---
name: change-models
description: Change the embedding model, reranker or Claude model, to get better results, more speed or lower cost, or to use another provider. Use for "too slow", "too expensive", "use Voyage", "use Sonnet", "other embedding model", "run without internet".
---

# Change models

Three independent choices, all in `.env`. Measure before and after (`measure` skill).

| Job | Setting | Default | Other choices |
| --- | --- | --- | --- |
| Vectors | `EMBED_PROVIDER`, `EMBED_MODEL` | local, on the processor | `voyage`: far faster loading |
| Reranking | `RERANK_PROVIDER`, `RERANK_MODEL` | local | `voyage`, or `none`: fastest, less exact |
| Answers | `ANSWER_MODEL`, `ANSWER_EFFORT` | `claude-opus-5-6`, medium | `claude-sonnet-5-6`: half the price; effort `low` |

Look up current models and prices in the providers' documentation before you recommend one.

## Vectors

```bash
# .env: EMBED_PROVIDER=voyage, VOYAGE_API_KEY=…
uv run ragbase doctor
uv run ragbase reindex     # empties the store and loads everything again: ask first
```

Vectors of two models cannot be compared, and mixing them would break search without any error. `sync` therefore refuses
to run until `reindex` is done. `EMBED_DIM` has to match the model; pgvector's index takes at most 4,000 numbers for
`halfvec`.

Voyage receives the text of every passage, after masking. Tell the person.

## Reranking

Can be changed at any time, no reindex. With the local model, reranking is nearly all of the waiting time of a search:
some seconds on a processor. With `none`, results come at once in the order of the two searches.

## Claude

- The default model needs 30-day data retention on the Claude account. Accounts with zero retention: choose a model that
  allows it.
- Cheaper: first `ANSWER_EFFORT=low`, then `claude-sonnet-5-6`. Measure with `--answers`.
- No API key at all: `use-in-claude`.

## Another provider

- Embeddings or reranking: `src/ragbase/embed.py` only. Add a branch in `embed_documents`, `_query` and `rerank`, the
  name in `config.py`, and test that query and document vectors come from the right input type.
- Answers: `src/ragbase/llm.py` holds all calls. `agent.py` expects Claude's message format, with tool calls as content
  blocks. For another provider translate in `llm.turn`, and expect to retest the prompts.
