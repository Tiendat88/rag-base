"""A Google shared drive, or a folder shared with a service account. Needs `uv sync --extra google`.

Google Docs, Sheets and Slides are exported to Markdown, xlsx and pptx, then read by the ordinary parsers.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from ragbase.parse import Unreadable
from ragbase.sources import File

GOOGLE = "application/vnd.google-apps."
FOLDER, SHORTCUT = GOOGLE + "folder", GOOGLE + "shortcut"
EXPORT = {
    GOOGLE + "document": ("text/markdown", ".md"),
    GOOGLE + "spreadsheet": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    GOOGLE + "presentation": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
}
FIELDS = "id, name, mimeType, parents, modifiedTime, webViewLink, shortcutDetails"
RETRIES = 5


class GoogleDrive:
    name = "google_drive"

    def __init__(self, root: str, key_file: Path, key_json: str = "", service: Any = None):
        if not root:
            raise ValueError("GOOGLE_DRIVE_ID is not set")
        self.root = root
        self.key_file, self.key_json = key_file, key_json
        self._service = service
        self._mine = threading.local()

    @property
    def service(self) -> Any:
        """One client per thread: the Google client is not safe to share between threads."""
        if self._service is not None:
            return self._service
        if not hasattr(self._mine, "service"):
            from google.oauth2.service_account import Credentials
            from googleapiclient.discovery import build

            scopes = ["https://www.googleapis.com/auth/drive.readonly"]
            if self.key_json:
                credentials = Credentials.from_service_account_info(json.loads(self.key_json), scopes=scopes)
            else:
                credentials = Credentials.from_service_account_file(str(self.key_file), scopes=scopes)
            self._mine.service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        return self._mine.service

    def _children(self, folder: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        token = None
        while True:
            r = (
                self.service.files()
                .list(
                    q=f"'{folder}' in parents and trashed = false",
                    fields=f"nextPageToken, incompleteSearch, files({FIELDS})",
                    pageSize=1000,
                    pageToken=token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute(num_retries=RETRIES)
            )
            if r.get("incompleteSearch"):
                raise RuntimeError("Google returned an incomplete list; not using it, missing files would look deleted")
            out += r.get("files", [])
            token = r.get("nextPageToken")
            if not token:
                return out

    def files(self) -> Iterator[File]:
        """Folder by folder from the root. Slower than one query for the whole drive, but it gives every path, stays
        inside the root and does not depend on Drive's search index, which can lag behind."""
        seen = {self.root}
        todo = [(self.root, "")]
        given: set[str] = set()
        while todo:
            folder, head = todo.pop()
            for f in self._children(folder):
                name = f["name"].replace(" / ", " - ").strip()
                target, mime = f["id"], f["mimeType"]
                if mime == SHORTCUT:
                    target = f.get("shortcutDetails", {}).get("targetId", "")
                    mime = f.get("shortcutDetails", {}).get("targetMimeType", "")
                    if not target:
                        continue
                if mime == FOLDER:
                    if target not in seen:  # a shortcut can point back to a parent folder
                        seen.add(target)
                        todo.append((target, f"{head}{name} / "))
                    continue
                if target in given:
                    continue
                given.add(target)
                if target != f["id"]:
                    f = (
                        self.service.files()
                        .get(fileId=target, fields=FIELDS, supportsAllDrives=True)
                        .execute(num_retries=RETRIES)
                    )
                yield File(
                    id=target,
                    path=head + name,
                    version=f.get("modifiedTime", ""),
                    url=f.get("webViewLink", ""),
                    mime=mime,
                    modified_at=datetime.fromisoformat(f["modifiedTime"]) if f.get("modifiedTime") else None,
                    parse_as=name + EXPORT[mime][1] if mime in EXPORT else name,
                )

    def read(self, file: File) -> bytes:
        files = self.service.files()
        if file.mime in EXPORT:
            return files.export(fileId=file.id, mimeType=EXPORT[file.mime][0]).execute(num_retries=RETRIES)
        if file.mime.startswith(GOOGLE):
            raise Unreadable(f"{file.mime.removeprefix(GOOGLE)} files have no text to export")
        return files.get_media(fileId=file.id, supportsAllDrives=True).execute(num_retries=RETRIES)
