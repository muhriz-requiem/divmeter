from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = r"(alchemy|gdocs|playwright|rea|windows[_-]?mcp)"
IMPORT_PATTERN = re.compile(
    rf"^\s*(?:from|import)\s+{FORBIDDEN}\b", re.IGNORECASE | re.MULTILINE
)


def test_core_has_no_mcp_namespace_imports() -> None:
    offenders = [
        str(path)
        for path in (ROOT / "chronofence").rglob("*.py")
        if IMPORT_PATTERN.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_runtime_dependencies_stay_empty() -> None:
    lines = {
        line.strip()
        for line in (ROOT / "pyproject.toml").read_text(encoding="utf-8").splitlines()
    }
    assert "dependencies = []" in lines
