"""Tests run on the real Postgres with test vectors: no model download, no network, no key.

Each test gets the sample documents. The database is separate (ragbase_test) and is emptied, so never point it at real data.
"""

import os
import shutil
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).parent.parent
os.chdir(ROOT)
BASE = (
    os.environ.get("TEST_DATABASE_URL")
    or os.environ.get("DATABASE_URL")
    or "postgresql://ragbase:ragbase@127.0.0.1:5544/ragbase"
)
TEST_URL = make_conninfo(**(conninfo_to_dict(BASE) | {"dbname": "ragbase_test"}))
os.environ |= {
    "DATABASE_URL": TEST_URL, "EMBED_PROVIDER": "hash", "RERANK_PROVIDER": "none", "CARDS": "off", "SOURCE": "folder",
    "AUTH_MODE": "local", "LOCAL_USER": "admin@example.com", "PUBLIC_URL": "http://localhost:8000",
}  # fmt: skip
for key in ("EMBED_MODEL", "RERANK_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
    os.environ[key] = ""

from ragbase import access, db, sync  # noqa: E402
from ragbase.config import Settings, settings  # noqa: E402

Settings.model_config["env_file"] = None  # your own .env must not change the result of a test


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(BASE, autocommit=True) as c:
        c.execute("drop database if exists ragbase_test with (force)")
        c.execute("create database ragbase_test")
    db.migrate()
    yield
    db.close()


@pytest.fixture
def docs(tmp_path, monkeypatch):
    """A private copy of the samples, so a test may edit, rename and delete files."""
    folder = tmp_path / "docs"
    shutil.copytree(ROOT / "samples" / "docs", folder)
    for name in ("permissions.csv", "members.csv"):
        shutil.copy(ROOT / "samples" / name, tmp_path / name)
    monkeypatch.setattr(settings(), "source_folder", folder)
    monkeypatch.setattr(settings(), "permissions_file", tmp_path / "permissions.csv")
    monkeypatch.setattr(settings(), "members_file", tmp_path / "members.csv")
    return folder


@pytest.fixture
def store(docs):
    res = sync.run(force=True)
    assert not res.problems
    return docs


@pytest.fixture
def staff(store):
    return access.viewer("staff@example.com")


@pytest.fixture
def admin(store):
    return access.viewer("admin@example.com")
