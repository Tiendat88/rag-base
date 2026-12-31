---
name: setup
description: Get ragbase running on this machine and load the person's own documents. Use for "set it up", "install", "run it", "start", "load my files", or when nothing works yet.
---

# Set up

Do the steps yourself and check each one before the next. Tell the person what is happening in a sentence.

## 1. Tools

Check `docker info` and `uv --version`.

- No uv: `curl -LsSf https://astral.sh/uv/install.sh | sh` (Windows: `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`). Ask before installing.
- No Docker: ask the person to install and start Docker Desktop. Instead of Docker, any Postgres 15 or later with the `vector` extension 0.8 or later works: put its address in `DATABASE_URL`.
- Windows without `make`: run the lines of the `Makefile` one by one.

## 2. Try it with the sample documents

```bash
make demo
```

The first run downloads about 1.7 GB of search models. It ends with search results for a question about leave, and
"Handbook / Leave policy.md" should be first. If not: `uv run ragbase doctor` and follow what it says.

Port 5544 taken: set `DB_PORT` and the port inside `DATABASE_URL` in `.env`, then again.

Show the person the difference permissions make:

```bash
uv run ragbase search "senior mechanic salary" --as staff@example.com
uv run ragbase search "senior mechanic salary" --as mai@example.com
```

## 3. Answers

Two ways. Ask which one they want:

- **In the assistant they already use (Claude Code, Codex, Antigravity, OpenCode…), no API key:** the `connect` skill. The quickest.
- **With `ragbase ask` or the API, for a program or an interface of their own:** needs Claude credentials: `ant auth login`,
  or `ANTHROPIC_API_KEY` in `.env`. The person enters the key into the file; do not ask for it in the chat. Then
  `uv run ragbase ask "how many days of leave do I get"`. For an interface: docs/06-api.md.

## 4. Their own documents

Ask: where are the documents, and who may read what?

1. In `.env`: `SOURCE=folder` and `SOURCE_FOLDER=/their/folder`, or Google Drive (docs/02-loading.md).
2. Copy `samples/permissions.csv` and `samples/members.csv` to `config/`, point `PERMISSIONS_FILE` and `MEMBERS_FILE`
   there, and fill them in with the person: the `permissions` skill. For one person alone, two lines do:
   `permissions.csv` with `path,groups` and `,all`; `members.csv` with `email,groups` and `me@example.com,admin`, and
   the same address in `LOCAL_USER`.
3. Before the first load, count the files. Local models make about one passage per second on a laptop processor, so
   more than a few hundred files are better loaded with Voyage: the `change-models` skill.
4. `uv run ragbase sync`. The sample documents disappear by themselves, because the source is the same kind. If you
   changed to another kind of source: `uv run ragbase forget folder`.
5. `uv run ragbase status`: go through what was not loaded and why, and which documents only admins can see.
6. Ask five real questions together. Write them into `config/questions.yaml`: the `measure` skill.

## Finished when

`ragbase doctor` has no FAIL, `ragbase status` holds no surprises, and the person has asked a question of their own and
opened its source.
