"""The Drive source against a stand-in for Google's client."""

import pytest

from ragbase.sources.google_drive import FOLDER, GOOGLE, SHORTCUT, GoogleDrive


class Call:
    def __init__(self, value):
        self.value = value

    def execute(self, num_retries=0):
        return self.value


class Fake:
    def __init__(self, tree, incomplete=False):
        self.tree, self.incomplete = tree, incomplete

    def files(self):
        return self

    def list(self, q, pageToken=None, **_):  # noqa: N803, the name Google uses
        found = self.tree[q.split("'")[1]]
        n = int(pageToken or 0)
        page = {"files": found[n : n + 2], "incompleteSearch": self.incomplete}
        return Call(page | ({"nextPageToken": str(n + 2)} if n + 2 < len(found) else {}))

    def get(self, fileId, **_):  # noqa: N803
        return Call(next(f for v in self.tree.values() for f in v if f["id"] == fileId))

    def export(self, fileId, mimeType):  # noqa: N803
        return Call(f"{fileId}:{mimeType}".encode())


def item(i, name, mime, **more):
    return {
        "id": i,
        "name": name,
        "mimeType": mime,
        "modifiedTime": "2026-05-01T08:00:00Z",
        "webViewLink": f"https://x/{i}",
    } | more


def test_walks_folders_pages_and_shortcuts():
    target = {"shortcutDetails": {"targetId": "root", "targetMimeType": FOLDER}}
    to_doc = {"shortcutDetails": {"targetId": "d1", "targetMimeType": GOOGLE + "document"}}
    tree = {
        "root": [
            item("f1", "Sales", FOLDER),
            item("d1", "Plan", GOOGLE + "document"),
            item("p1", "Terms.pdf", "application/pdf"),
        ],
        "f1": [
            item("s1", "Loop", SHORTCUT, **target),
            item("s2", "Copy", SHORTCUT, **to_doc),
            item("x1", "Prices", GOOGLE + "spreadsheet"),
        ],
    }
    drive = GoogleDrive("root", None, service=Fake(tree))
    files = {f.id: f for f in drive.files()}
    assert set(files) == {"d1", "p1", "x1"}
    assert files["x1"].path == "Sales / Prices" and files["x1"].parse_as == "Prices.xlsx"
    assert drive.read(files["d1"]) == b"d1:text/markdown"


def test_incomplete_list_is_an_error():
    with pytest.raises(RuntimeError, match="incomplete"):
        list(GoogleDrive("root", None, service=Fake({"root": []}, incomplete=True)).files())
