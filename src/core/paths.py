#!/usr/bin/env python3
"""
Canonical Clients-First Path Resolver for Open Video Studio (v3.3.0).
Single source of truth for ALL CLI tools and the Web Studio so every command
agrees on where client raw uploads, auto-workspace files, previews & deliveries live.

Canonical layout:
  clients/<client>/
    01_raw_uploads/<project>/
    assets/logos/
    02_auto_workspace/
      merged_rough_cuts/
      analysis_and_scripts/<project>/
      project_scenes/<project>/
      previews/
    03_final_deliveries/<project>/
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLIENTS_DIR = ROOT / "clients"
ASSETS_DIR = ROOT / "assets"
PRESETS_DIR = ROOT / "presets"


def safe_slug(name: str, fallback: str = "default_client") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", name.strip()).strip("_")
    return cleaned or fallback


@dataclass(frozen=True)
class ProjectPaths:
    client: str
    project: str
    client_dir: Path
    raw_dir: Path
    assets_dir: Path
    merged_dir: Path
    analysis_dir: Path
    scenes_dir: Path
    previews_dir: Path
    deliveries_dir: Path

    @property
    def merged_video(self) -> Path:
        return self.merged_dir / f"{self.project}_merged.mp4"

    @property
    def preview_video(self) -> Path:
        return self.previews_dir / f"{self.project}_preview.mp4"

    @property
    def polished_video(self) -> Path:
        return self.previews_dir / f"{self.project}_polished_preview.mp4"

    def ensure(self) -> "ProjectPaths":
        for d in (
            self.raw_dir,
            self.assets_dir / "logos",
            self.merged_dir,
            self.analysis_dir,
            self.scenes_dir,
            self.previews_dir,
            self.deliveries_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)
        return self


def list_clients() -> list[str]:
    if not CLIENTS_DIR.exists():
        return []
    return sorted(d.name for d in CLIENTS_DIR.iterdir() if d.is_dir() and not d.name.startswith("."))


def _infer_from_path(raw: Path) -> ProjectPaths | None:
    resolved = raw.resolve()
    parts = resolved.parts
    # Match .../clients/<client>/01_raw_uploads/<project>(/...)
    for i in range(len(parts) - 3):
        if parts[i].lower() == "clients" and parts[i + 2].lower() == "01_raw_uploads":
            client = safe_slug(parts[i + 1])
            project = safe_slug(parts[i + 3], "project_01")
            cdir = Path(*parts[: i + 2])
            return _build_for_client(cdir, client, project)
    # Match .../clients/<client>/02_auto_workspace/<bucket>/<project_or_file>
    for i in range(len(parts) - 3):
        if parts[i].lower() == "clients" and parts[i + 2].lower() == "02_auto_workspace":
            client = safe_slug(parts[i + 1])
            leaf = Path(parts[i + 4]).stem if len(parts) > i + 4 else Path(parts[i + 3]).stem
            project = safe_slug(leaf.replace("_merged", "").replace("_preview", ""), "project_01")
            cdir = Path(*parts[: i + 2])
            return _build_for_client(cdir, client, project)
    return None


def _build_for_client(cdir: Path, client: str, project: str) -> ProjectPaths:
    ws = cdir / "02_auto_workspace"
    return ProjectPaths(
        client=client,
        project=project,
        client_dir=cdir,
        raw_dir=cdir / "01_raw_uploads" / project,
        assets_dir=cdir / "assets",
        merged_dir=ws / "merged_rough_cuts",
        analysis_dir=ws / "analysis_and_scripts" / project,
        scenes_dir=ws / "project_scenes" / project,
        previews_dir=ws / "previews",
        deliveries_dir=cdir / "03_final_deliveries" / project,
    )


def resolve_project(target: str, client: str | None = None, must_exist: bool = False) -> ProjectPaths:
    """
    Resolve a project specified as:
      - Full/relative path (e.g. 'clients/acme/01_raw_uploads/promo_01' or 'D:/shoots/clip_batch')
      - '<client>/<project>' shorthand (e.g. 'acme/promo_01')
      - '<project>' with optional --client '<client>' (or auto-discovered in clients/*/01_raw_uploads/<project>)
    Never falls back to legacy root 01_raw_uploads/ or 03_analysis_and_scripts/.
    """
    raw_path = Path(target)
    if raw_path.exists() and (raw_path.is_dir() or raw_path.is_file()):
        inferred = _infer_from_path(raw_path)
        if inferred is not None:
            return inferred
        # External explicit folder path: store work inside a tidy sibling _ovs_workspace folder
        base_dir = raw_path.resolve() if raw_path.is_dir() else raw_path.resolve().parent
        proj = safe_slug(raw_path.name if raw_path.is_dir() else raw_path.stem, "project_01")
        ws = base_dir / "_ovs_workspace"
        return ProjectPaths(
            client="external",
            project=proj,
            client_dir=base_dir,
            raw_dir=base_dir,
            assets_dir=base_dir,
            merged_dir=ws / "merged_rough_cuts",
            analysis_dir=ws / "analysis_and_scripts" / proj,
            scenes_dir=ws / "project_scenes" / proj,
            previews_dir=ws / "previews",
            deliveries_dir=ws / "final_deliveries" / proj,
        )

    # Shorthand "client/project"
    if not client and ("/" in target or "\\" in target):
        segs = [s for s in re.split(r"[/\\]+", target) if s]
        if len(segs) == 2:
            client, target = segs[0], segs[1]

    proj_slug = safe_slug(target, "project_01")
    if client:
        c_slug = safe_slug(client)
        paths = _build_for_client(CLIENTS_DIR / c_slug, c_slug, proj_slug)
        if must_exist and not paths.raw_dir.exists():
            raise FileNotFoundError(f"Project raw folder not found: {paths.raw_dir}")
        return paths

    # Auto-discover across clients/*/01_raw_uploads/<project>
    matches: list[ProjectPaths] = []
    if CLIENTS_DIR.exists():
        for cdir in sorted(d for d in CLIENTS_DIR.iterdir() if d.is_dir()):
            cand = cdir / "01_raw_uploads" / proj_slug
            if cand.exists():
                matches.append(_build_for_client(cdir, cdir.name, proj_slug))
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(m.client for m in matches)
        raise ValueError(f"Project '{proj_slug}' exists in multiple clients ({names}). Pass --client <slug>.")

    if must_exist:
        raise FileNotFoundError(
            f"Project '{target}' not found under clients/*/01_raw_uploads/. "
            f"Pass --client <slug> or a full folder path."
        )
    # Default new project under clients/default_client/
    c_slug = "default_client"
    return _build_for_client(CLIENTS_DIR / c_slug, c_slug, proj_slug)


def resolve_analysis_file(target: str, filename: str, client: str | None = None) -> Path:
    """Locate an analysis file (e.g. analysis_report.json) inside clients/<c>/02_auto_workspace/."""
    p = Path(target)
    if p.exists() and p.is_file():
        return p
    proj = resolve_project(target, client=client, must_exist=False)
    cand = proj.analysis_dir / filename
    if cand.exists():
        return cand
    # Search across all clients' analysis folders by project slug
    slug = safe_slug(target, "project_01")
    if CLIENTS_DIR.exists():
        for cdir in sorted(d for d in CLIENTS_DIR.iterdir() if d.is_dir()):
            alt = cdir / "02_auto_workspace" / "analysis_and_scripts" / slug / filename
            if alt.exists():
                return alt
    return cand
