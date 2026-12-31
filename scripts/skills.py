"""Copies .agents/skills to .claude/skills: Claude Code looks only there, the other tools share the first folder.

Copies and not links, because links do not survive a ZIP download or Git on Windows. `make skills` after every change.
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).parent.parent
SOURCE, COPY = ROOT / ".agents" / "skills", ROOT / ".claude" / "skills"

if __name__ == "__main__":
    shutil.rmtree(COPY, ignore_errors=True)
    shutil.copytree(SOURCE, COPY, ignore=shutil.ignore_patterns(".DS_Store"))
    print(f"{len(list(COPY.glob('*/SKILL.md')))} skills copied to .claude/skills")
