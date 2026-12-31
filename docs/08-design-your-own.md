# Design your own RAG system

This page is a questionnaire with consequences. Answer it before you write code, or let your agent do it with you:
*"Use the design skill."* The result is a one-page `DESIGN.md`.

## 1. Ten real questions

Write down ten questions that people really ask, with the answer and the document it is in. Everything else follows from
these. If nobody can name ten, it is too early to build.

| Many of the questions are like | You need above all |
| --- | --- |
| "How does… work", "may I…" | good sections and clean documents: the base as it is |
| "Where is the file…" | good names and summaries: `CARDS=auto` |
| "How many… / list all…" | tables: `query_table`; for live numbers a tool on the database |
| "What did we agree with X" | names: keyword search, transcripts as a source, dates |
| "Compare A and B", "summarise everything about…" | an agent with several rounds and a model with higher effort |
| "What changed since…" | versions: keep old files in an archive with the date in their name |

## 2. The documents

- **How many, and how fast do they change?** Below some hundred pages you need no RAG. From some hundred files on, use a paid
  embedding service for loading.
- **Which types?** Take five files of each type and look at the parsed text before anything else. This decides more than the
  choice of any model.
- **Which one is right when two disagree?** Somebody has to own this. No search solves it.
- **Which languages?** The default models handle many. The keyword search needs spaces between words, so Chinese, Japanese
  and Thai need a word splitter in `words.py`.

## 3. The people

- **Does everyone see everything?** Then one row in the permission table is enough. If not, draw the groups first, with few
  of them: five good groups beat fifty exact ones.
- **Where do they ask?** In Claude, Codex, Antigravity or another assistant: MCP, no interface to build. In your product or chat tool: the API.
- **What happens when an answer is wrong?** An annoyed colleague, or a wrong dose? The higher the damage, the more: always
  show the source text, let a person decide, and refuse more readily.

## 4. What fits

| Case | Start with | Change |
| --- | --- | --- |
| **Own notes and papers** | defaults, MCP in your assistant, one admin | nothing |
| **Company handbook, 10 to 200 people** | Google Drive, Voyage, MCP or API, tokens | groups, questions from the first week |
| **Customer support, visible to customers** | a folder with only published texts, API, every customer in one group | stricter prompt: no general knowledge, hand over to a person; limits per visitor (not included) |
| **Contracts, legal** | folder rights per client, higher effort | sections by clause in `parse.py`; quotes word by word |
| **Many tables** | `query_table` | tidy tables; for live data a tool on the database |
| **Meetings, courses** | `.vtt` files as source | speaker names; link to the minute in the recording |
| **Technical manuals, scans** | `VISION=on` | part numbers in questions; the original page shown to the model for drawings |
| **Source code** | probably not this | coding agents search code directly |

## 5. The order of work

1. **Day one:** samples running, then 50 of your own files, and your ten questions through `ragbase search`. Fix parsing.
2. **Then:** groups and permissions, tested as the person with the fewest rights.
3. **Then:** all documents. Go through `ragbase status`. Thirty questions in the question file; write down the first numbers.
4. **Then:** three to five friendly people for a week. Read every question they ask.
5. **Only now** improve: search, prompt, models, one at a time, measured.
6. **Then everyone.** Tell them what it knows, what it does not know, and how to say "wrong".

The usual mistake is to begin with 5 and never get to 4.

## 6. Leave out at first

A chat window of your own, several agents, every [optional technique](10-techniques.md) at once, memory of each person, training a model, automatic
actions. Each can be right later. None repairs missing documents, and all of them make it harder to see why an answer is
wrong.
