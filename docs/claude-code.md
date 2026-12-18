# Connect Claude Code and Codex

These are four different connections. Test them separately.

| Connection | What verifies it | What it cannot prove |
| --- | --- | --- |
| Local Claude Code → Agent Relay MCP | Claude Code reports the server is connected; the MCP tools exchange a task and result with the relay | That a hosted Claude account is signed in |
| Local Codex → Agent Relay MCP | Codex lists the adapter, and using `relay_inbox` / `relay_get` in a real session returns matching data | That ChatGPT Dots exposes the same MCP configuration |
| Selected local Claude Code transcript | The official SDK returns text from the configured project/session only | Access to Claude.ai, other projects, Duet or arbitrary cloud histories |
| Existing Claude Code cloud session | Signed-in CLI queues one approved note; an acknowledgment with the matching handoff ID verifies receipt | Cloud transcript access, instant execution or personal Duet access |

## Local Claude Code and Codex

Follow the README to start the loopback relay. On the same machine install the MCP requirements. Give each host only its own `RELAY_TOKEN`; keep tokens out of Git, terminal logs, and shared config files. Start the host from an environment that supplies that token. Register the absolute path of the adapter from your own shell:

```sh
claude mcp add --scope local --transport stdio agent-relay -- python3 /path/to/mcp_adapter.py
claude mcp list
codex mcp add agent-relay -- python3 /path/to/mcp_adapter.py
codex mcp list --json
```

Some Codex launches filter inherited variables; set `env_vars = ["RELAY_TOKEN", "RELAY_URL"]` under `[mcp_servers.agent-relay]` in your own local Codex config if needed. Run the real host with its peer's token, not the token belonging to the other host. Then submit a synthetic handoff with a unique ID, use `relay_inbox` in the worker, and use `relay_result` and `relay_get` to verify the matching receipt. Check [Claude Code MCP setup](https://code.claude.com/docs/en/mcp) for host-specific permissions.

## Selected local transcript

Install `python -m pip install -r requirements-claude.txt` on the same computer as the local Claude Code transcript. Configure an absolute project directory and an explicit space-separated list of private local session UUIDs. Never use a public transcript Share link.

```sh
RELAY_CLAUDE_PROJECT_ROOT=/path/to/project RELAY_CLAUDE_SESSION_IDS=UUID \
  python3 claude_local.py UUID --limit 15
```

This returns bounded user/assistant text and an offset. It does not read other session IDs, upload content, return tool payloads, or start a model. Text may still contain sensitive details; it is **not redacted**. Review before sharing. For the origin of the reader see [Anthropic's session-browser guide](https://platform.claude.com/cookbook/claude-agent-sdk-05-building-a-session-browser).

## Existing Claude Code cloud session

Install the official Claude Code CLI and sign in through its own `claude auth login` flow. No credentials are needed by Agent Relay itself. Check readiness and copy the bare ID of **one** owner-approved Code cloud session from Claude Code's session menu. This tool cannot discover, create, or message a personal Duet session.

```sh
python3 claude_cloud.py check
printf '%s' 'Synthetic connectivity check only. Do not edit anything.' |
  python3 claude_cloud.py send --session session_PRIVATE --handoff DEMO-01 --approved
```

The wrapper invokes the [official cloud follow-up command](https://code.claude.com/docs/en/claude-code-on-the-web#send-follow-ups-from-the-cli) with fixed flags and passes the approved note as text on stdin. `queued` is not an acknowledgment. Check the selected session for the matching handoff ID before believing delivery, and check it before retrying an ambiguous send or timeout. There is no background sending, automatic retry, or permission override.

## Personal Duet and personal Dot

The verified shared-app path is [the Gmail draft protocol](duet-handoff.md). Opening Duet in a browser is an interactive, account-scoped option, not a persistent API. A future cloud Dot MCP connection needs both a workspace that supports installing custom MCP and a separately authorized remotely hosted service. Neither this local config nor the Claude Code wrappers grant that access.
