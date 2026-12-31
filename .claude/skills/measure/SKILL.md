---
name: measure
description: Build a question file and measure search and answer quality, before and after a change. Use for "test", "evaluate", "is it good enough", "compare", "accuracy", and always after changing loading, search, prompts or models.
---

# Measure

```yaml
- question: how many days of annual leave do I get?
  as: staff@example.com                # whose permissions
  documents: ["Handbook / Leave policy"]   # part of the path; any of them counts
  answer: 15 days, under the 2026 policy   # for --answers
- question: what does a senior mechanic earn?
  as: staff@example.com
  forbidden: [Salary bands]            # must never appear
```

```bash
uv run ragbase eval config/questions.yaml             # search only: free with local models
uv run ragbase eval config/questions.yaml --answers   # also writes and grades answers: costs model calls
```

With only the sample documents, use `samples/questions.yaml`. With local models a question takes 3 to 15 seconds, depending
on the processor and what else is running: start long files in the background.

## The question file

- Real questions in people's own words: from `ragbase questions`, from chats, from the inbox. Questions written while
  looking at the document use its words and are too easy.
- 30 is a start, 100 is good. Mix: facts, counting in a table, two documents, an old and a new version, no answer in any
  document, and permission tests.
- Someone who knows the subject writes or confirms `answer`. Do not write the expected answers yourself from what the
  system said.

## Reading the result

- `leaks` must be 0. The command fails otherwise. Fix that before anything else.
- `right_document_in_top_3` shows whether search works. `right_document_first` moves by chance with few questions: with
  50 questions one question is two points, so a difference of one or two means nothing.
- `answers_correct` was graded by a model. Read all the wrong ones and a few of the right ones yourself.
- Each run is saved in `eval-results/` with the models used. Compare question by question, not only the totals.

Before `--answers`: estimate. One answer is one to a few calls with about 10,000 to 40,000 tokens read, plus one short
call for grading. Multiply by the number of questions and the current price, and ask.

Report both numbers, before and after, the number of questions, and which questions got worse.
