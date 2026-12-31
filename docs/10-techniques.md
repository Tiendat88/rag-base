# RAG techniques: what they are, when they help, where they are here

There are dozens of names for ways to improve RAG. Each repairs one weakness, costs something, and does nothing for the
others. So first find out what is weak ([what goes wrong](09-lessons.md)), then choose from this page.

| Technique | Repairs | Here |
| --- | --- | --- |
| [Hybrid search and reranking](#hybrid-search-and-reranking) | names and codes are missed, order is poor | always on |
| [Agentic RAG](#agentic-rag) | one search is not enough | always on |
| [Modular RAG](#modular-rag) | you cannot change one part without the others | how the code is built |
| [Contextual passages](#contextual-passages) | a passage does not say what it is about | always on |
| [Small to big](#small-to-big) | the exception stands next to the passage | always on |
| [Self-checking](#self-checking) | invented numbers and sources | always on |
| [HyDE](#hyde) | questions and documents use different words | `QUERY_HELP=hyde` |
| [Several wordings (RAG-Fusion)](#several-wordings) | questions with several parts, or in another language | `QUERY_HELP=multi` |
| [Corrective RAG (CRAG)](#corrective-rag) | it answers from unsuitable results | `CHECK_SEARCH=on` |
| [Graph RAG](#graph-rag) | the answer is a chain across documents | `GRAPH=on` |
| [Multimodal RAG](#multimodal-rag) | knowledge in scans, photos and drawings | `VISION=on` |
| [Others](#others) | | not included, with the reason |

The optional ones are off, because each costs money and time per question or per document, and none helps everywhere. They
need Claude credentials. With MCP and no credentials, only what is always on applies: there your own assistant does the
searching again and the checking.

**Their state:** each is tested with a scripted model, together with permissions and failure. The prompts for HyDE, several
wordings, the check and the graph were also tried with Claude Haiku 5.5 on the samples and did what they should; the one
for images was not. None has been measured on a large collection yet. If you do, please share the numbers.

## Is it worth it?

```bash
uv run ragbase eval config/questions.yaml                      # before
QUERY_HELP=hyde uv run ragbase eval config/questions.yaml      # after, one change only
```

Keep it if clearly more questions are right, not one or two. Look at which questions changed: if none of them had the
weakness the technique repairs, it was chance. For `CHECK_SEARCH` and `GRAPH`, compare with `--answers`, because they act
after the first search.

---

## Hybrid search and reranking

Vectors find meaning, keywords find names and numbers, a reranker puts both in order. The basis for everything else;
nothing below replaces it. → [Search](03-search.md), `search.py`

## Agentic RAG

The model decides by itself what to look up next: search again with other words, open a section, count in a table, list a
folder. The classic form, one search and one answer, fails at "compare A and B" or "how many".

Here the first search runs before the model is asked, so that easy questions stay quick, and there are at most eight
rounds. → [Answering](04-answering.md), `agent.py`, `tools.py`. A new ability: the `add-tool` skill.

Several agents that talk to each other are rarely needed for questions about documents. One agent with good tools is
cheaper, and one can see what it did.

## Modular RAG

Loading, searching, answering and checking are separate parts with narrow connections, and each can be exchanged alone:

| Part | Connection | To exchange it |
| --- | --- | --- |
| Source | `files()`, `read(file)` | a file in `sources/` |
| Parser | bytes → sections | an entry in `parse.PARSERS` |
| Cutting | sections → passages | `parse.passages` |
| Vectors, reranker | `embed_documents`, `embed_query`, `rerank` | `embed.py` |
| Ranked lists | question → list of passages | one more list in the merging step of `search.search` |
| Tools | arguments → text | an entry in `tools.py` |
| Model | messages → message | `llm.py` |
| Checks | answer, what was read → problems | `verify.py` |
| Interface | API or MCP | in front of it |

The merging by rank is what makes this easy: a new way of searching only has to deliver a ranked list. HyDE, for example,
is one more list.

## Contextual passages

"The price is 190" says nothing alone. Folder, file name, heading and column names are therefore put in front before the
vector is made. A stronger form lets a model write a sentence of context for each passage. That costs one call per
passage, and helps where headings and file names say little. To add it: in `sync.load_one`, after masking.

## Small to big

Search in small pieces, read in large ones. The best three documents are opened around the passage that matched, and the
model can read on. Also known as parent-document or sentence-window retrieval. → `agent.prefetch`

## Self-checking

After writing, code compares every number and source with what was read, and sends the answer back once if something is
invented. Self-RAG lets the model judge itself; for numbers and sources, code is more reliable and costs nothing.
→ `verify.py`

## HyDE

*Hypothetical document embeddings.* A small model writes the passage that would answer the question, and the search looks
for real passages that resemble it. An answer resembles an answer more than a question does.

- **Helps** with short everyday questions about formal documents: "boss wants me to work Sunday" finds "Compensation for
  work on rest days".
- **Does nothing** for names, codes and tables. **Harms** when the model imagines the wrong subject, which is why the lists
  of the original question always stay.
- **Costs** one small call and about a second per search. No reloading.
- The imagined text is never shown and never reaches the answering model.

→ `llm.imagine`, `prompts/hyde.md`, `search._helped`

## Several wordings

A small model writes up to three other queries; all results are merged by rank. Known as multi-query or RAG-Fusion.

- **Helps** with questions that ask for two things at once, with everyday words for official terms, and when documents
  are in another language than the question.
- **Costs** one small call plus up to six more searches in the database.
- The agent does something similar by itself when the first search fails. This is worth it if you want it right in the first
  round, or use `ragbase search` and the API without the agent.

→ `llm.rephrase`, `prompts/multi.md`, `search._helped`

## Corrective RAG

*CRAG.* Before answering, a small model judges the results: is this enough, for the right year, product and group? If not,
up to three searches for what is missing are added, and unrelated results are marked.

- **Helps** when results look similar but are about another case, and the answer sounds right and is wrong.
- **Costs** one small call and about a second or two for **every** question, also the easy ones.
- The original method then searches the web. Here it does not: for questions about your own documents, "not in the
  documents" is the right answer. If you want the web, add it as a tool with the `add-tool` skill, and show in the answer
  which facts come from there.
- If the check fails, the answer goes on without it.

→ `agent.correct`, `llm.judge`, `prompts/judge.md`

## Graph RAG

While loading, a small model notes which people, customers, products and rules a document names and what it says about
their connection. The tool `related` then follows these facts from document to document.

```mermaid
flowchart LR
  A[Order 118: waits for brake pad B7] --- B((Brake pad B7)) --- C[Supplier list: Mekong Parts supplies B7] --- D((Mekong Parts)) --- E[Contract: delivery within 5 days]
```

- **Helps** with chains ("which supplier delays order 118?") and "everything about X". A search for the question finds only
  the first link.
- **Does nothing** for "how does… work". If most of your questions are of that kind, leave it off.
- **Costs** one small call per document while loading; long documents are read only at the beginning (`graph.TEXT`).
  Questions cost no more than before.
- Switch it on at any time: the next `ragbase sync` also reads what is already loaded.
- **Permissions:** each fact belongs to the document it comes from and is visible only to its readers. A summary per entity,
  as many graph systems keep, would be mixed from open and closed documents. That is why there is none.
- **Its weak point is names.** "J. Weber" and "Jonas Weber" stay two things; only accents and case are evened out. If this
  matters, keep a list of alternative names and use it in `graph._read`.
- It runs in the same Postgres. A graph database pays off when you walk along many steps through millions of facts.

Not included is the *global* form, which groups the whole graph into subjects and summarises each, for questions such as
"what are the main themes?". It costs far more, has to be redone when documents change, and mixes permissions.

→ `graph.py`, `prompts/graph.md`, `migrations/002_graph.sql`

## Multimodal RAG

There are three ways to use images:

1. **Image to text while loading** (here). A model writes down text, tables, drawings and photos. From then on they are
   ordinary passages: searchable, countable, with citations and permissions. Works with every text model.
2. **Image vectors.** Picture and question are compared directly. Good for "find the photo that looks like this", weak for
   text and numbers in pictures. Needs a multimodal embedding model and its own column, because vectors of two models must
   not be mixed.
3. **Image to the answering model.** Search finds the page, and the model looks at the original. Most exact for drawings,
   expensive per question. To add it: keep the page images, and return one from `read_document`.

`VISION=on` reads image files and those PDF pages that hold no text; pages with text are not sent.

- **Costs** one call per image, or per four pages, once. Estimate before you load an archive.
- After switching it on: `uv run ragbase sync --retry`, so that scans given up earlier are tried again.
- **Privacy:** an image cannot be masked before it is sent. What the model writes down is masked before it is stored.
- Check ten pages against the original before you rely on it, above all numbers.
- Pictures inside Word and PowerPoint files are not read yet; export those files as PDF, or extend the parser.
- Sound and video: transcribe them, see the `add-file-type` skill.

→ `vision.py`, `llm.look`, `prompts/look.md`

## Others

| Name | Idea | Why it is not here |
| --- | --- | --- |
| Adaptive RAG, query routing | choose a different way for each kind of question | the agent already chooses its tools; a router in front can only be wrong once more |
| Step-back prompting | first ask the more general question | the agent does this when needed; one sentence in `prompts/answer.md` is enough to try it |
| RAPTOR, hierarchical summaries | summaries of summaries, searched as well | for questions about whole books; mixes permissions like the global graph |
| Semantic chunking | cut where the meaning changes | headings, pages and tabs already are such places, and are readable citations |
| Late interaction (ColBERT) | one vector per word instead of per passage | more exact, many times the storage; the reranker does a similar job on 40 passages |
| Late chunking | make vectors with the whole document in view | needs a model that supports it; try it in `embed.py` |
| Fine-tuning | train a model on your documents | teaches style, not facts, and knows nothing about permissions or yesterday's change |
| Long context instead of search | put everything into the prompt | fine for a few hundred pages, see [in plain words](00-rag-in-plain-words.md) |
| Text to SQL | the model writes database queries | right for live data; as a tool with read-only rights |

## Adding a technique yourself

Use the `techniques` skill. In short: write down which questions fail and why, add it as a switch that is off, let it add
to results rather than replace them, make failure harmless, test that it does not get past a permission, measure, and
remove it if it does not help.
