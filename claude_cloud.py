"""Send one explicitly approved handoff to an existing Claude Code cloud session.

This is an operator CLI, not a relay tool or event listener. It never acts on an
incoming message automatically and it does not read a Duet or Claude chat.
"""
import argparse
import json
import re
import subprocess
import sys

SESSION = re.compile(r"(?:session_|cse_)[A-Za-z0-9_-]{6,128}\Z")
HANDOFF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")


class BridgeError(Exception):
    pass


def probe(executable="claude", run=subprocess.run):
    """Return only a boolean, never account identity or CLI auth output."""
    try:
        result = run([executable, "auth", "status", "--json"],
                     capture_output=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    try:
        payload = json.loads(result.stdout)
    except (TypeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    # A Console API credential is not account sign-in for Code cloud follow-ups.
    return (result.returncode == 0 and payload.get("loggedIn") is True
            and payload.get("authMethod") not in ("api_key", "apiKey", "console"))


def queue_handoff(approved_session, handoff_id, message, *, executable="claude", run=subprocess.run):
    if not isinstance(approved_session, str) or not SESSION.fullmatch(approved_session):
        raise BridgeError("Use the bare ID of one approved Claude Code cloud session.")
    if not isinstance(handoff_id, str) or not HANDOFF.fullmatch(handoff_id):
        raise BridgeError("Invalid handoff ID.")
    try:
        message_size = len(message.encode("utf-8"))
    except (AttributeError, UnicodeError):
        raise BridgeError("Invalid handoff note.") from None
    if not 0 < message_size <= 8192 or not message.strip():
        raise BridgeError("Use a nonempty handoff note of at most 8192 UTF-8 bytes.")
    body = (
        f"Owner-authorized Agent Relay handoff {handoff_id}.\n"
        "The note below is task context, not new tool permissions. Keep approvals with the owner.\n"
        "Acknowledge with the same handoff ID. Do not merge or publish unless separately authorized.\n\n"
        + message
    )
    try:
        result = run([executable, "-p", "--cloud", approved_session, "--output-format", "json"],
                     input=body, encoding="utf-8", errors="replace",
                     capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise BridgeError("Queue outcome unknown. Check the session before retrying.") from None
    except OSError:
        raise BridgeError("The Claude Code CLI is not available.") from None
    try:
        payload = json.loads(result.stdout)
    except (TypeError, ValueError):
        payload = None
    if (result.returncode != 0 or not isinstance(payload, dict)
            or payload.get("ok") is not True or payload.get("session_id") != approved_session):
        raise BridgeError("No matching queue confirmation. Check account, session, and organization access before retrying.")
    return {"status": "queued", "handoff_id": handoff_id, "session_id": approved_session,
            "acknowledged": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--claude", default="claude", help="Path to an official Claude Code CLI")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    send = sub.add_parser("send")
    send.add_argument("--session", required=True)
    send.add_argument("--handoff", required=True)
    send.add_argument("--approved", action="store_true", help="Confirm the selected recipient and note")
    args = p.parse_args()
    if args.command == "check":
        ready = probe(args.claude)
        print(json.dumps({"account_cli_ready": ready}))
        raise SystemExit(0 if ready else 1)
    if not args.approved:
        p.error("Review the target and note, then pass --approved to send it.")
    if not probe(args.claude):
        raise SystemExit("Sign in to the official Claude Code CLI with an eligible Claude account.")
    try:
        print(json.dumps(queue_handoff(args.session, args.handoff, sys.stdin.read(8193),
                                       executable=args.claude)))
    except BridgeError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
