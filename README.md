# Mac Cleaner

A small, self-contained macOS utility that scans your disk (read-only), shows a dashboard of caches, big files, and old backups, and lets you delete them safely — with an optional LLM that explains *what each folder is* and *why it's safe (or not) to remove*.

## Features

- **Read-only scan** — caches (`~/.npm`, `~/.gradle`, `~/.cache`, `~/Library/Caches`, `~/Library/Logs`, Xcode `DerivedData`), app data (`~/.nvm`, `~/.vscode`, `~/.dotnet`, …), files over 500 MB, and old backups (Time Machine snapshots, iOS backups, `*.previous`/`*.old` copies).
- **Safety tiers** — every item is `safe`, `review`, or `keep`, from a built-in whitelist/blocklist.
- **Safe deletion** — Trash by default (undoable), permanent only if you choose it, and every path is re-validated before it's touched (symlink-escape, protected dirs, and `$HOME` are refused).
- **Optional LLM descriptions** — connect any OpenAI-compatible or Anthropic-compatible API (or the YandexGPT / GigaChat presets) and each item gets a one-sentence "what's in this and why it's safe/review" note.
- **Browser dashboard** — check items, see sizes, filter, delete, re-scan, quit.
- **Zero dependencies** — Python 3 standard library only.

<img width="963" height="690" alt="Screenshot 2026-12-15 at 17 03 11" src="https://github.com/user-attachments/assets/ed667bc4-38b2-4c4d-a723-4f1138dd1c8a" />

## Requirements

- macOS (Apple Silicon or Intel), Python 3 (standard library only — no pip installs).
- Optional: an LLM API key for the description feature.

## Install & run

**As an app** (easiest):

1. Copy `app/MacCleaner.app` to your Desktop or `/Applications`.
2. First launch: **right-click → Open** (the app is ad-hoc signed, so Gatekeeper asks once).
3. Optional but recommended: **System Settings → Privacy & Security → Full Disk Access → + → add Mac Cleaner**, so the scan sees protected folders (Safari, Mail, etc.). Relaunch after granting.

**From source:**

```bash
cd mac_cleaner
python3 main.py
```

The scan runs, then a browser tab opens with the dashboard. The app shuts itself down after 30 minutes idle (or click **Quit**).

## Usage

- The dashboard groups items into **Safe to clear** (green), **Review** (yellow), and **Keep** (gray, not selectable).
- Tick items and click **Delete selected** → choose **Move to Trash** or **Permanently delete**; it shows the exact paths before anything happens.
- **Settings** → pick an LLM provider (OpenAI / Anthropic / YandexGPT / GigaChat, or **Custom — OpenAI/Anthropic-compatible** to paste your own base URL + model + key).
- **Re-scan** re-runs the scan in place (with a live status bar); **Quit** stops the app.

## LLM providers

Credentials are stored in `~/.mac-cleaner/config.json` (permissions 0600, git-ignored). You can also use env vars: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `YANDEX_API_KEY` + `YANDEX_FOLDER_ID`, `GIGACHAT_CLIENT_ID` + `GIGACHAT_CLIENT_SECRET`.

Custom providers: choose **Custom — OpenAI-compatible** or **Custom — Anthropic-compatible** and enter a base URL, model, API key, and optional extra headers (JSON).

The LLM is **advisory only** — it annotates items but never makes a "keep" item selectable.

## Safety model

- The scan is read-only; nothing is deleted unless you tick it and confirm.
- Deletion default is **Trash**; permanent delete is an explicit per-item choice.
- Before deleting, each path is re-validated: it must resolve inside `$HOME`, not be `$HOME` itself, not be under a protected dir, match a scanned item, and be selectable. Symlinks are never followed.

## Development

Run the tests:

```bash
python3 -m unittest discover -s tests -t .
```

Layout: `scan.py` (scan), `classify.py` (tiers), `safety.py` (delete guardrails), `progress.py` (scan progress), `providers.py`/`llm.py` (LLM), `server.py` (localhost server), `main.py` (entrypoint), `dashboard.html` (UI), `app/` (`.app` bundle), `tests/`.
