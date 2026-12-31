# RAG in plain words

A language model knows a lot about the world and nothing about your documents. RAG, retrieval-augmented generation, means:
**look it up first, then answer from what was found.** That is all. The rest of this repository is about looking up well
and about noticing when it went wrong.

```mermaid
flowchart LR
  subgraph Loading, ahead of time
    A[Files] --> B[Text in sections] --> C[Passages] --> D[(Database)]
  end
  subgraph Answering, in seconds
    Q[Question] --> S[Search] --> R[Best passages] --> M[Claude] --> V[Check] --> W[Answer with sources]
  end
  D --> S
```

| Word | What it means here |
| --- | --- |
| **Passage** (chunk) | A piece of a document, about 200 words: small enough to be about one thing, large enough to be understood alone. |
| **Vector** (embedding) | A list of numbers that stands for the meaning of a text. Texts that mean similar things have similar numbers, also across languages. |
| **Vector search** | Finds passages that mean something similar. Good with everyday questions, weak with names, codes and numbers. |
| **Keyword search** | Finds passages with the same words. The other way round: strong with names and codes, blind to synonyms. |
| **Hybrid search** | Both, merged. |
| **Reranker** | A slower model that reads question and passage together and says how well they fit. It puts the best 40 into the right order. |
| **Context** | Everything the model sees when it answers. More is not better: it costs money, time and attention. |
| **Agent** | A model that may use tools and decides itself what to look up next. |
| **MCP** | A standard plug between assistants such as Claude or Codex and tools such as this one. |
| **Hallucination** | A fluent sentence with nothing behind it. Usually the search failed first and the model filled the gap. |
| **Eval** | A list of questions with known answers, asked again after every change. |

## Do you need RAG?

- **A few documents**, together below some hundred pages: give them to Claude directly. A Claude project does that.
- **The answer is in a database** (orders, stock): give the model a tool that queries it. Searching text about numbers
  gives wrong numbers. The `add-tool` skill shows how.
- **Many documents, changing, not everyone may read everything, and answers need a source:** that is RAG.

## What separates a demo from a system people trust

A demo takes an afternoon. These points take the remaining time, and they are what this repository already contains:

1. Files change, move and disappear, and the store follows without anybody pressing a button.
2. People see only what they may see, in answers, file names and counts alike.
3. "How many" is counted, not guessed.
4. Every fact has a source that opens, and an invented number is noticed.
5. When nothing is found, it says so.
6. You can tell whether a change made it better.

Next: [design your own](08-design-your-own.md), or how each part works: [architecture](01-architecture.md).
