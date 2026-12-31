---
name: techniques
description: Choose, switch on, compare or add a RAG technique such as HyDE, multi-query, RAG-Fusion, corrective RAG (CRAG), Self-RAG, agentic RAG, modular RAG, graph RAG or multimodal RAG. Use when the person names a technique, asks "should I use…", or wants more than the basic search.
---

# RAG techniques

Read `docs/10-techniques.md`: what each repairs, what it costs and where it is in the code.

## 1. From the name to the need

People often ask for a technique they have read about. Explain in two sentences what it does, then look for its weakness in
their questions:

```bash
uv run ragbase questions --bad
uv run ragbase eval config/questions.yaml
```

| The failing questions are | Try |
| --- | --- |
| short, in everyday words; the document speaks formally | `QUERY_HELP=hyde` |
| two questions in one, or in another language than the documents | `QUERY_HELP=multi` |
| answered from the wrong year, product or group | `CHECK_SEARCH=on` |
| chains over several documents, "everything about X" | `GRAPH=on` |
| about scans, photos, drawings | `VISION=on` |
| about something that is in no document, not loaded or closed to that person | none: `fix-wrong-answer` skill |

If none fits, say so. If they want to try it anyway, that is fine: it is a switch.

## 2. Switch on one, and measure

1. Claude credentials are needed: `uv run ragbase doctor`.
2. Estimate the cost and ask. `GRAPH` and `VISION`: number of documents or pages times one call. The others: per question.
3. Run the evaluation, change **one** line in `.env`, run it again. `CHECK_SEARCH` and `GRAPH` with `--answers`.
4. `GRAPH`: `uv run ragbase sync`, then look at what was noted:
   `uv run ragbase tool related '{"name": "A NAME", "steps": 2}'`. Try it as a person with few rights, too.
5. `VISION`: `uv run ragbase sync --retry`, then compare ten pages with the original.
6. Report the numbers, which questions changed, and the extra cost. Recommend keeping it or switching it off.

## 3. Add one that is not there

1. Find the original paper or documentation and read it; names are used loosely.
2. Choose the place. Another way to find passages: one more ranked list in `search._helped`. A step before the answer: like
   `agent.correct`. Knowledge prepared while loading: like `graph.build`. An ability: the `add-tool` skill.
3. Keep to the pattern of the existing ones:
   - a setting in `config.py`, **off**, and a line in `.env.example`
   - the model call in `llm.py` with a prompt file and a fixed shape (`llm._fill`)
   - it adds, and does not replace what the plain search found
   - an error is logged and the answer goes on
   - everything it stores belongs to a document (`doc_id … on delete cascade`) and is read through `search.gate`
4. Tests in `tests/test_techniques.py`: it does something, failure is harmless, a person without rights sees nothing of it.
5. Measure. If it does not clearly help, take it out again and write down what you found in `docs/10-techniques.md`.
