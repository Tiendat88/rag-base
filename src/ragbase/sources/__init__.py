"""Where documents come from.

A source answers two questions: which files exist now, and what is in this one. It knows nothing about permissions,
passages or vectors, so a new source is one small file. See .claude/skills/add-source.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from ragbase.config import settings


@dataclass(frozen=True)
class File:
    id: str  # must stay the same when the file is renamed or moved, if the source can manage that
    path: str  # "Folder / Subfolder / Name.docx"
    version: str  # anything that changes when the content changes
    url: str = ""  # where a reader opens the original
    mime: str = ""
    modified_at: datetime | None = None
    parse_as: str = ""  # file name to choose the parser by, when it differs from the last part of the path


class Source(Protocol):
    name: str

    def files(self) -> Iterator[File]:
        """Every file, on every pass. Raise if the listing is incomplete: a short list looks like deleted files."""
        ...

    def read(self, file: File) -> bytes: ...


def current() -> Source:
    s = settings()
    if s.source == "google_drive":
        from ragbase.sources.google_drive import GoogleDrive

        return GoogleDrive(s.google_drive_id, s.google_service_account_file, s.google_service_account_json)
    from ragbase.sources.folder import Folder

    return Folder(s.source_folder, s.source_url)
