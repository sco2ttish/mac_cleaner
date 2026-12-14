"""Provider registry and config for the advisory LLM classifier."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

ApiType = Literal["openai", "anthropic"]
AuthType = Literal["bearer_key", "anthropic_key", "oauth_cc"]

CONFIG_PATH = Path.home() / ".mac-cleaner" / "config.json"


@dataclass
class Provider:
    name: str
    api_type: ApiType
    base_url: str
    auth: AuthType
    model: str
    extra_headers: dict = field(default_factory=dict)
    extra_body: dict = field(default_factory=dict)
    ssl_verify: bool = True
    api_key: str | None = None
    client_id: str | None = None
    client_secret: str | None = None


REGISTRY: dict[str, Provider] = {
    "openai": Provider(
        name="openai",
        api_type="openai",
        base_url="https://api.openai.com/v1",
        auth="bearer_key",
        model="gpt-4o-mini",
    ),
    "anthropic": Provider(
        name="anthropic",
        api_type="anthropic",
        base_url="https://api.anthropic.com/v1",
        auth="anthropic_key",
        model="claude-haiku-5-5",
    ),
    "yandexgpt": Provider(
        name="yandexgpt",
        api_type="openai",
        base_url="https://llm.api.cloud.yandex.net/v1",
        auth="bearer_key",
        model="yandexgpt/latest",
    ),
    # GigaChat serves over self-signed certs (Russian root CA not in the macOS
    # trust store), so TLS verification is disabled for this provider only.
    # Trade-off: a MITM on the GigaChat connection is possible; the client is
    # still authenticated via OAuth2. A user who installs the CA could re-enable it.
    "gigachat": Provider(
        name="gigachat",
        api_type="openai",
        base_url="https://api.giga.chat/v1",
        auth="oauth_cc",
        model="GigaChat",
        ssl_verify=False,
    ),
}


def _has_credentials(p: Provider) -> bool:
    if p.auth == "oauth_cc":
        return bool(p.client_id and p.client_secret)
    return bool(p.api_key)


def _from_config(cfg: dict) -> Provider | None:
    name = cfg.get("provider")

    if name == "custom":
        api_type = cfg.get("api_type")
        base_url = cfg.get("base_url")
        model = cfg.get("model")
        if api_type not in ("openai", "anthropic") or not base_url or not model:
            return None
        headers = cfg.get("extra_headers") or {}
        if not isinstance(headers, dict):
            headers = {}
        auth = "anthropic_key" if api_type == "anthropic" else "bearer_key"
        return Provider(
            name="custom",
            api_type=api_type,
            base_url=str(base_url).rstrip("/"),
            auth=auth,
            model=model,
            api_key=cfg.get("api_key"),
            extra_headers=dict(headers),
        )

    if name not in REGISTRY:
        return None
    p = replace(REGISTRY[name])
    p.api_key = cfg.get("api_key")
    p.client_id = cfg.get("client_id")
    p.client_secret = cfg.get("client_secret")
    if cfg.get("model"):
        p.model = cfg["model"]
    if name == "yandexgpt":
        folder = cfg.get("folder_id")
        if folder:
            p.model = f"gpt://{folder}/{p.model}"
            p.extra_headers["x-folder-id"] = folder
    return p


def load_config() -> Provider | None:
    """Active provider from config file, else env vars, else None (heuristic-only)."""
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text())
            p = _from_config(cfg)
            if p and _has_credentials(p):
                return p
        except (OSError, ValueError):
            pass

    if os.environ.get("ANTHROPIC_API_KEY"):
        return replace(REGISTRY["anthropic"], api_key=os.environ["ANTHROPIC_API_KEY"])
    if os.environ.get("OPENAI_API_KEY"):
        return replace(REGISTRY["openai"], api_key=os.environ["OPENAI_API_KEY"])
    if os.environ.get("YANDEX_API_KEY"):
        p = replace(REGISTRY["yandexgpt"], api_key=os.environ["YANDEX_API_KEY"])
        folder = os.environ.get("YANDEX_FOLDER_ID")
        if folder:
            p.model = f"gpt://{folder}/{p.model}"
            p.extra_headers["x-folder-id"] = folder
        return p
    if os.environ.get("GIGACHAT_CLIENT_ID") and os.environ.get("GIGACHAT_CLIENT_SECRET"):
        return replace(
            REGISTRY["gigachat"],
            client_id=os.environ["GIGACHAT_CLIENT_ID"],
            client_secret=os.environ["GIGACHAT_CLIENT_SECRET"],
        )
    return None


def save_config(provider: str, secrets: dict) -> None:
    """Persist provider + credentials atomically with owner-only (0600) permissions.

    Uses os.open(..., 0o600) so a newly-created file is never world-readable,
    even briefly; the chmod covers a pre-existing file with wrong permissions.
    """
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps({"provider": provider, **secrets}, indent=2)
    fd = os.open(CONFIG_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(data)
    os.chmod(CONFIG_PATH, 0o600)


def config_summary() -> dict:
    """Non-secret config info for the dashboard settings panel."""
    p = load_config()
    if p is None:
        return {"provider": None, "configured": False, "model": None}
    return {
        "provider": p.name,
        "configured": True,
        "model": p.model,
        "has_key": _has_credentials(p),
    }
