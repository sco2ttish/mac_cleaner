"""Advisory LLM classifier: ask a provider to tier scan items, with heuristic fallback."""

from __future__ import annotations

import base64
import json
import ssl
import time
import urllib.request
import uuid

from classify import heuristic_tier
from providers import Provider
from scan import ScanItem

LLMVerdict = dict  # {tier: str, reason: str, confidence: float}

_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def _fmt_bytes(b: int) -> str:
    if b >= 1_000_000_000:
        return f"{b / 1_000_000_000:.1f} GB"
    if b >= 1_000_000:
        return f"{b / 1_000_000:.0f} MB"
    if b >= 1_000:
        return f"{b / 1_000:.0f} KB"
    return f"{b} B"


def _build_prompt(items: list[ScanItem]) -> str:
    lines = []
    for i in items:
        line = f"- {i.path} | kind={i.kind} | {_fmt_bytes(i.bytes)}"
        if i.details:
            top = ", ".join(f"{n} ({_fmt_bytes(v)})" for n, v in i.details[:12])
            line += f" | contains: {top}"
        lines.append(line)
    listing = "\n".join(lines)
    return (
        "You are helping a user decide whether it is safe to delete files/folders on macOS. "
        "For each path below, using its name, kind, and top-level contents (when given), produce:\n"
        "- tier: 'safe' (a cache or regenerable artifact), 'review' (app data — deleting affects the app), or 'keep' (user content — never delete).\n"
        "- reason: ONE concise sentence describing WHAT this is, WHAT'S inside it, and WHY it's safe to delete or needs review.\n"
        "- confidence: 0.0-1.0.\n"
        "Return ONLY a JSON object with a 'results' array, each item {path, tier, reason, confidence}.\n\n" + listing
    )


def _post_json(url: str, headers: dict, body: dict, ssl_verify: bool = True) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    ctx = None if ssl_verify else ssl._create_unverified_context()
    with urllib.request.urlopen(req, context=ctx, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_form(url: str, headers: dict, form: str, ssl_verify: bool = True) -> dict:
    data = form.encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    ctx = None if ssl_verify else ssl._create_unverified_context()
    with urllib.request.urlopen(req, context=ctx, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_access_token(provider: Provider) -> str:
    """GigaChat OAuth2 client-credentials: exchange id/secret for a 30-min token."""
    cached = _TOKEN_CACHE.get(provider.name)
    if cached and cached[1] > time.time():
        return cached[0]

    auth = base64.b64encode(
        f"{provider.client_id}:{provider.client_secret}".encode()
    ).decode()
    headers = {
        "Authorization": f"Basic {auth}",
        "RqUID": str(uuid.uuid4()),
        "content-type": "application/x-www-form-urlencoded",
    }
    resp = _post_form(
        "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        headers,
        "scope=GIGACHAT_API_PERS",
        ssl_verify=provider.ssl_verify,
    )
    token = resp["access_token"]
    expires_in = float(resp.get("expires_in", 1800))
    _TOKEN_CACHE[provider.name] = (token, time.time() + expires_in - 60)
    return token


def _chat(items: list[ScanItem], provider: Provider) -> dict:
    prompt = _build_prompt(items)
    if provider.api_type == "anthropic":
        url = provider.base_url.rstrip("/") + "/messages"
        headers = {
            "x-api-key": provider.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": provider.model,
            "max_tokens": 2000,
            "messages": [{"role": "user", "content": prompt}],
        }
        return _post_json(url, headers, body, ssl_verify=provider.ssl_verify)

    url = provider.base_url.rstrip("/") + "/chat/completions"
    bearer = provider.api_key if provider.auth == "bearer_key" else _get_access_token(provider)
    headers = {"Authorization": f"Bearer {bearer}", "content-type": "application/json"}
    headers.update(provider.extra_headers)
    body = {
        "model": provider.model,
        "temperature": 0.0,
        "messages": [{"role": "user", "content": prompt}],
    }
    body.update(provider.extra_body)
    return _post_json(url, headers, body, ssl_verify=provider.ssl_verify)


def _extract_text(response: dict) -> str:
    if "choices" in response:
        return response["choices"][0]["message"]["content"]
    if "content" in response:
        for block in response["content"]:
            if isinstance(block, dict) and block.get("type") == "text":
                return block["text"]
    return ""


def _parse(response: dict) -> dict[str, LLMVerdict]:
    text = _extract_text(response).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return {}
    results = data.get("results") if isinstance(data, dict) else data
    if not isinstance(results, list):
        return {}
    verdicts: dict[str, LLMVerdict] = {}
    for r in results:
        if not isinstance(r, dict):
            continue
        path = r.get("path")
        tier = r.get("tier")
        if path and tier in ("safe", "review", "keep"):
            try:
                conf = float(r.get("confidence", 0.5))
            except (TypeError, ValueError):
                conf = 0.5
            verdicts[str(path)] = {"tier": tier, "reason": r.get("reason", ""), "confidence": conf}
    return verdicts


def enrich(items: list[ScanItem], provider: Provider | None) -> dict[str, LLMVerdict]:
    """Return per-path LLM verdicts for non-keep items; empty on any failure."""
    if not provider or not items:
        return {}
    targets = [i for i in items if heuristic_tier(i) != "keep"]
    if not targets:
        return {}
    try:
        response = _chat(targets, provider)
        parsed = _parse(response)
    except Exception:
        return {}

    result: dict[str, LLMVerdict] = {}
    for item in targets:
        verdict = parsed.get(item.path)
        if verdict:
            result[item.path] = verdict
    return result
