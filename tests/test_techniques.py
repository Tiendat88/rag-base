"""The optional techniques with a scripted model: off by default, harmless when they fail, never past a permission."""

import io

import pytest

from ragbase import access, agent, embed, graph, llm, parse, search, sync, tools, vision
from ragbase.config import settings
from test_agent import model, says  # noqa: F401


@pytest.fixture
def switch(monkeypatch):
    monkeypatch.setattr(llm, "ready", lambda: True)
    return lambda name, value: monkeypatch.setattr(settings(), name, value)


def test_all_are_off_by_default():
    fields = type(settings()).model_fields
    assert {fields[n].default for n in ("query_help", "check_search", "graph", "vision")} == {"off"}
    assert "related" not in {t["name"] for t in tools.specs()}


# ---------------------------------------------------------------- HyDE and several wordings


def test_hyde_adds_what_the_question_alone_misses(staff, switch, monkeypatch):
    question = "zzz"
    before = search.search(staff, question, 1)[0].path
    monkeypatch.setattr(
        llm, "imagine", lambda q: "Do not charge a swollen battery, put it into the metal box in the yard"
    )
    switch("query_help", "hyde")
    after = search.search(staff, question, 3)
    assert "Workshop manual" not in before and any("Workshop manual" in h.path for h in after)


def test_other_wordings_are_searched_and_failure_is_harmless(staff, switch, monkeypatch):
    switch("query_help", "multi")
    monkeypatch.setattr(llm, "rephrase", lambda q: ("doctor's note sick leave",))
    assert any("Leave policy" in h.path for h in search.search(staff, "zzz", 3))
    monkeypatch.setattr(llm, "rephrase", lambda q: 1 / 0)
    assert search.search(staff, "annual leave", 3)


def test_imagined_text_goes_in_as_a_document():
    assert embed.embed_passage("leave") == tuple(embed.embed_documents(["leave"])[0])


# ---------------------------------------------------------------- corrective RAG


def test_a_weak_search_is_repaired_before_the_answer(staff, switch, model, monkeypatch):  # noqa: F811
    switch("check_search", "on")
    monkeypatch.setattr(
        llm,
        "judge",
        lambda q, m: llm.Judgement(enough=False, queries=["swollen battery metal box"], irrelevant=["D1", "D99"]),
    )
    model.script.append(says("Call the shop manager."))
    steps = []
    agent.answer(staff, "what now?", on=agent.Events(step=steps.append))
    seen = model.seen[0].messages[-1]["content"]
    assert "Second search" in seen and "metal box" in seen and "unrelated to the question: D1." in seen
    assert any("Searching again" in s for s in steps)


@pytest.mark.parametrize(
    "verdict", [llm.Judgement(enough=True, queries=["x"], irrelevant=[]), None, RuntimeError("down")]
)
def test_a_good_or_failed_check_changes_nothing(staff, switch, model, monkeypatch, verdict):  # noqa: F811
    def judge(question, material):
        if isinstance(verdict, Exception):
            raise verdict
        return verdict

    switch("check_search", "on")
    monkeypatch.setattr(llm, "judge", judge)
    agent.answer(staff, "annual leave?")
    assert "Second search" not in model.seen[0].messages[-1]["content"]


# ---------------------------------------------------------------- graph RAG


def notes(path, text):
    """Two documents share "Mekong Parts"; one of them is closed to staff."""
    if "Workshop manual" in path:
        names, facts = (
            ["Mekong Parts", "Brake pad B7"],
            [("Mekong Parts", "Brake pad B7", "Mekong Parts supplies brake pad B7.")],
        )
    elif "Salary bands" in path:
        names, facts = (
            ["MEKONG parts", "Secret Bonus"],
            [("Mekong Parts", "Secret Bonus", "Mekong Parts pays a secret bonus.")],
        )
    elif "Welcome" in path:
        names, facts = (
            ["Brake pad B7", "Riverside"],
            [("Brake pad B7", "Riverside", "Brake pad B7 is stored in Riverside.")],
        )
    else:
        names, facts = [], []
    return llm.Graph(
        entities=[llm.Entity(name=n, kind="thing") for n in names],
        relations=[llm.Relation(a=a, b=b, fact=f) for a, b, f in [*facts, ("Nobody", "Nothing", "Invented.")]],
    )


def test_graph_follows_chains_but_not_past_permissions(store, switch, monkeypatch):
    switch("graph", "on")
    monkeypatch.setattr(llm, "read_graph", notes)
    assert sync.run().graphed == 11 and sync.run().graphed == 0  # what was loaded before is read once, and only once
    staff, hr = access.viewer("staff@example.com"), access.viewer("mai@example.com")
    book = tools.Notebook(staff)
    text, bad = book.call("related", {"name": "mekong parts", "steps": 2})
    assert not bad and "supplies brake pad" in text and "stored in Riverside" in text and "[D1]" in text
    assert "bonus" not in text.lower() and "Invented" not in text
    assert "bonus" in tools.Notebook(hr).related("Mekong Parts")
    assert "Riverside" not in tools.Notebook(staff).related("Mekong Parts", 1)
    assert graph.around(staff, "Secret Bonus") == ([], [])
    (store / "Workshop" / "Workshop manual.docx").unlink()
    sync.run()
    assert "supplies" not in tools.Notebook(staff).related("Mekong Parts")


# ---------------------------------------------------------------- multimodal


def scan(pages):
    from pypdf import PdfWriter

    out, w = io.BytesIO(), PdfWriter()
    for _ in range(pages):
        w.add_blank_page(200, 200)
    w.write(out)
    return out.getvalue()


def test_scans_and_images_become_text(store, admin, switch, monkeypatch):
    calls = []

    def look(data, mime, pages):
        calls.append((mime, pages))
        return [
            llm.Seen(number=n, text=f"Part | Bin\nChain {n} | A\nPassword: Example-Secret-9")
            for n in range(1, pages + 1)
        ]

    (store / "IT" / "Scan.pdf").write_bytes(scan(5))
    (store / "IT" / "Shelf.png").write_bytes(b"png")
    first = sync.run()
    assert first.skipped == 1 and first.left_out == {".png": 1}
    sync.run(), sync.run()
    monkeypatch.setattr(llm, "look", look)
    switch("vision", "on")
    res = sync.run(retry=True)
    assert res.loaded == 2 and sorted(calls) == [("application/pdf", 1), ("application/pdf", 4), ("image/png", 1)]
    page = search.read(admin, next(d["id"] for d in search.documents(admin) if "Scan" in d["path"]))
    assert [t[0] for t in page.toc] == [f"page {n}" for n in range(1, 6)]
    assert "Chain 1" in page.parts[4].body and "Example-Secret" not in page.parts[4].body


def test_pages_with_text_are_not_sent(switch, monkeypatch):
    from pathlib import Path

    switch("vision", "on")
    monkeypatch.setattr(llm, "look", lambda *a: 1 / 0)
    data = Path("samples/docs/Sales/Rental terms.pdf").read_bytes()
    assert vision.read("a.pdf", data) == parse.parse("a.pdf", data)
