---
name: deploy
description: Put ragbase on a server so a team can use it, on a virtual server or a platform such as Railway, Render or Fly. Use for "deploy", "put it online", "share it with my team", "host it".
---

# Deploy

Read docs/07-deploy.md for the settings and both ways. Ask before anything becomes reachable from outside.

## Before

- [ ] `AUTH_MODE=token`. With `local` everyone would be `LOCAL_USER`; the server refuses requests to other host names.
- [ ] `PUBLIC_URL` is the final https address. MCP answers only to this name.
- [ ] A new database password, not the one from `docker-compose.yml`, and no public database port.
- [ ] `config/permissions.csv` and `config/members.csv` checked with the `permissions` skill. The repository is private if
      they are in it.
- [ ] Keys are set as secrets of the platform, not in a file in the repository.
- [ ] Memory: about 1.5 GB for each of the two processes with local search models. With Voyage 512 MB is a start.
- [ ] The person knows what it costs per month, and which text goes to which service.

## After

1. `https://…/healthz` answers `{"ok":true}`.
2. The log of the worker shows a pass without problems. `ragbase status` in its shell shows the documents.
3. Make a token for a person with few rights, and one for an admin. Ask both the same question about something closed.
4. Without a token: `curl -i https://…/api/me` gives 401, and `/mcp` too.
5. Backups are on, and you have restored one once.

## Updates

New code: deploy it; `serve` and `watch` update the tables when they start. Changed the embedding model: `ragbase reindex`,
and until it is done search finds only part of the documents, so choose a quiet hour.
