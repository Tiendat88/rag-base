---
name: fix-wrong-answer
description: Find out why an answer is wrong, incomplete or missing, and fix the cause. Use for "the answer is wrong", "it does not find", "it made that up", "bad answer", "improve quality", or to work through questions people marked as wrong.
---

# Fix a wrong answer

Find the step that failed before changing anything. Go through them in this order; stop at the first that is broken.

```bash
uv run ragbase questions --bad       # what people marked as wrong, with their comments
```

| # | Check | If this is it |
| --- | --- | --- |
| 1 | Is the right answer in any document? Ask the person which one. | Missing document: they have to add it. Nothing to fix here. |
| 2 | `ragbase status`: is that document loaded? | The reason is shown: file type, scan, damaged, held by a brake. |
| 3 | `ragbase search "question" --as THEIR_EMAIL`, and again as admin | Found only as admin: `permissions` skill. |
| 4 | Is the text of the passage right? Look for lost tables, mixed columns, missing pages. | `add-file-type` skill |
| 5 | Is the right passage in the first ten? | Below: search |
| 6 | It was found, and the answer is still wrong | Below: answer |
| 7 | Two documents disagree | The person decides which one counts; archive the old one. |

## Search misses it

Try the search with the words of the document. If that works, question and document use different words:

- The best fix is in the document: a heading or a sentence that uses the everyday word. It helps every reader.
- Summaries (`CARDS=auto` with credentials) help `find_files` when names say little.
- Many near-identical files in front: see `SAME_TEXT` and `COPIES` in `search.py`.
- A better search model: `change-models` skill. The numbers at the top of `search.py` are for the end, and only with
  `measure`: tuning on one question breaks others.

## The answer is wrong although the passage was there

- It counted by reading: did it call `query_table`? The description in `tools.SPECS` tells it when to.
- It missed a condition elsewhere in the document: the model saw a fragment. `OPEN_DOCS` and `OPEN_CHARS` in `agent.py`
  decide how much it sees at once.
- It used an old version: put old files into an archive folder, or remove them.
- Only when the same mistake shows up in several questions: one sentence in `prompts/answer.md`, saying what to do and
  why. Do not write rules for one question or lists of keywords. The model finds a way around them, and the next question
  differs.

## After the fix

Put the question into the question file and run `ragbase eval` before and after. Report: what was wrong, in which step,
what you changed, the numbers.
