# Loading documents

`ragbase sync` makes the store match the source. `ragbase watch` does it again every `SYNC_EVERY_SECONDS`.

## One pass

1. Refuse if the embedding model changed.
2. Read the permission and member tables. Unreadable or empty: stop, nothing is changed.
3. List **all** files. Any error: stop, nothing is changed.
4. Write new names, folders and permissions. This is cheap and takes effect at once.
5. Remove what is gone, unless it is suspiciously much.
6. Load what is new or changed: parse → mask → summarise → cut → embed → write in one transaction.

A file is loaded again only when its `version` changed, and then only passages with new text get new vectors.

### The brakes

| It stops when | Because | Go on with |
| --- | --- | --- |
| a listing fails, or is incomplete | half a list looks like deleted files | fix the source |
| the permission table is empty or lacks a column | it looks like "nobody may read anything" | fix the table |
| more than 20 files **and** more than 10% are gone, or all of them | probably a disk that is not mounted, or a moved folder | look, then `sync --force` |
| more than 2,000 new files | somebody dropped a backup into the folder; it costs money and crowds the results | look, then `sync --force` |

`ragbase status` shows what was held, what could not be read and why, and which files only admins see.

## From file to passages

| Type | Section | Shown in a citation as |
| --- | --- | --- |
| .md, .txt, .docx, Google Docs | heading, with the headings above it | Leave policy › Sick leave |
| .xlsx, .csv, .tsv, Google Sheets | tab | tab Prices |
| .html, .htm (saved web pages) | heading; each table is a tab of its own | Guide › Parts |
| .pdf | page | page 4 |
| .pptx, Google Slides | slide, with speaker notes | slide 7 |
| .vtt, .srt | five minutes of talk | minute 15 |

**Text.** Short sections join the one before. Sections are cut into passages of about 1,400 characters at line ends.

**Tables.** Cut only between rows. The column names are kept with every passage, because a row such as `14 | open | 230`
means nothing without them. Of a very long tab, the first 80 passages are searched and the rest is only stored: a
thousand rows of an export look alike, crowd out everything else in search, and are used by counting anyway.

Tables **inside** Word files, Google Docs and Markdown stay in their text and can be counted there.

**What a vector is made from:** folder, file name, heading, column names, then the text. "The price is 190" finds nothing;
"Sales / Price list 2026 › E-bikes: the price is 190" does.

**Summaries.** With Claude credentials and `CARDS=auto`, each document gets one or two sentences on what it is for.
They help to find a file by what it is about. Without credentials the first lines are used.

**Web pages.** Scripts and styles are left out; menus and footers stay. A table with at least two rows and two columns
can be counted; a table that holds another table only arranges the page. Pages that draw their text with scripts are
reported as unreadable.

**Scans** have no text. They are reported as "needs OCR", never loaded as empty. `VISION=on` reads them, and
images, with a model: [multimodal](10-techniques.md#multimodal-rag).

## Links

An answer links to the original file. For a folder that is a `file://` path on this machine. If others use the system, set
`SOURCE_URL` to where they can open the folder, such as a file server or a repository.

## Google Drive

1. In the Google Cloud console: create a project, enable the Google Drive API, create a service account and a JSON key.
2. Share the folder or shared drive with the address of the service account, as a viewer.
3. `uv sync --extra google`, and in `.env`:

```bash
SOURCE=google_drive
GOOGLE_DRIVE_ID=...            # the last part of the folder's or shared drive's address
GOOGLE_SERVICE_ACCOUNT_FILE=service-account.json
```

Google's own sharing settings are not copied: `permissions.csv` decides who can ask about what. The link in an answer
opens the file with the reader's own Google rights. Google exports documents only up to a certain size; larger ones are
listed in `ragbase status`.

## Speed and cost

- Local model: free, about one passage per second on a recent laptop (25 to 40 seconds for the 30 passages of the samples, model
  start included). Fine for trying and for some hundred files.
- Voyage: characters ÷ 4 ≈ tokens. For example 10,000 files × 30 passages × 400 tokens = 120 million tokens. At $0.12 per
  million (`voyage-4-large`, December 2026) that is about $14, once. Check the current price.

## Better documents beat better code

- One subject per file, a name that says what it is, headings.
- Old versions go into a folder `Archive`, or away. Two valid-looking versions are the most common cause of wrong answers.
- One table per tab, column names in one row, no merged cells.
- Write abbreviations out once.
