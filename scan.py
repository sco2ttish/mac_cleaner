"""Read-only disk scan: caches, big files, and old backups under a home dir."""

from __future__ import annotations

import os
import progress
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Known cache dirs (relative to home) — regenerable, safe to clear.
CACHE_DIRS = [
    ".npm",
    ".nuget",
    ".cache",
    ".gradle",
    "Library/Caches",
    "Library/Logs",
    "Library/Developer/Xcode/DerivedData",
]

# Known app-data dirs (relative to home) — deleting affects the owning app.
APPDATA_DIRS = [
    ".nvm",
    ".vscode",
    ".local/share",
    ".dsh",
    ".dotnet",
    "Library/Developer/CoreSimulator",  # simulator devices/app data, not a cache
]

IOS_BACKUP = "Library/Application Support/MobileSync/Backup"


@dataclass
class ScanItem:
    path: str
    bytes: int
    kind: str  # 'cache' | 'appdata' | 'bigfile' | 'backup'
    age_days: int | None = None
    note: str = ""
    details: list[tuple[str, int]] | None = None
    selectable: bool = True
    tier: str = "review"  # 'safe' | 'review' | 'keep' — set by classify/main
    llm: dict | None = None  # {tier, reason, confidence} — advisory, set by main


def _dir_size_bytes(path: Path) -> int:
    """Size of a directory via `du -sk` (returns bytes, 0 on error/missing)."""
    proc = subprocess.run(
        ["du", "-sk", str(path)], capture_output=True, text=True
    )
    # `du` can exit non-zero on protected subdirs while still printing a total.
    if not proc.stdout.strip():
        return 0
    try:
        return int(proc.stdout.split()[0]) * 1024
    except (ValueError, IndexError):
        return 0


def _find_paths(home: Path, args: list[str]) -> list[Path]:
    proc = subprocess.run(
        ["find", str(home), *args], capture_output=True, text=True
    )
    # `find` exits non-zero on permission errors (protected dirs) while still
    # printing valid matches to stdout — parse stdout regardless of exit code.
    return [Path(line) for line in proc.stdout.splitlines() if line.strip()]


def _dir_listing(path: Path, limit: int = 25) -> list[tuple[str, int]]:
    """Top-level entries of a directory with sizes, largest first."""
    try:
        with os.scandir(path) as it:
            entries = [e.path for e in it]
    except OSError:
        return []
    if not entries:
        return []
    proc = subprocess.run(["du", "-sk", *entries], capture_output=True, text=True)
    result: list[tuple[str, int]] = []
    for line in proc.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        try:
            kb = int(parts[0])
        except ValueError:
            continue
        result.append((Path(parts[1]).name, kb * 1024))
    result.sort(key=lambda x: x[1], reverse=True)
    return result[:limit]


def _collect_big_files(home: Path) -> list[ScanItem]:
    items: list[ScanItem] = []
    for p in _find_paths(home, ["-type", "f", "-size", "+500M"]):
        try:
            size = os.stat(p).st_size
        except OSError:
            continue
        items.append(ScanItem(path=str(p), bytes=size, kind="bigfile"))
    return items


def _collect_snapshots() -> list[ScanItem]:
    """Time Machine local snapshots (system-wide; needs root to delete)."""
    proc = subprocess.run(
        ["tmutil", "listlocalsnapshots", "/"], capture_output=True, text=True
    )
    if proc.returncode != 0:
        return []
    items: list[ScanItem] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line and not line.startswith("Snapshots for"):
            items.append(
                ScanItem(
                    path=line,
                    bytes=0,
                    kind="backup",
                    note="Time Machine local snapshot (delete needs root)",
                    selectable=False,
                )
            )
    return items


def collect_items(home: Path) -> list[ScanItem]:
    """Read-only scan of `home`, returning cache/appdata/bigfile/backup items."""
    items: list[ScanItem] = []
    progress.set_phase("Measuring caches and app data…")

    for rel in CACHE_DIRS:
        p = home / rel
        if p.exists():
            items.append(
                ScanItem(path=str(p), bytes=_dir_size_bytes(p), kind="cache", details=_dir_listing(p))
            )

    for rel in APPDATA_DIRS:
        p = home / rel
        if p.exists():
            items.append(
                ScanItem(path=str(p), bytes=_dir_size_bytes(p), kind="appdata", details=_dir_listing(p))
            )

    progress.set_phase("Finding large files…")
    items.extend(_collect_big_files(home))

    progress.set_phase("Scanning backups…")
    # Old backups: *.previous / *.old directory copies.
    for p in _find_paths(
        home, ["-type", "d", "(", "-name", "*.previous", "-o", "-name", "*.old", ")"]
    ):
        items.append(
            ScanItem(path=str(p), bytes=_dir_size_bytes(p), kind="backup", details=_dir_listing(p))
        )

    ios = home / IOS_BACKUP
    if ios.exists():
        items.append(
            ScanItem(path=str(ios), bytes=_dir_size_bytes(ios), kind="backup", details=_dir_listing(ios))
        )

    if home == Path.home():
        items.extend(_collect_snapshots())

    return items
