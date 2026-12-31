"""A folder on disk: the simplest source, and the pattern for new ones."""

from __future__ import annotations

import hashlib
import mimetypes
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from ragbase.sources import File


class Folder:
    name = "folder"

    def __init__(self, root: Path, url: str = ""):
        self.root = root.resolve()
        self.url = (url or self.root.as_uri()).rstrip("/")

    def files(self) -> Iterator[File]:
        if not self.root.is_dir():
            raise FileNotFoundError(f"SOURCE_FOLDER does not exist: {self.root}")
        for p in sorted(self.root.rglob("*")):
            rel = p.relative_to(self.root)
            if not p.is_file() or p.is_symlink() or any(part.startswith((".", "~$")) for part in rel.parts):
                continue
            path = " / ".join(rel.parts)
            doc_id = hashlib.sha256(rel.as_posix().encode()).hexdigest()[:16]
            yield File(
                id=doc_id,
                path=path,
                # The content, not the date: copying or checking out a folder changes every date
                version=hashlib.sha256(p.read_bytes()).hexdigest()[:16],
                url=f"{self.url}/{quote(rel.as_posix())}",
                mime=mimetypes.guess_type(p.name)[0] or "",
                modified_at=datetime.fromtimestamp(p.stat().st_mtime, UTC),
            )

    def read(self, file: File) -> bytes:
        return self.root.joinpath(*file.path.split(" / ")).read_bytes()
