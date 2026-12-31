"""Who is asking, for the API and for MCP over HTTP.

local: no sign-in, everyone is LOCAL_USER, and only requests addressed to this machine are served.
token: each person has a token made with `ragbase token create EMAIL`. For single sign-on, replace `email_of`.
"""

from __future__ import annotations

import hashlib
import secrets
from urllib.parse import urlsplit

from ragbase import db
from ragbase.config import settings

HOME = {"localhost", "127.0.0.1", "[::1]", "::1"}


def _hash(token: str) -> str:
    return hashlib.sha256(
        token.encode()
    ).hexdigest()  # tokens are 256 random bits, so a slow password hash adds nothing


def create(email: str, label: str = "") -> str:
    token = "rb_" + secrets.token_urlsafe(32)
    with db.connect() as c:
        c.execute(
            "insert into tokens (hash, email, label) values (%s, %s, %s)", (_hash(token), email.strip().lower(), label)
        )
    return token


def revoke(email: str) -> int:
    with db.connect() as c:
        return c.execute("delete from tokens where email = %s", (email.strip().lower(),)).rowcount


def email_of(token: str) -> str | None:
    if not token:
        return None
    with db.connect() as c:
        row = c.execute(
            "update tokens set last_used_at = now() where hash = %s returning email", (_hash(token),)
        ).fetchone()
    return row["email"] if row else None


def here(host: str) -> bool:
    """Is this Host header this machine? A web page elsewhere can make a browser call localhost under another name
    (DNS rebinding), and a server that skips sign-in must not answer that."""
    return (urlsplit(f"//{host}").hostname or "") in HOME


def public_host() -> str:
    return urlsplit(settings().public_url).netloc
