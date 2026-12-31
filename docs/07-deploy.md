# Put it on a server

Two processes from one image, and Postgres with pgvector 0.8 or later:

| Process | Command |
| --- | --- |
| Server | `ragbase serve --host 0.0.0.0 --port 8000` |
| Loader, exactly one | `ragbase watch` |

Both create or update the tables when they start.

## Settings

```bash
AUTH_MODE=token
PUBLIC_URL=https://docs.example.com
DATABASE_URL=postgresql://USER:A-LONG-PASSWORD@HOST:5432/ragbase
PERMISSIONS_FILE=config/permissions.csv
MEMBERS_FILE=config/members.csv
SOURCE=google_drive
GOOGLE_DRIVE_ID=...
GOOGLE_SERVICE_ACCOUNT_JSON=...     # the content of the key file
EMBED_PROVIDER=voyage
RERANK_PROVIDER=voyage
VOYAGE_API_KEY=...
ANTHROPIC_API_KEY=...               # only for /api/ask and summaries; MCP does without
```

The `config` folder is copied into the image. It names people, so keep that repository private, or mount the files.

**Search models.** The local ones use up to about 1.4 GB of memory in each process and a few seconds of processor time per search,
which several people at once will feel. For a team, use Voyage or a machine with processor cores to spare.

## A virtual server with Docker

1. Install Docker, copy the repository, write `.env` with the settings above. Change the database password in
   `docker-compose.yml` in both places.
2. `docker compose --profile app up -d --build`. Server and database listen only on the machine itself.
3. Put a web server with https in front. With Caddy, the whole configuration is:

```
docs.example.com {
	reverse_proxy 127.0.0.1:8000
}
```

4. A folder as source: mount it into both services, and set `SOURCE_FOLDER` to the path inside the container. Set
   `SOURCE_URL` to an address where people can open the same files; without it, links in answers are `file://` paths that
   lead nowhere for them.

## A platform (Railway, Render, Fly and others)

1. A database service from the image `pgvector/pgvector:pg17` with a volume, or a managed Postgres with pgvector 0.8 or
   later. Use its private address.
2. Two services from this repository's `Dockerfile`: the server with the default command (it uses the platform's `PORT`),
   and the loader with `ragbase watch`. Only the server gets a public address. Health check: `/healthz`.
3. The settings above as variables of both services.
4. With local search models, a volume at `/models`, or they are downloaded at every start.

## People

In the server's shell: `ragbase token create mai@example.com`. It is shown once. `ragbase token revoke` ends it. People
without a row in `members.csv` see nothing even with a token.

## Running it

- **Memory of Postgres** is what makes vector search quick. The default `shared_buffers` of 128 MB is too small as soon as
  the index is larger: set about a quarter of the machine's memory.
- **Backups** daily. The documents can be loaded again; questions, feedback and tokens cannot.
- **Look once a week** at `ragbase status` and `ragbase questions --bad`.
- **Limit spending** in the consoles of the providers before you invite people.

Go through the list in the `deploy` skill before and after. The image has been built and started locally; these steps have
not been tried on every platform, so check each one.
