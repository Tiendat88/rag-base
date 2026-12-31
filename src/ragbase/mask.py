"""Hide secrets and personal ID numbers.

Used twice on purpose: when loading, so a secret never reaches the database, the embedding provider or the model; and
when reading, so a rule added today also covers what was loaded yesterday.

Only the value is hidden. The account name and the place stay, so an answer can still say where to look.
"""

from __future__ import annotations

import re

SECRET = "[secret hidden]"  # noqa: S105
PERSONAL = "[ID number hidden]"

_NAME = (
    r"pass[ _-]?words?|passwd|pass[ _-]?code|pwd|mật[ _-]?khẩu|mat[ _-]?khau|"
    r"(?:api|secret|access|private)[ _-]?(?:key|token)|client[ _-]?secret|recovery codes?|backup codes?"
)
_KEYS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|(?<![\w/.-])(?:sk|pk|rk)[-_](?=[\w-]*\d)(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{20,}"  # Anthropic, OpenAI, Stripe
    r"|\bAIza[\w-]{30,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_\w{30,}"
    r"|\bxox[abprs]-[\w-]{10,}|\bya29\.[\w-]{20,}|(?<![\w=/-])eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}",
    re.S,
)
_URL_LOGIN = re.compile(r"(://[^\s/@:|]+:)([^\s/@|]+)(@)")
_URL_PARAM = re.compile(
    r"([?&](?:pwd|password|api_?key|(?:access|auth|refresh|api)_token|client_secret|secret)=)([^&\s|]{6,})", re.I
)
# "Password: x", "API key = x", "mật khẩu là x". Prose such as "password must be changed" has no separator.
_SAID = re.compile(
    rf"((?<![^\W_])(?:{_NAME})(?:[ \t]+(?!is\b|là\b)[^\W\d_]+)?[*_`\"]*[ \t]*(?:[:=：]|[ \t](?:is|là)[ \t]*:?)[ \t*_`\"“']*)"
    r"([^\s|*`\"”']{4,})",
    re.I,
)
_COLUMN = re.compile(rf"^\W*(?:[^\W\d_]+[ _-]){{0,2}}(?:{_NAME})\W*$", re.I)
_EMPTY = re.compile(r"[-–—_.xX✓?*•]*|n/?a|none|null|yes|no|true|false|có|không|chưa", re.I)
_VERBS = re.compile(
    r"(?:must|should|required|changed?|reset|needed|expired?|stored|managed|kept|bắt|phải|được)\b", re.I
)

_ID_NAME = r"national id|identity card|id card(?: number| no\.?)?|passport(?: number| no\.?)?|ssn|social security number|cccd|cmnd|căn cước(?: công dân)?|hộ chiếu"  # noqa: E501
_ID_SAID = re.compile(rf"((?<![^\W_])(?:{_ID_NAME})[^\d\n|]{{0,20}}?)([A-Z]?\d[\d \-]{{5,15}}\d)", re.I)
_ID_COLUMN = re.compile(rf"^\W*(?:số |no\.? )?(?:{_ID_NAME})\W*$", re.I)
_CARD = re.compile(r"(?<![\d.])(?:\d[ -]?){13,19}(?![\d.])")


def _luhn(digits: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _card(m: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", m[0])
    return PERSONAL if 13 <= len(digits) <= 19 and digits[0] in "3456" and _luhn(digits) else m[0]


def _said(m: re.Match[str]) -> str:
    return m[0] if _EMPTY.fullmatch(m[2]) or _VERBS.match(m[2]) or m[2].startswith("[") else m[1] + SECRET


def hide_text(text: str) -> str:
    text = _KEYS.sub(SECRET, text)
    text = _URL_LOGIN.sub(rf"\1{SECRET}\3", text)
    text = _URL_PARAM.sub(rf"\1{SECRET}", text)
    text = _SAID.sub(_said, text)
    text = _ID_SAID.sub(rf"\1{PERSONAL}", text)
    return _CARD.sub(_card, text)


def columns(line: str) -> dict[int, str]:
    """A table's header line → {column number: what to put instead of its values}."""
    out: dict[int, str] = {}
    for n, name in enumerate(line.split(" | ")):
        if len(name) <= 60 and _COLUMN.match(name):
            out[n] = SECRET
        elif len(name) <= 60 and _ID_COLUMN.match(name):
            out[n] = PERSONAL
    return out


def hide(body: str, header: str = "") -> str:
    """Hide in a passage. `header`: the column names of the table the passage belongs to."""
    if not header and " | " not in body:
        return hide_text(body)
    cols = columns(header)
    lines = []
    for line in body.split("\n"):
        if " | " not in line:
            lines.append(line)
            continue
        cols = columns(line) or cols  # tables stacked in one tab: the nearest header line above wins
        cells = line.split(" | ")
        if not columns(line):
            for n, sign in cols.items():
                if n < len(cells) and not _EMPTY.fullmatch(cells[n].strip(" |:")):
                    cells[n] = f"| {sign}" if cells[n].startswith("|") else sign
        lines.append(" | ".join(cells))
    return hide_text("\n".join(lines))
