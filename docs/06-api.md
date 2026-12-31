# API: build your own interface

There is no web page in this repository. People ask from their own assistant ([connect](../.agents/skills/connect/SKILL.md)),
or you put a chat window, a Slack bot or a phone app in front of this API. `ragbase serve` starts it on port 8000;
`/docs` describes every field.

| Request | Does |
| --- | --- |
| `POST /api/ask` | answers, as a stream of events |
| `GET /api/search?q=…&limit=10` | passages without an answer; needs no Claude credentials |
| `GET /api/documents` | what this person may read |
| `GET /api/documents/{id}?start=0` | the text of a document, in parts |
| `POST /api/feedback` | `{"question_id": 12, "verdict": "bad", "comment": "…"}` |
| `GET /api/me` | who am I, my groups, number of documents |
| `GET /healthz` | is it alive |
| `/mcp` | the MCP server |

With `AUTH_MODE=token`, send `Authorization: Bearer rb_…`. With `local`, only this machine is answered.

## Asking

```bash
curl -N localhost:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"question": "How many days of leave do I get?", "history": []}'
```

| Event | Data | What to do with it |
| --- | --- | --- |
| `step` | "Searching: leave policy" | show it while people wait |
| `draft` | the next piece of text, or `null` | append it; on `null`, throw away what is shown |
| `done` | `text`, `sources`, `question_id`, `seconds`, `unsupported` | replace the draft with this |
| `error` | a sentence for the person | show it |

`text` has marks such as `[D1]` or `[D2 page 4]`. `sources` lists title, path, link and date for each key: turn the marks
into links with it. `unsupported` holds numbers that were not found in any document: show a warning next to them.

## Advice for an interface

- Escape everything before showing it. Text from documents must never become HTML.
- Show sources with every answer, with their dates. They are what makes people trust it, or notice an old file.
- Two buttons, right and wrong, and a field for what is wrong. Send it to `/api/feedback`. This is how the system gets
  better.
- Show what it is doing from the first second.
- The token belongs to the person. Do not put one shared token into a web page: everybody would have the same rights.
  With your own login, replace `auth.email_of`.
- A bot in a group chat answers to everyone who reads there: use the rights they all have, not those of the person asking.
