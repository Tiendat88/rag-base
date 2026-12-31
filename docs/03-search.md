# Search

All of it is in `src/ragbase/search.py`. If a passage is not found here, no model can answer from it.

```mermaid
flowchart LR
  Q[Question] --> V[Vectors: 60 nearest]
  Q --> K[Rare words: 60 best]
  V --> F[Merge by rank]
  K --> F
  F --> L[At most 4 per document, 40 in all]
  L --> R[Reranker]
  R --> C[Copies of a template last]
  C --> T[Best 8 to 10]
```

## Why each step is there

**Vectors** find "how long can I stay home when ill" in "Sick leave". They miss "form B-17" and people's names.

**Keywords** find exactly those. Words are compared without accents and in pairs of neighbours, so *sick leave* counts
as something rarer than *sick* and *leave*. For languages that write a word as several syllables, such as Vietnamese,
pairs are what makes keyword search work at all. "popup" also finds "pop up". Words that occur in more than 5% of all
passages do not select anything; they only add to the score.

**Merging by rank.** The scores of the two searches cannot be compared, their ranks can: each hit gets
`1 / (20 + rank)` from each list. No weights to tune.

**At most four per document,** or one long file fills the page.

**Reranking** reads question and passage together. It is the largest single gain in order and the slowest step. The date
of the document is part of what it reads, so that of two versions the newer one tends to win.

**Copies last.** Fifty contracts from one template all match equally well. Two stay in front, the rest moves back; nothing
is dropped.

## Permissions and the vector index

A vector index first looks for neighbours and applies the filter afterwards. For a person who may read 2% of the store,
the 100 nearest passages may all be forbidden, and the search comes back empty although there are matches. Three
settings in `_near` prevent that: a larger `ef_search`, and `iterative_scan`, which goes on until enough rows pass the
filter (pgvector 0.8 or later).

This mistake is nasty, because administrators, who test the system, never see it. **Always test as a person with few
rights.**

## When a service is down

No vector within six seconds: search by words alone. No reranker: the merged order. After a timeout the service is left
alone for a minute, so not every person waits. An answer that is a little worse is better than an error.

## Changing it

The numbers at the top of the file are starting points. Before you touch them:

1. Have at least 30, better 100 real questions ([measuring](04-answering.md#measuring)).
2. Look at the questions that fail, one by one. The cause is more often a missing file, lost table structure or a
   missing permission than a parameter.
3. Change one thing, measure, and keep it only if it helps clearly.

Worth trying, in this order: better file names and headings → a better embedding model → `RERANKED` 40 → 80 → passage
size. Usually not worth it on a store like this: letting a model rewrite every question (the agent already searches again
with other words when it needs to), a graph database, a different model for each kind of document.
