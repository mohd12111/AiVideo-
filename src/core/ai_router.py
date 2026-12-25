#!/usr/bin/env python3
"""
Open Video Studio v5.7.0 — Optional Free & Local AI Provider Router.
Default mode is `local_builtin` (100% offline, zero API, zero tokens).
Users may optionally configure a local model server (Ollama / LM Studio) OR paste
their own free-tier API key (Gemini Free, Groq Free, OpenRouter Free, Hugging Face Free).
Config & keys are stored STRICTLY locally in gitignored `clients/.ovs_ai_config.json`.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "clients" / ".ovs_ai_config.json"

PROVIDERS: dict[str, dict[str, Any]] = {
    "local_builtin": {
        "name": "Built-in Local Engine (Default — 100% Offline)",
        "needs_key": False,
        "needs_url": False,
        "default_url": "",
        "default_model": "builtin-cv-v5",
        "kind": "local",
    },
    "ollama": {
        "name": "Ollama Local (Free & Offline)",
        "needs_key": False,
        "needs_url": True,
        "default_url": "http://127.0.0.1:11434",
        "default_model": "llama3.2",
        "kind": "local",
    },
    "lmstudio": {
        "name": "LM Studio / Custom Local (OpenAI-Compatible)",
        "needs_key": False,
        "needs_url": True,
        "default_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "kind": "local",
    },
    "gemini_free": {
        "name": "Google Gemini Free Tier (BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.0-flash",
        "kind": "free_api",
    },
    "groq_free": {
        "name": "Groq Free Tier (BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "kind": "free_api",
    },
    "openrouter_free": {
        "name": "OpenRouter Free Models (:free, BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://openrouter.ai/api/v1",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "kind": "free_api",
    },
    "huggingface_free": {
        "name": "Hugging Face Free Inference (BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://router.huggingface.co/v1",
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "kind": "free_api",
    },
}


def _default_cfg() -> dict[str, Any]:
    return {
        "provider": "local_builtin",
        "base_url": "",
        "model": "builtin-cv-v5",
        "api_key": "",
        "enabled": True,
    }


def load_config() -> dict[str, Any]:
    cfg = _default_cfg()
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
    except Exception:
        pass
    if cfg.get("provider") not in PROVIDERS:
        cfg["provider"] = "local_builtin"
    return cfg


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 6:
        return "*" * len(key)
    return f"{'*' * 8}{key[-4:]}"


def get_public_config() -> dict[str, Any]:
    cfg = load_config()
    raw_key = str(cfg.get("api_key") or "")
    return {
        "provider": cfg["provider"],
        "base_url": cfg.get("base_url") or PROVIDERS[cfg["provider"]]["default_url"],
        "model": cfg.get("model") or PROVIDERS[cfg["provider"]]["default_model"],
        "has_key": bool(raw_key),
        "api_key_masked": _mask_key(raw_key),
        "providers": PROVIDERS,
        "storage": "clients/.ovs_ai_config.json (local only, gitignored)",
    }


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    cur = load_config()
    prov = str(data.get("provider") or cur["provider"]).strip()
    if prov not in PROVIDERS:
        raise ValueError(f"Unknown AI provider '{prov}'.")
    meta = PROVIDERS[prov]
    cur["provider"] = prov
    cur["base_url"] = str(data.get("base_url") or meta["default_url"]).strip().rstrip("/")
    cur["model"] = str(data.get("model") or meta["default_model"]).strip()
    if "api_key" in data and data["api_key"] is not None:
        new_key = str(data["api_key"]).strip()
        # Only overwrite stored key if user pasted a real non-masked value
        if new_key and not new_key.startswith("****"):
            cur["api_key"] = new_key
    if data.get("clear_key"):
        cur["api_key"] = ""
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def clear_key() -> dict[str, Any]:
    return save_config({"clear_key": True})


def list_ollama_models(base_url: str = "http://127.0.0.1:11434") -> dict[str, Any]:
    url = base_url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name", "") for m in (data.get("models") or []) if m.get("name")]
        return {"ok": True, "models": models, "url": base_url}
    except Exception as exc:
        return {"ok": False, "models": [], "error": f"Ollama not reachable at {base_url} ({exc})"}


def _http_json(url: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 12) -> dict[str, Any]:
    hdrs = {"Content-Type": "application/json", "User-Agent": "open-video-studio/5.7"}
    if headers:
        hdrs.update(headers)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def generate_text(prompt: str, system: str = "You are a concise video director assistant.") -> dict[str, Any]:
    cfg = load_config()
    prov = cfg["provider"]
    if prov == "local_builtin":
        return {"ok": True, "provider": prov, "text": "Built-in local engine ready (100% offline, zero API cost)."}

    base = (cfg.get("base_url") or PROVIDERS[prov]["default_url"]).rstrip("/")
    model = cfg.get("model") or PROVIDERS[prov]["default_model"]
    key = str(cfg.get("api_key") or "")

    if PROVIDERS[prov]["needs_key"] and not key:
        return {"ok": False, "provider": prov, "error": "No API key saved for this provider. Paste your free-tier key first."}

    try:
        if prov == "ollama":
            data = _http_json(f"{base}/api/generate", {"model": model, "prompt": f"{system}\n\n{prompt}", "stream": False}, timeout=20)
            return {"ok": True, "provider": prov, "model": model, "text": str(data.get("response") or "").strip()}
        if prov == "gemini_free":
            url = f"{base}/models/{model}:generateContent?key={key}"
            data = _http_json(url, {"contents": [{"parts": [{"text": f"{system}\n\n{prompt}"}]}]}, timeout=20)
            cands = data.get("candidates") or []
            txt = cands[0]["content"]["parts"][0]["text"] if cands else ""
            return {"ok": True, "provider": prov, "model": model, "text": txt.strip()}
        # OpenAI-compatible (lmstudio, groq_free, openrouter_free, huggingface_free)
        hdrs = {"Authorization": f"Bearer {key}"} if key else {}
        data = _http_json(
            f"{base}/chat/completions",
            {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}], "max_tokens": 220},
            headers=hdrs,
            timeout=20,
        )
        choices = data.get("choices") or []
        txt = choices[0]["message"]["content"] if choices else ""
        return {"ok": True, "provider": prov, "model": model, "text": str(txt).strip()}
    except urllib.error.HTTPError as exc:
        msg = exc.read().decode("utf-8", errors="ignore")[:220]
        return {"ok": False, "provider": prov, "error": f"HTTP {exc.code}: {msg}"}
    except Exception as exc:
        return {"ok": False, "provider": prov, "error": str(exc)}


def test_connection() -> dict[str, Any]:
    cfg = load_config()
    if cfg["provider"] == "local_builtin":
        return {"ok": True, "provider": "local_builtin", "message": "Built-in Local Engine is active (100% free, zero API, offline)."}
    res = generate_text("Reply with only: OK", system="Reply strictly with the word OK.")
    if res.get("ok"):
        return {"ok": True, "provider": cfg["provider"], "model": res.get("model", ""), "message": f"Connected! Reply: {res.get('text', '')[:80]}"}
    return {"ok": False, "provider": cfg["provider"], "error": res.get("error", "Connection failed")}
