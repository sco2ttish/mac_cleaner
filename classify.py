"""Heuristic safety classification of scan items into safe/review/keep tiers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from scan import ScanItem

Tier = Literal["safe", "review", "keep"]

_HOME = Path.home()

# Directories (or their descendants) that must never be offered for deletion.
NEVER_DELETE: list[Path] = [
    _HOME / "Documents",
    _HOME / "Pictures",
    _HOME / "Desktop",
    _HOME / "Music",
    _HOME / "Movies",
    _HOME / "my_projects",
    _HOME / ".ssh",
    _HOME / ".gnupg",
    _HOME / ".claude",
    _HOME / "Library" / "Application Support" / "Claude",  # Claude Code VM bundle (active runtime)
]

# Known-regenerable cache roots — safe to clear.
CACHE_WHITELIST: list[Path] = [
    _HOME / ".npm",
    _HOME / ".nuget",
    _HOME / ".cache",
    _HOME / ".gradle",
    _HOME / "Library" / "Caches",
    _HOME / "Library" / "Logs",
    _HOME / "Library" / "Developer" / "Xcode" / "DerivedData",
    _HOME / "Library" / "Developer" / "CoreSimulator",
]

# Name patterns that signal a superseded copy / backup.
BACKUP_PATTERNS: list[str] = [r"\.previous$", r"\.old$", r"\.bak$"]


def _is_under(path: Path, root: Path) -> bool:
    """True if `path` is `root` or a descendant, matching at component boundaries."""
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def heuristic_tier(item: ScanItem) -> Tier:
    """Classify a scan item by where it lives: keep > safe > backup > review."""
    p = Path(item.path)

    for root in NEVER_DELETE:
        if _is_under(p, root):
            return "keep"

    for root in CACHE_WHITELIST:
        if _is_under(p, root):
            return "safe"

    for pattern in BACKUP_PATTERNS:
        if re.search(pattern, p.name):
            return "review"

    return "review"
