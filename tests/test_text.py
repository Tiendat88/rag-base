"""Parts that need no database: words, parsing, masking, number checks."""

import pytest

from ragbase import mask, parse, table, verify
from ragbase.words import fold, spellings, terms


def test_words():
    assert fold("  Báo-giá ĐIỆN  ") == "bao gia dien"
    assert terms("Báo giá") == ["bao", "gia", "bao_gia"]
    assert "pop_up" in spellings("popup") and spellings("pop_up") == ["popup"]
    assert fold("日本語 テスト")  # scripts other than Latin survive


def test_headings_keep_their_path():
    long = "word " * 200
    s = parse.headings(f"# Guide\n{long}\n## Billing\n{long}\n### Refunds\n{long}\n## Hours\n{long}")
    assert [x.title for x in s] == ["Guide", "Guide › Billing", "Guide › Billing › Refunds", "Guide › Hours"]


def test_code_comments_are_not_headings():
    assert len(parse.headings("# A\n" + "x " * 400 + "\n```\n# not a heading\n```\n" + "y " * 400)) == 1


def test_no_text_is_lost():
    text = "\n".join(f"Line {n}. " + "word " * (n % 400) for n in range(300))
    ps = parse.passages([parse.Section("s", text, "text")])
    assert "".join("".join(p.body for p in ps).split()) == "".join(text.split())
    assert max(len(p.body) for p in ps) <= parse.PASSAGE * 1.6


def test_long_table_keeps_every_row_but_searches_the_first_part():
    rows = [["name", "city"]] + [[f"person {n}", "x" * 60] for n in range(5000)]
    ps = parse.passages([parse.grid("t", rows)])
    assert sum(len(p.body.split("\n")) for p in ps) == 5001
    assert sum(not p.tail for p in ps) == parse.SEARCHED


def test_tables_in_text():
    text = "intro\n| Part | Bin |\n| --- | --- |\n| Chain | A |\n| Cable |  |\n\nmore\n\nx | y\n1 | 2"
    found = table.in_text("Stock", text)
    assert list(found) == ["Stock", "Stock (table 2)"]
    t = table.build("Stock", found["Stock"])
    assert t.columns == ["Part", "Bin"] and t.rows == [["Chain", "A"], ["Cable", ""]]


def test_web_page_keeps_headings_and_tables():
    page = b"""<html><head><title>Stock</title><style>p{color:red}</style><script>var hidden = 1;</script></head>
    <body><h1>Guide</h1><p>Opening words.</p><h2>Parts</h2><p># not a heading</p>
    <table><caption>Shelf</caption><tr><th>Part</th><th>Bin</th></tr>
    <tr><td>Chain</td><td rowspan="2">A</td></tr><tr><td>Cable<br>inner</td></tr></table>
    <table><tr><td>only a box</td></tr></table></body></html>"""
    text, shelf = parse.parse("a.html", page)
    assert text.title == "Guide" and "## Parts" in text.text and "Opening words." in text.text
    assert "only a box" in text.text and "hidden" not in text.text and "color" not in text.text
    assert (shelf.kind, shelf.title, shelf.header) == ("sheet", "Guide › Parts › Shelf", "Part | Bin")
    assert shelf.text.split("\n") == ["Part | Bin", "Chain | A", "Cable inner | A"]


def test_web_page_layout_tables_and_other_encodings():
    page = (
        '<meta charset="windows-1252"><h1>Café</h1><table><tr><td><table><tr><th>a</th><th>b</th></tr>'
        "<tr><td>1</td><td>2</td></tr></table></td><td>side menu</td></tr></table>"
    ).encode("windows-1252")
    text, data = parse.parse("a.htm", page)
    assert "Café" in text.text and "side menu" in text.text and data.text == "a | b\n1 | 2"
    with pytest.raises(parse.Unreadable, match="scripts"):
        parse.parse("a.html", b"<script>draw()</script>")


def test_pipes_inside_a_cell_do_not_move_columns():
    s = parse.parse("a.csv", b"name,note\nA,x | y\n")[0]
    assert s.text.split("\n")[1].count(" | ") == 1


def test_unreadable_files_say_why():
    with pytest.raises(parse.Unreadable, match="empty"):
        parse.parse("a.md", b"")
    with pytest.raises(parse.Unreadable, match="damaged"):
        parse.parse("a.docx", b"not a zip")


@pytest.mark.parametrize(
    "text",
    [
        "Password: Tiger#99x",
        "password is Tiger#99x",
        "mật khẩu: Tiger#99x",
        "The admin password = Tiger#99x",
        "https://bob:Tiger#99x@host.example/",
        "https://host.example/?api_key=Tiger-99x-long",
        "API key: Tiger#99x",
        "**Password:** Tiger#99x",
    ],
)
def test_secrets_are_hidden(text):
    out = mask.hide_text(text)
    assert "Tiger" not in out and mask.SECRET in out


@pytest.mark.parametrize(
    "text",
    [
        "Passwords must be changed every year.",
        "Password: must be at least 12 characters",
        "Ask the IT desk for a new password.",
        "Token count: 5000",
        "Order 1234567890123 arrived",
        "The secret is patience.",
    ],
)
def test_prose_is_left_alone(text):
    assert mask.hide_text(text) == text


def test_secret_and_id_columns():
    body = "user | password | id card\nann | hunter2 | 012345678901\nbob | - | "
    out = mask.hide(body, body.split("\n")[0])
    assert "hunter2" not in out and "012345678901" not in out
    assert "ann" in out and out.split("\n")[2] == "bob | - | "
    md = mask.hide("| user | password |\n| --- | --- |\n| ann | hunter2 |")
    assert "hunter2" not in md and "| --- | --- |" in md


def test_card_and_id_numbers():
    assert "4111" not in mask.hide_text("Paid with 4111 1111 1111 1111")
    assert mask.hide_text("Passport number: B1234567") == f"Passport number: {mask.PERSONAL}"


def test_numbers_are_checked():
    read = ["The fee is 1,200,000 on 2026-05-31, 7.5 days"]
    assert verify.unsupported_numbers("1.200.000, 31/05/2026, 7,5 [D1 page 44]", read) == []
    assert verify.unsupported_numbers("It costs 1,300,000", read) == ["1,300,000"]
    assert verify.unsupported_numbers("1. first\n12. twelfth", read) == []


def test_citations():
    ids, invented = verify.cited("a [D2 page 4], b [D1, D3], c [D1 tab [2026] x], d [D9]", {"D1", "D2", "D3"})
    assert ids == ["D2", "D1", "D3"] and invented == ["D9"]


def test_table_counts_and_compares():
    t = table.build("t", ["day | who | sum\n2026-01-05 | Ann | 1,200\n2026-02-01 | Bob | 300\n2026-03-01 | Ann | 50"])
    late = table.ask(t, [{"column": "day", "op": "gte", "value": "2026-02-01"}], "", ["sum"], 10)
    assert "3 rows under the header" in late and "2 rows match" in late and ": 350 " in late
    assert "Ann: 2; Bob: 1" in table.ask(t, [], "who", [], 10)
    assert "Ann: 1250" in table.ask(t, [], "who", ["sum"], 10)
    with pytest.raises(table.Unclear, match="day; who; sum"):
        table.ask(t, [{"column": "colour", "op": "is", "value": "red"}], "", [], 10)
