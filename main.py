"""Entrypoint: scan → classify → enrich → serve dashboard → open browser."""

from __future__ import annotations

import secrets
import shutil
import socket
import threading
import time
import webbrowser
from pathlib import Path

import classify
import llm
import progress
import providers
import scan
import server


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _tag_for(path: str) -> str:
    p = path.lower()
    if "/android" in p or "/avd" in p:
        return "Android AVD"
    if "/claude" in p:
        return "Claude VM"
    if "/steam" in p:
        return "Steam"
    if "/winebottle" in p:
        return "Wine"
    if "/telegram" in p:
        return "Telegram"
    if "/wallpaper" in p:
        return "Wallpaper"
    if "/google" in p:
        return "Google"
    return "Other"


def _largest_files(items: list[scan.ScanItem]) -> list[dict]:
    big = sorted((i for i in items if i.kind == "bigfile"), key=lambda i: i.bytes, reverse=True)
    return [
        {
            "name": Path(i.path).name,
            "path": str(Path(i.path).parent),
            "bytes": i.bytes,
            "tag": _tag_for(i.path),
        }
        for i in big[:40]
    ]


def build_payload(home: Path) -> dict:
    items = scan.collect_items(home)
    progress.set_phase("Classifying…")
    for item in items:
        item.tier = classify.heuristic_tier(item)
        item.selectable = item.tier != "keep"

    progress.set_phase("Asking the LLM for descriptions…")
    provider = providers.load_config()
    verdicts = llm.enrich(items, provider)
    for item in items:
        v = verdicts.get(item.path)
        if v:
            item.llm = v

    usage = shutil.disk_usage(home)
    meta = {
        "home": str(home),
        "free_bytes": usage.free,
        "total_bytes": usage.total,
        "provider": provider.name if provider else None,
        "scan_time": time.strftime("%Y-%m-%d %H:%M"),
    }
    progress.done()
    return {
        "items": items,
        "files": _largest_files(items),
        "llm": verdicts,
        "meta": meta,
    }


def main() -> None:
    home = Path.home()
    data = build_payload(home)
    port = _free_port()
    token = secrets.token_urlsafe(16)

    server_thread = threading.Thread(
        target=server.run, args=(data, port, token, lambda: build_payload(home)), daemon=True
    )
    server_thread.start()

    url = f"http://127.0.0.1:{port}/?token={token}"
    # Never log the token — print the base URL only.
    print(f"Mac Cleaner serving at http://127.0.0.1:{port}")
    webbrowser.open(url)

    # Block until the server shuts down (idle timeout); then exit.
    server_thread.join()


if __name__ == "__main__":
    main()
