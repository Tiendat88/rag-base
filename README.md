# ragbase

**A base for your own RAG system, made to be handed to your coding agent.**

Works with Claude Code, Codex, Antigravity, OpenCode, Cursor, VS Code Copilot and Gemini CLI.

[Tiếng Việt](README.vi.md)

RAG means: the assistant looks things up in *your* documents before it answers, and shows where it found them. A demo takes
an afternoon. What takes months is the rest: rights, files that change, tables that must be counted, numbers nobody
invented, knowing whether a change made it better. That rest is what you get here:

- **Code that runs**: about 4,000 lines of Python on Postgres. No RAG framework, so you and your agent can read all of it.
- **The design**, with the reason for each decision and when to decide otherwise.
- **The experience**: what goes wrong, how it looks and what helps.
- **The well-known techniques**, as switches: HyDE, multi-query, corrective RAG, graph RAG, multimodal. With what each repairs
  and costs, so you choose by need and not by name.
- **Twelve skills**, step-by-step recipes your agent follows, from "I only have an idea" to a server for a team.

## Start with your agent

You need one of the agents below and [Docker](https://docs.docker.com/get-docker/). Programming knowledge helps, but is not required.

```bash
git clone https://github.com/Tiendat88/rag-base && cd rag-base
```

| Your agent | Start it | Guide and skills | Asks your documents through |
| --- | --- | --- | --- |
| Claude Code | `claude` | `CLAUDE.md` → `AGENTS.md`, `.claude/skills` | `.mcp.json` |
| Codex | `codex`, and trust the folder | `AGENTS.md`, `.agents/skills` | `.codex/config.toml` |
| Antigravity | open the folder, or `agy` | `AGENTS.md`, `.agents/skills` | `.agents/mcp_config.json` |
| OpenCode | `opencode` | `AGENTS.md`, `.agents/skills` | `opencode.json` |
| Cursor | open the folder | `AGENTS.md`, `.agents/skills` | `.cursor/mcp.json` |
| VS Code Copilot | open the folder | `AGENTS.md`, `.agents/skills` | `.vscode/mcp.json` |
| Gemini CLI | `gemini` | `AGENTS.md`, `.agents/skills` | `.gemini/settings.json` |

All of it is in the repository, nothing to copy. Another agent: tell it to read `AGENTS.md`.

Then say what you want, in your own language:

> Read AGENTS.md. I want an assistant that answers questions about ______. The documents are in ______, and ______ will
> use it. Use the design skill: ask me what you need to know, write DESIGN.md, then build the first version with some of my
> files.

Only want to see it work first?

> Set it up with the sample documents and show me what it can do.

Later:

> - This answer is wrong: "…". Find out why.
> - Our documents are in Notion. Add that.
> - Only management may see the folder Contracts.
> - Put it on a server for my team.

## Or by hand

```bash
make demo                                            # install, start the database, load the samples, search once
uv run ragbase search "e-bike rental for a week"
uv run ragbase ask "How many days of leave do I get?"  # needs Claude credentials, see below
```

Needs [uv](https://docs.astral.sh/uv/) and Docker. The first start downloads about 1.7 GB of search models. Everything except
the answers then runs on your machine, without a key.

**Answers**, one of two ways:

- **In your agent, no API key:** open this folder in it and allow the server `ragbase`. Ask
  "Using ragbase: how many repair orders are waiting for parts?" [From other folders, Claude Desktop, a team](.agents/skills/connect/SKILL.md)
- **`ragbase ask` and the API**, which answer with Claude:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

There is no web page: ask in your agent, or put your own interface in front of the [API](docs/06-api.md).

## What it does

```mermaid
flowchart LR
  F[Folder or Google Drive] --> P[Sections: headings, tabs, pages] --> M[Hide secrets] --> D[(Postgres)]
  Q[Question + person] --> S[Vectors + rare words] --> R[Reranker] --> C[Claude with tools] --> V[Check numbers and sources] --> A[Answer with links]
  D --> S
```

| | |
| --- | --- |
| **Loads** | Markdown, text, saved web pages, Word, Excel, CSV, PowerPoint, PDF with text, transcripts, Google Docs, Sheets and Slides. Follows changes by itself, and stops when a change looks like an accident. |
| **Searches** | By meaning and by rare words, without regard to accents, then sorted by a reranker. Many languages. |
| **Respects rights** | Folder → groups → people. In the database query, not in the prompt. No rule means closed. |
| **Counts** | "How many" goes through every row of a table, in code. |
| **Cites** | Heading, page, tab or minute. Links are set by code; numbers that occur in no document are sent back. |
| **Hides** | Passwords, keys, ID numbers, before they are stored or sent. |
| **Measures** | Right document found, answers correct, leaks. |
| **Connects** | MCP for Claude, Codex, Antigravity, OpenCode, Cursor and others; JSON API. |

## The knowledge

| | |
| --- | --- |
| [RAG in plain words](docs/00-rag-in-plain-words.md) | the terms, and when you do not need it |
| [Architecture](docs/01-architecture.md) | parts, decisions, alternatives |
| [Loading](docs/02-loading.md) · [Search](docs/03-search.md) · [Answering](docs/04-answering.md) | how and why, step by step |
| [Permissions and privacy](docs/05-permissions-and-privacy.md) | what is protected and what is not |
| [API](docs/06-api.md) · [Deploy](docs/07-deploy.md) | interface and server |
| [**Design your own**](docs/08-design-your-own.md) | from your questions to a plan |
| [**What goes wrong**](docs/09-lessons.md) | symptoms, causes, remedies |
| [**Techniques**](docs/10-techniques.md) | agentic, modular, HyDE, CRAG, graph, multimodal and others |

For agents: [AGENTS.md](AGENTS.md) and the [skills](.agents/skills).

## State of things

Version 0.1. Tested automatically on a real Postgres: loading, rights, masking, counting, the answer loop and every
optional technique with a scripted model, API and MCP. Tried by hand: local search models, the container image, and questions over MCP from Claude Code, Codex and
Antigravity. OpenCode was seen to load the skills and connect, without a full answer. The settings for Cursor, VS Code and Gemini CLI follow
their documentation and have not been opened there. **Not yet tried
against the live services:** `ragbase ask` and the optional techniques with the Claude API, Voyage and Google Drive. If you are the first, please report
how it went.

Not included: single sign-on, OAuth for claude.ai connectors, more than one source at a time.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · Apache License 2.0. The company in the samples, Lotus Bikes, is invented.
