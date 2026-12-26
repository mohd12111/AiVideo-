#!/usr/bin/env python3
"""
Open Video Studio v6.9.0 — Persistent Local AI Usage Tracker (Used & Left).
Stores strictly numeric stats (zero API keys, zero prompt contents) inside
gitignored `clients/.ovs_ai_usage.json`.

Tracks:
  - Per-provider & per-model daily/monthly/all-time calls, OK, 429s, errors, tokens, latency
  - Live provider-reported rate-limit headers (`x-ratelimit-*-requests`, `x-ratelimit-*-tokens`)
  - OpenRouter live `/api/v1/key` credits/usage snapshot when queried
  - Honest `source` flag: "exact_header" | "exact_api" | "local_only"
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
USAGE_FILE = ROOT / "clients" / ".ovs_ai_usage.json"
_LOCK = threading.Lock()


def _today_str() -> str:
    return time.strftime("%Y-%m-%d")


def _month_str() -> str:
    return time.strftime("%Y-%m")


def _default_provider_entry() -> dict[str, Any]:
    return {
        "day": _today_str(),
        "month": _month_str(),
        "today_requests": 0,
        "today_ok": 0,
        "today_429": 0,
        "today_errors": 0,
        "today_tokens_in": 0,
        "today_tokens_out": 0,
        "tokens_estimated": False,
        "month_requests": 0,
        "all_time_requests": 0,
        "last_call_at": "",
        "last_model": "",
        "last_latency_ms": 0,
        "last_status": "",
        "quota": {
            "source": "local_only",
            "limit_req": None,
            "remaining_req": None,
            "reset_req": "",
            "limit_tok": None,
            "remaining_tok": None,
            "reset_tok": "",
            "credits_used": None,
            "credits_remaining": None,
            "credits_limit": None,
            "updated_at": "",
        },
    }


def _load_unlocked() -> dict[str, Any]:
    try:
        if USAGE_FILE.exists():
            data = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("providers"), dict):
                return data
    except Exception:
        pass
    return {"providers": {}}


def _save_unlocked(data: dict[str, Any]) -> None:
    try:
        USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
        USAGE_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def _rollover(ent: dict[str, Any]) -> None:
    t, m = _today_str(), _month_str()
    if ent.get("day") != t:
        ent["day"] = t
        ent["today_requests"] = 0
        ent["today_ok"] = 0
        ent["today_429"] = 0
        ent["today_errors"] = 0
        ent["today_tokens_in"] = 0
        ent["today_tokens_out"] = 0
        ent["tokens_estimated"] = False
    if ent.get("month") != m:
        ent["month"] = m
        ent["month_requests"] = 0


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(str(val).strip()))
    except Exception:
        return None


def _extract_header_quota(headers: dict[str, str] | None) -> dict[str, Any]:
    if not headers:
        return {}
    h = {str(k).lower(): str(v).strip() for k, v in headers.items()}
    out: dict[str, Any] = {}
    lr = _to_int(h.get("x-ratelimit-limit-requests") or h.get("x-ratelimit-requests-limit"))
    rr = _to_int(h.get("x-ratelimit-remaining-requests") or h.get("x-ratelimit-requests-remaining"))
    lt = _to_int(h.get("x-ratelimit-limit-tokens") or h.get("x-ratelimit-tokens-limit"))
    rt = _to_int(h.get("x-ratelimit-remaining-tokens") or h.get("x-ratelimit-tokens-remaining"))
    if lr is not None:
        out["limit_req"] = lr
    if rr is not None:
        out["remaining_req"] = rr
    if lt is not None:
        out["limit_tok"] = lt
    if rt is not None:
        out["remaining_tok"] = rt
    rst_r = h.get("x-ratelimit-reset-requests") or h.get("retry-after") or ""
    rst_t = h.get("x-ratelimit-reset-tokens") or ""
    if rst_r:
        out["reset_req"] = rst_r[:32]
    if rst_t:
        out["reset_tok"] = rst_t[:32]
    return out


def record_call(
    pid: str,
    model: str,
    *,
    ok: bool,
    status_code: int = 200,
    latency_ms: int = 0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    estimated: bool = False,
    headers: dict[str, str] | None = None,
    error: str = "",
) -> None:
    if not pid or pid == "local_builtin":
        return
    with _LOCK:
        data = _load_unlocked()
        ent = data["providers"].setdefault(pid, _default_provider_entry())
        _rollover(ent)
        ent["today_requests"] = int(ent.get("today_requests") or 0) + 1
        ent["month_requests"] = int(ent.get("month_requests") or 0) + 1
        ent["all_time_requests"] = int(ent.get("all_time_requests") or 0) + 1
        ent["last_call_at"] = time.strftime("%H:%M:%S")
        ent["last_model"] = str(model or "")
        ent["last_latency_ms"] = max(0, int(latency_ms))
        if ok:
            ent["today_ok"] = int(ent.get("today_ok") or 0) + 1
            ent["last_status"] = "OK"
        elif status_code == 429 or "429" in (error or "") or "quota" in (error or "").lower():
            ent["today_429"] = int(ent.get("today_429") or 0) + 1
            ent["last_status"] = "429 LIMIT"
        else:
            ent["today_errors"] = int(ent.get("today_errors") or 0) + 1
            ent["last_status"] = f"ERR {status_code}" if status_code and status_code != 200 else "ERR"
        ent["today_tokens_in"] = int(ent.get("today_tokens_in") or 0) + max(0, int(tokens_in))
        ent["today_tokens_out"] = int(ent.get("today_tokens_out") or 0) + max(0, int(tokens_out))
        if estimated and (tokens_in > 0 or tokens_out > 0):
            ent["tokens_estimated"] = True
        hq = _extract_header_quota(headers)
        if hq:
            q = ent.setdefault("quota", _default_provider_entry()["quota"])
            q.update(hq)
            q["source"] = "exact_header"
            q["updated_at"] = time.strftime("%H:%M:%S")
        _save_unlocked(data)


def update_quota_snapshot(pid: str, quota_patch: dict[str, Any], source: str = "exact_api") -> None:
    if not pid or not quota_patch:
        return
    with _LOCK:
        data = _load_unlocked()
        ent = data["providers"].setdefault(pid, _default_provider_entry())
        _rollover(ent)
        q = ent.setdefault("quota", _default_provider_entry()["quota"])
        q.update(quota_patch)
        q["source"] = source
        q["updated_at"] = time.strftime("%H:%M:%S")
        _save_unlocked(data)


def get_provider_usage(pid: str) -> dict[str, Any]:
    with _LOCK:
        data = _load_unlocked()
        raw = data["providers"].get(pid)
        ent = dict(raw) if isinstance(raw, dict) else _default_provider_entry()
        _rollover(ent)
        ent["quota"] = dict(ent.get("quota") or _default_provider_entry()["quota"])
        ent["today_tokens_total"] = int(ent.get("today_tokens_in") or 0) + int(ent.get("today_tokens_out") or 0)
        return ent


def get_summary() -> dict[str, Any]:
    with _LOCK:
        data = _load_unlocked()
        provs: dict[str, dict[str, Any]] = {}
        tot_calls = tot_toks = tot_429 = 0
        for pid, raw in (data.get("providers") or {}).items():
            if not isinstance(raw, dict):
                continue
            ent = dict(raw)
            _rollover(ent)
            ent["quota"] = dict(ent.get("quota") or _default_provider_entry()["quota"])
            ent["today_tokens_total"] = int(ent.get("today_tokens_in") or 0) + int(ent.get("today_tokens_out") or 0)
            provs[pid] = ent
            tot_calls += int(ent.get("today_requests") or 0)
            tot_toks += ent["today_tokens_total"]
            tot_429 += int(ent.get("today_429") or 0)
        return {
            "day": _today_str(),
            "total_calls_today": tot_calls,
            "total_tokens_today": tot_toks,
            "total_429_today": tot_429,
            "providers": provs,
        }


def reset_stats(provider_id: str | None = None) -> dict[str, Any]:
    with _LOCK:
        data = _load_unlocked()
        if provider_id:
            data["providers"].pop(provider_id, None)
        else:
            data["providers"] = {}
        _save_unlocked(data)
    return get_summary()
