---
name: design
description: Plan a RAG system for the person's own case before building, and write DESIGN.md. Use for "I want to build a RAG / chatbot / knowledge base for…", "how should I design this", "what do I need", "where do I start", or when a goal is given without details.
---

# Design a RAG system for this person

Goal: one page, `DESIGN.md`, that fits this case, and then the first working version today. Not a study.

Read `docs/08-design-your-own.md` and `docs/09-lessons.md` first. They hold the choices and what usually goes wrong.

## 1. Ask, few and simple

At most two rounds of questions, in the person's language, without technical words. Offer a suggestion with each question,
so that "yes" is enough. Look yourself at what you can: files in the folder, types, number, size.

1. What will people ask? Three to ten examples. If they have none, propose some and let them correct you.
2. Where are the documents, and may I look at a few?
3. Who will use it, and may everyone see everything?
4. Where do they want to ask: in an assistant they already have (Claude, Codex, Antigravity…), or in something of their own?
5. How bad is a wrong answer?
6. Is there a budget, and may text go to outside services?

## 2. Look at the documents

Take up to five files per type and read the parsed text (command in the `add-file-type` skill). Note what is lost: scans,
merged tables, screenshots. Count files and characters, and estimate loading time and cost with the formulas in
`docs/02-loading.md`, using current prices.

## 3. Say so if RAG is the wrong tool

A few documents, live data in a database, or source code: say what fits better, and why.

## 4. Write DESIGN.md

- **For whom and what for**, in two sentences, with the ten questions
- **Documents:** source, types, number, what needs work
- **Groups and rights**
- **Choices:** search models, answer model, MCP or API. For each one sentence why, and what it costs per month
- **Changes to the base:** which files, which skill. As few as possible
- **Not now:** what was left out on purpose
- **Finished when:** measurable, for example "27 of 30 questions have the right document in the first three, no leaks"
- **Steps**, each with something the person can try

Show it, ask for changes, then start with step one: the `setup` skill, with 50 of their files.

## 5. While building

After every step let the person ask a question of their own. Write down decisions that change in `DESIGN.md`: the next
session, with you or another agent, starts from it.
