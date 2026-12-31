# What goes wrong, and what helps

Collected from building and running a system like this. Symptom first, because that is where you will be when you read it.

## Not found

| What you see | What it was | What helps |
| --- | --- | --- |
| It works for admins, others find nothing | The vector index applied the permission filter after choosing neighbours | `iterative_scan`, larger `ef_search`; test as a person with few rights |
| A document is "there" but never found | It is a scan, or the parser lost the tables; it was loaded as nearly empty | Report files without text as errors. Look at parsed text, not at file counts |
| Codes, names, form numbers are missed | Vectors only | Keyword search beside it, with rare words weighing more |
| "popup" is not found, "pop up" is | Spelling | Compare joined and split forms |
| Files disappeared overnight | An incomplete listing was taken for deletions | List completely or raise; hold large deletions |
| The new file is not there yet | Somebody had to approve it | No approval; the folder is the truth |

## Found, but wrong

| What you see | What it was | What helps |
| --- | --- | --- |
| The rule of two years ago | Old and new version both in the store | Archive folder; date in the text the reranker reads; the prompt says "use the newest and say so" |
| The same template ten times, the policy on place 30 | Near-copies match equally well | Move copies back, limit passages per document |
| "There are 17 open orders", in truth 214 | It counted what it had read | Count in code over all rows |
| A number that is in no document | It filled a gap | Compare numbers with what was read, send it back once |
| A link that leads nowhere | The model wrote it | The model writes IDs, code writes links |
| "15 days", but not for part-time staff | It saw a fragment, the exception stood below | Open the section around the hit |
| A confident answer although nothing was found | It used general knowledge | Say "not in the documents"; label general knowledge |

## Leaks

| What you see | What it was | What helps |
| --- | --- | --- |
| A file name says it all | Only the content was protected | Names, folders and counts go through the same filter |
| The Wi-Fi password in an answer | It was in a document everybody may read | Mask before storing |
| Everything visible after a new feature | A new query without a filter | One function for the filter, and no reading without a viewer |
| Everything closed after an edit in the table | An empty file was taken as the new truth | An unreadable table changes nothing |

## Slow or expensive

| What you see | What it was | What helps |
| --- | --- | --- |
| Slower every week | The vector index no longer fits into memory | `shared_buffers`; smaller vectors (`halfvec`) |
| Every answer needs four model calls | The model had to search first | Search before the first call and open the best documents |
| Everything is loaded again every night | `version` changed without the content changing | Compare content, not the date of copying |
| The cache never works | The beginning of the prompt changes each time | Unchanging parts first, only append |
| All wait because one service is slow | No time limit | A short limit, then go on without it |

## With people

- **They ask three words, not a question.** "leave part-time". Test with such questions.
- **They do not report wrong answers.** They stop using it. Read the log of questions yourself, every week.
- **"The AI is wrong" often means "our documents are wrong".** The system makes contradictions visible that were always
  there. Bring them to the owner of the document; this is a benefit, not a failure.
- **They trust it more than it deserves after a week.** Show the source and its date with every answer.

## About improving

- Look at twenty wrong answers before building anything. They usually have three causes.
- An idea that sounds convincing and does not improve the numbers goes out again. Keep a list of what you tried and what
  came out, or you will try it again.
- With 50 questions, a difference of two is chance.
- Rules in the prompt for single cases pile up and begin to contradict each other. Fix the step that failed.
