"""Delete-time path guardrails: validate a selection, then Trash or permanently remove."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Literal

from classify import NEVER_DELETE, _is_under
from scan import ScanItem

DeleteMode = Literal["trash", "permanent"]

HOME = Path.home().resolve()
TRASH = HOME / ".Trash"


def validate_selection(
    paths: list[str], items: list[ScanItem]
) -> tuple[list[str], list[dict]]:
    """Split `paths` into accepted paths and rejections with reasons.

    Guards, in order: protected-dir (lexical), exists, stays inside HOME
    after symlink resolution, not resolving into a protected dir (symlink
    traversal), membership of the SELECTED path in the scan results, and
    that the matched item is selectable. Returns the resolved path for any
    accepted entry so deletion never re-traverses a symlink component.
    """
    items_by_path = {os.path.abspath(i.path): i for i in items}
    accepted: list[str] = []
    rejected: list[dict] = []

    for p in paths:
        given = Path(os.path.abspath(p))

        if any(_is_under(given, root) for root in NEVER_DELETE):
            rejected.append({"path": p, "reason": "under a protected directory"})
            continue

        try:
            real = Path(p).resolve(strict=True)
        except (OSError, RuntimeError):
            rejected.append({"path": p, "reason": "path does not exist"})
            continue

        if real == HOME:
            rejected.append({"path": p, "reason": "refusing to delete the home directory"})
            continue
        if not _is_under(real, HOME):
            rejected.append({"path": p, "reason": "resolves outside home (symlink escape)"})
            continue
        if any(_is_under(real, root) for root in NEVER_DELETE):
            rejected.append(
                {"path": p, "reason": "resolves into a protected directory (symlink traversal)"}
            )
            continue

        # Match the SELECTED path (a real scan item), not its resolved target.
        item = items_by_path.get(os.path.abspath(p))
        if item is None:
            rejected.append({"path": p, "reason": "not in scan results"})
            continue
        if not item.selectable or item.tier == "keep":
            rejected.append({"path": p, "reason": "item is not selectable"})
            continue

        accepted.append(str(real))

    return accepted, rejected


def _unique_trash_name(trash: Path, name: str) -> Path:
    candidate = trash / name
    if not candidate.exists():
        return candidate
    stem, suffix = os.path.splitext(name)
    n = 1
    while True:
        candidate = trash / f"{stem} {n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def _onerror_make_writable(func, path, exc_info):
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    try:
        os.chflags(path, 0)
    except (OSError, AttributeError):
        pass
    func(path)


def delete_path(path: str, mode: DeleteMode) -> dict:
    """Move `path` to Trash or permanently remove it. Never follows symlinks."""
    src = Path(path)
    try:
        if mode == "trash":
            TRASH.mkdir(parents=True, exist_ok=True)
            dest = _unique_trash_name(TRASH, src.name)
            shutil.move(str(src), str(dest))
            return {"status": "ok", "message": f"moved to Trash as '{dest.name}'", "freed_bytes": 0}

        if mode == "permanent":
            if src.is_symlink():
                src.unlink()
                return {"status": "ok", "message": "removed symlink", "freed_bytes": 0}
            if src.is_dir():
                shutil.rmtree(src, onerror=_onerror_make_writable)
                return {"status": "ok", "message": "removed directory", "freed_bytes": 0}
            size = src.stat().st_size
            src.unlink()
            return {"status": "ok", "message": "removed", "freed_bytes": size}

        return {"status": "error", "message": f"unknown mode '{mode}'", "freed_bytes": 0}
    except OSError as e:
        return {"status": "error", "message": str(e), "freed_bytes": 0}
