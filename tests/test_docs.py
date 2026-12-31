"""The guides are read by people and by agents, who both believe them: paths, commands and settings must exist."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from ragbase.config import Settings

ROOT = Path(__file__).parent.parent
SKILLS = sorted((ROOT / ".agents" / "skills").glob("*/SKILL.md"))
GUIDES = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md"), *(ROOT / "config").glob("*.md"), *SKILLS]
name = lambda p: str(p.relative_to(ROOT))  # noqa: E731


@pytest.mark.parametrize("file", GUIDES, ids=name)
def test_paths_exist(file):
    text = file.read_text(encoding="utf-8")
    named = re.findall(r"(?<![\w/.])((?:src|docs|tests|samples|scripts|\.github)/[\w./-]*\w)", text)
    linked = [x for x in re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", text)]
    missing = [p for p in named if not (ROOT / p).exists() and "NAME" not in p]
    missing += [p for p in linked if not (file.parent / p).exists()]
    assert not missing


def test_paths_named_in_the_code_exist():
    for file in (ROOT / "src").rglob("*.py"):
        for p in re.findall(r"((?:docs|\.agents/skills)/[\w.-]*\w)", file.read_text(encoding="utf-8")):
            assert (ROOT / p).exists(), f"{file.name}: {p}"


def test_commands_exist():
    usage = subprocess.run([sys.executable, "-m", "ragbase.cli", "--help"], capture_output=True, text=True).stdout
    known = set(re.search(r"\{([\w,]+)\}", usage)[1].split(","))
    for file in GUIDES:
        used = set(re.findall(r"(?:uv run (?:--quiet )?|`)ragbase ([a-z]+)", file.read_text(encoding="utf-8")))
        assert used <= known, f"{name(file)}: {used - known}"


def test_every_setting_in_the_example_exists():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    named = {m[1].lower() for x in lines if (m := re.match(r"(?:# )?([A-Z][A-Z_]+)=", x))}
    assert named - {"db_port"} <= set(Settings.model_fields)


def test_skills_are_listed_and_described():
    guide = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for file in SKILLS:
        head = file.read_text(encoding="utf-8").split("---")[1]
        assert f"name: {file.parent.name}\n" in head and "description: " in head
        assert f"`{file.parent.name}`" in guide


def test_claude_code_has_the_same_skills_and_guide():
    copy = ROOT / ".claude" / "skills"
    files = lambda d: {str(f.relative_to(d)): f.read_bytes() for f in d.rglob("*.md")}  # noqa: E731
    assert files(copy) == files(ROOT / ".agents" / "skills"), "run `make skills`"
    assert (ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"


def test_every_tool_starts_the_same_server():
    read = lambda f: json.loads((ROOT / f).read_text(encoding="utf-8"))  # noqa: E731
    servers = [read(f)["mcpServers"] for f in (".mcp.json", ".agents/mcp_config.json", ".cursor/mcp.json")]
    servers += [read(".gemini/settings.json")["mcpServers"], read(".vscode/mcp.json")["servers"]]
    servers += [tomllib.loads((ROOT / ".codex/config.toml").read_text(encoding="utf-8"))["mcp_servers"]]
    commands = [[s["ragbase"]["command"], *s["ragbase"]["args"]] for s in servers]
    commands += [read("opencode.json")["mcp"]["ragbase"]["command"]]
    assert all(c == ["uv", "run", "--quiet", "ragbase", "mcp"] for c in commands)
