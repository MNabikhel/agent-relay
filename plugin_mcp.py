"""Private stdio MCP entrypoint for an owner-controlled ChatGPT tunnel."""
import os

from mcp_adapter import main


if __name__ == "__main__":
    mode = os.environ.get("RELAY_PLUGIN_MODE", "read")
    if mode not in ("read", "write"):
        raise SystemExit("RELAY_PLUGIN_MODE must be read or write.")
    # Default discovery is read-only; server-side per-route access still applies.
    main(write_enabled=(mode == "write"))
