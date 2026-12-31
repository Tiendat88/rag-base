# Contributing

Ideas, bug reports and pull requests are welcome, also when you wrote them with Claude or another assistant.

1. For anything larger than a fix, open an issue first and say what you want to do and for whom.
2. `make setup`, make the change, add a test that fails without it.
3. `make lint` and `make test`. Tests need the database, but no key and no download.
4. Changed loading, search, prompts or models? Put the `ragbase eval` numbers before and after into the pull request,
   with the number of questions.
5. Read "Rules that must survive every change" in [CLAUDE.md](CLAUDE.md). A change that breaks one of them needs a very
   good reason.

Never put real documents, names, addresses or keys into issues, tests or samples. Lotus Bikes, the company in `samples/`,
is invented; add to it if you need another case.

Especially useful: new sources, new file types, evaluation on public question sets, and languages without spaces between
words, which the keyword search does not split yet.

By contributing you agree that your work is published under the Apache License 2.0.
