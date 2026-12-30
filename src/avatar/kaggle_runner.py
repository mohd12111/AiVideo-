#!/usr/bin/env python3
"""
Open Video Studio — Automated Free Kaggle GPU Runner.

Orchestrates the full hands-off flow from the Dashboard (zero manual uploads):
  1. Direct script -> `avatar_timeline.json` + `ovs_avatar_<ep>_kaggle.ipynb`
  2. Upload client's `photos/` + `voice/` as a **Private** Kaggle Dataset
  3. Push & execute the notebook on Kaggle's free **T4 GPU** (`enable_gpu: true`)
  4. Poll kernel status until `complete` / `error`
  5. Download output ZIP/MP4s and extract `scene_*.mp4` straight into
     `clients/<client>/01_raw_uploads/<ep>/`!

Credentials live strictly in `~/.kaggle/kaggle.json` (never inside the repo).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "avatar"))

from paths import CLIENTS_DIR, safe_slug  # noqa: E402
import notebook_builder  # noqa: E402
import script_director  # noqa: E402

NO_WIN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
KAGGLE_JSON = Path.home() / ".kaggle" / "kaggle.json"
KAGGLE_TOKEN = Path.home() / ".kaggle" / "access_token"

_JOB_LOCK = threading.Lock()
_JOB: dict[str, Any] = {
    "running": False,
    "status": "idle",
    "step": "",
    "progress": 0,
    "logs": [],
    "error": "",
    "client": "",
    "episode": "",
    "imported_clips": [],
}


def _slug_k(val: str) -> str:
    return re.sub(r"[^a-z0-9\-]+", "-", val.lower()).strip("-") or "ovs-avatar"


def _find_kaggle_exe() -> str | None:
    exe = shutil.which("kaggle")
    if exe:
        return exe
    venv_cand = ROOT / ".venv" / ("Scripts/kaggle.exe" if os.name == "nt" else "bin/kaggle")
    return str(venv_cand) if venv_cand.exists() else None


def get_kaggle_auth() -> dict[str, Any]:
    username = os.environ.get("KAGGLE_USERNAME", "").strip()
    has_key = bool(os.environ.get("KAGGLE_KEY", "").strip() or os.environ.get("KAGGLE_API_TOKEN", "").strip())
    token_mode = "env" if has_key else ""
    if KAGGLE_TOKEN.exists():
        try:
            tok = KAGGLE_TOKEN.read_text(encoding="utf-8-sig").strip()
            if tok:
                has_key = True
                token_mode = "access_token"
        except Exception:
            pass
    if KAGGLE_JSON.exists():
        try:
            d = json.loads(KAGGLE_JSON.read_text(encoding="utf-8-sig"))
            username = username or str(d.get("username") or "").strip()
            if not has_key and str(d.get("key") or "").strip():
                has_key = True
                token_mode = "kaggle_json"
        except Exception:
            pass
    cli_path = _find_kaggle_exe()
    configured = bool(has_key and (token_mode in ("access_token", "env") or username))
    return {
        "configured": configured,
        "username": username,
        "token_mode": token_mode,
        "cli_installed": bool(cli_path),
        "cli_path": cli_path or "",
        "token_file": str(KAGGLE_TOKEN if token_mode == "access_token" else KAGGLE_JSON),
    }


def save_kaggle_auth(username: str = "", api_key: str = "") -> dict[str, Any]:
    k = api_key.strip()
    u = username.strip()
    if not k:
        return {"ok": False, "error": "Kaggle API key / token is required."}
    KAGGLE_TOKEN.parent.mkdir(parents=True, exist_ok=True)
    if k.startswith("KGAT_"):
        KAGGLE_TOKEN.write_text(k, encoding="utf-8")
        try:
            os.chmod(KAGGLE_TOKEN, 0o600)
        except Exception:
            pass
        return {"ok": True, **get_kaggle_auth()}
    if not u:
        return {"ok": False, "error": "Legacy Kaggle keys require both username and API key."}
    KAGGLE_JSON.write_text(json.dumps({"username": u, "key": k}, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(KAGGLE_JSON, 0o600)
    except Exception:
        pass
    return {"ok": True, **get_kaggle_auth()}


def get_job_status() -> dict[str, Any]:
    with _JOB_LOCK:
        return dict(_JOB, logs=list(_JOB["logs"]), imported_clips=list(_JOB["imported_clips"]))


def _log(msg: str, progress: int | None = None, step: str | None = None) -> None:
    with _JOB_LOCK:
        _JOB["logs"].append(f"[{time.strftime('%H:%M:%S')}] {msg}")
        if len(_JOB["logs"]) > 200:
            _JOB["logs"] = _JOB["logs"][-200:]
        if progress is not None:
            _JOB["progress"] = max(0, min(100, progress))
        if step is not None:
            _JOB["step"] = step


def _run_k(cmd: list[str], cwd: Path | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd or ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WIN,
    )
    out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode, out


def start_kaggle_job(client: str, episode: str, script_text: str, clients_root: Path | None = None, username_override: str = "") -> dict[str, Any]:
    auth = get_kaggle_auth()
    if not auth["configured"]:
        return {"ok": False, "error": "Kaggle API token not configured yet. Save your Kaggle token first."}
    username = (username_override or auth["username"] or os.environ.get("KAGGLE_USERNAME", "")).strip()
    if not username:
        return {"ok": False, "error": "Kaggle username is required to create the private dataset & notebook."}

    with _JOB_LOCK:
        if _JOB["running"]:
            return {"ok": False, "error": "A Kaggle GPU job is already running."}
        _JOB.update({
            "running": True,
            "status": "running",
            "step": "Preparing",
            "progress": 5,
            "logs": [f"[{time.strftime('%H:%M:%S')}] Starting automated Kaggle GPU job for {client} / {episode}..."],
            "error": "",
            "client": safe_slug(client),
            "episode": safe_slug(episode, "episode_01"),
            "imported_clips": [],
        })

    c_root = (clients_root or CLIENTS_DIR).resolve()
    c_slug = safe_slug(client)
    ep_slug = safe_slug(episode, "episode_01")

    def _worker() -> None:
        try:
            k_exe = _find_kaggle_exe()
            if not k_exe:
                _log("Installing official `kaggle` CLI in background...", 8, "Installing Kaggle CLI")
                rc, out = _run_k([sys.executable, "-m", "pip", "install", "-q", "kaggle"])
                if rc != 0:
                    raise RuntimeError(f"Could not install kaggle CLI: {out[-300:]}")
                k_exe = _find_kaggle_exe()
                if not k_exe:
                    raise RuntimeError("kaggle CLI not found after install.")

            c_dir = c_root / c_slug
            av_dir = c_dir / "assets" / "avatar"
            nb_dir = av_dir / "notebooks" / ep_slug
            nb_dir.mkdir(parents=True, exist_ok=True)
            ds_stage = av_dir / "_kaggle_dataset_stage"
            if ds_stage.exists():
                shutil.rmtree(ds_stage)
            (ds_stage / "photos").mkdir(parents=True, exist_ok=True)
            (ds_stage / "voice").mkdir(parents=True, exist_ok=True)

            # Copy uploaded photos & voice into private dataset staging folder
            photo_count = 0
            voice_count = 0
            if (av_dir / "photos").exists():
                for f in (av_dir / "photos").iterdir():
                    if f.is_file():
                        shutil.copy2(f, ds_stage / "photos" / f.name)
                        photo_count += 1
            if (av_dir / "voice").exists():
                for f in (av_dir / "voice").iterdir():
                    if f.is_file():
                        shutil.copy2(f, ds_stage / "voice" / f.name)
                        voice_count += 1
            if photo_count == 0:
                raise RuntimeError("Upload at least 1 avatar photo before running Kaggle GPU.")
            _log(f"Staged {photo_count} photo(s) and {voice_count} voice sample(s).", 18, "Directing Script")

            # Build timeline + notebook targeting our private dataset
            ds_slug = _slug_k(f"ovs-avatar-{c_slug}")[:48]
            ds_ref = f"{username}/{ds_slug}"
            timeline = script_director.direct_script(script_text, c_slug, ep_slug)
            script_director.save_timeline(timeline, nb_dir)
            nb = notebook_builder.build_notebook(timeline, platform="kaggle")
            # Point notebook DATASET_DIR directly to the pushed private dataset
            for cell in nb["cells"]:
                if cell.get("cell_type") == "code":
                    cell["source"] = [
                        ln.replace("my-avatar-pack", ds_slug) for ln in cell["source"]
                    ]
            nb_path = nb_dir / f"ovs_avatar_{ep_slug}_kaggle.ipynb"
            nb_path.write_text(json.dumps(nb, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            _log(f"Generated notebook with {timeline['scene_count']} directed scene(s).", 28, "Uploading Private Dataset")

            # Push Private Kaggle Dataset
            ds_meta = {
                "title": f"OVS Avatar {c_slug}",
                "id": ds_ref,
                "licenses": [{"name": "other"}],
                "isPrivate": True,
            }
            (ds_stage / "dataset-metadata.json").write_text(json.dumps(ds_meta, indent=2), encoding="utf-8")
            rc, out = _run_k([k_exe, "datasets", "version", "-p", str(ds_stage), "-m", f"Auto update {ep_slug}", "--dir-mode", "zip"])
            if rc != 0:
                rc, out = _run_k([k_exe, "datasets", "create", "-p", str(ds_stage), "--dir-mode", "zip"])
                if rc != 0:
                    raise RuntimeError(f"Kaggle dataset upload failed: {out[-400:]}")
            _log(f"Private dataset synced: {ds_ref}", 48, "Pushing GPU Notebook")

            # Push Private GPU Kernel
            k_slug = _slug_k(f"ovs-avatar-{c_slug}-{ep_slug}")[:50]
            k_ref = f"{username}/{k_slug}"
            k_stage = av_dir / "_kaggle_kernel_stage"
            if k_stage.exists():
                shutil.rmtree(k_stage)
            k_stage.mkdir(parents=True, exist_ok=True)
            shutil.copy2(nb_path, k_stage / nb_path.name)
            k_meta = {
                "id": k_ref,
                "title": f"OVS Avatar {c_slug} {ep_slug}",
                "code_file": nb_path.name,
                "language": "python",
                "kernel_type": "notebook",
                "is_private": True,
                "enable_gpu": True,
                "enable_internet": True,
                "dataset_sources": [ds_ref],
                "competition_sources": [],
                "kernel_sources": [],
            }
            (k_stage / "kernel-metadata.json").write_text(json.dumps(k_meta, indent=2), encoding="utf-8")
            rc, out = _run_k([k_exe, "kernels", "push", "-p", str(k_stage)])
            if rc != 0:
                raise RuntimeError(f"Kaggle kernel push failed: {out[-400:]}")
            _log(f"GPU notebook running on Kaggle: {k_ref}", 62, "Running on Free T4 GPU")

            # Poll status up to ~20 min
            for attempt in range(80):
                time.sleep(15)
                rc, sout = _run_k([k_exe, "kernels", "status", k_ref])
                low = sout.lower()
                if "complete" in low:
                    _log("Kaggle GPU run finished! Downloading outputs...", 84, "Downloading Clips")
                    break
                if "error" in low or "cancel" in low:
                    raise RuntimeError(f"Kaggle kernel stopped: {sout[-300:]}")
                pct = min(82, 62 + attempt // 3)
                _log(f"Cloud GPU status: {sout.splitlines()[-1][:80] if sout else 'running'}", pct)
            else:
                raise RuntimeError("Timed out waiting for Kaggle kernel (check Kaggle notebook page).")

            # Download outputs & unzip MP4s straight into episode Raw folder
            out_dl = av_dir / "_kaggle_output"
            if out_dl.exists():
                shutil.rmtree(out_dl)
            out_dl.mkdir(parents=True, exist_ok=True)
            rc, dout = _run_k([k_exe, "kernels", "output", k_ref, "-p", str(out_dl)])
            if rc != 0:
                raise RuntimeError(f"Output download failed: {dout[-300:]}")

            raw_dest = c_dir / "01_raw_uploads" / ep_slug
            raw_dest.mkdir(parents=True, exist_ok=True)
            imported: list[str] = []
            for zp in out_dl.rglob("*.zip"):
                with zipfile.ZipFile(zp, "r") as zf:
                    for member in zf.namelist():
                        if member.lower().endswith((".mp4", ".mov", ".webm")):
                            fname = Path(member).name
                            target = raw_dest / fname
                            target.write_bytes(zf.read(member))
                            imported.append(fname)
            for mp in out_dl.rglob("*.mp4"):
                target = raw_dest / mp.name
                if not target.exists():
                    shutil.copy2(mp, target)
                    imported.append(mp.name)

            _log(f"Imported {len(imported)} clip(s) into Raw folder: {', '.join(imported) if imported else 'manifest only'}", 100, "Completed")
            with _JOB_LOCK:
                _JOB.update({"running": False, "status": "done", "progress": 100, "imported_clips": imported})
        except Exception as exc:
            _log(f"ERROR: {exc}", step="Error")
            with _JOB_LOCK:
                _JOB.update({"running": False, "status": "error", "error": str(exc)})

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "status": "started"}
