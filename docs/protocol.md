# Task relay protocol v1

Except for `GET /health`, use `Authorization: Bearer <peer token>`. Mutations use JSON and a bounded body; all responses are JSON. Successful tasks have `id`, `seq`, `sender`, `recipient`, `text`, `status`, `created`, `result`, and `updated`. The server assigns identity and timestamps.

| Operation | Body / result |
|---|---|
| POST /v1/tasks | JSON `recipient`, `key` (idempotency key), `text`. Returns 201 on create, 200 on exact retry. |
| GET /v1/inbox?after=0 | Returns addressed tasks with `tasks`, `next_after`, and `has_more`; maximum 50 per page. |
| GET /v1/history?after=0 | Paginated task history for the caller’s approved read/full routes; includes incoming and outgoing tasks. |
| GET /v1/tasks/{id} | Sender and recipient can read state. Unrelated peers see 404. |
| POST /v1/tasks/{id}/result | Recipient only. JSON `status` (`completed` or `failed`) and `result`. Exact retry returns the saved result. |
| GET /health | Local liveness only. |

409 means a retry disagrees with saved content. There are no subscriptions or worker leases yet. Do not put credentials, private files, real customer data, or approval tokens into text fields. There is no authorization inheritance: a sender can enqueue text but cannot command another connector or bypass its confirmation requirements.

## Extending the relay

An adapter implements submit, inbox, get, and result. Keep agent/task coordination separate from the tools the coding agent uses to do the work. For future public interoperability, see [A2A and MCP](https://a2a-protocol.org/latest/topics/a2a-and-mcp/). Use official APIs, apply narrowly scoped credentials, and add integration tests for each host before calling it connected. Do not treat authenticated transport as approval for downstream work.
