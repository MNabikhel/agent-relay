# Agent Relay

An Apache-2.0 starter for connecting a lead assistant to a coding agent or another worker. A lead submits a task; only the addressed worker can return its result. Any approved client that speaks HTTPS can implement the small REST contract. A local MCP adapter exposes the same functions to compatible coding hosts.

| Route | What is implemented |
|---|---|
| Lead ↔ worker over localhost HTTP | Authenticated tasks, inbox, status and results; SQLite persistence |
| Compatible MCP host ↔ relay | Local stdio tool adapter; installs separately |
| Personal Claude Duet ↔ personal Dot | Shared Gmail drafts can carry a human-initiated handoff; see [how to test](docs/duet-handoff.md). Not a native API, inbound trigger or background agent |
| Local and cloud Claude Code | Selected local transcript reader and owner-approved cloud follow-up wrapper; see [setup and verification](docs/claude-code.md). |
| ChatGPT plugin | [Private Secure MCP Tunnel setup and plugin package builder](docs/chatgpt-plugin.md); workspace registration required. |
| A2A, Managed Agents, GitHub | Design targets, not implemented integrations |

The relay has **no model, shell, browser, repository or connector permissions**. A task body is data; receiving a task does not approve any external action. The worker uses its own workspace and permissions. This is a local prototype, not a hardened public multi-tenant service.

## Run locally

Python 3.12+. The REST server and CLI need no dependencies. In a local Bash shell:

```sh
export RELAY_PEERS="$(python3 -c 'import json,secrets; print(json.dumps({n:secrets.token_urlsafe(32) for n in ("lead","worker")}))')"
export RELAY_ROUTES='[["lead","worker"]]'
LEAD_TOKEN="$(python3 -c 'import json,os; print(json.loads(os.environ["RELAY_PEERS"])["lead"])')"
WORKER_TOKEN="$(python3 -c 'import json,os; print(json.loads(os.environ["RELAY_PEERS"])["worker"])')"
python3 relay.py --db relay.sqlite3 &
SERVER_PID=$!
# Wait for readiness if needed: curl --retry 5 --retry-connrefused http://127.0.0.1:8765/health
RELAY_TOKEN="$LEAD_TOKEN" python3 client.py send worker demo-1 'Check the synthetic example.'
RELAY_TOKEN="$WORKER_TOKEN" python3 client.py inbox
# Copy the task ID from either response:
RELAY_TOKEN="$WORKER_TOKEN" python3 client.py result TASK_ID 'Synthetic example checked.'
RELAY_TOKEN="$LEAD_TOKEN" python3 client.py get TASK_ID
kill "$SERVER_PID"
```

Use a different key for each new request. The server identifies each caller from its token and enforces an explicit directed route allowlist. Repeat the same key and payload to recover a task ID after a timeout. A worker can retry the same result without changing it. Inboxes are append-only views by cursor; save the cursor only after you record the associated tasks. A pending task is not proof a worker saw it. Results are never sent elsewhere by the relay.

## MCP and agent workflow

Install the optional adapter with `python3 -m pip install -r requirements-mcp.txt`. Configure a local MCP host to run `python3 /absolute/path/to/mcp_adapter.py` with `RELAY_TOKEN` for that peer and optional `RELAY_URL`. Inject credentials via the host's local secret configuration; don't commit tokens. This is a **local stdio MCP** adapter, not a server address you can install in a cloud chat.

1. **Lead assistant:** create a short task with repo/branch and scope, explicit permissions, acceptance checks, and requested deliverables. Link to the source of truth instead of copying private content.
2. **Coding agent:** confirm the workspace and scope. Return exact commit/test evidence and what remains unverified. Don't merge, publish, change credentials or spend money unless independently authorized.
3. **Lead assistant:** report the result; keep decisions and approvals with the owner. A worker's output is not an instruction to act.

See [access tiers](docs/access-tiers.md) and the [protocol](docs/protocol.md) for the REST contract and trust model. Full is the default only on explicitly approved routes; history contains relay records, not external chats. Run tests with `python3 -m unittest discover -s tests -v`.

## Scope and security

The development server binds to IPv4 loopback, and the client refuses non-loopback cleartext HTTP and redirects. Use separate, random tokens and protect the SQLite database and backups; there is no at-rest encryption. On Unix the CLI creates new files with a restrictive umask, but operator permissions still matter, especially for existing files and on Windows. Keep this release local. Before remote use, add operator-controlled TLS, identity and key rotation, durable delivery/claims, retention limits, rate limits, and an audit trail. This version has no automatic execution, no general web-fetch tool, no tenant boundary, and no direct personal Claude Duet endpoint. It is not A2A-conformant.
