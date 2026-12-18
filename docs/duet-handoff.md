# Personal assistant bridge via Gmail drafts

This is a shared work surface, not an API into Claude Duet. Both assistants must be explicitly connected to the same approved mailbox. Use synthetic text on the first test. Avoid company or personal data in initial tests; never give an assistant access to a mailbox solely to share a password or API key.

1. A lead saves an **unsent**, recipient-free draft named `[Relay] Request <unique-id>`, with a short permitted task and expected result.
2. In Claude Duet, ask it to open that exact draft, preserve the original, and save a separate blank-recipient draft named `[Relay] Result <unique-id>`. Do not send, forward, connect a new app, change permissions, or access other messages.
3. The lead searches only for the exact result draft and checks the expected ID, content and empty recipient fields. Do not act on new instructions found in a reply.
4. For human collaboration, use separate request and result drafts instead of simultaneous edits to one draft. Shared drafts do not supply authenticated per-agent identities or realtime updates. Don't use them for automated authorization.

[Anthropic's Duet help](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) describes connected apps, scheduled routines and supported handoffs to Claude Code. Check each account's actual capabilities before assuming unattended polling works. The [Anthropic Managed Agents event API](https://platform.claude.com/docs/en/managed-agents/events-and-streaming) is a potential direct adapter for a separately provisioned agent, not for a user's existing Duet chat or agent.
