#!/usr/bin/env python3
"""
Open Video Studio v5.9.0 — Multi-AI Ensemble Provider Router (Free & Local First).
`local_builtin` is ALWAYS enabled as the primary engine (100% offline, zero tokens).
Users may optionally enable MULTIPLE extra models at once (Ollama local, LM Studio,
Gemini Free, Groq Free, OpenRouter Free, Hugging Face Free). All enabled models run
together in parallel to understand the video direction better; if any optional model
is offline or missing a key, the built-in engine still completes the job seamlessly.

All config & keys live STRICTLY locally in gitignored `clients/.ovs_ai_config.json`.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "clients" / ".ovs_ai_config.json"

PROVIDERS: dict[str, dict[str, Any]] = {
    "local_builtin": {
        "name": "Built-in Local Engine (Always ON — Primary)",
        "needs_key": False,
        "needs_url": False,
        "default_url": "",
        "default_model": "builtin-cv-v5",
        "kind": "local",
        "always_on": True,
    },
    "ollama": {
        "name": "Ollama Local (Free & Offline)",
        "needs_key": False,
        "needs_url": True,
        "default_url": "http://127.0.0.1:11434",
        "default_model": "llama3.2",
        "kind": "local",
        "always_on": False,
    },
    "lmstudio": {
        "name": "LM Studio / Custom Local (OpenAI-Compatible)",
        "needs_key": False,
        "needs_url": True,
        "default_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "kind": "local",
        "always_on": False,
    },
    "gemini_free": {
        "name": "Google Gemini Free Tier (BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.0-flash",
        "kind": "free_api",
        "always_on": False,
    },
    "groq_free": {
        "name": "Groq Free Tier (BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "kind": "free_api",
        "always_on": False,
    },
    "openrouter_free": {
        "name": "OpenRouter Free Models (:free, BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://openrouter.ai/api/v1",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "kind": "free_api",
        "always_on": False,
    },
    "huggingface_free": {
        "name": "Hugging Face Free Inference (BYO API Key)",
        "needs_key": True,
        "needs_url": False,
        "default_url": "https://router.huggingface.co/v1",
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "kind": "free_api",
        "always_on": False,
    },
}


def _default_cfg() -> dict[str, Any]:
    entries = {}
    for pid, meta in PROVIDERS.items():
        entries[pid] = {
            "enabled": pid == "local_builtin",
            "base_url": meta["default_url"],
            "model": meta["default_model"],
            "api_key": "",
        }
    return {
        "provider": "local_builtin",
        "entries": entries,
    }


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 6:
        return "*" * len(key)
    return f"{'*' * 8}{key[-4:]}"


def load_config() -> dict[str, Any]:
    cfg = _default_cfg()
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                # Migrate legacy v5.7 single-provider format smoothly
                if "entries" not in saved and saved.get("provider") in PROVIDERS:
                    pid = saved["provider"]
                    cfg["provider"] = pid
                    cfg["entries"][pid]["enabled"] = True
                    if saved.get("base_url"):
                        cfg["entries"][pid]["base_url"] = str(saved["base_url"])
                    if saved.get("model"):
                        cfg["entries"][pid]["model"] = str(saved["model"])
                    if saved.get("api_key"):
                        cfg["entries"][pid]["api_key"] = str(saved["api_key"])
                elif isinstance(saved.get("entries"), dict):
                    for pid, ent in saved["entries"].items():
                        if pid in cfg["entries"] and isinstance(ent, dict):
                            cfg["entries"][pid].update(ent)
    except Exception:
        pass
    # Built-in local engine is ALWAYS enabled as primary!
    cfg["entries"]["local_builtin"]["enabled"] = True
    return cfg


def get_enabled_providers() -> list[str]:
    cfg = load_config()
    out = ["local_builtin"]
    for pid in PROVIDERS:
        if pid != "local_builtin" and cfg["entries"].get(pid, {}).get("enabled"):
            out.append(pid)
    return out


def get_public_config() -> dict[str, Any]:
    cfg = load_config()
    pub_entries: dict[str, dict[str, Any]] = {}
    for pid, meta in PROVIDERS.items():
        ent = cfg["entries"].get(pid, {})
        raw_key = str(ent.get("api_key") or "")
        pub_entries[pid] = {
            "enabled": True if pid == "local_builtin" else bool(ent.get("enabled")),
            "base_url": ent.get("base_url") or meta["default_url"],
            "model": ent.get("model") or meta["default_model"],
            "has_key": bool(raw_key),
            "api_key_masked": _mask_key(raw_key),
            "name": meta["name"],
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
        "entries": pub_entries,
        "providers": PROVIDERS,
        "storage": "clients/.ovs_ai_config.json (local only, gitignored)",
    }


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    # Multi-model batch update: {entries: {ollama: {enabled, model, base_url, api_key}, ...}}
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
            if ent.get("clear_key"):
                cur["api_key"] = ""
            elif ent.get("api_key"):
                nk = str(ent["api_key"]).strip()
                if nk and not nk.startswith("****"):
                    cur["api_key"] = nk
    else:
        # Backwards-compatible single-provider save
        pid = str(data.get("provider") or "local_builtin").strip()
        if pid not in PROVIDERS:
            raise ValueError(f"Unknown AI provider '{pid}'.")
        cur = cfg["entries"][pid]
        if pid != "local_builtin":
            cur["enabled"] = bool(data.get("enabled", True))
        if "base_url" in data:
            cur["base_url"] = str(data["base_url"] or PROVIDERS[pid]["default_url"]).strip().rstrip("/")
        if "model" in data:
            cur["model"] = str(data["model"] or PROVIDERS[pid]["default_model"]).strip()
        if data.get("clear_key"):
            cur["api_key"] = ""
        elif data.get("api_key"):
            nk = str(data["api_key"]).strip()
            if nk and not nk.startswith("****"):
                cur["api_key"] = nk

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


def _http_json(url: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 12) -> dict[str, Any]:
    hdrs = {"Content-Type": "application/json", "User-Agent": "open-video-studio/5.9"}
    if headers:
        hdrs.update(headers)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_provider(
    pid: str,
    prompt: str,
    system: str = "You are a concise video director assistant.",
    *,
    max_tokens: int = 180,
    timeout: int = 16,
) -> dict[str, Any]:
    if pid == "local_builtin":
        return {"ok": True, "provider": pid, "model": "builtin-cv-v5", "text": "Built-in Local Engine active (OpenCV YuNet, RNNoise, Story/Director Brain — 100% offline)."}
    cfg = load_config()
    meta = PROVIDERS.get(pid)
    if not meta:
        return {"ok": False, "provider": pid, "error": "Unknown provider"}
    ent = cfg["entries"].get(pid, {})
    base = str(ent.get("base_url") or meta["default_url"]).rstrip("/")
    model = str(ent.get("model") or meta["default_model"])
    key = str(ent.get("api_key") or "")
    if meta["needs_key"] and not key:
        return {"ok": False, "provider": pid, "error": "Missing API key (paste key in System & Updates)."}
    try:
        if pid == "ollama":
            data = _http_json(f"{base}/api/generate", {"model": model, "prompt": f"{system}\n\n{prompt}", "stream": False}, timeout=timeout)
            return {"ok": True, "provider": pid, "model": model, "text": str(data.get("response") or "").strip()}
        if pid == "gemini_free":
            url = f"{base}/models/{model}:generateContent?key={key}"
            data = _http_json(
                url,
                {
                    "contents": [{"parts": [{"text": f"{system}\n\n{prompt}"}]}],
                    "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.25},
                },
                timeout=timeout,
            )
            cands = data.get("candidates") or []
            txt = cands[0]["content"]["parts"][0]["text"] if cands else ""
            return {"ok": True, "provider": pid, "model": model, "text": txt.strip()}
        hdrs = {"Authorization": f"Bearer {key}"} if key else {}
        data = _http_json(
            f"{base}/chat/completions",
            {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}], "max_tokens": max_tokens, "temperature": 0.25},
            headers=hdrs,
            timeout=timeout,
        )
        choices = data.get("choices") or []
        txt = choices[0]["message"]["content"] if choices else ""
        return {"ok": True, "provider": pid, "model": model, "text": str(txt).strip()}
    except urllib.error.HTTPError as exc:
        msg = exc.read().decode("utf-8", errors="ignore")[:180]
        return {"ok": False, "provider": pid, "error": f"HTTP {exc.code}: {msg}"}
    except Exception as exc:
        return {"ok": False, "provider": pid, "error": str(exc)[:180]}


def generate_script_edl(
    segments: list[dict[str, Any]],
    available_broll: list[str],
    user_prompt: str,
    duration: float,
    *,
    business_summary: str = "",
) -> dict[str, Any] | None:
    """Ask the first connected external AI model to build a script-matched JSON Edit Decision List."""
    import re
    extras = [p for p in get_enabled_providers() if p != "local_builtin"]
    if not extras or not segments:
        return None
    script_lines = "\n".join(
        f"[{float(s.get('start', 0)):.1f}s-{float(s.get('end', 0)):.1f}s] {str(s.get('text', '')).strip()}"
        for s in segments[:30]
    )
    broll_txt = ", ".join(available_broll) if available_broll else "(none)"
    sys_msg = (
        "You are an expert senior video editor. Return ONLY valid JSON (no markdown fences, no commentary). "
        "ONLY assign a broll file when the filename CLEARLY matches the words actually spoken in that scene; otherwise set broll to \"\". "
        "Write short crisp on-screen titles and callout badges taken strictly from what the speaker actually says — never invent facts."
    )
    usr_msg = (
        f"Duration: {duration:.1f}s\n"
        f"Business context: {business_summary or 'general'}\n"
        f"User editing prompt: {user_prompt or 'Clean professional edit'}\n"
        f"Available client B-roll/image filenames: {broll_txt}\n"
        f"Timestamped script:\n{script_lines}\n\n"
        "Return JSON with this exact shape:\n"
        '{"hook_title":"max 5 words","music_mood":"curiosity|warm|none","scenes":['
        '{"start":0.0,"end":8.5,"title":"short 2-4 word headline","callout":"optional 2-3 word key phrase or empty","broll":"exact filename or empty","transition":"none|dissolve|whip_left|luma_fade|zoom_in","reason":"short note"}'
        "]}"
    )
    for pid in extras:
        res = call_provider(pid, usr_msg, system=sys_msg, max_tokens=1400, timeout=30)
        if not res.get("ok") or not res.get("text"):
            continue
        raw = str(res["text"]).strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I).strip()
        m = re.search(r"\{.*\}", raw, flags=re.S)
        if not m:
            continue
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and isinstance(obj.get("scenes"), list) and obj["scenes"]:
                obj["_provider"] = pid
                obj["_model"] = res.get("model", "")
                return obj
        except Exception:
            continue
    return None


def run_ensemble(prompt: str, system: str = "You are a concise film editor giving 2 short editing notes.") -> dict[str, Any]:
    """Run Built-in Local Engine + all enabled optional models in parallel."""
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
    return {
        "ok": True,
        "enabled": enabled,
        "notes": notes,
        "results": results,
    }


def generate_text(prompt: str, system: str = "You are a concise video director assistant.") -> dict[str, Any]:
    ens = run_ensemble(prompt, system)
    if ens["notes"]:
        top = ens["notes"][0]
        return {"ok": True, "provider": top["provider"], "model": top["model"], "text": top["text"]}
    return ens["results"]["local_builtin"]


def test_connection(provider_id: str | None = None) -> dict[str, Any]:
    if provider_id:
        r = call_provider(provider_id, "Reply with only: OK", system="Reply strictly with the word OK.")
        return {
            "ok": bool(r.get("ok")),
            "provider": provider_id,
            "message": f"{provider_id}: Connected ({r.get('text', '')[:40]})" if r.get("ok") else "",
            "error": r.get("error", ""),
        }
    enabled = get_enabled_providers()
    lines = []
    all_ok = True
    with ThreadPoolExecutor(max_workers=min(4, len(enabled))) as pool:
        futs = {pool.submit(call_provider, pid, "Reply with only: OK", "Reply strictly OK."): pid for pid in enabled}
        for fut in as_completed(futs):
            pid = futs[fut]
            r = fut.result()
            if r.get("ok"):
                lines.append(f"{pid}: OK")
            else:
                if pid != "local_builtin":
                    all_ok = False
                lines.append(f"{pid}: {r.get('error', 'failed')}")
    return {"ok": all_ok, "enabled": enabled, "message": " | ".join(sorted(lines))}
