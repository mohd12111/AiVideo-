#!/usr/bin/env python3
"""
Open Video Studio v6.8.0 — Multi-AI Auto-Failover Router + Free Web Bridge.
`local_builtin` is ALWAYS enabled as the offline foundation.
Users may enable MULTIPLE latest free cloud & local providers at once:
  - Google Gemini Free, GitHub Models (free OpenAI GPT-4.1/4o), NVIDIA NIM Free,
    Groq Free, OpenRouter Free (:free), Cerebras Free, Mistral Free, SambaNova Free,
    Cohere Trial Free, Hugging Face Free, Custom OpenAI-Compatible (FreeAI / any URL),
    OpenAI Direct (BYO credits), Ollama Local, LM Studio Local.

Features:
  - Automatic cooldown & failover on HTTP 429 (quota), 404 (retired), 503, or timeout
  - Live `refresh_latest_models()` directly against provider endpoints
  - Free Web Bridge (`build_web_bridge_prompt` + `parse_custom_edl`) for zero-key
    ChatGPT / Gemini / Claude browser workflows (zero scraping, zero stored passwords)

All config & keys live STRICTLY locally in gitignored `clients/.ovs_ai_config.json`.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "clients" / ".ovs_ai_config.json"

import ai_usage  # noqa: E402

_COOLDOWN: dict[tuple[str, str], float] = {}
_LAST_USED: dict[str, Any] = {"provider": "", "model": "", "at": ""}

PROVIDERS: dict[str, dict[str, Any]] = {
    "local_builtin": {
        "name": "Built-in Local Engine (Always ON — Primary)",
        "needs_key": False,
        "needs_url": False,
        "default_url": "",
        "default_model": "builtin-cv-v5",
        "fallback_models": ["builtin-cv-v5"],
        "key_url": "",
        "kind": "local",
        "always_on": True,
    },
    "gemini_free": {
        "name": "Google Gemini Free Tier",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-3.8-flash",
        "fallback_models": [
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
            "gemini-2.5-flash",
        ],
        "key_url": "https://aistudio.google.com/apikey",
        "key_steps": [
            "Open aistudio.google.com/apikey and sign in with Google.",
            "Click 'Create API key' (pick any project or create a new one).",
            "Copy the key (starts with AIza...), paste it here, and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "nvidia_free": {
        "name": "NVIDIA NIM Free (Nemotron / Llama / DeepSeek)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://integrate.api.nvidia.com/v1",
        "default_model": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "fallback_models": [
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
            "nvidia/nemotron-3.5-lightning-30b-a3b",
        ],
        "key_url": "https://build.nvidia.com/",
        "key_steps": [
            "Open build.nvidia.com and sign in with a free NVIDIA account.",
            "Pick any model card (e.g. Llama 3.3 or Nemotron) and click 'Get API Key'.",
            "Click 'Generate Key', copy the key (starts with nvapi-...), paste it here, and Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "groq_free": {
        "name": "Groq Free Tier (Fastest Llama / Qwen)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "fallback_models": [
            "llama-3.3-70b-versatile",
            "meta-llama/llama-4-scout-17b-16e-instruct",
            "qwen/qwen3-32b",
            "llama-3.1-8b-instant",
        ],
        "key_url": "https://console.groq.com/keys",
        "key_steps": [
            "Open console.groq.com/keys and sign in with Google or email.",
            "Click 'Create API Key', give it a name (e.g. Studio), and submit.",
            "Copy the key (starts with gsk_...), paste it here, and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "openrouter_free": {
        "name": "OpenRouter Free Models (:free)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://openrouter.ai/api/v1",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "fallback_models": [
            "meta-llama/llama-3.3-70b-instruct:free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "z-ai/glm-5.3:free",
            "qwen/qwen3-235b-a22b:free",
        ],
        "key_url": "https://openrouter.ai/keys",
        "key_steps": [
            "Open openrouter.ai/keys and sign in with Google or GitHub.",
            "Click 'Create Key' (no credit card needed for ':free' models).",
            "Copy the key (starts with sk-or-...), paste it here, and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "cerebras_free": {
        "name": "Cerebras Free Tier (Ultra-Fast)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.cerebras.ai/v1",
        "default_model": "llama-3.3-70b",
        "fallback_models": ["llama-3.3-70b", "llama3.1-8b", "qwen-3-32b"],
        "key_url": "https://cloud.cerebras.ai/",
        "key_steps": [
            "Open cloud.cerebras.ai and sign in for a free tier account.",
            "Go to 'API Keys' in the left sidebar and click 'Generate API Key'.",
            "Copy the key (starts with csk-...), paste it here, and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "mistral_free": {
        "name": "Mistral Free Tier",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.mistral.ai/v1",
        "default_model": "mistral-small-latest",
        "fallback_models": ["mistral-small-latest", "open-mistral-nemo"],
        "key_url": "https://console.mistral.ai/api-keys/",
        "key_steps": [
            "Open console.mistral.ai/api-keys and create a free account.",
            "Select the free 'Experiment' plan (if asked) and click 'Create new key'.",
            "Copy the key, paste it here, and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "sambanova_free": {
        "name": "SambaNova Free Tier",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.sambanova.ai/v1",
        "default_model": "Meta-Llama-3.3-70B-Instruct",
        "fallback_models": ["Meta-Llama-3.3-70B-Instruct", "Meta-Llama-3.1-8B-Instruct"],
        "key_url": "https://cloud.sambanova.ai/apis",
        "key_steps": [
            "Open cloud.sambanova.ai/apis and sign in with Google or email.",
            "Click 'Create New API Key' under the API Keys section.",
            "Copy the key, paste it here, and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "cohere_free": {
        "name": "Cohere Free Trial",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.cohere.ai/compatibility/v1",
        "default_model": "command-a-03-2025",
        "fallback_models": ["command-a-03-2025", "command-r-08-2024"],
        "key_url": "https://dashboard.cohere.com/api-keys",
        "key_steps": [
            "Open dashboard.cohere.com/api-keys and sign in for a free trial account.",
            "Under 'Trial keys', copy the default key or click '+ New Trial Key'.",
            "Paste the key here and click Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "huggingface_free": {
        "name": "Hugging Face Free Inference",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://router.huggingface.co/v1",
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "fallback_models": ["Qwen/Qwen2.5-7B-Instruct", "meta-llama/Llama-3.1-8B-Instruct"],
        "key_url": "https://huggingface.co/settings/tokens",
        "key_steps": [
            "Open huggingface.co/settings/tokens and sign in.",
            "Click 'Create new token' -> select 'Fine-grained' or 'Read'.",
            "Enable 'Make calls to Inference Providers', generate, copy (hf_...), and Save.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "custom_free": {
        "name": "Custom Free API (FreeAI / Any OpenAI-Compatible)",
        "needs_key": False,
        "needs_url": True,
        "default_url": "https://api.example.com/v1",
        "default_model": "gpt-4o-mini",
        "fallback_models": ["gpt-4o-mini"],
        "key_url": "",
        "key_steps": [
            "Find any OpenAI-compatible free API provider (e.g. FreeAI, SiliconFlow, etc.).",
            "Copy its Base URL (ending in /v1), Model ID, and your free API key.",
            "Paste all three above and click Save + Test.",
        ],
        "kind": "free_api",
        "always_on": False,
    },
    "openai_byok": {
        "name": "OpenAI Direct (BYO Key / Credits)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "fallback_models": ["gpt-4.1-mini", "gpt-4o-mini"],
        "key_url": "https://platform.openai.com/api-keys",
        "key_steps": [
            "Open platform.openai.com/api-keys (requires OpenAI API credits / billing).",
            "Click '+ Create new secret key', copy (sk-...), paste it here, and Save.",
        ],
        "kind": "byok",
        "always_on": False,
    },
    "ollama": {
        "name": "Ollama Local (Free & Offline)",
        "needs_key": False,
        "needs_url": True,
        "default_url": "http://127.0.0.1:11434",
        "default_model": "llama3.2",
        "fallback_models": ["llama3.2"],
        "key_url": "https://ollama.com/",
        "key_steps": [
            "Install Ollama from ollama.com (free, runs offline on your PC).",
            "Run 'ollama pull llama3.2' in PowerShell/CMD once.",
            "Click 'Latest' above and tick the checkbox — no API key needed.",
        ],
        "kind": "local",
        "always_on": False,
    },
    "lmstudio": {
        "name": "LM Studio / Local OpenAI Server",
        "needs_key": False,
        "needs_url": True,
        "default_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "fallback_models": ["local-model"],
        "key_url": "https://lmstudio.ai/",
        "key_steps": [
            "Install LM Studio from lmstudio.ai and download any free GGUF model.",
            "Open the 'Local Server' tab and click 'Start Server' (port 1234).",
            "Keep the default Base URL above and click Test — no API key needed.",
        ],
        "kind": "local",
        "always_on": False,
    },
}

REFRESHABLE_PROVIDERS = {
    "gemini_free", "nvidia_free", "groq_free",
    "openrouter_free", "cerebras_free", "mistral_free", "sambanova_free",
    "custom_free", "ollama",
}


def _default_cfg() -> dict[str, Any]:
    entries = {}
    for pid, meta in PROVIDERS.items():
        entries[pid] = {
            "enabled": pid == "local_builtin",
            "base_url": meta["default_url"],
            "model": meta["default_model"],
            "fallback_models": list(meta.get("fallback_models") or [meta["default_model"]]),
            "api_key": "",
        }
    return {"provider": "local_builtin", "entries": entries}


def _mask_key(key: str) -> str:
    if not key:
        return ""
    return "*" * len(key) if len(key) <= 6 else f"{'*' * 8}{key[-4:]}"


def load_config() -> dict[str, Any]:
    cfg = _default_cfg()
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict) and isinstance(saved.get("entries"), dict):
                for pid, ent in saved["entries"].items():
                    if pid in cfg["entries"] and isinstance(ent, dict):
                        cfg["entries"][pid].update(ent)
    except Exception:
        pass
    cfg["entries"]["local_builtin"]["enabled"] = True
    return cfg


def get_enabled_providers() -> list[str]:
    cfg = load_config()
    out = ["local_builtin"]
    for pid in PROVIDERS:
        if pid != "local_builtin" and cfg["entries"].get(pid, {}).get("enabled"):
            out.append(pid)
    return out


def _is_cooled_down(pid: str, model: str) -> bool:
    exp = _COOLDOWN.get((pid, model), 0.0)
    if exp <= time.time():
        _COOLDOWN.pop((pid, model), None)
        return False
    return True


def _mark_cooldown(pid: str, model: str, err_msg: str) -> None:
    low = (err_msg or "").lower()
    if any(x in low for x in ("404", "410", "end of life", "gone", "not found", "deprecated", "decommissioned")):
        _COOLDOWN[(pid, model)] = time.time() + 3600
    elif any(x in low for x in ("429", "quota", "rate", "resource_exhausted")):
        _COOLDOWN[(pid, model)] = time.time() + 300
    elif any(x in low for x in ("503", "overloaded", "timeout", "timed out")):
        _COOLDOWN[(pid, model)] = time.time() + 120


def _provider_model_chain(pid: str, ent: dict[str, Any]) -> list[str]:
    primary = str(ent.get("model") or PROVIDERS[pid]["default_model"]).strip()
    fbs = ent.get("fallback_models") or PROVIDERS[pid].get("fallback_models") or []
    out: list[str] = []
    for m in [primary] + list(fbs):
        ms = str(m or "").strip()
        if ms and ms not in out:
            out.append(ms)
    return out


def get_public_config() -> dict[str, Any]:
    cfg = load_config()
    now = time.time()
    pub_entries: dict[str, dict[str, Any]] = {}
    for pid, meta in PROVIDERS.items():
        ent = cfg["entries"].get(pid, {})
        raw_key = str(ent.get("api_key") or "")
        chain = _provider_model_chain(pid, ent)
        cooled = {m: max(1, int(round(_COOLDOWN[(pid, m)] - now))) for m in chain if _is_cooled_down(pid, m)}
        pub_entries[pid] = {
            "enabled": True if pid == "local_builtin" else bool(ent.get("enabled")),
            "base_url": ent.get("base_url") or meta["default_url"],
            "model": ent.get("model") or meta["default_model"],
            "fallback_models": chain,
            "cooldowns": cooled,
            "usage": ai_usage.get_provider_usage(pid) if pid != "local_builtin" else None,
            "has_key": bool(raw_key),
            "api_key_masked": _mask_key(raw_key),
            "name": meta["name"],
            "key_url": meta.get("key_url", ""),
            "key_steps": list(meta.get("key_steps") or []),
            "refreshable": pid in REFRESHABLE_PROVIDERS,
            "kind": meta["kind"],
            "needs_key": meta["needs_key"],
            "needs_url": meta["needs_url"],
            "always_on": meta["always_on"],
        }
    active = [p for p, e in pub_entries.items() if e["enabled"]]
    return {
        "provider": active[1] if len(active) > 1 else "local_builtin",
        "active_providers": active,
        "active_count": len(active),
        "last_used": dict(_LAST_USED),
        "usage_summary": ai_usage.get_summary(),
        "entries": pub_entries,
        "providers": PROVIDERS,
        "storage": "clients/.ovs_ai_config.json (local only, gitignored)",
    }


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    if isinstance(data.get("entries"), dict):
        for pid, ent in data["entries"].items():
            if pid not in PROVIDERS or not isinstance(ent, dict):
                continue
            cur = cfg["entries"][pid]
            if pid != "local_builtin" and "enabled" in ent:
                cur["enabled"] = bool(ent["enabled"])
            if "base_url" in ent:
                cur["base_url"] = str(ent["base_url"] or PROVIDERS[pid]["default_url"]).strip().rstrip("/")
            if "model" in ent:
                cur["model"] = str(ent["model"] or PROVIDERS[pid]["default_model"]).strip()
            if isinstance(ent.get("fallback_models"), list):
                cleaned = [str(m).strip() for m in ent["fallback_models"] if str(m).strip()]
                if cleaned:
                    cur["fallback_models"] = cleaned[:8]
            if ent.get("clear_key"):
                cur["api_key"] = ""
            elif ent.get("api_key"):
                nk = str(ent["api_key"]).strip()
                if nk and not nk.startswith("****"):
                    cur["api_key"] = nk
                    for k in [ck for ck in _COOLDOWN if ck[0] == pid]:
                        _COOLDOWN.pop(k, None)
    cfg["entries"]["local_builtin"]["enabled"] = True
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def clear_key(provider_id: str | None = None) -> dict[str, Any]:
    cfg = load_config()
    targets = [provider_id] if (provider_id and provider_id in PROVIDERS) else list(PROVIDERS.keys())
    for pid in targets:
        cfg["entries"][pid]["api_key"] = ""
        if pid != "local_builtin" and provider_id:
            cfg["entries"][pid]["enabled"] = False
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def list_ollama_models(base_url: str = "http://127.0.0.1:11434") -> dict[str, Any]:
    url = base_url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name", "") for m in (data.get("models") or []) if m.get("name")]
        return {"ok": True, "models": models, "url": base_url}
    except Exception as exc:
        return {"ok": False, "models": [], "error": f"Ollama not reachable at {base_url} ({exc})"}


def _http_json_ex(url: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 12) -> tuple[dict[str, Any], dict[str, str], int]:
    hdrs = {"Content-Type": "application/json", "User-Agent": "open-video-studio/6.9"}
    if headers:
        hdrs.update(headers)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="ignore").strip()
        resp_hdrs = {k.lower(): v for k, v in resp.headers.items()}
        ct = resp_hdrs.get("content-type", "")
        if not raw:
            raise ValueError(f"Empty response from endpoint (HTTP {resp.status}).")
        try:
            return json.loads(raw), resp_hdrs, int(resp.status)
        except json.JSONDecodeError as exc:
            snippet = raw[:120].replace("\n", " ").replace("\r", " ")
            raise ValueError(f"Endpoint returned non-JSON ({ct or 'unknown'}): '{snippet}' — check Base URL or if provider retired.") from exc


def _http_json(url: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 12) -> dict[str, Any]:
    data, _, _ = _http_json_ex(url, payload, headers, timeout)
    return data


def fetch_provider_quota(provider_id: str | None = None) -> dict[str, Any]:
    """Refresh live remaining quota / credit info where providers expose an API endpoint (e.g. OpenRouter)."""
    cfg = load_config()
    targets = [provider_id] if (provider_id and provider_id in PROVIDERS) else [
        p for p, e in cfg["entries"].items() if e.get("api_key") and p != "local_builtin"
    ]
    refreshed: list[str] = []
    errors: dict[str, str] = {}
    for pid in targets:
        key = str(cfg["entries"].get(pid, {}).get("api_key") or "").strip()
        if not key:
            continue
        if pid == "openrouter_free":
            try:
                data, _, _ = _http_json_ex(
                    "https://openrouter.ai/api/v1/key",
                    headers={"Authorization": f"Bearer {key}"},
                    timeout=8,
                )
                d = data.get("data") or {}
                ai_usage.update_quota_snapshot(pid, {
                    "credits_used": d.get("usage"),
                    "credits_limit": d.get("limit"),
                    "credits_remaining": d.get("limit_remaining"),
                }, source="exact_api")
                refreshed.append(pid)
            except Exception as exc:
                errors[pid] = str(exc)[:120]
    return {"ok": True, "refreshed": refreshed, "errors": errors, "usage_summary": ai_usage.get_summary(), "config": get_public_config()}


def _gemini_version_key(name: str) -> tuple[float, int, str]:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", name.lower())
    ver = float(m.group(1)) if m else 0.0
    rank = 3 if "flash" in name.lower() and "lite" not in name.lower() else (2 if "pro" in name.lower() else 1)
    if "preview" in name.lower() or "exp" in name.lower():
        rank -= 1
    return (ver, rank, name)


def refresh_latest_models(provider_id: str | None = None, *, auto_select: bool = True) -> dict[str, Any]:
    cfg = load_config()
    targets = [provider_id] if (provider_id and provider_id in PROVIDERS) else sorted(REFRESHABLE_PROVIDERS)
    updated: dict[str, list[str]] = {}
    errors: dict[str, str] = {}

    for pid in targets:
        ent = cfg["entries"].get(pid, {})
        meta = PROVIDERS[pid]
        base = str(ent.get("base_url") or meta["default_url"]).rstrip("/")
        key = str(ent.get("api_key") or "").strip()
        try:
            found: list[str] = []
            if pid == "gemini_free":
                if not key:
                    errors[pid] = "No key saved yet (using latest defaults)."
                    continue
                data = _http_json(f"{base}/models?key={key}", timeout=8)
                for m in (data.get("models") or []):
                    methods = m.get("supportedGenerationMethods") or []
                    nm = str(m.get("name") or "").replace("models/", "").strip()
                    low = nm.lower()
                    if "generateContent" not in methods or not low.startswith("gemini-"):
                        continue
                    if any(x in low for x in ("embedding", "imagen", "veo", "tts", "audio", "live", "robotics", "computer-use", "gemma")):
                        continue
                    found.append(nm)
                found.sort(key=_gemini_version_key, reverse=True)
                found = found[:6]
            elif pid == "openrouter_free":
                data = _http_json("https://openrouter.ai/api/v1/models", timeout=10)
                items = []
                for m in (data.get("data") or []):
                    nm = str(m.get("id") or "").strip()
                    low = nm.lower()
                    if not nm or nm.startswith("~") or not nm.endswith(":free"):
                        continue
                    if any(x in low for x in ("vision-only", "embed", "tts", "lyria", "audio", "image", "flux", "whisper", "toolcall", "veo", "imagen", "sora")):
                        continue
                    items.append((int(m.get("created") or 0), nm))
                items.sort(key=lambda x: (-x[0], x[1]))
                found = [nm for _, nm in items[:8]]
            elif pid == "ollama":
                res = list_ollama_models(base)
                if res.get("ok"):
                    found = list(res.get("models") or [])[:8]
                else:
                    errors[pid] = res.get("error", "Ollama offline")
                    continue
            else:
                if meta["needs_key"] and not key:
                    errors[pid] = "No key saved yet (using latest defaults)."
                    continue
                if "example.com" in base:
                    continue
                hdrs = {"Authorization": f"Bearer {key}"} if key else {}
                models_url = f"{base}/models"
                data = _http_json(models_url, headers=hdrs, timeout=8)
                raw_list = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
                for m in (raw_list or []):
                    nm = str((m.get("id") or m.get("name")) if isinstance(m, dict) else m).strip()
                    low = nm.lower()
                    if not nm or any(x in low for x in ("whisper", "tts", "playai", "guard", "embed", "orpheus", "rerank", "bge", "clip", "sdxl", "flux", "imagen", "veo")):
                        continue
                    found.append(nm)
                found.sort(key=lambda s: ("gpt-4.1" not in s.lower(), "gpt-4o" not in s.lower(), "nemotron" not in s.lower(), "70b" not in s.lower(), "llama-4" not in s.lower(), s))
                found = found[:6]

            if found:
                ent["fallback_models"] = found
                if auto_select:
                    ent["model"] = found[0]
                updated[pid] = found
                for k in [ck for ck in _COOLDOWN if ck[0] == pid]:
                    _COOLDOWN.pop(k, None)
        except Exception as exc:
            errors[pid] = str(exc)[:120]

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "updated": updated, "errors": errors, "config": get_public_config()}


def call_provider(
    pid: str,
    prompt: str,
    system: str = "You are a concise video director assistant.",
    *,
    max_tokens: int = 180,
    timeout: int = 16,
    model_override: str = "",
    json_mode: bool = False,
) -> dict[str, Any]:
    if pid == "local_builtin":
        return {"ok": True, "provider": pid, "model": "builtin-cv-v5", "text": "Built-in Local Engine active (OpenCV YuNet, RNNoise, Story/Director Brain — 100% offline)."}
    cfg = load_config()
    meta = PROVIDERS.get(pid)
    if not meta:
        return {"ok": False, "provider": pid, "error": "Unknown provider"}
    ent = cfg["entries"].get(pid, {})
    base = str(ent.get("base_url") or meta["default_url"]).rstrip("/")
    model = str(model_override or ent.get("model") or meta["default_model"]).strip()
    key = str(ent.get("api_key") or "")
    if meta["needs_key"] and not key:
        return {"ok": False, "provider": pid, "model": model, "error": "Missing API key — paste your key and click Save Key."}
    t0 = time.time()
    est_in = max(1, (len(system) + len(prompt)) // 4)
    try:
        if pid == "ollama":
            data, resp_hdrs, st_code = _http_json_ex(f"{base}/api/generate", {"model": model, "prompt": f"{system}\n\n{prompt}", "stream": False}, timeout=timeout)
            txt = str(data.get("response") or "").strip()
            tin = int(data.get("prompt_eval_count") or est_in)
            tout = int(data.get("eval_count") or max(1, len(txt) // 4))
            ai_usage.record_call(pid, model, ok=True, status_code=st_code, latency_ms=int((time.time()-t0)*1000), tokens_in=tin, tokens_out=tout, estimated=not bool(data.get("eval_count")), headers=resp_hdrs)
            return {"ok": True, "provider": pid, "model": model, "text": txt}
        if pid == "gemini_free":
            url = f"{base}/models/{model}:generateContent?key={key}"
            gen_cfg: dict[str, Any] = {"maxOutputTokens": max_tokens, "temperature": 0.25}
            if json_mode:
                gen_cfg["responseMimeType"] = "application/json"
            data, resp_hdrs, st_code = _http_json_ex(
                url,
                {
                    "contents": [{"parts": [{"text": f"{system}\n\n{prompt}"}]}],
                    "generationConfig": gen_cfg,
                },
                timeout=timeout,
            )
            cands = data.get("candidates") or []
            parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
            txt = "".join(str(p.get("text") or "") for p in parts if not p.get("thought")).strip()
            um = data.get("usageMetadata") or {}
            tin = int(um.get("promptTokenCount") or est_in)
            tout = int(um.get("candidatesTokenCount") or max(1, len(txt) // 4))
            ai_usage.record_call(pid, model, ok=True, status_code=st_code, latency_ms=int((time.time()-t0)*1000), tokens_in=tin, tokens_out=tout, estimated=not bool(um), headers=resp_hdrs)
            return {"ok": True, "provider": pid, "model": model, "text": txt}
        hdrs = {"Authorization": f"Bearer {key}"} if key else {}
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.25,
        }
        data, resp_hdrs, st_code = _http_json_ex(f"{base}/chat/completions", body, headers=hdrs, timeout=timeout)
        choices = data.get("choices") or []
        txt = str(choices[0]["message"]["content"] if choices else "").strip()
        um = data.get("usage") or {}
        tin = int(um.get("prompt_tokens") or est_in)
        tout = int(um.get("completion_tokens") or max(1, len(txt) // 4))
        ai_usage.record_call(pid, model, ok=True, status_code=st_code, latency_ms=int((time.time()-t0)*1000), tokens_in=tin, tokens_out=tout, estimated=not bool(um), headers=resp_hdrs)
        return {"ok": True, "provider": pid, "model": model, "text": txt}
    except urllib.error.HTTPError as exc:
        msg = exc.read().decode("utf-8", errors="ignore")[:200]
        err = f"HTTP {exc.code}: {msg}"
        ehdrs = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        ai_usage.record_call(pid, model, ok=False, status_code=int(exc.code), latency_ms=int((time.time()-t0)*1000), headers=ehdrs, error=err)
        _mark_cooldown(pid, model, err)
        return {"ok": False, "provider": pid, "model": model, "error": err}
    except Exception as exc:
        err = str(exc)[:180]
        ai_usage.record_call(pid, model, ok=False, status_code=0, latency_ms=int((time.time()-t0)*1000), error=err)
        _mark_cooldown(pid, model, err)
        return {"ok": False, "provider": pid, "model": model, "error": err}


def _iter_failover_candidates() -> list[tuple[str, str]]:
    cfg = load_config()
    ready: list[tuple[str, str]] = []
    cooled: list[tuple[str, str]] = []
    for pid in get_enabled_providers():
        if pid == "local_builtin":
            continue
        ent = cfg["entries"].get(pid, {})
        if PROVIDERS[pid]["needs_key"] and not ent.get("api_key"):
            continue
        for model in _provider_model_chain(pid, ent):
            (cooled if _is_cooled_down(pid, model) else ready).append((pid, model))
    return ready + cooled


def parse_custom_edl(raw_text: str, source_label: str = "web_bridge") -> dict[str, Any] | None:
    """Safely parse & validate JSON Edit Decision List pasted from ChatGPT / Gemini / Claude Web."""
    if not raw_text or not str(raw_text).strip():
        return None
    raw = str(raw_text).strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I).strip()
    m = re.search(r"\{.*\}", raw, flags=re.S)
    if not m:
        return None
    obj = json.loads(m.group(0))
    if not isinstance(obj, dict) or not isinstance(obj.get("scenes"), list) or not obj["scenes"]:
        return None
    obj["_provider"] = source_label
    obj["_model"] = "pasted-json"
    return obj


def build_web_bridge_prompt(
    segments: list[dict[str, Any]],
    available_broll: list[str],
    user_prompt: str,
    duration: float,
    *,
    business_summary: str = "",
    brief_notes: str = "",
    attached_files: list[str] | None = None,
) -> str:
    """Create a copy-ready prompt for free ChatGPT / Gemini / Claude browser tabs (zero API key!)."""
    script_lines = "\n".join(
        f"[{float(s.get('start', 0)):.1f}s-{float(s.get('end', 0)):.1f}s] {str(s.get('text', '')).strip()}"
        for s in segments[:40]
    ) or "(No spoken transcript detected — split evenly into 4-6 engaging scenes.)"
    broll_txt = ", ".join(available_broll) if available_broll else "(none)"
    att_txt = ", ".join(attached_files or []) or "(none)"
    notes_block = f"\nExtra brief / attached notes:\n{brief_notes.strip()[:1200]}\n" if (brief_notes or "").strip() else ""
    return (
        "You are an expert senior film editor. Return ONLY valid raw JSON matching the exact schema below — "
        "no markdown commentary before or after.\n"
        "RULES:\n"
        "1. ONLY assign a `broll` filename when it CLEARLY matches what is spoken in that scene (or was explicitly attached). Otherwise set `broll` to \"\".\n"
        "2. Write crisp short headlines & benefit callouts strictly from the script/notes — never invent claims.\n"
        "3. Cover the full video duration smoothly from 0.0s to the end.\n\n"
        f"Duration: {duration:.1f}s\n"
        f"Business context: {business_summary or 'general'}\n"
        f"Editing direction: {user_prompt or 'Clean professional cinematic edit'}\n"
        f"Attached priority files: {att_txt}\n"
        f"Available client B-roll/image filenames: {broll_txt}\n"
        f"{notes_block}"
        f"Timestamped script:\n{script_lines}\n\n"
        "Exact JSON schema to return:\n"
        "{\n"
        '  "hook_title": "max 5 words",\n'
        '  "music_mood": "curiosity|warm|none",\n'
        '  "scenes": [\n'
        '    {"start": 0.0, "end": 8.5, "title": "2-4 word headline", "callout": "optional 2-3 word badge or empty", "broll": "exact filename or empty", "transition": "none|dissolve|whip_left|luma_fade|zoom_in", "reason": "why this choice"}\n'
        "  ]\n"
        "}"
    )


def generate_script_edl(
    segments: list[dict[str, Any]],
    available_broll: list[str],
    user_prompt: str,
    duration: float,
    *,
    business_summary: str = "",
    brief_notes: str = "",
    attached_files: list[str] | None = None,
) -> dict[str, Any] | None:
    candidates = _iter_failover_candidates()
    if not candidates or not segments:
        return None
    usr_msg = build_web_bridge_prompt(
        segments, available_broll, user_prompt, duration,
        business_summary=business_summary,
        brief_notes=brief_notes,
        attached_files=attached_files,
    )
    sys_msg = "Return ONLY valid JSON with no markdown fences or explanation."
    for pid, model in candidates[:10]:
        res = call_provider(pid, usr_msg, system=sys_msg, max_tokens=4096, timeout=45, model_override=model, json_mode=True)
        if not res.get("ok") or not res.get("text"):
            continue
        try:
            obj = parse_custom_edl(str(res["text"]), source_label=pid)
            if obj:
                obj["_model"] = model
                _LAST_USED.update({"provider": pid, "model": model, "at": time.strftime("%H:%M:%S")})
                return obj
        except Exception:
            continue
    return None


def run_ensemble(prompt: str, system: str = "You are a concise film editor giving 2 short editing notes.") -> dict[str, Any]:
    enabled = get_enabled_providers()
    results: dict[str, dict[str, Any]] = {"local_builtin": call_provider("local_builtin", prompt, system)}
    extras = [p for p in enabled if p != "local_builtin"]
    if extras:
        with ThreadPoolExecutor(max_workers=min(4, len(extras))) as pool:
            futs = {pool.submit(call_provider, pid, prompt, system): pid for pid in extras}
            for fut in as_completed(futs):
                pid = futs[fut]
                try:
                    results[pid] = fut.result()
                except Exception as exc:
                    results[pid] = {"ok": False, "provider": pid, "error": str(exc)[:160]}
    notes = []
    for pid in extras:
        r = results.get(pid, {})
        if r.get("ok") and r.get("text"):
            notes.append({"provider": pid, "model": r.get("model", ""), "text": r["text"]})
    return {"ok": True, "enabled": enabled, "notes": notes, "results": results}


def generate_text(prompt: str, system: str = "You are a concise video director assistant.") -> dict[str, Any]:
    ens = run_ensemble(prompt, system)
    if ens["notes"]:
        top = ens["notes"][0]
        return {"ok": True, "provider": top["provider"], "model": top["model"], "text": top["text"]}
    return ens["results"]["local_builtin"]


def test_connection(provider_id: str | None = None) -> dict[str, Any]:
    if provider_id:
        cfg = load_config()
        meta = PROVIDERS.get(provider_id)
        if not meta:
            return {"ok": False, "provider": provider_id, "error": "Unknown provider"}
        ent = cfg["entries"].get(provider_id, {})
        if meta["needs_key"] and not str(ent.get("api_key") or "").strip():
            return {"ok": False, "provider": provider_id, "error": "Missing API key — paste your key and click Save Key."}
        chain = _provider_model_chain(provider_id, ent)
        last_err = ""
        for idx, mdl in enumerate(chain[:6]):
            r = call_provider(provider_id, "Reply with only: OK", system="Reply strictly with the word OK.", max_tokens=20, timeout=14, model_override=mdl)
            if r.get("ok"):
                # Auto-promote working model to primary if configured primary failed!
                if idx > 0:
                    cfg["entries"][provider_id]["model"] = mdl
                    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
                    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
                _LAST_USED.update({"provider": provider_id, "model": mdl, "at": time.strftime("%H:%M:%S")})
                note = f" (auto-switched to working model!)" if idx > 0 else ""
                return {
                    "ok": True,
                    "provider": provider_id,
                    "model": mdl,
                    "message": f"{provider_id} ({mdl}): Connected!{note}",
                    "config": get_public_config(),
                }
            last_err = str(r.get("error") or "failed")
            # Stop immediately on invalid API key (no point retrying more models!)
            if "401" in last_err or "API_KEY_INVALID" in last_err or "invalid api key" in last_err.lower() or "unauthorized" in last_err.lower():
                break
        # If every configured model returned 404/410 (retired/EOL), auto-refresh live models & retry once!
        if provider_id in REFRESHABLE_PROVIDERS and any(x in last_err.lower() for x in ("404", "410", "end of life", "not found", "deprecated")):
            ref = refresh_latest_models(provider_id, auto_select=True)
            for mdl in (ref.get("updated") or {}).get(provider_id, [])[:5]:
                if mdl in chain:
                    continue
                r = call_provider(provider_id, "Reply with only: OK", system="Reply strictly with the word OK.", max_tokens=20, timeout=14, model_override=mdl)
                if r.get("ok"):
                    cfg = load_config()
                    cfg["entries"][provider_id]["model"] = mdl
                    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
                    _LAST_USED.update({"provider": provider_id, "model": mdl, "at": time.strftime("%H:%M:%S")})
                    return {
                        "ok": True,
                        "provider": provider_id,
                        "model": mdl,
                        "message": f"{provider_id} ({mdl}): Connected! (auto-refreshed past retired models)",
                        "config": get_public_config(),
                    }
        return {"ok": False, "provider": provider_id, "error": last_err}
    enabled = get_enabled_providers()
    lines = []
    all_ok = True
    with ThreadPoolExecutor(max_workers=min(4, len(enabled))) as pool:
        futs = {pool.submit(test_connection, pid): pid for pid in enabled if pid != "local_builtin"}
        lines.append("local_builtin: OK")
        for fut in as_completed(futs):
            pid = futs[fut]
            r = fut.result()
            if r.get("ok"):
                lines.append(f"{pid} ({r.get('model','')}): OK")
            else:
                all_ok = False
                lines.append(f"{pid}: {str(r.get('error', 'failed'))[:90]}")
    return {"ok": all_ok, "enabled": enabled, "message": " | ".join(sorted(lines)), "config": get_public_config()}
