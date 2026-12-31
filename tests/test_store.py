"""Loading, permissions and search on a real database."""

import os
from pathlib import Path

import pytest

from ragbase import access, db, search, store, sync, table
from ragbase.config import settings


def paths(hits):
    return {h.path for h in hits}


def doc(who, name):
    return next(d["id"] for d in search.documents(who) if name in d["path"])


# ---------------------------------------------------------------- permissions


def test_what_you_may_not_read_is_nowhere(staff, admin):
    salaries = doc(admin, "Salary bands")
    assert not any("Salary" in p for p in paths(search.search(staff, "salary bands senior mechanic 2,600", 30)))
    assert search.read(staff, salaries) is None
    assert table.run(staff, doc(admin, "Price list")) is None
    assert not search.find_files(staff, "salary bands")
    assert search.browse(staff, "Human Resources") is None
    assert any("Salary" in p for p in paths(search.search(access.viewer("mai@example.com"), "salary bands", 30)))


def test_a_stranger_sees_nothing(store):
    stranger = access.viewer("nobody@example.com")
    assert stranger.groups == () and search.documents(stranger) == [] and search.search(stranger, "leave") == []


def test_longest_path_wins_and_no_row_means_nobody():
    rules = access.Rules([{"path": "Sales", "groups": "sales"}, {"path": "sales/public", "groups": "all"}])
    assert rules.groups_of("Sales / Public / a.md")[0] == ["all"]
    assert rules.groups_of("Sales / Publications / a.md")[0] == ["sales"]
    assert rules.groups_of("Other / a.md")[0] == []


def test_permission_change_needs_no_reload(store, staff):
    file = settings().permissions_file
    file.write_text(file.read_text().replace("Workshop,all", "Workshop,workshop"))
    res = sync.run()
    assert res.loaded == 0 and res.updated == 2
    assert not any("Workshop" in d["path"] for d in search.documents(staff))


def test_tables_inside_documents_are_counted(store, admin):
    """In Markdown as in Word: the text stays where it is, and the table in it can be counted."""
    salaries = doc(admin, "Salary bands")
    assert "Several tabs" in table.run(admin, salaries)
    assert "Senior mechanic: 1" in table.run(admin, salaries, tab="Salary bands 2026", group_by="Level")
    (store / "IT" / "Devices.html").write_text(
        "<h1>Devices</h1><table><tr><th>Device</th><th>Status</th></tr><tr><td>Till</td><td>working</td></tr>"
        "<tr><td>Printer</td><td>needs repair</td></tr></table>"
    )
    sync.run()
    where = [{"column": "Status", "op": "is", "value": "needs repair"}]
    assert "2 rows under the header" in (said := table.run(admin, doc(admin, "Devices"), where=where))
    assert "1 rows match" in said


# ---------------------------------------------------------------- loading


def test_new_address_of_the_folder_needs_no_reload(store, staff, monkeypatch):
    monkeypatch.setattr(settings(), "source_url", "https://files.example.com/docs/")
    res = sync.run()
    assert res.loaded == 0 and res.updated > 0
    assert all(d["url"].startswith("https://files.example.com/docs/") for d in search.documents(staff))


def test_second_pass_does_nothing(store):
    res = sync.run()
    assert (res.loaded, res.updated, res.removed) == (0, 0, 0)


def test_edit_pays_only_for_what_changed(store, admin):
    file = store / "Workshop" / "Notes.md"
    text = "\n".join(f"# Part {n}\n" + f"sentence {n} " * 100 for n in range(6))
    file.write_text(text)
    first = sync.run()
    file.write_text(text.replace("sentence 3", "phrase 3"))
    second = sync.run()
    assert first.vectors == 6 and second.vectors == 1


def test_deleted_file_leaves_the_store(store, admin):
    (store / "Handbook" / "Leave policy.md").unlink()
    assert sync.run().removed == 1
    assert not any(d["path"].endswith("Leave policy.md") for d in search.documents(admin))


def test_mass_deletion_is_held(store, admin, monkeypatch):
    monkeypatch.setattr(sync, "SMALL", 2)
    for f in list((store / "Handbook").rglob("*.md")):
        f.unlink()
    res = sync.run()
    assert res.removed == 0 and "gone from the source" in res.problems[0]
    assert sync.run(force=True).removed == 3


@pytest.mark.parametrize("content", ["", "path,groups\n", "folder,who\na,b\n"])
def test_broken_permission_table_changes_nothing(store, staff, content):
    before = len(search.documents(staff))
    settings().permissions_file.write_text(content)
    res = sync.run()
    assert "Nothing was changed" in res.problems[0] and len(search.documents(staff)) == before


def test_missing_folder_is_not_an_empty_folder(store, admin, monkeypatch):
    monkeypatch.setattr(settings(), "source_folder", Path("/no/such/folder"))
    before = len(search.documents(admin))
    assert "Nothing was changed" in sync.run().problems[0] and len(search.documents(admin)) == before


def test_empty_folder_is_held(store, admin, monkeypatch, tmp_path):
    """A disk that is not mounted looks like this."""
    (tmp_path / "empty").mkdir()
    monkeypatch.setattr(settings(), "source_folder", tmp_path / "empty")
    before = len(search.documents(admin))
    res = sync.run()
    assert res.removed == 0 and "gone from the source" in res.problems[0]
    assert len(search.documents(admin)) == before


def test_flood_of_new_files_is_held(store, monkeypatch):
    monkeypatch.setattr(settings(), "max_new_files", 2)
    for n in range(3):
        (store / f"new {n}.md").write_text("hello world")
    res = sync.run()
    assert res.loaded == 0 and "3 new files" in res.problems[0]


def test_broken_file_is_named_and_not_retried_for_ever(store):
    (store / "broken.docx").write_bytes(b"nope")
    assert [sync.run().skipped for _ in range(4)] == [1, 1, 1, 0]
    assert "damaged" in next(iter(store_skipped().values()))["reason"]


def store_skipped():
    return store.skipped()


def test_other_embedding_model_is_refused(store, monkeypatch):
    monkeypatch.setattr(settings(), "embed_model", "another-model")
    assert "reindex" in sync.run().problems[0]


def test_secrets_never_reach_the_database(store):
    with db.connect() as c:
        text = "\n".join(r["body"] for r in c.execute("select body from passages"))
    assert "Pedal-Fast" not in text and "Example#Counter" not in text and "sk-example" not in text
    assert "counter1@lotusbikes.example" in text


# ---------------------------------------------------------------- search and reading


def test_search_finds_by_rare_word_and_without_accents(staff):
    assert search.search(staff, "swollen battery")[0].path.startswith("Workshop / Workshop manual")
    assert "Quy trình" in search.search(staff, "phi giu xe qua han")[0].path


def test_odd_questions_do_not_break_search(staff):
    for q in ("", "'", "a & b | !c", "\\", "it's 100%", "🚲", "x" * 5000, "%(viewer_groups)s"):
        search.search(staff, q)


def test_template_copies_do_not_fill_the_page(store, admin):
    text = "This rental contract covers the bike, the helmet, the lock and the insurance of the renter for the season. "
    for n in range(8):
        (store / "Handbook" / f"Contract {n}.md").write_text(text * 3 + f"Customer {n}")
    sync.run()
    hits = search.search(admin, "rental contract insurance", 12)
    assert sum("Contract" in h.path for h in hits[:3]) <= 2 and len(paths(hits)) > 5


def test_read_in_parts_gives_the_whole_document(admin):
    orders = doc(admin, "Repair orders")
    whole = search.read(admin, orders, max_chars=10**9)
    parts, start = [], 0
    while start >= 0:
        page = search.read(admin, orders, start=start, max_chars=3000)
        parts += page.parts
        start = page.more
    assert [p.body for p in parts] == [p.body for p in whole.parts]
    assert search.read(admin, orders, find="waiting riverside", max_chars=50).found > 1


def test_table_over_all_rows(admin):
    text = table.run(
        admin, doc(admin, "Repair orders"), where=[{"column": "Status", "op": "is", "value": "waiting for parts"}]
    )
    assert "240 rows under the header" in text and "14 rows match" in text
    tabs = table.run(admin, doc(admin, "Price list"))
    assert "Rental" in tabs and "Service" in tabs


def test_browse(staff):
    path, folders, files = search.browse(staff, "handbook")
    assert path == "Handbook" and folders == {"Archive": 1} and len(files) == 3


def test_every_migration_file_is_named_once():
    names = [f for f in os.listdir("src/ragbase/migrations") if f.endswith(".sql")]
    assert len({n.split("_")[0] for n in names}) == len(names)
