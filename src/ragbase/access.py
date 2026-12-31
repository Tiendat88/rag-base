"""Who may read what.

Two tables decide everything:
- permissions: a folder or file path → the groups that may read it. The longest matching path wins.
- members: an email → the groups that person belongs to.

No matching row means nobody but admins can read it. A forgotten row then shows up as "I cannot find it", not as a leak.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from ragbase import db
from ragbase.words import fold

ALL = "all"  # everyone who has an account
ADMIN = "admin"  # reads everything


class BadTable(ValueError):
    """The permission or member table cannot be trusted. The loader then changes nothing."""


@dataclass(frozen=True)
class Viewer:
    """The person asking. Every read takes one; there is no way to search without saying who asks."""

    email: str
    groups: tuple[str, ...] = ()

    @property
    def admin(self) -> bool:
        return ADMIN in self.groups


def _rows(file: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with file.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = set(columns) - set(reader.fieldnames or [])
            if missing:
                raise BadTable(f"{file}: no column {', '.join(sorted(missing))}")
            rows = [{k: (v or "").strip() for k, v in r.items() if k} for r in reader]
    except OSError as e:
        raise BadTable(f"cannot read {file}: {e.strerror}") from e
    if not rows:
        raise BadTable(f"{file} is empty")
    return rows


def split_groups(text: str) -> list[str]:
    return sorted({g.strip().lower() for g in text.replace(";", ",").split(",") if g.strip()})


class Rules:
    """permissions.csv: columns path, groups. Path parts are separated by /, accents and case do not matter."""

    def __init__(self, rows: list[dict[str, str]]):
        self.rows = {self._key(r["path"]): (split_groups(r["groups"]), r["path"]) for r in rows}

    @staticmethod
    def _key(path: str) -> tuple[str, ...]:
        return tuple(k for part in path.replace(" / ", "/").split("/") if (k := fold(part)))

    def groups_of(self, path: str) -> tuple[list[str], str]:
        """→ groups, and the row that decided. An empty path in the table is the rule for everything else."""
        key = self._key(path)
        for n in range(len(key), -1, -1):
            if key[:n] in self.rows:
                groups, row = self.rows[key[:n]]
                return groups, row or "(default)"
        return [], "no matching row"


def load_rules(file: Path) -> Rules:
    return Rules(_rows(file, ("path", "groups")))


def load_members(file: Path) -> list[tuple[str, str]]:
    rows = _rows(file, ("email", "groups"))
    return sorted({(r["email"].lower(), g) for r in rows if r["email"] for g in split_groups(r["groups"])})


def save_members(pairs: list[tuple[str, str]]) -> None:
    with db.connect() as c:
        c.execute("delete from members")
        with c.cursor() as cur:
            cur.executemany("insert into members values (%s, %s)", pairs)


def viewer(email: str) -> Viewer:
    """Unknown people get no group at all, not even `all`."""
    email = email.strip().lower()
    with db.connect() as c:
        groups = [r["grp"] for r in c.execute("select grp from members where email = %s", (email,))]
    return Viewer(email, tuple(sorted({*groups, ALL})) if groups else ())
