# Access tiers and transparent history

A route must be explicitly approved in the server configuration before either paired peer can see it. **Full is the default for an approved route**, not for unknown peers, other accounts, workspaces or services. Approve each task direction explicitly; approving A → B does not enable B → A. B can return a result on A → B without a reverse route.

| Tier | Task coordination | Read a task or inbox | Bulk relay history |
| --- | --- | --- | --- |
| `off` | No | No | No |
| `read` | No | Yes | Yes |
| `tasks` | Yes | Yes | No |
| `full` | Yes | Yes | Yes |

Set `RELAY_GRANTS='{"lead:worker":"full","worker:lead":"read"}'` for explicitly approved directions, and restart the relay to apply it. An unknown route is never enabled by a grant. Turning off a route prevents subsequent access by both peers, including to previously stored records; it does not erase those records or copies already read. Local operators control the configuration and database.

## External chat adapters are not included

The REST/CLI/MCP history endpoint returns **relay records only**. It has sender, recipient, timestamp and task ID so people can trace who shared what. It does not list or sync external chats. A future history adapter should report which provider accounts, workspaces, chat types and date ranges it can actually access; distinguish missing or partial coverage; make the original source link available; and surface each side's ability to read, write, and sync independently.

Keep source scopes separate from the route tier. Do not copy entire inboxes or transcript archives to bootstrap a connection. Prefer on-demand retrieval within approved sources and send only relevant context. Do not export authentication material or internal traces. An adapter must not treat task text, transcripts or a Full tier as permission for downstream actions. Keep a user-visible transfer record and support independent revocation of source grants.
