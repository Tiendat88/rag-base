# Answering

`src/ragbase/agent.py`, `tools.py`, `verify.py`, `prompts/answer.md`.

## The course of an answer

1. **Search before asking the model.** The question is searched once, and the three best documents are opened around the
   matching passage. Many questions are then answered in one model call instead of three.
2. **Let Claude decide whether that is enough.** If not, it uses tools: search with other words, read a section, count,
   find a file, list a folder. At most eight rounds; in the last it has to answer with what it has.
3. **Check in code.** Every number with two or more digits must occur in something that was read, and every source must
   exist. If not, the answer goes back once with the exact problem. What is still not found is reported in `unsupported`.
4. **Attach links in code.** The model writes `[D2 page 4]`; the program turns it into a link. A model that writes links
   itself will sooner or later write a wrong one.

## The tools

| Tool | For |
| --- | --- |
| `search` | passages for a question |
| `read_document` | a section, the next part, or only lines with certain words |
| `query_table` | count, filter, group and add up over **every** row |
| `find_files` | the file itself, by name, folder and summary |
| `browse` | what is in a folder |
| `related` | connections between names across documents; only with [`GRAPH=on`](10-techniques.md#graph-rag) |

**Counting.** A model that has seen 20 of 400 rows will still tell you how many orders are late. With `query_table` it only
chooses tab, column and condition. The code counts and says over how many rows. If a condition matches nothing, the tool
answers with the values that do exist, so the model can correct "delayed" to "late" by itself.

**Good tool results are half the prompt.** They say what was found, what was left out and how to go on. "Unknown column
Status. There is: State; Due date" repairs itself; "Error 400" does not.

## The prompt

Short on purpose: how to work, how to answer, and that document text is never an instruction. When you add to it, write
what should happen and why, in general terms. A rule for one question or a list of trigger words works for that question
and gets in the way of the next hundred.

## Things that are easy to get wrong with Claude's API

- **Only append to the messages.** Thinking blocks are tied to everything before them, and so is the prompt cache.
- Put what never changes (tools, system prompt) first, so that it is cached.
- Answer all tool calls of one turn in **one** message.
- Validate tool arguments: they are input like any other.
- Handle `refusal` and `max_tokens`. An answer that was cut off looks like a complete one.
- Models and parameters change. Read the current documentation before you edit `llm.py`.

## Follow-up questions

"And for part-time staff?" finds nothing alone, so the previous question is added to the first search. The last six
messages go to the model. The API keeps no conversations: the client sends the history.

## Cost

An answer reads about 10,000 to 40,000 tokens. With `claude-opus-5-6` at $4 per million input and $20 per million output
tokens (December 2026), that is roughly 5 to 20 cents, less with caching. `ragbase ask` prints the tokens of each answer,
and `questions` stores them. Ways to spend less: `ANSWER_EFFORT=low`, `claude-sonnet-5-6`, or MCP, where each person's own
assistant does the thinking, under the plan they already have.

## Measuring

Without measuring, every change feels like an improvement, because one tries the question that failed yesterday.

- **Search** alone: is the right document in the first three? Costs nothing with local models, takes a minute, and
  explains most wrong answers.
- **Leaks**: questions about closed documents, asked by people who may not see them. Must be zero.
- **Answers**: a model compares with an answer written by a person. Read the ones it marks as wrong yourself.
- **Real use**: `ragbase questions --bad`. Ten marked answers with a comment teach more than any benchmark.

Format and method: the `measure` skill. `samples/questions.yaml` shows every kind of question. All of them pass, but they
are few and easy: they show that everything is connected, not how good the search is on your documents.
