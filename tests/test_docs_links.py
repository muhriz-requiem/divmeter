"""Every relative Markdown link in the repository must resolve.

Excludes frozen audit snapshots (`audits/snapshot/`) because those files are
hash-pinned copies with their own relative paths. External URLs are not fetched;
the test only checks local targets.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[[^\]]+\]\(([^)#]+?)\)")


def markdown_files() -> list[Path]:
    return [
        path
        for path in ROOT.rglob("*.md")
        if ".git" not in path.parts and "snapshot" not in path.parts
    ]


def test_relative_markdown_links_resolve() -> None:
    missing: list[str] = []
    for path in markdown_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in LINK.finditer(text):
            target = match.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if not (path.parent / target).exists():
                missing.append(f"{path.relative_to(ROOT)} -> {target}")
    assert not missing, "\n".join(missing)


def test_portfolio_stays_within_word_budget() -> None:
    text = (ROOT / "PORTFOLIO.md").read_text(encoding="utf-8")
    assert len(text.split()) <= 1200
