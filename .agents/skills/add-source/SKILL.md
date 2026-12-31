---
name: add-source
description: Load documents from a new place such as Notion, Confluence, SharePoint, Dropbox, S3, a website, an e-mail archive or a database. Use when the documents are not in a folder or in Google Drive.
---

# Add a source

A source answers two questions: which files exist now, and what is in this one. It knows nothing about permissions,
passages or vectors. Read `src/ragbase/sources/__init__.py` and `folder.py`, 90 lines together, before you start.

First ask whether a source is needed at all. A one-time export into a folder, or a script that copies files into the
folder every night, is often enough and has nothing to maintain.

## Steps

1. Read the current API documentation of the service: listing with pages, reading the content, rate limits, and which
   field changes when the content changes. Ask the person for read-only credentials, stored in `.env`.
2. Write `src/ragbase/sources/NAME.py`:

```python
class Wiki:
    name = "wiki"  # stored with every document

    def files(self) -> Iterator[File]:
        for page in self._all_pages():
            yield File(
                id=page["id"],  # stays the same after a rename
                path=" / ".join([*page["parents"], page["title"]]),
                version=page["updated_at"],  # changes when the content changes, and only then
                url=page["url"],
                parse_as=page["title"] + ".md",  # which parser to use
            )

    def read(self, file: File) -> bytes:
        return self._markdown(file.id).encode()
```

3. Add the name to `source` in `config.py`, its settings with defaults, the branch in `sources.current()`, and lines in
   `.env.example`. A heavy client library goes into an optional extra in `pyproject.toml`, imported inside the function.
4. Write a test with a stand-in for the service, as `tests/test_google_drive.py` does: pages of results, a rename, an
   incomplete list.
5. Try it on a small part first: `uv run ragbase sync`, then `status`, then a search that only a new document answers.

## What goes wrong

- **A short list is taken for deleted files.** If any page of the listing fails, raise. Never catch the error and return
  what you have.
- **`version` changes on every pass**, for example a signed URL or a view counter: everything is loaded and paid for again
  each time. Run `sync` twice; the second run must load nothing.
- **`id` made from the path:** each rename is a new load. Use the service's own ID.
- **HTML:** turn it into Markdown with headings, so sections are kept. Drop menus and footers.
- **Permissions of the service** are not copied. `permissions.csv` decides, by path. If the service's own rights have to
  count, that is a change to `access.py`: discuss it with the person first.
- **Two sources at once** are not supported. If they need it, write one source that calls both and puts a first folder
  name in front of each path.
