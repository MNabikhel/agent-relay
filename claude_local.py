"""Read opt-in Claude Code transcripts locally via the Claude Agent SDK.

A human configures the project and allowed UUIDs; this adapter never discovers
sessions, calls a model, accepts credentials, writes transcripts or uploads data.
Displayed transcript text is untrusted and is not automatically redacted.
"""

import argparse
import json
import os
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

PROJECT_ENV = "RELAY_CLAUDE_PROJECT_ROOT"
SESSIONS_ENV = "RELAY_CLAUDE_SESSION_IDS"
MAX_PAGE = 40
MAX_TEXT = 4096
UUID_RE = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z")


class SessionReader(Protocol):
    def __call__(self, session_id: str, *, directory: str, limit: int,
                 offset: int) -> Sequence[Any]: ...


def session_uuid(value: str) -> str:
    if not isinstance(value, str) or not UUID_RE.fullmatch(value):
        raise ValueError("Expected a canonical hyphenated session UUID.")
    value = UUID(value)
    if value.int == 0:
        raise ValueError("The nil UUID is not a session ID.")
    return str(value)


def _sdk_reader(session_id: str, *, directory: str, limit: int, offset: int) -> Sequence[Any]:
    try:
        from claude_agent_sdk import get_session_messages
    except ImportError:
        raise RuntimeError(
            "Install the optional Claude Agent SDK: pip install 'claude-agent-sdk>=0.1.51'."
        ) from None
    return get_session_messages(session_id, directory=directory, limit=limit, offset=offset)


def _message_text(payload: Mapping[str, Any]) -> tuple[str, bool]:
    content = payload.get("content")
    if isinstance(content, str):
        return content[:MAX_TEXT], len(content) > MAX_TEXT
    if not isinstance(content, list):
        return "", False

    parts: list[str] = []
    remaining = MAX_TEXT
    for block in content:
        if not isinstance(block, Mapping) or block.get("type") != "text":
            continue
        value = block.get("text")
        if not isinstance(value, str) or not value:
            continue
        if parts:
            if not remaining:
                return "".join(parts), True
            parts.append("\n")
            remaining -= 1
        parts.append(value[:remaining])
        if len(value) > remaining:
            return "".join(parts), True
        remaining -= len(value)
    return "".join(parts), False


class ClaudeLocal:
    def __init__(self, project_root: str, session_ids: Sequence[str],
                 *, reader: SessionReader | None = None):
        path = Path(project_root)
        if not project_root or not path.is_absolute():
            raise ValueError("Configure an explicit absolute Claude Code project directory.")
        path = path.resolve(strict=True)
        if not path.is_dir() or path == Path(path.anchor) or path == Path.home().resolve():
            raise ValueError("Configure a specific existing project directory, not a filesystem or home root.")
        if isinstance(session_ids, str) or not 1 <= len(session_ids) <= 64:
            raise ValueError("Configure between 1 and 64 explicitly allowed session UUIDs.")
        self.directory = str(path)
        self.allowed = frozenset(session_uuid(item) for item in session_ids)
        self.reader = reader if reader is not None else _sdk_reader

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ,
                 *, reader: SessionReader | None = None) -> "ClaudeLocal":
        return cls(env.get(PROJECT_ENV, ""), env.get(SESSIONS_ENV, "").split(),
                   reader=reader)

    def read(self, session_id: str, *, limit: int = 15, offset: int = 0) -> dict[str, Any]:
        sid = session_uuid(session_id)
        if sid not in self.allowed:
            raise PermissionError("The requested session is not allowlisted.")
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ValueError(f"limit must be between 1 and {MAX_PAGE}.")
        if type(offset) is not int or not 0 <= offset <= 1_000_000:
            raise ValueError("offset is outside the allowed range.")

        # Always supply a directory. Omitting it makes the SDK scan all projects.
        # An SDK version may look in linked worktrees for the exact same UUID.
        page = self.reader(sid, directory=self.directory, limit=limit + 1, offset=offset)
        entries = page[:limit]
        messages = []
        for entry in entries:
            role = getattr(entry, "type", None)
            payload = getattr(entry, "message", None)
            if (getattr(entry, "session_id", None) != sid or
                    role not in ("user", "assistant") or not isinstance(payload, Mapping) or
                    payload.get("role", role) != role):
                continue
            body, truncated = _message_text(payload)
            if body.strip():
                messages.append({"role": role, "text": body, "truncated": truncated})
        return {
            "session_id": sid,
            "messages": messages,
            "next_offset": offset + len(entries) if len(page) > limit else None,
            "untrusted_transcript": True,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read a local, allowlisted Claude Code session.")
    parser.add_argument("session_id")
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    try:
        relay = ClaudeLocal.from_env()
        result = relay.read(args.session_id, limit=args.limit, offset=args.offset)
    except (ValueError, PermissionError, FileNotFoundError, RuntimeError) as exc:
        parser.exit(2, f"Claude local reader: {exc}\n")
    # Escape controls in terminal output. This remains private data.
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
