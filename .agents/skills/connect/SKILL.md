---
name: connect
description: Ask about the documents from Claude Code, Codex, Antigravity, OpenCode, Cursor, VS Code Copilot, Gemini CLI, Claude Desktop or another MCP client, without an API key. Use for "MCP", "connect", "use it in Codex", "ask from Claude", "use it in my editor".
---

# Connect an assistant

The person's own assistant does the thinking and calls the store's tools. No API key is needed. Everything here runs on
this machine with the permissions of `LOCAL_USER`.

## In this folder

The settings are already here. Open the folder in the tool, allow the server `ragbase` if it asks, and ask something.

| Tool | Settings | Check |
| --- | --- | --- |
| Claude Code | `.mcp.json` | `/mcp` |
| Codex | `.codex/config.toml`, read only after the person trusts the folder | `/mcp` |
| Antigravity | `.agents/mcp_config.json` | `/mcp` |
| OpenCode | `opencode.json` | `opencode mcp list` |
| Cursor | `.cursor/mcp.json` | Settings → MCP |
| VS Code with Copilot | `.vscode/mcp.json` | "MCP: List Servers" |
| Gemini CLI | `.gemini/settings.json` | `/mcp` |

## From every folder

Put the full path of this repository in place of `/path/to/rag-base`.

```bash
claude mcp add --scope user ragbase -- uv --directory /path/to/rag-base run --quiet ragbase mcp
codex mcp add ragbase -- uv --directory /path/to/rag-base run --quiet ragbase mcp
agy mcp add ragbase -- uv --directory /path/to/rag-base run --quiet ragbase mcp
```

OpenCode: in `~/.config/opencode/opencode.json`, the block from `opencode.json` here with
`["uv", "--directory", "/path/to/rag-base", "run", "--quiet", "ragbase", "mcp"]` as `command`.

Claude Desktop (Settings → Developer → Edit Config), Cursor (`~/.cursor/mcp.json`) and most other clients:

```json
{
  "mcpServers": {
    "ragbase": {
      "command": "/full/path/to/uv",
      "args": ["--directory", "/path/to/rag-base", "run", "--quiet", "ragbase", "mcp"]
    }
  }
}
```

Desktop apps do not know the shell's PATH: use the full path from `which uv`.

## A team, over the network

Needs a deployed server with `AUTH_MODE=token` (`deploy` skill). Make one token per person:

```bash
uv run ragbase token create mai@example.com
```

The person then connects to `https://docs.example.com/mcp` with their own token:

```bash
claude mcp add --scope user --transport http ragbase https://docs.example.com/mcp --header "Authorization: Bearer rb_…"
codex mcp add ragbase --url https://docs.example.com/mcp --bearer-token-env-var RAGBASE_TOKEN
agy mcp add --header "Authorization: Bearer rb_…" ragbase https://docs.example.com/mcp
opencode mcp add ragbase --url https://docs.example.com/mcp --header "Authorization=Bearer rb_…"
```

Custom connectors on claude.ai and ChatGPT sign in with OAuth, which ragbase does not have. To add it, put an OAuth
provider in front and replace the token check in `mcp_server.Tokens` and `auth.email_of`; read the current MCP
authorization documentation first.

## Check

Ask something only one document answers, and see that the answer links to it. Then ask as somebody with fewer rights.

- Server does not start: run `uv run ragbase mcp` by hand. It should wait silently. Anything printed to standard output
  breaks the protocol, so log to standard error only.
- The first search is slow or times out: it downloads the search models. Run `uv run ragbase search "test"` once first.
- The assistant answers from general knowledge: say "look in our documents". For everyday use put that into the
  instructions of the project.
- The assistant reads the files in `samples/` directly instead of asking the store: say "with the ragbase tools". From
  another folder this does not happen.
- How tools are used is described in `INSTRUCTIONS` in `src/ragbase/mcp_server.py` and in `tools.SPECS`.
