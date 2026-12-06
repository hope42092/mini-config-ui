#!/usr/bin/env python3
"""mini-swe-agent 供应商配置核心逻辑。

管理供应商列表（~/.mini-config-ui/providers.json），
并把选中的供应商写成 mini-swe-agent 能读取的 .env 配置。
"""
from __future__ import annotations

import json
import os
import re
import shlex
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOME = Path.home()
APP_DIR = Path(os.environ.get("MINI_CONFIG_HOME", HOME / ".mini-config-ui"))
PROVIDERS_FILE = APP_DIR / "providers.json"
MINI_ENV = Path(
    os.environ.get(
        "MINI_ENV_PATH",
        HOME / "Library" / "Application Support" / "mini-swe-agent" / ".env",
    )
)

FORMATS = {
    "openai": {
        "label": "OpenAI Chat Completions",
        "prefix": "openai/",
        "key_env": "OPENAI_API_KEY",
        "base_env": "OPENAI_API_BASE",
        "default_base": "https://api.openai.com/v1",
    },
    "anthropic": {
        "label": "Anthropic Messages",
        "prefix": "anthropic/",
        "key_env": "ANTHROPIC_API_KEY",
        "base_env": "ANTHROPIC_API_BASE",
        "default_base": "https://api.anthropic.com",
    },
    "gemini": {
        "label": "Google Gemini",
        "prefix": "gemini/",
        "key_env": "GEMINI_API_KEY",
        "base_env": "GEMINI_API_BASE",
        "default_base": "https://generativelanguage.googleapis.com/v1beta",
    },
    "openrouter": {
        "label": "OpenRouter",
        "prefix": "openrouter/",
        "key_env": "OPENROUTER_API_KEY",
        "base_env": "OPENROUTER_API_BASE",
        "default_base": "https://openrouter.ai/api/v1",
    },
}

SEED = [
    {
        "id": "claude-official",
        "name": "Claude Official",
        "notes": "",
        "websiteUrl": "https://www.anthropic.com/claude-code",
        "apiFormat": "anthropic",
        "apiKey": "",
        "baseUrl": "",
        "official": True,
        "models": [{"id": "claude-opus-4-6-20260205", "name": ""}],
    },
]


def load_providers() -> list[dict]:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    if not PROVIDERS_FILE.exists():
        save_providers(SEED)
        return [dict(p) for p in SEED]
    try:
        data = json.loads(PROVIDERS_FILE.read_text("utf-8"))
    except (json.JSONDecodeError, OSError):
        data = []
    return data if isinstance(data, list) else []


def save_providers(providers: list[dict]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PROVIDERS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(providers, ensure_ascii=False, indent=2) + "\n", "utf-8")
    os.replace(tmp, PROVIDERS_FILE)
    try:
        PROVIDERS_FILE.chmod(0o600)
    except OSError:
        pass


def mask_key(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


def parse_env(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:]
        if "=" not in line:
            continue
        key, raw = line.split("=", 1)
        key = key.strip()
        raw = raw.strip()
        if raw and raw[0] in "'\"" and raw[-1] == raw[0]:
            try:
                parts = shlex.split(raw)
                raw = parts[0] if parts else ""
            except ValueError:
                raw = raw[1:-1]
        result[key] = raw
    return result


def read_env() -> dict[str, str]:
    try:
        return parse_env(MINI_ENV.read_text("utf-8"))
    except OSError:
        return {}


def _format_value(value: str) -> str:
    if value == "" or re.fullmatch(r"[A-Za-z0-9_./:@%+\-]+", value):
        return value
    return shlex.quote(value)


def write_env(updates: dict[str, str], remove: tuple[str, ...] = ()) -> None:
    MINI_ENV.parent.mkdir(parents=True, exist_ok=True)
    try:
        lines = MINI_ENV.read_text("utf-8").splitlines()
    except OSError:
        lines = []

    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        target = stripped[7:] if stripped.startswith("export ") else stripped
        key = target.split("=", 1)[0].strip() if "=" in target else ""
        if key in remaining:
            out.append(f"{key}={_format_value(remaining.pop(key))}")
        elif key and key in remove:
            continue
        else:
            out.append(line)
    for key, value in remaining.items():
        out.append(f"{key}={_format_value(value)}")

    content = "\n".join(out).rstrip("\n")
    MINI_ENV.write_text(content + ("\n" if content else ""), "utf-8")
    try:
        MINI_ENV.chmod(0o600)
    except OSError:
        pass


def find_provider(provider_id: str) -> dict | None:
    for p in load_providers():
        if p.get("id") == provider_id:
            return p
    return None


def full_model_name(provider: dict) -> str:
    fmt = FORMATS.get(provider.get("apiFormat", "openai"), FORMATS["openai"])
    models = provider.get("models") or []
    raw = (models[0].get("id") if models else "") or ""
    raw = raw.strip()
    if not raw:
        raise ValueError("该供应商还没有配置模型")
    prefix = fmt["prefix"]
    return raw if raw.startswith(prefix) else prefix + raw


def apply_provider(provider: dict) -> dict:
    fmt = FORMATS.get(provider.get("apiFormat", "openai"), FORMATS["openai"])
    model = full_model_name(provider)
    updates: dict[str, str] = {
        "MSWEA_MODEL_NAME": model,
        "MSWEA_CONFIGURED": "true",
    }
    # 没填 key / base 时，清掉同格式旧供应商残留的行，避免切换后仍用旧中转
    removals: list[str] = []
    api_key = (provider.get("apiKey") or "").strip()
    if api_key:
        updates[fmt["key_env"]] = api_key
    else:
        removals.append(fmt["key_env"])
    base_url = (provider.get("baseUrl") or "").strip()
    if base_url:
        updates[fmt["base_env"]] = base_url
    else:
        removals.append(fmt["base_env"])
    write_env(updates, remove=tuple(removals))
    return {
        "model": model,
        "envFile": str(MINI_ENV),
        "updated": list(updates),
        "removed": removals,
    }


def unapply_config() -> dict:
    """移除当前生效配置：清除 .env 里 mini-swe-agent 写入的所有行。"""
    remove = ["MSWEA_MODEL_NAME", "MSWEA_CONFIGURED"]
    for fmt in FORMATS.values():
        remove.append(fmt["key_env"])
        remove.append(fmt["base_env"])
    write_env({}, remove=tuple(remove))
    return {"envFile": str(MINI_ENV), "removed": remove}


def _request_json(url: str, headers: dict[str, str], timeout: int = 20):
    def run(use_proxy: bool):
        handlers = [] if use_proxy else [urllib.request.ProxyHandler({})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    try:
        return run(True)
    except Exception:
        return run(False)


def _models_url(provider: dict) -> tuple[str, dict[str, str]]:
    fmt_name = provider.get("apiFormat", "openai")
    fmt = FORMATS.get(fmt_name, FORMATS["openai"])
    base = (provider.get("baseUrl") or fmt["default_base"]).strip().rstrip("/")
    key = (provider.get("apiKey") or "").strip()
    if fmt_name == "gemini":
        url = f"{base}/models"
        if key:
            url += "?key=" + urllib.parse.quote(key)
        return url, {}
    url = base + "/models"
    if fmt_name == "anthropic":
        headers = {"anthropic-version": "2023-06-01"}
        if key:
            headers["x-api-key"] = key
        return url, headers
    headers = {}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return url, headers


def fetch_models(provider: dict) -> list[dict]:
    url, headers = _models_url(provider)
    data = _request_json(url, headers)
    items = data.get("data") or data.get("models") or []
    models: list[dict] = []
    for item in items:
        if isinstance(item, str):
            models.append({"id": item, "name": ""})
        elif isinstance(item, dict):
            mid = item.get("id") or item.get("name") or ""
            if mid:
                models.append({"id": mid, "name": item.get("display_name") or ""})
    return models


def test_provider(provider: dict) -> dict:
    started = time.time()
    models = fetch_models(provider)
    elapsed = int((time.time() - started) * 1000)
    return {"ok": True, "latencyMs": elapsed, "modelCount": len(models)}


def normalize_provider(raw: dict) -> dict:
    pid = (raw.get("id") or "").strip()
    if not re.fullmatch(r"[a-z0-9-]{2,64}", pid):
        raise ValueError("供应商标识只能使用小写字母、数字和连字符（2-64 位）")
    name = (raw.get("name") or "").strip()
    if not name:
        raise ValueError("请填写供应商名称")
    fmt = raw.get("apiFormat") or "openai"
    if fmt not in FORMATS:
        raise ValueError("不支持的接口格式")
    models = []
    for m in raw.get("models") or []:
        mid = (m.get("id") or "").strip() if isinstance(m, dict) else str(m).strip()
        if mid:
            models.append(
                {
                    "id": mid,
                    "name": ((m.get("name") or "").strip() if isinstance(m, dict) else ""),
                }
            )
    base_url = (raw.get("baseUrl") or "").strip()
    if not base_url and not raw.get("official"):
        raise ValueError("请填写 Base URL")
    return {
        "id": pid,
        "name": name,
        "notes": (raw.get("notes") or "").strip(),
        "websiteUrl": (raw.get("websiteUrl") or "").strip(),
        "apiFormat": fmt,
        "apiKey": (raw.get("apiKey") or "").strip(),
        "baseUrl": base_url,
        "official": bool(raw.get("official")),
        "models": models,
    }


def upsert_provider(raw: dict) -> dict:
    provider = normalize_provider(raw)
    providers = load_providers()
    for idx, existing in enumerate(providers):
        if existing.get("id") == provider["id"]:
            providers[idx] = provider
            break
    else:
        providers.append(provider)
    save_providers(providers)
    return provider


def delete_provider(provider_id: str) -> bool:
    providers = load_providers()
    kept = [p for p in providers if p.get("id") != provider_id]
    if len(kept) == len(providers):
        return False
    save_providers(kept)
    return True
