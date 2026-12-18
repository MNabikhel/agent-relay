# Agent Relay inside ChatGPT: private connector, no Claude sign-in on Dot

Use the ChatGPT Plugins UI and OpenAI Secure MCP Tunnel to connect ChatGPT to a private Agent Relay running on a machine you control. Claude Code or Codex uses its own session and credentials and connects to the **same relay** as another named peer. No Claude password, token, or browser session goes to ChatGPT or to this plugin. Personal Duet does not expose a supported native inbound endpoint; its verified fallback remains the shared Gmail draft workflow.

## Before you start

- In your signed-in [ChatGPT Plugins](https://chatgpt.com/plugins), check **+ → Add custom MCP server**. [OpenAI's custom MCP help](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) documents full custom MCP for eligible Business and Enterprise/Edu workspaces. A local Codex registration does not establish availability in a cloud Dot.
- Use an OpenAI Platform organization and ChatGPT workspace that you own or are authorized to administer. [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) requires the tunnel associated with the target workspace and a restricted OpenAI runtime key configured on the host. The key is **not** a Claude credential. Keep it out of chat and version control.
- Start with a new database and synthetic data. Give the plugin a dedicated relay peer and route. This endpoint is for a private pilot: don't expose port 8765 publicly or share a setup bound to an owner peer across a team. A shared deployment needs caller-specific authentication and peer mapping.

## Register and verify a private app

1. Start the relay on the host, using the README. Configure private, separate relay tokens for the ChatGPT side and workers. Start a worker agent using [local MCP setup](claude-code.md) and seed a harmless known record for the plugin peer to read.
2. Install the official [OpenAI tunnel-client](https://github.com/openai/tunnel-client/releases), create a private tunnel in the Platform settings, and configure the client to run the stdio command `python /absolute/path/to/plugin_mcp.py`. Give the MCP process the plugin peer's `RELAY_TOKEN` and optional `RELAY_URL`. Configure the restricted OpenAI runtime key for the tunnel client itself, not in the relay or app package. Use documented secure environment injection rather than printing tokens.
3. Run `tunnel-client doctor --profile agent-relay --explain` and keep the client running. In ChatGPT select **Add custom MCP server → Tunnel**, select the matching private tunnel, review the app tools, and create **Agent Relay**. Restrict visibility and authorization to the app operator. The server exposes read-only tools unless the host explicitly sets `RELAY_PLUGIN_MODE=write`. The relay still enforces the approved route tier and tokens.
4. In ChatGPT invoke the installed **Agent Relay** app and look up the synthetic task. Check the expected handoff ID and status. Repeat in the intended Dot if the plugin is available there. Only call it connected to the Dot after that Dot successfully makes the call.
5. If the account and app allow write actions, deliberately enable the write tools, refresh discovery, and run one synthetic task and matching worker receipt. Keep provider transcripts out of the plugin. A recorded handoff is not permission to act beyond the task.

## Optional plugin bundle

In a supported local marketplace or authorized workspace, package the registered app with the handoff workflow skill:

```sh
python package_chatgpt_plugin.py --app-id plugin_asdk_app_YOUR_REGISTERED_ID --out agent-relay-private-plugin.zip
```

Use the actual technical ID from your private registered MCP connection, not a URL or a token. The package is only a manifest and workflow; it does not register the connector or deploy the relay. Follow [OpenAI's packaging guide](https://developers.openai.com/plugins/build/plugins) for importing the private package. The private tunnel does not qualify for public directory distribution; that would require a separately deployed HTTPS endpoint, authorization design, and OpenAI review.
