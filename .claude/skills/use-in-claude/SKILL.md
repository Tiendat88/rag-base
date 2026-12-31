---
name: use-in-claude
description: Connect ragbase to Claude Code, Claude Desktop or another MCP client so a person can ask about the documents there, without an API key. Use for "MCP", "connect to Claude", "ask from Claude", "use it in Claude Desktop".
---

# Use it in Claude

The person's own Claude does the thinking and calls the store's tools. No API key is needed.

## Claude Code, in this repository

`.mcp.json` is already here. Start Claude Code in this folder, approve the `ragbase` server, check with `/mcp`.

## Claude Code, from everywhere

```bash
claude mcp add --scope user ragbase -- uv --directory /full/path/to/this/repo run --quiet ragbase mcp
```

## Claude Desktop

Settings → Developer → Edit Config, then restart the app:

```json
{
  "mcpServers": {
    "ragbase": {
      "command": "/full/path/to/uv",
      "args": ["--directory", "/full/path/to/this/repo", "run", "--quiet", "ragbase", "mcp"]
    }
  }
}
```

Use the full path from `which uv`: the app does not know your shell's PATH.

Both ways run on this machine with the permissions of `LOCAL_USER`.

## A team, over the network

Needs a deployed server with `AUTH_MODE=token` (`deploy` skill). Make one token per person:

```bash
uv run ragbase token create mai@example.com
```

The person then runs, with their own token:

```bash
claude mcp add --scope user --transport http ragbase https://docs.example.com/mcp --header "Authorization: Bearer rb_…"
```

Custom connectors on claude.ai sign in with OAuth, which ragbase does not have. To add it, put an OAuth provider in
front and replace the token check in `mcp_server.Tokens` and `auth.email_of`; read the current MCP authorization
documentation first.

## Check

Ask something only one document answers, and see that the answer links to it. Then ask as somebody with fewer rights.

- Server does not start: run `uv run ragbase mcp` by hand. It should wait silently. Anything printed to standard output
  breaks the protocol, so log to standard error only.
- Claude answers from general knowledge: say "look in our documents". For everyday use put that into the instructions
  of the project.
- How tools are used is described in `INSTRUCTIONS` in `src/ragbase/mcp_server.py` and in `tools.SPECS`.
