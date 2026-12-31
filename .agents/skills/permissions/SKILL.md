---
name: permissions
description: Decide who may read which documents, add or remove people, or find out why someone can or cannot see something. Use for "permissions", "access", "who can see", "add a user", "she cannot find it", "he should not see this".
---

# Permissions

Two CSV files, named in `.env`. They take effect at the next `sync`, without loading documents again.

`permissions.csv`: which groups read a folder or file. The longest matching path wins; accents and case do not matter.

```csv
path,groups
Handbook,all
Sales,"sales, management"
Sales/Rental terms.pdf,all
Human Resources,hr
```

`members.csv`: which groups a person is in.

```csv
email,groups
ceo@example.com,admin
mai@example.com,"hr, sales"
staff@example.com,staff
```

- `all`: everyone listed in `members.csv`. `admin`: reads everything. Every other name is yours to choose.
- No matching row: admins only. An empty `path` is the rule for everything else; leave it out unless they ask for it.
- The longest path **replaces** the shorter one; it does not add to it. `Sales/Contracts,management` closes that folder
  to the group `sales`.
- **A row for a single file ends when the file is renamed**, and next year's file has no row of its own: both then follow the
  folder. If something must stay closed, give it a folder and close that.
- Someone who is in no row of `members.csv` sees nothing, not even `all`.

While `.env` still points to `samples/`, copy both files to `config/` first and change `PERMISSIONS_FILE` and
`MEMBERS_FILE`. The tests use the files in `samples/`, so editing those breaks tests.

## Fill it in with the person

List the top folders (`uv run ragbase status` names what has no row), and ask for each: everyone, some groups, or nobody?
Ask about salaries, contracts, personal files and board papers explicitly. Do not guess rights from folder names: if
unsure, leave the row out and say so.

## Check, every time

```bash
uv run ragbase sync
uv run ragbase search "salary" --as staff@example.com
uv run ragbase search "salary" --as mai@example.com
```

Add each case that must stay closed to the question file, with `forbidden:`. `ragbase eval` counts leaks and fails on
any: the `measure` skill.

## "I cannot find it"

1. `ragbase search "…" --as THEIR_EMAIL`, then the same without `--as`. Found only by the admin: it is permissions.
2. `ragbase status`: is the file loaded at all, or has it no permission row?
3. Only if both are fine: the `fix-wrong-answer` skill.

Answer the person who asked, and ask whoever owns the document before opening it to more people.
