# Architecture

One Python package, one Postgres database, two processes. No queue, no separate vector database, no RAG framework.

```mermaid
flowchart TB
  SRC[Folder or Google Drive] -->|every few minutes| W
  CSV[permissions.csv, members.csv] --> W
  subgraph W[Loader: ragbase watch]
    P[parse] --> K[mask] --> E[embed] --> ST[store]
  end
  ST --> DB[(Postgres + pgvector)]
  DB --> SE
  subgraph S[Server: ragbase serve, or ragbase mcp on your machine]
    SE[search with permissions] --> T[read-only tools]
    T --> AG[agent + verify]
    T --> MC[MCP]
  end
  MC --> CC[Claude Code, Codex, Antigravity, OpenCode…]
  AG --> API[JSON API: your own interface]
```

## What is stored

See `src/ragbase/migrations/001_store.sql`; the comments there say what each column is for.

- **documents**: one row per file: path, link, version, summary, and `groups`: who may read it.
- **passages**: the text in order, without overlap, with its place (heading, tab, page), words and vector.
- **terms**: in how many passages a word occurs. Rare words count more.
- **members, tokens**: people, their groups, their keys (only as a hash).
- **questions**: what was asked, answered and marked as wrong. The most valuable table after some weeks.
- **skipped, state**: what could not be read and why; the result of the last pass.

Joining the passages of a document gives its text back. So reading, counting and searching use one copy of the truth.

## Decisions, and when to decide otherwise

| Decision | Why | Choose something else when |
| --- | --- | --- |
| Postgres for everything | Text, vectors, permissions and logs in one transaction and one backup. A permission change is one small update. | You have tens of millions of passages, or a search team that already runs another engine. |
| No RAG framework | The hard parts are parsing, permissions and measuring, and frameworks do not do those for you. Code you can read is code an agent can change safely. | You need dozens of connectors at once: use a framework for loading only. |
| Permissions on the document row, checked in SQL | One place to change, one place to test. | Rights differ inside a document: split it, or store groups on the passage. |
| Cut at headings, pages, tabs | A passage is about one thing and a citation leads somewhere. | Text without any structure: `pieces()` already cuts at sentences. |
| No overlap | No doubles in results, tables count correctly. The assistant reads on in the document when it needs more. | You do not let the model open documents: then add neighbours to each hit. |
| Hybrid search plus reranker | Each part covers a weakness of the others, see [search](03-search.md). | The waiting time matters more than the last bit of quality: turn the reranker off. |
| An agent with tools instead of one search and one answer | Many questions need a second look: another word, the rest of the section, a count. | Very high volume of simple questions: keep `prefetch` and set `ROUNDS` to 0. |
| MCP and an API instead of a web page | People already have an assistant open. Interfaces are a matter of taste and easy to build on an API. | |
| No approval step before loading | Where people have to approve files, the store is always out of date. What is in the folder is in the store. | Publishing to customers: use a separate folder that only a few people can write to. |
| CSV files for rights | Everybody can read and check them. | You have a directory (Google, Microsoft): replace `access.load_members`. |

## Size

Rules of thumb for planning; measure your own:

- A passage takes about 2 KB for its vector and a few KB with text, words and indexes. Vector search is quick when the
  index fits into the memory of Postgres (`shared_buffers`), and slow when it does not.
- `find_files` and `browse` read the list of all readable documents. Comfortable up to some ten thousand files; beyond
  that, turn them into SQL.
- One pass lists the whole source. With very large drives, set `SYNC_EVERY_SECONDS` higher.

This repository has been tested with its small sample set. Do a trial load of your own documents before you promise
anything about size or speed.
