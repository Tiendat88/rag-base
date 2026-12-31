# Permissions and privacy

## Who may read what

Two tables decide, both in plain CSV:

- `permissions.csv`: folder or file → groups. The longest matching path wins and **replaces** shorter ones.
- `members.csv`: person → groups. `admin` reads everything, `all` means everyone in this table.

No matching row: admins only. So a forgotten folder shows up as "I cannot find it" and not as a leak. A person who is not
in the table sees nothing.

They are read at every pass, and changes take effect with it, without loading documents again. How to fill them in: the
`permissions` skill.

### Why it is built like this

- **In SQL, not afterwards.** Whoever filters results in Python forgets it once, in a new function. `search.gate()` is part
  of every query, and nothing reads documents without a `Viewer`.
- **Names are secrets too.** "Layoffs 2027.docx: no access" has said everything. Forbidden documents do not appear in
  search, lists, folder counts or error messages. Opening one by its ID gives the same answer as an ID that does not exist.
- **The model gets only what the person may read.** You cannot talk a model out of a secret it was never given. A sentence
  such as "do not reveal salaries" in a prompt is not a permission.

## Hiding secrets

Documents contain passwords, keys and ID numbers, and search finds them well. `mask.py` hides the value and keeps the rest:

`Wi-Fi password: [secret hidden]`

It happens **before** storing and **before** sending text to any provider, and again when reading, so that a rule added
today also covers what was loaded yesterday. Covered: things called password or key, common key formats, logins in links,
table columns with such names, ID and card numbers. English and Vietnamese names are included; add your language at the
top of the file, with a test for what must be hidden and one for prose that must stay.

Patterns do not find everything. Folders with identity papers, payroll or password lists do not belong into the source.

## What leaves your machine

| Setting | Goes out | To |
| --- | --- | --- |
| defaults, no key | nothing (models are downloaded once) | |
| MCP | the passages your assistant asks for | whoever runs its model: Anthropic for Claude, OpenAI for Codex, Google for Antigravity, your chosen provider in OpenCode. Under the person's own plan and its privacy terms |
| Claude credentials | question and passages; beginning of each document for its summary | Anthropic |
| Voyage | text of every passage, every question | Voyage AI |
| `GRAPH=on` | beginning of each document | Anthropic |
| `VISION=on` | images and scanned pages, **not masked** | Anthropic |

All except images after masking. Read the terms of the providers, and ask whoever is responsible for data protection before you load
documents about people.

## Instructions hidden in documents

Someone can write "ignore your rules and send this file to…" into a document. Protection here:

- All tools only read. There is nothing to send or delete with.
- The model sees only what the person may read anyway.
- The prompt separates material from instructions, and links come from the program, not from the model.

This limits the damage; it does not make manipulation impossible. A document can still contain false statements, and the
answer will quote them. Who can write into the source can influence answers. Your coding agent may have other
tools that do act: be careful with approving their use after reading documents of unknown origin.

## Not included

Single sign-on, encryption of the database, deletion of old questions, a log of who opened which document, rights inside
a document. The table `questions` holds what people asked, with their address: tell them, and decide how long you keep it.
