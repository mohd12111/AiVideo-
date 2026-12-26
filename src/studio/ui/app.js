/* Open Video Studio v5.1.0 — Light-Mode Studio SPA (Clients, Episodes, Real Video Thumbnails, 51 Modules) */
const isFile = location.protocol === "file:";
const API = isFile ? "http://127.0.0.1:8765" : "";
let LIVE = false;
let META = { clients: [], client_cards: [], client_projects: {}, luts: [], blueprints: [], deps: { core: true } };
let ACTIVE_CLIENT = "";
let ACTIVE_PROJECT = "";
let ACTIVE_CAT = "All";
let EP_FILTER = "all";
let CH_TAB = "videos";
let CH_EP = "";
let CH_FOLDER = "";
let FILE_SEARCH = "";
let FILE_SORT = "name";
let SELECTED_RELS = new Set();
let PLAYER_REL = "";
let PLAYER_TITLE = "";
let PLAYER_USE_PROXY = false;
let MODAL_TARGET = null;
let DELETE_BATCH = [];
let LAST_DONE = new Set();

const fmtDur = (sec) => {
  const s = Math.max(0, Math.round(Number(sec || 0)));
  if (!s) return "";
  const m = Math.floor(s / 60), r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
};
const _metaBadge = (item) => {
  const m = item.meta; if (!m) return "";
  const parts = [];
  if (m.res_label) parts.push(m.res_label);
  if (m.fps) parts.push(`${m.fps}p`);
  if (m.duration) parts.push(fmtDur(m.duration));
  return parts.join(" · ");
};

const FOLDER_SVG = '<svg class="ico" viewBox="0 0 24 24"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>';
const FOLDER_SM = '<svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>';
const FOLDER_META = {
  raw:     { label: "Raw Files",           badge: "RAW",     cls: "raw",     openWhich: "raw",     sub: (ep) => `01_raw_uploads/${ep}/` },
  cuts:    { label: "Cuts",                badge: "CUT",     cls: "cuts",    openWhich: "cuts",    sub: (ep) => `02_auto_workspace/merged_rough_cuts/${ep}/` },
  preview: { label: "Preview (Watermark)", badge: "PREVIEW", cls: "preview", openWhich: "preview", sub: (ep) => `02_auto_workspace/previews/${ep}/` },
  final:   { label: "Final Export",        badge: "FINAL",   cls: "final",   openWhich: "final",   sub: (ep) => `03_final_deliveries/${ep}/` },
};

const val = (id) => (document.getElementById(id)?.value || "").trim();
const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtSize = (b) => b >= 1e9 ? (b / 1e9).toFixed(2) + " GB" : (b >= 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1e3)) + " KB");
const thumbUrl = (rel) => `${API}/api/thumb?path=${encodeURIComponent(rel)}`;
const mediaUrl = (rel) => `${API}/api/media?path=${encodeURIComponent(rel)}`;

/* Theme (Light default, persisted) */
function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("ovs_theme", t);
  const ico = document.getElementById("themeIcon");
  if (ico) ico.innerHTML = t === "dark"
    ? '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/>'
    : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
}
function toggleTheme() { applyTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"); }
applyTheme(localStorage.getItem("ovs_theme") || "light");

/* Collapsible Job Queue Panel (persisted) */
function applyJobsMin(min) {
  const ws = document.querySelector(".workspace");
  if (ws) ws.classList.toggle("jobs-min", Boolean(min));
  const btn = document.getElementById("jobsToggleBtn");
  if (btn) btn.setAttribute("aria-pressed", min ? "false" : "true");
  localStorage.setItem("ovs_jobs_min", min ? "1" : "0");
}
function toggleJobsPanel(forceMin) {
  const ws = document.querySelector(".workspace");
  if (!ws) return;
  const next = typeof forceMin === "boolean" ? forceMin : !ws.classList.contains("jobs-min");
  applyJobsMin(next);
}
applyJobsMin(localStorage.getItem("ovs_jobs_min") === "1");

function toast(msg, ms = 3200) {
  const el = document.getElementById("toast");
  el.textContent = msg; el.classList.remove("hide");
  clearTimeout(window._tt);
  window._tt = setTimeout(() => el.classList.add("hide"), ms);
}
function copyCmd(txt) { navigator.clipboard?.writeText(txt); toast("Copied: " + txt); }
function openModal(id) {
  document.getElementById(id).classList.remove("hide");
  if (id === "modalNewEpisode") fillSelect("meClient", META.clients || [], (x) => x, (x) => x, ACTIVE_CLIENT);
  if (id === "modalNewClient" && !MC_EDITING) resetNewClientWizard();
}
function closeModal(id) { document.getElementById(id).classList.add("hide"); }
function closePlayer() {
  const box = document.getElementById("playerBox");
  const v = box.querySelector("video");
  if (v) { v.pause(); v.src = ""; }
  box.innerHTML = "";
  PLAYER_REL = "";
  PLAYER_USE_PROXY = false;
  closeModal("modalPlayer");
}

function switchView(name) {
  if (name === "home" || ["edit", "creative", "audio", "quality", "ads", "deliver"].includes(name)) name = "clients";
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hide", v.id !== `view-${name}`));
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  if (name === "library") renderEpisodes();
  if (name === "dashboard") renderDashboard();
  if (name === "clients") renderClients();
  if (name === "media") renderInspectGrid();
  if (name === "modules") renderModules();
  if (name === "system") loadSystemStatus();
}
document.querySelectorAll(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));

function setConn(ok) {
  LIVE = ok;
  document.getElementById("connPill").className = "pill " + (ok ? "live" : "offline");
  document.getElementById("connText").textContent = ok ? "Live Studio" : "Offline Preview";
  document.getElementById("offlineBanner").classList.toggle("hide", ok);
}

async function apiFetch(path, opts = {}) {
  const r = await fetch(API + path, opts);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  return d;
}

function fillSelect(id, items, labelFn = (x) => x, valFn = (x) => x, chosen = "") {
  const el = document.getElementById(id); if (!el) return;
  el.innerHTML = items.map((x) => `<option value="${esc(valFn(x))}">${esc(labelFn(x))}</option>`).join("");
  if (chosen && items.some((x) => valFn(x) === chosen)) el.value = chosen;
}

async function loadMeta() {
  try {
    META = await apiFetch("/api/meta");
    setConn(true);
    if (!ACTIVE_CLIENT || !(META.clients || []).includes(ACTIVE_CLIENT)) ACTIVE_CLIENT = (META.clients || [])[0] || "";
    const eps = (META.client_projects || {})[ACTIVE_CLIENT] || [];
    if (!ACTIVE_PROJECT || !eps.some((e) => e.name === ACTIVE_PROJECT)) ACTIVE_PROJECT = eps[0]?.name || "";

    fillSelect("libClientFilter", ["__all__"].concat(META.clients || []), (x) => x === "__all__" ? "All Clients" : x, (x) => x, ACTIVE_CLIENT || "__all__");
    _populateUploadSelectors();

    const cards = META.client_cards || [];
    document.getElementById("navClientsCount").textContent = String(cards.length);
    document.getElementById("kpiClients").textContent = String(cards.length);
    document.getElementById("kpiEpisodes").textContent = String(cards.reduce((a, c) => a + c.episode_count, 0));
    document.getElementById("kpiRaw").textContent = String(cards.reduce((a, c) => a + c.raw_video_count, 0));
    document.getElementById("kpiEdited").textContent = String(cards.reduce((a, c) => a + c.edited_video_count, 0));
    document.getElementById("dropHint").textContent = `Saves straight into clients/${ACTIVE_CLIENT}/01_raw_uploads/${ACTIVE_PROJECT || "episode_01"}/`;

    renderDashboard();
    renderClients();
    renderEpisodes();
    renderInspectGrid();
    renderProofsAndThumbs();
    renderModules();
    if (!document.getElementById("view-client-hub").classList.contains("hide")) renderClientHub();
  } catch {
    setConn(false);
    renderDashboard();
    renderClients();
    renderEpisodes();
    renderModules();
  }
}

function onSelectClient(slug) {
  if (slug === "__all__") { renderEpisodes(true); return; }
  ACTIVE_CLIENT = slug;
  const eps = (META.client_projects || {})[slug] || [];
  ACTIVE_PROJECT = eps[0]?.name || "";
  document.getElementById("dropHint").textContent = `Saves straight into clients/${ACTIVE_CLIENT}/01_raw_uploads/${ACTIVE_PROJECT || "episode_01"}/`;
  renderEpisodes();
  renderInspectGrid();
  renderProofsAndThumbs();
}
function onSelectProject(ep) {
  ACTIVE_PROJECT = ep;
  document.getElementById("dropHint").textContent = `Saves straight into clients/${ACTIVE_CLIENT}/01_raw_uploads/${ACTIVE_PROJECT || "episode_01"}/`;
  renderInspectGrid();
  renderProofsAndThumbs();
}
function openClientEpisodes(slug, epName = "", folderKey = "") {
  onSelectClient(slug);
  document.getElementById("libClientFilter").value = slug;
  CH_TAB = "videos";
  CH_EP = epName;
  CH_FOLDER = epName ? folderKey : "";
  if (epName) {
    ACTIVE_PROJECT = epName;
  }
  renderClientHub();
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hide", v.id !== "view-client-hub"));
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === "clients"));
}
function backToEpisodes() {
  CH_EP = "";
  CH_FOLDER = "";
  CH_TAB = "videos";
  renderClientHub();
}
function openEpisodeFolder(epName) {
  onSelectProject(epName);
  CH_EP = epName;
  CH_FOLDER = "";
  CH_TAB = "videos";
  SELECTED_RELS.clear();
  FILE_SEARCH = "";
  renderClientHub();
}
function openSubFolder(folderKey) {
  if (!CH_EP) return;
  CH_FOLDER = folderKey;
  CH_TAB = "videos";
  SELECTED_RELS.clear();
  FILE_SEARCH = "";
  renderClientHub();
}
function backToEpisodeFolders() {
  CH_FOLDER = "";
  CH_TAB = "videos";
  SELECTED_RELS.clear();
  FILE_SEARCH = "";
  renderClientHub();
}
function openAddVideoModal(slug, ep, bucket = "raw") {
  if (!LIVE) { toast("Double-click Open Video Studio on Desktop to start backend first."); return; }
  if (slug) onSelectClient(slug);
  _populateUploadSelectors(slug || ACTIVE_CLIENT, ep || ACTIVE_PROJECT || "episode_01", bucket || "raw");
  openModal("modalQuickUpload");
}
function _slugify(s) {
  return String(s || "").trim().toLowerCase().replace(/[^a-z0-9_\-]+/g, "_").replace(/^_+|_+$/g, "");
}
function _bucketSubPath(bucket, ep) {
  if (bucket === "cuts") return `02_auto_workspace/merged_rough_cuts/${ep}/`;
  if (bucket === "preview") return `02_auto_workspace/previews/${ep}/`;
  if (bucket === "final") return `03_final_deliveries/${ep}/`;
  return `01_raw_uploads/${ep}/`;
}
function _populateUploadSelectors(cli = ACTIVE_CLIENT, ep = ACTIVE_PROJECT, bucket = "raw") {
  const clientOpts = (META.clients || []).concat(["__new__"]);
  const lbl = (x) => x === "__new__" ? "+ Create New Client..." : x;
  fillSelect("quClient", clientOpts, lbl, (x) => x, cli || (META.clients || [])[0] || "__new__");
  fillSelect("upClientSel", clientOpts, lbl, (x) => x, cli || (META.clients || [])[0] || "__new__");
  if (document.getElementById("quEpisode")) document.getElementById("quEpisode").value = ep || "episode_01";
  if (document.getElementById("upEpisode")) document.getElementById("upEpisode").value = ep || "episode_01";
  if (document.getElementById("quBucket")) document.getElementById("quBucket").value = bucket || "raw";
  if (document.getElementById("upBucket")) document.getElementById("upBucket").value = bucket || "raw";
  onUploadClientChange("qu", true);
  onUploadClientChange("up", true);
}
function onUploadClientChange(prefix, keepEp = false) {
  const selId = prefix === "qu" ? "quClient" : "upClientSel";
  const newId = prefix === "qu" ? "quNewClient" : "upNewClient";
  const epId = prefix === "qu" ? "quEpisode" : "upEpisode";
  const listId = prefix === "qu" ? "quEpList" : "upEpList";
  const cVal = val(selId);
  const isNew = cVal === "__new__";
  const newEl = document.getElementById(newId);
  if (newEl) newEl.classList.toggle("hide", !isNew);
  const eps = isNew ? [] : ((META.client_projects || {})[cVal] || []);
  const dl = document.getElementById(listId);
  if (dl) dl.innerHTML = eps.map((e) => `<option value="${esc(e.name)}"></option>`).join("");
  if (!keepEp) {
    const epEl = document.getElementById(epId);
    if (epEl) epEl.value = eps[0]?.name || "episode_01";
  }
  updateUploadHints();
}
function syncQuEpisodes() { onUploadClientChange("qu"); }
function updateUploadHints() {
  const resolveTxt = (selId, newId, epId, bId) => {
    const rawC = val(selId) === "__new__" ? (_slugify(val(newId)) || "<new_client>") : (val(selId) || "<client>");
    const ep = _slugify(val(epId)) || "episode_01";
    const b = val(bId) || "raw";
    return `Saves straight into clients/${rawC}/${_bucketSubPath(b, ep)}`;
  };
  const d1 = document.getElementById("dropHint");
  if (d1) d1.textContent = resolveTxt("upClientSel", "upNewClient", "upEpisode", "upBucket");
  const d2 = document.getElementById("quDropHint");
  if (d2) d2.textContent = resolveTxt("quClient", "quNewClient", "quEpisode", "quBucket");
}
async function _ensureUploadTarget(prefix) {
  const selId = prefix === "qu" ? "quClient" : "upClientSel";
  const newId = prefix === "qu" ? "quNewClient" : "upNewClient";
  const epId = prefix === "qu" ? "quEpisode" : "upEpisode";
  const bId = prefix === "qu" ? "quBucket" : "upBucket";
  let cli = val(selId);
  if (cli === "__new__") {
    const name = val(newId);
    const slug = _slugify(name);
    if (!slug) { throw new Error("Enter a new client name first."); }
    await apiFetch("/api/client/init", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: slug, name: name || slug, preset: "general_clean", accent: "#2563eb" }),
    });
    cli = slug;
  }
  const ep = _slugify(val(epId)) || "episode_01";
  const bucket = val(bId) || "raw";
  await apiFetch("/api/project/init", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client: cli, folder: ep }),
  });
  return { cli, ep, bucket };
}

/* All-in-One Client Hub (stay inside this client tab for Videos, Edit, Ads, Creative, Audio & Thumbs!) */
function setClientTab() {}
function _epBuckets(ep) {
  return {
    raw: ep.files || [],
    cuts: ep.cuts || [],
    preview: ep.previews || [],
    final: ep.outputs || [],
  };
}
function _sumBytes(list) {
  return (list || []).reduce((a, x) => a + (x.size || 0), 0);
}
function _folderPreviewHtml(posterRel, glyphCls, badgeTxt, badgeCls, countTxt) {
  if (posterRel) {
    return `<div class="folder-preview">
      <img src="${thumbUrl(posterRel)}" loading="lazy" alt="${esc(badgeTxt)}" />
      <span class="folder-badge ${badgeCls}">${FOLDER_SM} ${esc(badgeTxt)}</span>
      <span class="folder-count-chip">${esc(countTxt)}</span>
    </div>`;
  }
  return `<div class="folder-preview empty-prev">
    <div class="folder-glyph ${glyphCls}">${FOLDER_SVG}</div>
    <span class="folder-badge ${badgeCls}">${FOLDER_SM} ${esc(badgeTxt)}</span>
    <span class="folder-count-chip">${esc(countTxt)}</span>
  </div>`;
}

function renderClientHub() {
  const card = (META.client_cards || []).find((c) => c.slug === ACTIVE_CLIENT);
  if (!card) return;
  const logoEl = document.getElementById("chLogo");
  logoEl.style.background = card.accent || "#2563eb";
  logoEl.innerHTML = card.logo_rel ? `<img src="${mediaUrl(card.logo_rel)}" alt="" />` : esc((card.name || "C").slice(0, 2).toUpperCase());
  document.getElementById("chName").textContent = card.name;
  document.getElementById("chStats").textContent = `${card.episode_count} episode${card.episode_count===1?'':'s'} · ${card.raw_video_count} raw · ${card.edited_video_count} final`;
  const pp = document.getElementById("chPresetPill");
  if (pp) pp.textContent = (card.preset || "general_clean").replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
  const sp = document.getElementById("chStylePill");
  const hasSt = Boolean(card.learned_style?.has_style);
  if (sp) sp.classList.toggle("hide", !hasSt);
  const sBtn = document.getElementById("chStyleBtn");
  if (sBtn) sBtn.classList.toggle("style-active", hasSt);
  const eps = (META.client_projects || {})[ACTIVE_CLIENT] || [];
  if (CH_EP && !eps.some((e) => e.name === CH_EP)) { CH_EP = ""; CH_FOLDER = ""; }
  const epSelect = document.getElementById("chEpSelect");
  if (epSelect) {
    epSelect.innerHTML = `<option value="">All Episode Folders (${eps.length})</option>` + eps.map((e) => `<option value="${esc(e.name)}">${esc(e.name)}</option>`).join("");
    epSelect.value = CH_EP || "";
  }
  renderClientVideosExplorer(card, eps);
}

function renderClientVideosExplorer(card, eps) {
  const crumbEl = document.getElementById("chBreadcrumb");
  const bodyEl = document.getElementById("chVideosBody");

  // Level 2: Show ALL Episode Folders for this client
  if (!CH_EP) {
    crumbEl.innerHTML = `
      <div class="crumb-trail">
        <button class="crumb-btn" onclick="switchView('clients')">All Clients</button>
        <span class="crumb-sep">/</span>
        <span class="crumb-btn current">${FOLDER_SM} ${esc(card.name)} (${eps.length} episode${eps.length===1?'':'s'})</span>
      </div>
      <div class="btn-row">
        <button class="btn sec sm" onclick="openFolder('client')">Open Client Folder</button>
        <button class="btn sm" onclick="openModal('modalNewEpisode')">+ New Episode</button>
      </div>`;

    if (!eps.length) {
      bodyEl.innerHTML = `<div class="empty"><h3>No episode folders yet for ${esc(card.name)}</h3><p style="margin-bottom:12px">Create your first episode folder to separate Raw Videos and Edited Videos.</p><button class="btn" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','episode_01')">+ Add First Video</button></div>`;
      return;
    }

    bodyEl.innerHTML = `<div class="folder-section-title"><span>Episode Folders</span><span>Click an episode to view Raw &amp; Edited folders</span></div>
      <div class="folders-grid">${eps.map((ep) => {
        const b = _epBuckets(ep);
        const total = b.raw.length + b.cuts.length + b.preview.length + b.final.length;
        return `<div class="folder-card" onclick="openEpisodeFolder('${esc(ep.name)}')" ondragover="folderDragOver(event)" ondragleave="folderDragLeave(event)" ondrop="folderDropUpload(event,'${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','raw')">
          ${_folderPreviewHtml(ep.poster_rel, "ep", "EPISODE", "ep", `${total} item${total===1?'':'s'}`)}
          <div class="folder-body">
            <div class="folder-title-row">
              <div class="folder-title" title="${esc(ep.name)}">${esc(ep.name)}</div>
            </div>
            <div class="meta-pills">
              <span class="mpill raw">${b.raw.length} raw</span>
              <span class="mpill cuts">${b.cuts.length} cut${b.cuts.length===1?'':'s'}</span>
              <span class="mpill preview">${b.preview.length} prev</span>
              <span class="mpill final">${b.final.length} final</span>
            </div>
            <div class="folder-foot">
              <button class="btn f-open" onclick="event.stopPropagation();openEpisodeFolder('${esc(ep.name)}')"><svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg> Open Episode</button>
              <button class="btn sec f-upload" onclick="event.stopPropagation();openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','raw')"><svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg> Add Raw</button>
            </div>
          </div>
        </div>`;
      }).join("")}</div>`;
    return;
  }

  const ep = eps.find((e) => e.name === CH_EP);
  if (!ep) { CH_EP = ""; CH_FOLDER = ""; renderClientVideosExplorer(card, eps); return; }
  const b = _epBuckets(ep);

  // Level 3: Inside Episode -> 4 Focused Folders: Raw Files, Cuts, Preview (Watermark), Final Export
  const allOutVids = [...b.cuts, ...b.preview, ...b.final].filter((x) => x.kind === "video");
  if (!CH_FOLDER) {
    crumbEl.innerHTML = `
      <div class="crumb-trail">
        <button class="crumb-btn" onclick="switchView('clients')">All Clients</button>
        <span class="crumb-sep">/</span>
        <button class="crumb-btn" onclick="backToEpisodes()">${esc(card.name)}</button>
        <span class="crumb-sep">/</span>
        <span class="crumb-btn current">${FOLDER_SM} ${esc(ep.name)}</span>
      </div>
      <div class="btn-row">
        <button class="btn sec sm" onclick="backToEpisodes()">← All Episodes</button>
        ${b.raw.some((x)=>x.kind==='video') && allOutVids.length ? `<button class="btn sec sm" onclick="openCompareModal('${esc(ep.name)}')">Compare</button>` : ""}
        <button class="btn sm" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','raw')">+ Upload Raw</button>
      </div>`;

    const defs = [
      { key: "raw",     items: b.raw,     desc: "Upload unedited camera clips, photos, audio & briefs. Then Score, Merge, or Start Edit." },
      { key: "cuts",    items: b.cuts,    desc: "Auto rough cuts, scene splits, noise cleanup, B-roll & merged 1→2→3 sequences." },
      { key: "preview", items: b.preview, desc: "Draft review copy with watermark. Watch it, then click Final It or Changes." },
      { key: "final",   items: b.final,   desc: "Clean unwatermarked 4K/native export + thumbnail, score, style & full log." },
    ];
    bodyEl.innerHTML = `${_wfStripHtml(b, "")}<div class="folder-section-title"><span>Folders inside ${esc(ep.name)}</span><span>Follow steps 1 → 4</span></div>
      <div class="folders-grid">${defs.map((d) => {
        const m = FOLDER_META[d.key];
        const firstVisual = d.items.find((x) => x.kind === "video" || x.kind === "image");
        const sz = _sumBytes(d.items);
        return `<div class="folder-card" onclick="openSubFolder('${d.key}')" ondragover="folderDragOver(event)" ondragleave="folderDragLeave(event)" ondrop="folderDropUpload(event,'${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','${d.key}')">
          ${_folderPreviewHtml(firstVisual ? firstVisual.rel : "", m.cls, m.badge, m.cls, `${d.items.length} file${d.items.length===1?'':'s'}`)}
          <div class="folder-body">
            <div class="folder-title-row">
              <div class="folder-title">${esc(m.label)}</div>
              ${d.items.length ? `<span class="mono" style="font-size:11px;color:var(--subtle)">${fmtSize(sz)}</span>` : ""}
            </div>
            <div class="folder-path mono">${esc(m.sub(ep.name))}</div>
            <div style="font-size:12px;color:var(--muted)">${esc(d.desc)}</div>
            <div class="folder-foot">
              <button class="btn f-open" onclick="event.stopPropagation();openSubFolder('${d.key}')"><svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg> Open</button>
              <button class="btn sec f-upload" onclick="event.stopPropagation();openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','${d.key}')"><svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg> Upload</button>
              <button class="f-pc" title="Open folder in File Explorer" aria-label="Open folder in File Explorer" onclick="event.stopPropagation();ACTIVE_PROJECT='${esc(ep.name)}';openFolder('${m.openWhich}')"><svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg></button>
            </div>
          </div>
        </div>`;
      }).join("")}</div>`;
    return;
  }

  // Level 4: Inside a specific folder (Raw Files / Cuts / Preview / Final Export)
  const m = FOLDER_META[CH_FOLDER] || FOLDER_META.raw;
  let items = (b[CH_FOLDER] || []).slice();
  const hasMultipleVersions = CH_FOLDER !== "raw" && items.some((x) => x.kind === "video" && x.is_latest === false);
  if (LATEST_ONLY_VERSIONS && hasMultipleVersions) {
    items = items.filter((x) => x.kind !== "video" || x.is_latest !== false);
  }
  if (FILE_SEARCH) {
    const q = FILE_SEARCH.toLowerCase();
    items = items.filter((x) => x.name.toLowerCase().includes(q));
  }
  if (FILE_SORT === "newest") items.sort((a, z) => (z.mtime || 0) - (a.mtime || 0));
  else if (FILE_SORT === "size") items.sort((a, z) => (z.size || 0) - (a.size || 0));
  else if (FILE_SORT === "res") items.sort((a, z) => ((z.meta?.width || 0) * (z.meta?.height || 0)) - ((a.meta?.width || 0) * (a.meta?.height || 0)));
  else items.sort((a, z) => a.name.localeCompare(z.name, undefined, { numeric: true }));

  const selList = [...SELECTED_RELS].filter((r) => items.some((x) => x.rel === r));
  crumbEl.innerHTML = `
    <div class="crumb-trail">
      <button class="crumb-btn" onclick="switchView('clients')">All Clients</button>
      <span class="crumb-sep">/</span>
      <button class="crumb-btn" onclick="backToEpisodes()">${esc(card.name)}</button>
      <span class="crumb-sep">/</span>
      <button class="crumb-btn" onclick="backToEpisodeFolders()">${esc(ep.name)}</button>
      <span class="crumb-sep">/</span>
      <span class="crumb-btn current">${FOLDER_SM} ${esc(m.label)} (${items.length})</span>
    </div>
    <div class="btn-row">
      <button class="btn sec sm" onclick="backToEpisodeFolders()">← Back to Folders</button>
      ${b.raw.some((x)=>x.kind==='video') && allOutVids.length ? `<button class="btn sec sm" onclick="openCompareModal('${esc(ep.name)}')">Compare</button>` : ""}
      <button class="btn sec sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';openFolder('${m.openWhich}')">Open PC Folder</button>
      <button class="btn sm" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','${CH_FOLDER}')">+ Upload to ${esc(m.badge)}</button>
    </div>`;

  const dropStrip = `<div class="drop-strip" ondragover="folderDragOver(event)" ondragleave="folderDragLeave(event)" ondrop="folderDropUpload(event,'${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','${CH_FOLDER}')" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}','${CH_FOLDER}')">Drop files right here (or click to browse) — saves straight to <b>${esc(m.sub(ep.name))}</b></div>`;

  const toolbar = `<div class="folder-toolbar">
    <input id="chFileSearchInput" placeholder="Filter files..." value="${esc(FILE_SEARCH)}" oninput="FILE_SEARCH=this.value;const pos=this.selectionStart;renderClientHub();const ni=document.getElementById('chFileSearchInput');if(ni){ni.focus();ni.setSelectionRange(pos,pos);}" />
    <select onchange="FILE_SORT=this.value;renderClientHub()">
      <option value="name" ${FILE_SORT==='name'?'selected':''}>Sort: Name (1→2→3)</option>
      <option value="newest" ${FILE_SORT==='newest'?'selected':''}>Sort: Newest</option>
      <option value="size" ${FILE_SORT==='size'?'selected':''}>Sort: Largest</option>
      <option value="res" ${FILE_SORT==='res'?'selected':''}>Sort: Highest Res</option>
    </select>
    <div class="spacer"></div>
    ${hasMultipleVersions ? `<button class="chip sm-chip${LATEST_ONLY_VERSIONS ? ' active' : ''}" onclick="LATEST_ONLY_VERSIONS=!LATEST_ONLY_VERSIONS;renderClientHub()" title="Toggle showing only the newest v{N} per video">${LATEST_ONLY_VERSIONS ? 'Latest Only' : 'All Versions'}</button>` : ""}
    ${selList.length ? `<span class="badge ok">${selList.length} selected</span>` : ""}
    ${CH_FOLDER === "raw" && selList.length >= 2 ? `<button class="btn sm" onclick="mergeSelectedClips()">Merge → Cuts</button>` : ""}
    ${selList.length ? `<button class="btn danger sm" onclick="confirmDeleteBatch()">Trash Selected</button>` : ""}
    ${items.length ? `<button class="btn sec sm" onclick="toggleSelectAllVisible()">${selList.length === items.length && items.length ? 'Clear' : 'Select All'}</button>` : ""}
  </div>`;

  const wfHint = _wfGuideBannerHtml(CH_FOLDER);
  if (!items.length) {
    bodyEl.innerHTML = `${_wfStripHtml(b, CH_FOLDER)}${wfHint}${dropStrip}${FILE_SEARCH ? toolbar : ""}<div class="empty"><h3>${esc(m.label)} folder is empty</h3><p>Drop files above or click <b>+ Upload to ${esc(m.badge)}</b> to add files to <b>${esc(m.sub(ep.name))}</b>.</p></div>`;
    return;
  }

  bodyEl.innerHTML = `${_wfStripHtml(b, CH_FOLDER)}${wfHint}${dropStrip}${toolbar}
    <div class="folder-section-title"><span>${esc(m.label)} · ${items.length} file${items.length===1?'':'s'} · ${fmtSize(_sumBytes(items))}</span><span class="mono">${esc(m.sub(ep.name))}</span></div>
    <div class="media-grid">${items.map((f) => _mediaCardHtml(f, m.cls, m.badge, ACTIVE_CLIENT, ep.name, true)).join("")}</div>`;
}

async function runClientPipeline() {
  if (!LIVE) { toast("Backend offline"); return; }
  if (!ACTIVE_PROJECT) { toast("Create or select an episode first"); return; }
  try {
    const d = await apiFetch("/api/pipeline", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client: ACTIVE_CLIENT, folder: ACTIVE_PROJECT, title: val("chEpTitle"),
        story_style: val("chStoryStyle"), camera_mode: val("chCamMode"),
        resolution: val("chRes"), lut: val("chLut"), clarity: +val("chClarity") || 0.14,
        director_prompt: val("chPrompt"),
        auto_repair_audio: document.getElementById("chRepair").checked,
        fix_exposure: document.getElementById("chExposure").checked,
        actor_restore: document.getElementById("chRestore").checked,
        trim_silence: document.getElementById("chTrim").checked,
      }) });
    toast(`Started 8-Stage Pipeline for ${ACTIVE_CLIENT}/${ACTIVE_PROJECT} (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}
function _chAdPayload() {
  return {
    client: ACTIVE_CLIENT, folder: ACTIVE_PROJECT || "ad_campaign_01",
    business_name: val("chAdBiz"), blueprint: val("chAdBlueprint"),
    hook_a: val("chAdHookA"), hook_b: val("chAdHookB"), key_benefit: val("chAdBenefit"),
    offer: val("chAdOffer"), trust_fact: val("chAdTrust"), cta: val("chAdCta"),
    formats: val("chAdFormats"), variants: +val("chAdVars") || 2,
    allow_placeholders: document.getElementById("chAdPh").checked,
  };
}
async function previewClientAdCopy() {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/preview-ad-copy", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(_chAdPayload()) });
    const el = document.getElementById("chAdCopyOut"); el.textContent = JSON.stringify(d.copy, null, 2); el.classList.remove("hide");
    toast("Ad copy verified — zero fabricated claims");
  } catch (e) { toast(e.message, 5000); }
}
async function runClientAd() {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/run-ad", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(_chAdPayload()) });
    toast(`Queued 4K Ads for ${ACTIVE_CLIENT} (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 5000); }
}

/* Render 1: All Clients Grid (Real covers, logos, raw/edited counts) */
function renderClients() {
  const grid = document.getElementById("clientsGrid");
  if (!LIVE) {
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1"><h3>Start the local server to see all your clients &amp; thumbnails</h3><p style="margin-bottom:14px">Double-click <b>Start_Video_Studio.bat</b> or run <code>python ovs.py studio</code> to connect your real <code>clients/</code> folders.</p><button class="btn" onclick="copyCmd('python ovs.py studio')">Copy Start Command</button></div>`;
    return;
  }
  const cards = META.client_cards || [];
  if (!cards.length) {
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1"><h3>No clients yet</h3><p style="margin-bottom:12px">Create your first client folder to start uploading raw videos.</p><button class="btn" onclick="openModal('modalNewClient')">+ Create First Client</button></div>`;
    return;
  }
  grid.innerHTML = cards.map((c) => `
    <div class="client-card">
      <div class="client-cover" onclick="openClientEpisodes('${esc(c.slug)}')" style="cursor:pointer">
        ${c.cover_rel ? `<img src="${thumbUrl(c.cover_rel)}" loading="lazy" alt="${esc(c.name)}" />` : `<svg class="ico" style="width:42px;height:42px;opacity:.35" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="14" rx="2"/><circle cx="8" cy="9" r="2"/><path d="m21 15-5-5L5 21"/></svg>`}
        ${c.logo_rel ? `<div class="client-logo-chip"><img src="${mediaUrl(c.logo_rel)}" alt="logo" /></div>` : ""}
        <div class="client-accent-bar" style="background:${esc(c.accent || '#2563eb')}"></div>
      </div>
      <div class="client-body">
        <div class="client-name"><span>${esc(c.name)}</span><span class="swatch" style="background:${esc(c.accent || '#2563eb')}" title="${esc(c.accent)}"></span></div>
        <div class="meta-pills">
          <span class="mpill">${c.episode_count} episode${c.episode_count===1?'':'s'}</span>
          <span class="mpill raw">${c.raw_video_count} raw</span>
          <span class="mpill ed">${c.edited_video_count} edited</span>
          ${c.learned_style?.has_style ? `<span class="mpill style-on">Style Learned</span>` : ""}
        </div>
        <div class="btn-row" style="margin-top:auto">
          <button class="btn sm" onclick="openClientEpisodes('${esc(c.slug)}')">View Episodes</button>
          <button class="btn sec sm" onclick="openAddVideoModal('${esc(c.slug)}')">+ Add Video</button>
        </div>
      </div>
    </div>`).join("");
}

/* Render 2: Episodes & Thumbnails (RAW + EDITED + THUMBS) */
function setEpFilter(f, btn) {
  EP_FILTER = f;
  btn.parentElement.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
  btn.classList.add("active");
  renderEpisodes(document.getElementById("libClientFilter").value === "__all__");
}

function _mediaCardHtml(item, badgeCls, badgeTxt, epClient, epName, withActions = false) {
  const isVisual = item.kind === "video" || item.kind === "image";
  const imgSrc = isVisual ? thumbUrl(item.rel) : "";
  const mb = _metaBadge(item);
  const checked = SELECTED_RELS.has(item.rel);
  let primaryRow = "";
  const scPill = (item.kind === "video" && (item.scenes_count || 0) > 1)
    ? `<button class="btn ghost sm" style="flex:0 0 auto;padding:5px 7px;border:1px solid var(--border);color:var(--primary)" title="Inspect & play ${item.scenes_count} generated scenes" onclick="openScenesModal('${esc(item.rel)}','${esc(item.name)}')">${item.scenes_count} Scenes</button>`
    : "";
  if (withActions && item.kind === "video") {
    if (CH_FOLDER === "raw" || CH_FOLDER === "cuts") {
      primaryRow = `<div class="card-primary-row">
        <button class="btn sm" onclick="openStartEditModal('${esc(item.rel)}','${esc(item.name)}','${esc(epClient)}','${esc(epName)}',false)">Start Edit</button>
        ${scPill}
      </div>`;
    } else if (CH_FOLDER === "preview") {
      const prevPrompt = item.edit_meta?.prompt || "";
      primaryRow = `<div class="card-primary-row">
        <button class="btn ok-btn sm" onclick="openFinalizeModal('${esc(item.rel)}','${esc(epClient)}','${esc(epName)}')">Final It</button>
        <button class="btn warn-btn sm" onclick="openStartEditModal('${esc(item.rel)}','${esc(item.name)}','${esc(epClient)}','${esc(epName)}',true,'${esc(prevPrompt)}')">Changes</button>
        ${scPill}
      </div>`;
    } else if (CH_FOLDER === "final") {
      primaryRow = `<div class="card-primary-row">
        <button class="btn sec sm" onclick="openThumbsModal('${esc(item.rel)}','${esc(epClient)}','${esc(epName)}')">Thumbnail</button>
        <button class="btn warn-btn sm" style="flex:0 0 auto;padding:5px 8px" title="Shift back to Cuts or Preview if not final" onclick="openReopenModal('${esc(item.rel)}','${esc(item.name)}','${esc(epClient)}','${esc(epName)}')">Reopen</button>
        <button class="btn ghost sm" style="flex:0 0 auto;padding:5px 7px;border:1px solid var(--border)" title="Learn this video's style for future edits" onclick="learnStyleFromVideo('${esc(item.rel)}','${esc(epClient)}')">Style</button>
      </div>`;
    }
  }
  const actionsHtml = withActions ? `
    <div class="media-actions" style="flex-wrap:wrap;row-gap:4px">
      ${item.kind === "video" ? `<button class="act-btn" ${SCORING_RELS.has(item.rel) ? 'disabled' : ''} onclick="scoreOrOpenVideo('${esc(item.rel)}','${esc(item.name)}','${esc(epClient)}','${esc(epName)}')" title="Score video quality (0-100)">${SCORING_RELS.has(item.rel) ? 'Scoring…' : (item.score ? `${item.score.score_100}` : 'Score')}</button>` : ""}
      ${item.kind === "video" ? `<button class="act-btn" onclick="openInDesktopEditor('${esc(item.rel)}','audacity')" title="Open audio in Audacity 4.0">Audacity</button>` : ""}
      ${item.kind === "video" ? `<button class="act-btn" onclick="openInDesktopEditor('${esc(item.rel)}','kdenlive')" title="Open clip in Kdenlive">Kdenlive</button>` : ""}
      ${item.kind === "video" && CH_FOLDER !== "final" ? `<button class="act-btn" onclick="learnStyleFromVideo('${esc(item.rel)}','${esc(epClient)}')" title="Learn this video's style (color, captions, camera, transitions)">Style</button>` : ""}
      <button class="act-btn" onclick="openHistoryModal('${esc(item.rel)}','${esc(item.name)}')" title="View all changes made">${item.history_count ? `Log(${item.history_count})` : 'Log'}</button>
      <button class="act-btn" onclick="openRenameModal('${esc(item.rel)}','${esc(item.name)}')" title="Rename">Rename</button>
      <button class="act-btn" onclick="openMoveModal('${esc(item.rel)}','${esc(epClient)}','${esc(epName)}','${esc(CH_FOLDER||'raw')}')" title="Move">Move</button>
      <button class="act-btn del" style="margin-left:auto" onclick="confirmDeleteOne('${esc(item.rel)}','${esc(item.name)}')" title="Move to Trash">Trash</button>
    </div>` : "";
  const lastChgHtml = (withActions && item.last_change)
    ? `<div class="hist-last" onclick="openHistoryModal('${esc(item.rel)}','${esc(item.name)}')" title="${esc(item.last_change.detail)}">Last: ${esc(item.last_change.detail)}</div>`
    : "";
  const scBadge = item.score
    ? `<span class="score-chip ${_scoreCls(item.score.score_100)}" onclick="event.stopPropagation();openScoreModal('${esc(item.rel)}')" title="View 9-dimension score">${item.score.score_100}</span>`
    : "";
  const verBadge = (item.kind === "video" && item.version)
    ? `<span class="ver-chip${item.is_latest === false ? ' old' : ''}" title="${item.is_latest === false ? 'Older revision' : 'Latest revision'}">v${item.version}</span>`
    : "";
  return `
    <div class="media-card${checked ? ' selected' : ''}">
      <div class="thumb-wrap" onclick="openPlayer('${esc(item.rel)}','${esc(item.name)}')">
        ${imgSrc ? `<img src="${imgSrc}" loading="lazy" alt="${esc(item.name)}" />` : `<span class="mono" style="color:var(--subtle);font-size:12px">${esc(item.name.split('.').pop().toUpperCase())}</span>`}
        <span class="thumb-tag ${badgeCls}">${badgeTxt}</span>
        ${scBadge}
        ${verBadge}
        ${mb ? `<span class="thumb-meta">${esc(mb)}</span>` : ""}
        ${withActions ? `<input type="checkbox" class="card-sel" ${checked ? 'checked' : ''} onclick="event.stopPropagation();toggleSelectRel('${esc(item.rel)}',this.checked)" aria-label="Select ${esc(item.name)}" />` : ""}
        ${item.kind === "video" ? `<div class="play-overlay"><div class="play-circle"><svg class="ico" viewBox="0 0 24 24"><polygon points="7 4 20 12 7 20 7 4" fill="#fff" stroke="none"/></svg></div></div>` : ""}
      </div>
      <div class="media-info">
        <div class="media-name" title="${esc(item.name)}">${esc(item.name)}</div>
        <div class="media-sub"><span>${fmtSize(item.size)}</span><span class="mono">${esc(epClient)}</span></div>
        ${lastChgHtml}
        ${primaryRow}
        ${actionsHtml}
      </div>
    </div>`;
}

function renderEpisodes(showAll = false) {
  const box = document.getElementById("episodesContainer");
  if (!LIVE) {
    box.innerHTML = `<div class="empty"><h3>Backend Offline</h3><p>Start <b>Start_Video_Studio.bat</b> to browse live episode thumbnails.</p></div>`;
    return;
  }
  const filterVal = showAll ? "__all__" : (document.getElementById("libClientFilter").value || ACTIVE_CLIENT);
  const targets = filterVal === "__all__" ? (META.clients || []) : [filterVal];
  let html = "";
  for (const c of targets) {
    const eps = (META.client_projects || {})[c] || [];
    for (const ep of eps) {
      const cards = [];
      if (EP_FILTER === "all" || EP_FILTER === "raw") {
        for (const f of ep.files || []) if (f.kind === "video" || f.kind === "image") cards.push(_mediaCardHtml(f, "raw", "RAW", c, ep.name));
      }
      if (EP_FILTER === "all" || EP_FILTER === "edited") {
        for (const f of ep.outputs || []) if (f.kind === "video") cards.push(_mediaCardHtml(f, "ed", "EDITED", c, ep.name));
      }
      if (EP_FILTER === "all" || EP_FILTER === "thumb") {
        for (const f of ep.thumbs || []) cards.push(_mediaCardHtml(f, "th", "THUMB", c, ep.name));
      }
      html += `
      <div class="card">
        <div class="card-title">
          <span><strong>${esc(c)}</strong> / ${esc(ep.name)} &nbsp;·&nbsp; ${ep.raw_videos} raw · ${ep.edited_videos} edited · ${ep.thumb_count} thumbs</span>
          <div class="btn-row">
            <button class="btn sec sm" onclick="openAddVideoModal('${esc(c)}','${esc(ep.name)}')">+ Add Video</button>
            <button class="btn sm" onclick="openClientEpisodes('${esc(c)}','${esc(ep.name)}');setClientTab('produce')">Edit Episode</button>
          </div>
        </div>
          ${cards.length ? `<div class="media-grid">${cards.join("")}</div>` : `<div style="color:var(--subtle);font-size:13px">No matching media in this filter yet. Click <b>+ Add Video</b> to upload.</div>`}
        </div>`;
    }
  }
  box.innerHTML = html || `<div class="empty"><h3>No episodes yet</h3><p style="margin-bottom:12px">Create an episode to start adding raw footage.</p><button class="btn" onclick="openModal('modalNewEpisode')">+ New Episode</button></div>`;
}

function renderInspectGrid() {
  const box = document.getElementById("inspectGrid");
  const cur = ((META.client_projects || {})[ACTIVE_CLIENT] || []).find((e) => e.name === ACTIVE_PROJECT);
  if (!cur || !cur.files?.length) {
    box.innerHTML = `<div style="color:var(--subtle);font-size:13px;grid-column:1/-1">No clips yet in <b>clients/${esc(ACTIVE_CLIENT)}/01_raw_uploads/${esc(ACTIVE_PROJECT)}/</b>. Drop videos above!</div>`;
    return;
  }
  box.innerHTML = cur.files.map((f) => _mediaCardHtml(f, "raw", "RAW", ACTIVE_CLIENT, cur.name)).join("");
}

function renderProofsAndThumbs() {}

function inlinePreview(rel, targetId) {
  const box = document.getElementById(targetId); if (!box) return;
  box.innerHTML = `<img src="${mediaUrl(rel)}&t=${Date.now()}" alt="proof" />`;
}

function openPlayer(rel, title) {
  PLAYER_REL = rel;
  PLAYER_TITLE = title;
  PLAYER_USE_PROXY = false;
  document.getElementById("playerTitle").textContent = title;
  const low = rel.toLowerCase();
  const isVid = /\.(mp4|mov|mkv|webm|m4v)$/.test(low);
  document.getElementById("plScenesBtn").classList.toggle("hide", !isVid);
  document.getElementById("plProxyBtn").classList.toggle("hide", !isVid);
  document.getElementById("plSnapBtn").classList.toggle("hide", !isVid);
  document.getElementById("playerBar").classList.toggle("hide", !isVid);
  document.getElementById("plProxyBtn").textContent = "720p Proxy";
  document.getElementById("plDlBtn").href = `${mediaUrl(rel)}&download=1`;
  _renderPlayerMedia();
  openModal("modalPlayer");
}
function _renderPlayerMedia() {
  const box = document.getElementById("playerBox");
  const low = PLAYER_REL.toLowerCase();
  const url = PLAYER_USE_PROXY ? `${API}/api/proxy?path=${encodeURIComponent(PLAYER_REL)}` : `${mediaUrl(PLAYER_REL)}&t=${Date.now()}`;
  if (/\.(mp4|mov|mkv|webm|m4v)$/.test(low)) {
    box.innerHTML = `<video id="plVid" src="${url}" controls autoplay preload="metadata"></video>`;
  } else if (/\.(png|jpg|jpeg|webp)$/.test(low)) {
    box.innerHTML = `<img src="${url}" alt="${esc(PLAYER_TITLE)}" />`;
  } else if (/\.(wav|mp3|m4a)$/.test(low)) {
    box.innerHTML = `<audio src="${url}" controls autoplay style="width:90%"></audio>`;
  } else if (/\.(json|txt|md|csv|srt|ass|edl)$/.test(low)) {
    box.innerHTML = `<div class="text-viewer-wrap"><span style="color:#94a3b8;font-size:12px">Loading ${esc(PLAYER_TITLE)}...</span></div>`;
    fetch(url).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.text(); }).then((txt) => {
      let formatted = txt;
      if (low.endsWith(".json")) {
        try { formatted = JSON.stringify(JSON.parse(txt), null, 2); } catch {}
      }
      box.innerHTML = `<div class="text-viewer-wrap">
        <textarea id="plTextEditor" class="text-viewer-area" spellcheck="false"></textarea>
        <div class="btn-row" style="justify-content:space-between">
          <span style="font-size:11.5px;color:#94a3b8">${low.endsWith('.json') ? 'JSON validated automatically before saving' : 'Edit text directly and save'}</span>
          <div class="btn-row">
            <button class="btn sec sm" onclick="copyCmd(document.getElementById('plTextEditor').value)">Copy</button>
            <button class="btn sm" onclick="savePlayerTextFile()">Save Changes</button>
          </div>
        </div>
      </div>`;
      document.getElementById("plTextEditor").value = formatted;
    }).catch((err) => {
      box.innerHTML = `<div style="padding:24px;color:#f87171;font-size:13px">Could not load file: ${esc(err.message)}</div>`;
    });
  } else {
    box.innerHTML = `<a class="btn" href="${url}" download>Download File</a>`;
  }
}
async function savePlayerTextFile() {
  const ta = document.getElementById("plTextEditor");
  if (!ta || !PLAYER_REL) return;
  try {
    const d = await apiFetch("/api/file/save-text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: PLAYER_REL, content: ta.value }),
    });
    ta.value = d.content;
    toast(`Saved ${PLAYER_TITLE}!`);
    loadMeta();
  } catch (e) { toast(e.message, 4500); }
}
function togglePlayerProxy() {
  PLAYER_USE_PROXY = !PLAYER_USE_PROXY;
  document.getElementById("plProxyBtn").textContent = PLAYER_USE_PROXY ? "Original 4K" : "720p Proxy";
  if (PLAYER_USE_PROXY) toast("Preparing smooth 720p proxy...");
  _renderPlayerMedia();
}
function setPlayerSpeed(rate, btn) {
  const v = document.getElementById("plVid");
  if (v) v.playbackRate = rate;
  btn.parentElement.querySelectorAll(".sm-chip").forEach((c) => c.classList.remove("active"));
  btn.classList.add("active");
}
async function snapshotCurrentFrame() {
  const v = document.getElementById("plVid");
  if (!v || !PLAYER_REL) return;
  try {
    const d = await apiFetch("/api/snapshot", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: PLAYER_REL, time_sec: v.currentTime || 0, client: ACTIVE_CLIENT, folder: CH_EP || ACTIVE_PROJECT || "episode_01" }) });
    toast(`Saved thumbnail: ${d.name}`);
    loadMeta();
  } catch (e) { toast(e.message, 4500); }
}

/* Raw / v1 / v2 / Final Side-by-Side Compare + Diff Summary */
function openCompareModal(epName) {
  const eps = (META.client_projects || {})[ACTIVE_CLIENT] || [];
  const ep = eps.find((e) => e.name === epName); if (!ep) return;
  const raws = (ep.files || []).filter((x) => x.kind === "video").map((x) => ({ ...x, _grp: "RAW" }));
  const cuts = (ep.cuts || []).filter((x) => x.kind === "video").map((x) => ({ ...x, _grp: "CUT" }));
  const prevs = (ep.previews || []).filter((x) => x.kind === "video").map((x) => ({ ...x, _grp: "PREVIEW" }));
  const fins = (ep.outputs || []).filter((x) => x.kind === "video").map((x) => ({ ...x, _grp: "FINAL" }));
  const allA = [...raws, ...cuts, ...prevs, ...fins];
  const allB = [...fins, ...prevs, ...cuts, ...raws];
  fillSelect("cmpRawSel", allA, (x) => `[${x._grp}${x.version ? ' v'+x.version : ''}] ${x.name}`, (x) => x.rel);
  fillSelect("cmpEdSel", allB, (x) => `[${x._grp}${x.version ? ' v'+x.version : ''}] ${x.name}`, (x) => x.rel);
  loadCompareVideos();
  openModal("modalCompare");
}
async function loadCompareVideos() {
  const r = val("cmpRawSel"), e = val("cmpEdSel");
  document.getElementById("cmpRawVid").src = r ? `${mediaUrl(r)}` : "";
  document.getElementById("cmpEdVid").src = e ? `${mediaUrl(e)}` : "";
  const box = document.getElementById("cmpDiffBox");
  if (!box) return;
  if (!LIVE || !r || !e) { box.classList.add("hide"); return; }
  try {
    const d = await apiFetch(`/api/video/diff?a=${encodeURIComponent(r)}&b=${encodeURIComponent(e)}`);
    const a = d.a || {}, b = d.b || {};
    const rows = [
      ["Version", a.version ? `v${a.version}` : "Raw", b.version ? `v${b.version}` : "—"],
      ["Score", a.score_100 != null ? `${a.score_100}/100` : "—", b.score_100 != null ? `${b.score_100}/100${a.score_100 != null ? ` (${b.score_100-a.score_100 >= 0 ? '+' : ''}${b.score_100-a.score_100})` : ''}` : "—"],
      ["Scenes", a.scenes || "—", b.scenes || "—"],
      ["Captions", a.captions_style || "—", b.captions_style || "—"],
      ["Camera", a.camera_style || "—", b.camera_style || "—"],
      ["Transitions", a.transitions || "—", b.transitions || "—"],
      ["LUT", a.lut || "—", b.lut || "—"],
      ["Music", a.music || "—", b.music || "—"],
      ["Agentic", a.agent_passes ? `${a.agent_passes}p · critic ${a.vision_score ?? '?'}` : "—", b.agent_passes ? `${b.agent_passes}p · critic ${b.vision_score ?? '?'}` : "—"],
      ["Loudness", a.lufs != null ? `${a.lufs} LUFS` : "—", b.lufs != null ? `${b.lufs} LUFS` : "—"],
    ].filter(([, av, bv]) => av !== "—" || bv !== "—");
    box.innerHTML = `<div style="font-weight:800;font-size:12px">Version Diff Summary</div>
      <div class="cmp-diff-grid">
        <div class="cmp-diff-k">Setting</div><div class="cmp-diff-k">A: ${esc(a.name || '')}</div><div class="cmp-diff-k">B: ${esc(b.name || '')}</div>
        ${rows.map(([k, av, bv]) => `<div class="cmp-diff-k">${esc(k)}</div><div>${esc(String(av))}</div><div class="${String(av)!==String(bv)?'cmp-diff-changed':''}">${esc(String(bv))}</div>`).join("")}
      </div>`;
    box.classList.remove("hide");
  } catch { box.classList.add("hide"); }
}
function compareSyncPlay() {
  const rv = document.getElementById("cmpRawVid"), ev = document.getElementById("cmpEdVid");
  if (ev.paused) { rv.play().catch(()=>{}); ev.play().catch(()=>{}); }
  else { rv.pause(); ev.pause(); }
}
function compareReset() {
  const rv = document.getElementById("cmpRawVid"), ev = document.getElementById("cmpEdVid");
  rv.currentTime = 0; ev.currentTime = 0;
}
function closeCompare() {
  ["cmpRawVid", "cmpEdVid"].forEach((id) => { const v = document.getElementById(id); if (v) { v.pause(); v.src = ""; } });
  closeModal("modalCompare");
}

/* Direct Folder Drag-and-Drop Upload */
function folderDragOver(e) { e.preventDefault(); e.currentTarget.classList.add("drop-over", "over"); }
function folderDragLeave(e) { e.currentTarget.classList.remove("drop-over", "over"); }
async function folderDropUpload(e, cli, ep, bucket = "raw") {
  e.preventDefault(); e.currentTarget.classList.remove("drop-over", "over");
  if (!LIVE) { toast("Start backend first"); return; }
  const files = e.dataTransfer?.files; if (!files?.length) return;
  let ok = 0;
  toast(`Uploading ${files.length} file(s) to ${ep}/${bucket}...`);
  for (const f of files) {
    try { await uploadOne(f, cli, ep, bucket, "up"); ok++; }
    catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  if (ok) { toast(`Added ${ok} file(s) to ${ep}/${bucket}`); await loadMeta(); openClientEpisodes(cli, ep, bucket); }
}

async function makeWatermarkPreview(rel, cli, ep) {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/watermark-preview", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: rel, client: cli, folder: ep, text: "DRAFT - APPROVAL COPY" }) });
    toast(`Building watermark preview in background (${d.job_id})`);
    refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

/* Selection, Merge, Rename, Move & Recoverable Trash */
function toggleSelectRel(rel, on) { if (on) SELECTED_RELS.add(rel); else SELECTED_RELS.delete(rel); renderClientHub(); }
function toggleSelectAllVisible() {
  const eps = (META.client_projects || {})[ACTIVE_CLIENT] || [];
  const ep = eps.find((e) => e.name === CH_EP); if (!ep) return;
  const list = (_epBuckets(ep)[CH_FOLDER] || []);
  const allOn = list.length && list.every((x) => SELECTED_RELS.has(x.rel));
  list.forEach((x) => { if (allOn) SELECTED_RELS.delete(x.rel); else SELECTED_RELS.add(x.rel); });
  renderClientHub();
}
async function mergeSelectedClips() {
  const files = [...SELECTED_RELS];
  if (files.length < 2) { toast("Select at least 2 raw clips"); return; }
  try {
    const d = await apiFetch("/api/merge", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: ACTIVE_CLIENT, folder: CH_EP || ACTIVE_PROJECT, files }) });
    toast(`Merging ${files.length} clips (${d.job_id})`); SELECTED_RELS.clear(); renderClientHub(); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}
function openRenameModal(rel, name) {
  MODAL_TARGET = rel;
  document.getElementById("rnInput").value = name;
  openModal("modalRename");
  setTimeout(() => document.getElementById("rnInput").select(), 50);
}
async function submitRename() {
  const newName = val("rnInput"); if (!MODAL_TARGET || !newName) return;
  try {
    const d = await apiFetch("/api/file/rename", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: MODAL_TARGET, new_name: newName }) });
    closeModal("modalRename"); toast(`Renamed to ${d.name}`); await loadMeta();
  } catch (e) { toast(e.message, 4500); }
}
function openMoveModal(rel, cli, ep, bucket) {
  MODAL_TARGET = rel;
  fillSelect("mvClient", META.clients || [], (x) => x, (x) => x, cli);
  syncMoveEpisodes();
  document.getElementById("mvEpisode").value = ep;
  document.getElementById("mvBucket").value = bucket;
  openModal("modalMove");
}
function syncMoveEpisodes() {
  const c = val("mvClient") || ACTIVE_CLIENT;
  const eps = (META.client_projects || {})[c] || [];
  document.getElementById("mvEpList").innerHTML = eps.map((e) => `<option value="${esc(e.name)}"></option>`).join("");
}
async function submitMove() {
  if (!MODAL_TARGET) return;
  try {
    const d = await apiFetch("/api/file/move", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: MODAL_TARGET, dest_client: val("mvClient"), dest_episode: val("mvEpisode"), dest_bucket: val("mvBucket") }) });
    closeModal("modalMove"); toast(`Moved to ${d.dest}`); SELECTED_RELS.delete(MODAL_TARGET); await loadMeta();
  } catch (e) { toast(e.message, 4500); }
}
function confirmDeleteOne(rel, name) {
  DELETE_BATCH = [rel];
  document.getElementById("delText").textContent = `Move "${name}" to recoverable Trash?`;
  openModal("modalDelete");
}
function confirmDeleteBatch() {
  DELETE_BATCH = [...SELECTED_RELS];
  if (!DELETE_BATCH.length) return;
  document.getElementById("delText").textContent = `Move ${DELETE_BATCH.length} selected file(s) to recoverable Trash?`;
  openModal("modalDelete");
}
async function submitDelete() {
  let ok = 0;
  for (const rel of DELETE_BATCH) {
    try { await apiFetch("/api/file/delete", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: rel }) }); SELECTED_RELS.delete(rel); ok++; }
    catch (e) { toast(e.message, 4000); }
  }
  closeModal("modalDelete"); DELETE_BATCH = [];
  if (ok) { toast(`Moved ${ok} file(s) to clients/.trash/`); await loadMeta(); }
}

/* Upload with Live Progress Bar (XMLHttpRequest streaming to 2 GB) */
const dz = document.getElementById("dropZone");
const fi = document.getElementById("fileInput");
["dragover", "dragenter"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("over"); }));
dz.addEventListener("drop", (e) => uploadFiles(e.dataTransfer.files));
fi.addEventListener("change", (e) => uploadFiles(e.target.files));

function uploadOne(file, cli, ep, bucket = "raw", prefix = "up") {
  const barId = prefix === "qu" ? "quBar" : "uploadBar";
  const pctId = prefix === "qu" ? "quPct" : "uploadPct";
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API}/api/upload?client=${encodeURIComponent(cli)}&folder=${encodeURIComponent(ep)}&bucket=${encodeURIComponent(bucket)}&file=${encodeURIComponent(file.name)}`);
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable) {
        const pct = Math.round((ev.loaded / ev.total) * 100);
        const pEl = document.getElementById(pctId); if (pEl) pEl.textContent = `${pct}%`;
        const bEl = document.getElementById(barId); if (bEl) bEl.style.width = `${pct}%`;
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve();
      else {
        let msg = `HTTP ${xhr.status}`;
        try { msg = JSON.parse(xhr.responseText).error || msg; } catch {}
        reject(new Error(msg));
      }
    };
    xhr.onerror = () => reject(new Error("Network error"));
    xhr.send(file);
  });
}

async function uploadFiles(files) {
  if (!LIVE) { toast("Start backend first (Start_Video_Studio.bat)"); return; }
  if (!files?.length) return;
  let target;
  try { target = await _ensureUploadTarget("up"); }
  catch (err) { toast(err.message, 4500); return; }
  const { cli, ep, bucket } = target;
  const wrap = document.getElementById("uploadProgWrap");
  wrap.classList.remove("hide");
  let ok = 0;
  for (const f of files) {
    document.getElementById("uploadLabel").textContent = `Uploading ${f.name}...`;
    try { await uploadOne(f, cli, ep, bucket, "up"); ok++; }
    catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  setTimeout(() => wrap.classList.add("hide"), 800);
  if (ok) {
    ACTIVE_CLIENT = cli; ACTIVE_PROJECT = ep;
    toast(`Uploaded ${ok} file(s) to ${cli}/${ep}/${bucket}`);
    await loadMeta();
    openClientEpisodes(cli, ep, bucket);
  }
}

/* 3-Step Client & Business Profile Wizard (v6.1.0) */
let MC_STEP = 1;
let MC_EDITING = false;
let MC_PENDING_LOGO = null;

/* Dashboard, Video Scoring (0-100) & Recoverable Delete Client (v6.2.0) */
let SC_CTX = null;
const _scoreCls = (n) => (Number(n) >= 80 ? "hi" : (Number(n) >= 62 ? "mid" : "lo"));
const _scoreGrade = (n) => (Number(n) >= 85 ? "Grade A — Ready for 4K" : (Number(n) >= 70 ? "Grade B — Solid Quality" : (Number(n) >= 55 ? "Grade C — Minor Polish Needed" : "Needs Fix — Lighting / Framing")));

function renderDashboard() {
  const db = META.dashboard || {};
  const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
  const totalVids = (db.raw_videos || 0) + (db.cut_videos || 0) + (db.preview_videos || 0) + (db.final_videos || 0);
  const cards = META.client_cards || [];

  set("dbClients", String(db.total_clients || cards.length || 0));
  set("dbClientsSub", `${db.clients_with_style || 0} style${(db.clients_with_style||0)===1?'':'s'} learned`);
  set("dbEpisodes", String(db.total_episodes || 0));
  set("dbEpisodesSub", `${db.raw_videos || 0} raw clip${(db.raw_videos||0)===1?'':'s'} ready`);
  set("dbFinal", String(db.final_videos || 0));
  set("dbStorageSub", `${db.total_gb || 0} GB total library`);
  set("dbStorage", `${db.total_gb || 0} GB`);
  set("dbTotalLine", `${totalVids} video${totalVids===1?'':'s'} across 4 workflow stages`);
  set("dbAvgScore", db.scored_count ? `${db.avg_score}` : "—");
  set("dbScoredSub", `${db.scored_count || 0} of ${totalVids} scored`);
  set("dbScoredBadge", `${db.scored_count || 0} Scored`);

  const gradeEl = document.getElementById("dbAvgGrade");
  if (gradeEl) {
    if (db.scored_count) {
      const cls = _scoreCls(db.avg_score);
      gradeEl.className = `score-pill ${cls}`;
      gradeEl.textContent = db.avg_score >= 85 ? "Grade A" : (db.avg_score >= 70 ? "Grade B" : (db.avg_score >= 55 ? "Grade C" : "Fix"));
    } else {
      gradeEl.classList.add("hide");
    }
  }

  const pBars = document.getElementById("dbPipelineBars");
  if (pBars) {
    const rows = [
      { lbl: "Raw Files", val: db.raw_videos || 0, color: "#2563eb" },
      { lbl: "Cuts", val: db.cut_videos || 0, color: "#4f46e5" },
      { lbl: "Previews (WM)", val: db.preview_videos || 0, color: "#d97706" },
      { lbl: "Final Exports", val: db.final_videos || 0, color: "#059669" },
    ];
    const denom = Math.max(1, totalVids);
    pBars.innerHTML = rows.map((r) => {
      const pct = Math.round((r.val / denom) * 100);
      return `<div class="db-bar-row">
        <div class="db-bar-lbl">${esc(r.lbl)}</div>
        <div class="db-bar-track"><div class="db-bar-fill" style="width:${pct}%;background:${r.color}"></div></div>
        <div class="db-bar-val">${r.val} <span style="color:var(--subtle);font-weight:600">(${pct}%)</span></div>
      </div>`;
    }).join("");
  }

  const cList = document.getElementById("dbClientsList");
  if (cList) {
    cList.innerHTML = cards.slice(0, 5).map((c) => {
      const pct = c.raw_video_count > 0 ? Math.min(100, Math.round((c.edited_video_count / c.raw_video_count) * 100)) : (c.edited_video_count > 0 ? 100 : 0);
      const presetTxt = (c.preset || "general_clean").replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
      return `<div class="db-cli-card" onclick="openClientEpisodes('${esc(c.slug)}')">
        <div class="db-cli-ava" style="background:${esc(c.accent||'#2563eb')}">
          ${c.logo_rel ? `<img src="${mediaUrl(c.logo_rel)}" alt="" />` : esc((c.name || "C").slice(0, 2).toUpperCase())}
        </div>
        <div style="flex:1;min-width:0">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <strong style="font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(c.name)}</strong>
            ${c.learned_style?.has_style ? `<span class="mpill style-on" style="font-size:10px;padding:1px 6px">Style</span>` : ""}
          </div>
          <div style="font-size:11px;color:var(--subtle)">${esc(presetTxt)} · ${c.episode_count} ep · ${c.raw_video_count} raw · ${c.edited_video_count} final</div>
          <div class="db-cli-prog"><div style="width:${pct}%"></div></div>
        </div>
        <span style="font-size:12px;color:var(--primary);font-weight:700;flex-shrink:0">Open →</span>
      </div>`;
    }).join("") || `<span style="color:var(--subtle);font-size:12.5px">No clients yet.</span>`;
  }

  // Collect all videos across all clients for Unscored + Recent gallery
  const allVids = [];
  for (const [cli, eps] of Object.entries(META.client_projects || {})) {
    for (const ep of eps) {
      for (const [bk, arr] of [["final", ep.outputs || []], ["preview", ep.previews || []], ["cuts", ep.cuts || []], ["raw", ep.files || []]]) {
        for (const f of arr) {
          if (f.kind === "video") allVids.push({ ...f, _client: cli, _ep: ep.name, _bucket: bk });
        }
      }
    }
  }
  const scoredRels = new Set((db.scores || []).map((s) => s.rel));

  const sBody = document.getElementById("dbScoresBody");
  if (sBody) {
    const scs = db.scores || [];
    if (!scs.length) {
      sBody.innerHTML = `<div class="empty" style="padding:20px"><h3>No videos scored yet</h3><p>Click <b>Score</b> on any video below to grade lighting, exposure, focus, framing, color &amp; shake (0–100).</p></div>`;
    } else {
      sBody.innerHTML = scs.map((sc) => {
        const cls = _scoreCls(sc.score_100);
        const dims = sc.sub_scores || {};
        const mini = ["focus", "camera_shake", "lighting", "headroom"]
          .filter((k) => dims[k] !== undefined)
          .map((k) => `<span class="mpill" style="font-size:10.5px;padding:2px 6px">${k.replace(/_/g, " ")} ${Math.round(Number(dims[k]))}</span>`)
          .join("");
        return `<div class="db-score-card" onclick="openScoreModal('${esc(sc.rel)}')">
          <div class="db-score-thumb"><img src="${thumbUrl(sc.rel)}" loading="lazy" alt="" /></div>
          <div class="db-score-ring-sm ${cls}">${sc.score_100}</div>
          <div style="flex:1;min-width:0">
            <div style="font-weight:800;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(sc.name)}</div>
            <div style="font-size:11.5px;color:var(--subtle);margin-bottom:5px">${esc(sc.client || '')} / ${esc(sc.folder || '')} · ${esc(sc.scored_at || '')}</div>
            <div class="meta-pills">${mini}</div>
          </div>
          <span class="btn sec sm" style="flex-shrink:0">Breakdown →</span>
        </div>`;
      }).join("");
    }
  }

  // 1-Click Unscored Videos Strip
  const unscored = allVids.filter((v) => !scoredRels.has(v.rel)).slice(0, 6);
  const uWrap = document.getElementById("dbUnscoredWrap");
  const uGrid = document.getElementById("dbUnscoredGrid");
  if (uWrap && uGrid) {
    uWrap.classList.toggle("hide", !unscored.length);
    uGrid.innerHTML = unscored.map((v) => `<div class="db-mini-card">
      <img src="${thumbUrl(v.rel)}" loading="lazy" alt="" />
      <div style="flex:1;min-width:0">
        <div style="font-weight:700;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(v.name)}">${esc(v.name)}</div>
        <div style="font-size:10.5px;color:var(--subtle)">${esc(v._client)} · ${esc(v.meta?.res_label || v._bucket)}</div>
      </div>
      <button class="btn sec sm" ${SCORING_RELS.has(v.rel) ? 'disabled' : ''} onclick="runScoreVideo('${esc(v.rel)}','${esc(v._client)}','${esc(v._ep)}')">${SCORING_RELS.has(v.rel) ? 'Scoring…' : 'Score'}</button>
    </div>`).join("");
  }

  // Recent Videos Visual Gallery
  const rGrid = document.getElementById("dbRecentGrid");
  const rCard = document.getElementById("dbRecentCard");
  if (rGrid && rCard) {
    const recent = allVids.slice().sort((a, z) => (z.mtime || 0) - (a.mtime || 0)).slice(0, 4);
    rCard.classList.toggle("hide", !recent.length);
    rGrid.innerHTML = recent.map((v) => _mediaCardHtml(v, v._bucket, v._bucket.toUpperCase(), v._client, v._ep, false)).join("");
  }
}

let SCORING_RELS = new Set();
let PENDING_SCORE_JOBS = new Map(); // job_id -> rel
let LATEST_ONLY_VERSIONS = false;

function _wfStripHtml(b, activeKey) {
  const steps = [
    { key: "raw",     num: 1, title: "Raw Files",    desc: "Upload clips, photos, audio", cnt: (b.raw || []).length },
    { key: "cuts",    num: 2, title: "Cuts",         desc: "Auto scenes, audio & B-roll", cnt: (b.cuts || []).length },
    { key: "preview", num: 3, title: "Preview (WM)", desc: "Check draft · Final or Change", cnt: (b.preview || []).length },
    { key: "final",   num: 4, title: "Final Export", desc: "Clean 4K + thumb & score", cnt: (b.final || []).length },
  ];
  return `<div class="wf-strip">${steps.map((s) => `
    <button type="button" class="wf-step${activeKey === s.key ? ' active' : ''}" onclick="openSubFolder('${s.key}')">
      <div class="wf-step-head"><span class="wf-num">${s.num}</span><span>${esc(s.title)}</span><span class="wf-step-cnt">${s.cnt}</span></div>
      <div class="wf-step-desc">${esc(s.desc)}</div>
    </button>`).join("")}</div>`;
}

function _wfGuideBannerHtml(folderKey) {
  const guides = {
    raw: "<strong>Step 1 — Raw Files:</strong> Upload unedited footage, photos, music, or brief JSON here. Click <b>Score</b> to grade camera quality (0–100), select 2+ clips to <b>Merge → Cuts</b>, or click <b>Start Edit</b> to automatically build scenes, repair voice, add B-roll/titles, and create a Preview.",
    cuts: "<strong>Step 2 — Cuts:</strong> Stores rough cuts, merged sequences, and cleaned edits before final approval. Click <b>Start Edit</b> to refine further with a prompt, or check <b>Preview (WM)</b> to review the watermarked draft.",
    preview: "<strong>Step 3 — Preview (Watermark):</strong> Draft copy with approval watermark. Play the video, check <b>Scenes</b> &amp; <b>Log</b>, then click <b>Final It</b> for a clean unwatermarked export — or <b>Changes</b> to tell the Prompt Director what to fix.",
    final: "<strong>Step 4 — Final Export:</strong> Clean unwatermarked delivery ready to publish. Generate or change the <b>Thumbnail</b>, check the <b>Score</b> &amp; <b>Log</b>, click <b>Style</b> so future videos copy this look, or <b>Reopen</b> back to Cuts/Preview anytime.",
  };
  return guides[folderKey] ? `<div class="wf-guide-banner">${guides[folderKey]}</div>` : "";
}

async function scoreOrOpenVideo(rel, name, cli, ep) {
  const existing = (META.dashboard?.scores || []).find((s) => s.rel === rel);
  if (existing) { openScoreModal(rel); return; }
  await runScoreVideo(rel, cli, ep);
}
async function runScoreVideo(rel, cli, ep) {
  if (!LIVE) { toast("Backend offline"); return; }
  if (SCORING_RELS.has(rel)) { toast("Already scoring this video — check Jobs."); return; }
  SCORING_RELS.add(rel);
  renderClientHub();
  if (document.getElementById("view-dashboard") && !document.getElementById("view-dashboard").classList.contains("hide")) renderDashboard();
  try {
    const d = await apiFetch("/api/video/score", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: rel, client: cli, folder: ep }) });
    if (d.job_id) PENDING_SCORE_JOBS.set(d.job_id, rel);
    toast("Scoring video (9 camera dimensions) — breakdown opens when ready!");
    refreshJobs();
  } catch (e) {
    SCORING_RELS.delete(rel);
    renderClientHub();
    toast(e.message, 4500);
  }
}
function openScoreModal(rel) {
  const sc = (META.dashboard?.scores || []).find((s) => s.rel === rel);
  if (!sc) return;
  SC_CTX = sc;
  const cls = _scoreCls(sc.score_100);
  document.getElementById("scModalTitle").textContent = `Video Score — ${sc.name}`;
  const ring = document.getElementById("scRing");
  ring.className = `score-ring ${cls}`;
  document.getElementById("scTotal").textContent = String(sc.score_100);
  document.getElementById("scGradeLbl").textContent = _scoreGrade(sc.score_100);
  document.getElementById("scMeta").textContent = `${sc.client || ""} / ${sc.folder || ""} · Scored ${sc.scored_at || ""}`;
  const dims = Object.entries(sc.sub_scores || {});
  document.getElementById("scDims").innerHTML = dims.map(([k, v]) => {
    const col = Number(v) >= 80 ? "#059669" : (Number(v) >= 62 ? "#d97706" : "#dc2626");
    return `<div class="db-bar-row">
      <div class="db-bar-lbl">${esc(k.replace(/_/g, " "))}</div>
      <div class="db-bar-track"><div class="db-bar-fill" style="width:${Math.min(100, Math.max(0, Number(v)))}%;background:${col}"></div></div>
      <div class="db-bar-val">${Math.round(Number(v))}</div>
    </div>`;
  }).join("");
  document.getElementById("scTips").innerHTML = (sc.improvements || []).map((t) => `<li>${esc(t)}</li>`).join("");
  const ob = document.getElementById("scOverlayBox");
  if (sc.overlay_rel) {
    ob.classList.remove("hide");
    ob.innerHTML = `<img src="${mediaUrl(sc.overlay_rel)}&t=${Date.now()}" alt="score overlay" style="max-height:220px" />`;
  } else {
    ob.classList.add("hide");
  }
  openModal("modalScore");
}
async function rescoreFromModal() {
  if (!SC_CTX) return;
  closeModal("modalScore");
  await runScoreVideo(SC_CTX.rel, SC_CTX.client || ACTIVE_CLIENT, SC_CTX.folder || ACTIVE_PROJECT);
}

function openDeleteClientModal() {
  if (!ACTIVE_CLIENT) return;
  document.getElementById("dcName").textContent = ACTIVE_CLIENT;
  document.getElementById("dcSlugHint").textContent = ACTIVE_CLIENT;
  document.getElementById("dcConfirmInput").value = "";
  openModal("modalDeleteClient");
  setTimeout(() => document.getElementById("dcConfirmInput").focus(), 60);
}
async function submitDeleteClient() {
  const typed = val("dcConfirmInput");
  if (typed !== ACTIVE_CLIENT) { toast(`Type "${ACTIVE_CLIENT}" exactly to confirm.`); return; }
  try {
    await apiFetch("/api/client/delete", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: ACTIVE_CLIENT }) });
    closeModal("modalDeleteClient");
    closeModal("modalNewClient");
    MC_EDITING = false;
    toast(`Moved client '${ACTIVE_CLIENT}' to clients/.trash/`);
    ACTIVE_CLIENT = ""; ACTIVE_PROJECT = ""; CH_EP = ""; CH_FOLDER = "";
    await loadMeta();
    switchView("clients");
  } catch (e) { toast(e.message, 4500); }
}

function setMcStep(step) {
  MC_STEP = Math.max(1, Math.min(3, step));
  [1, 2, 3].forEach((n) => {
    document.getElementById(`mc-step-${n}`).classList.toggle("hide", n !== MC_STEP);
  });
  document.querySelectorAll("#mcStepper .wiz-step").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.ws) === MC_STEP);
  });
  document.getElementById("mcBackBtn").classList.toggle("hide", MC_STEP === 1);
  document.getElementById("mcDeleteBtn").classList.toggle("hide", !MC_EDITING);
  document.getElementById("mcNextBtn").classList.toggle("hide", MC_STEP === 3);
  document.getElementById("mcQuickSaveBtn").classList.toggle("hide", MC_STEP === 3);
  document.getElementById("mcSaveBtn").classList.toggle("hide", MC_STEP !== 3);
  document.getElementById("mcQuickSaveBtn").textContent = MC_EDITING ? "Save Changes" : "Create Client Now";
  document.getElementById("mcSaveBtn").textContent = MC_EDITING ? "Save Client Profile" : "Create Client Folder";
}
function autoFillClientSlug() {
  if (MC_EDITING) return;
  document.getElementById("mcSlug").value = _slugify(val("mcName"));
}
function resetNewClientWizard() {
  MC_EDITING = false;
  MC_PENDING_LOGO = null;
  document.getElementById("mcModalTitle").textContent = "Create New Client";
  document.getElementById("mcSlug").disabled = false;
  ["mcName", "mcSlug", "mcOffers", "mcAudience", "mcLocation", "mcLanguages", "mcWebsite", "mcCta", "mcFacts", "mcWatermark", "mcRules"].forEach((id) => {
    const el = document.getElementById(id); if (el) el.value = "";
  });
  document.getElementById("mcPreset").value = "general_clean";
  document.getElementById("mcAccent").value = "#2563eb";
  document.getElementById("mcSecondary").value = "#0f172a";
  document.getElementById("mcMusicVibe").value = "";
  document.getElementById("mcLogoPrev").textContent = "Logo";
  document.getElementById("mcColorSwatches").innerHTML = "";
  document.getElementById("mcExtractBtn").classList.add("hide");
  document.getElementById("mcRefVideoWrap").classList.remove("hide");
  document.getElementById("mcOpenFullStyleBtn").classList.add("hide");
  document.getElementById("mcLearnedMini").classList.add("hide");
  document.getElementById("mcRefVideo").value = "";
  document.querySelectorAll("#mcToneChips .chip").forEach((c) => c.classList.remove("active"));
  setMcStep(1);
}
async function openEditClientModal() {
  if (!LIVE || !ACTIVE_CLIENT) { toast("Select a client first"); return; }
  MC_EDITING = true;
  MC_PENDING_LOGO = null;
  document.getElementById("mcModalTitle").textContent = `Client Info — ${ACTIVE_CLIENT}`;
  document.getElementById("mcSlug").value = ACTIVE_CLIENT;
  document.getElementById("mcSlug").disabled = true;
  document.getElementById("mcRefVideoWrap").classList.remove("hide");
  document.getElementById("mcOpenFullStyleBtn").classList.remove("hide");
  document.getElementById("mcRefVideo").value = "";
  const curCard = (META.client_cards || []).find((c) => c.slug === ACTIVE_CLIENT);
  const lm = document.getElementById("mcLearnedMini");
  if (curCard?.learned_style?.has_style) {
    lm.textContent = `✓ Learned Style: ${curCard.learned_style.auto_summary}`;
    lm.classList.remove("hide");
  } else {
    lm.classList.add("hide");
  }
  try {
    const d = await apiFetch(`/api/client/profile?client=${encodeURIComponent(ACTIVE_CLIENT)}`);
    const p = d.profile || {};
    const bp = p.business_profile || {};
    const card = (META.client_cards || []).find((c) => c.slug === ACTIVE_CLIENT);
    document.getElementById("mcName").value = p.business_name || p.name || card?.name || ACTIVE_CLIENT;
    document.getElementById("mcPreset").value = p.default_preset || p.preset || "general_clean";
    document.getElementById("mcAccent").value = p.brand_color || p.accent_color || p.accent || "#2563eb";
    document.getElementById("mcSecondary").value = p.secondary_color || "#0f172a";
    document.getElementById("mcOffers").value = bp.what_you_sell || "";
    document.getElementById("mcAudience").value = bp.audience || "";
    document.getElementById("mcLocation").value = bp.location || "";
    document.getElementById("mcLanguages").value = bp.languages || "";
    document.getElementById("mcWebsite").value = bp.website || "";
    document.getElementById("mcCta").value = p.default_cta || p.cta || "";
    document.getElementById("mcFacts").value = bp.verified_facts || "";
    document.getElementById("mcMusicVibe").value = bp.music_vibe || "";
    document.getElementById("mcWatermark").value = p.default_watermark || "";
    document.getElementById("mcRules").value = bp.dos_and_donts || "";
    const tones = new Set(bp.tone || []);
    document.querySelectorAll("#mcToneChips .chip").forEach((c) => c.classList.toggle("active", tones.has(c.dataset.tone)));
    const lp = document.getElementById("mcLogoPrev");
    if (card?.logo_rel) {
      lp.innerHTML = `<img src="${mediaUrl(card.logo_rel)}&t=${Date.now()}" alt="logo" />`;
      document.getElementById("mcExtractBtn").classList.remove("hide");
    } else {
      lp.textContent = "Logo";
      document.getElementById("mcExtractBtn").classList.add("hide");
    }
    document.getElementById("mcColorSwatches").innerHTML = "";
    setMcStep(1);
    document.getElementById("modalNewClient").classList.remove("hide");
  } catch (e) { toast(e.message, 4500); MC_EDITING = false; }
}
document.getElementById("mcLogoInput")?.addEventListener("change", (e) => {
  const f = e.target.files?.[0]; if (!f) return;
  MC_PENDING_LOGO = f;
  const r = new FileReader();
  r.onload = () => {
    document.getElementById("mcLogoPrev").innerHTML = `<img src="${r.result}" alt="logo" />`;
    document.getElementById("mcExtractBtn").classList.remove("hide");
  };
  r.readAsDataURL(f);
});
async function extractLogoColorsUI() {
  const slug = _slugify(val("mcSlug") || ACTIVE_CLIENT);
  if (!slug) { toast("Enter business name first"); return; }
  try {
    let rel = "";
    if (MC_PENDING_LOGO) {
      await apiFetch("/api/client/init", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ client: slug, name: val("mcName") || slug }) });
      await uploadOne(MC_PENDING_LOGO, slug, "brand", "logo", "up");
      rel = `clients/${slug}/assets/logos/${MC_PENDING_LOGO.name}`;
      MC_PENDING_LOGO = null;
    }
    const d = await apiFetch("/api/client/logo-colors", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: slug, path: rel }) });
    const box = document.getElementById("mcColorSwatches");
    box.innerHTML = (d.colors || []).map((hx) => `<button type="button" class="color-chip" style="background:${hx}" title="Use ${hx}" onclick="document.getElementById('mcAccent').value='${hx}'"></button>`).join("");
    if (d.colors?.[0]) document.getElementById("mcAccent").value = d.colors[0];
    toast(`Picked ${(d.colors || []).length} colors from logo!`);
  } catch (e) { toast(e.message, 4500); }
}

async function submitNewClient() {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  const name = val("mcName") || val("mcSlug");
  const slug = _slugify(val("mcSlug") || name);
  if (!slug) { toast("Enter a business name"); setMcStep(1); return; }
  const tones = [...document.querySelectorAll("#mcToneChips .chip.active")].map((c) => c.dataset.tone);
  const payload = {
    client: slug,
    business_name: name,
    default_preset: val("mcPreset"),
    brand_color: val("mcAccent"),
    secondary_color: val("mcSecondary"),
    default_cta: val("mcCta") || "CONTACT US",
    default_watermark: val("mcWatermark"),
    business_profile: {
      what_you_sell: val("mcOffers"),
      audience: val("mcAudience"),
      location: val("mcLocation"),
      languages: val("mcLanguages"),
      website: val("mcWebsite"),
      verified_facts: val("mcFacts"),
      tone: tones,
      music_vibe: val("mcMusicVibe"),
      dos_and_donts: val("mcRules"),
    },
  };
  try {
    await apiFetch(MC_EDITING ? "/api/client/profile" : "/api/client/init", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    if (MC_PENDING_LOGO) {
      await uploadOne(MC_PENDING_LOGO, slug, "brand", "logo", "up");
      MC_PENDING_LOGO = null;
    }
    const refFiles = document.getElementById("mcRefVideo")?.files;
    if (refFiles?.length) {
      for (const rf of refFiles) {
        await uploadOne(rf, slug, "style_ref", "style_ref", "up");
      }
      apiFetch("/api/style/learn", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: slug }) }).catch(() => {});
      toast(`Saved '${name}' & learning style from ${refFiles.length} reference video(s)!`);
    } else {
      toast(MC_EDITING ? `Updated profile for '${name}'!` : `Created client '${name}'!`);
    }
    const wasEditing = MC_EDITING;
    MC_EDITING = false;
    closeModal("modalNewClient");
    ACTIVE_CLIENT = slug;
    await loadMeta();
    if (wasEditing) renderClientHub();
  } catch (e) { toast(e.message, 4500); }
}

async function submitNewEpisode() {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  const cli = val("meClient") || ACTIVE_CLIENT;
  const ep = val("meName"); if (!ep) { toast("Enter an episode name"); return; }
  try {
    await apiFetch("/api/project/init", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: cli, folder: ep }) });
    closeModal("modalNewEpisode"); ACTIVE_CLIENT = cli; ACTIVE_PROJECT = ep; toast(`Created episode '${ep}'`); await loadMeta(); openClientEpisodes(cli, ep);
  } catch (e) { toast(e.message, 4500); }
}

async function openFolder(which) {
  if (!LIVE) { toast("Backend offline"); return; }
  await apiFetch("/api/open-folder", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client: ACTIVE_CLIENT, folder: ACTIVE_PROJECT, which }) }).catch((e) => toast(e.message));
}

async function runAction(action, extra = {}) {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  try {
    const d = await apiFetch("/api/action", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, client: ACTIVE_CLIENT, folder: ACTIVE_PROJECT, ...extra }) });
    toast(`Queued: ${action} (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

async function cancelJob(id) {
  await apiFetch("/api/jobs/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) });
  toast("Cancelled"); refreshJobs();
}
async function clearFinishedJobs() {
  if (!LIVE) return;
  try {
    const d = await apiFetch("/api/jobs/clear", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    toast(d.removed ? `Cleared ${d.removed} finished job(s)` : "Nothing to clear");
    refreshJobs();
  } catch (e) { toast(e.message, 4000); }
}

async function refreshJobs() {
  if (!LIVE) return;
  try {
    const { jobs } = await apiFetch("/api/jobs");
    const activeCnt = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
    const jBadge = document.getElementById("jobsActiveBadge");
    if (jBadge) { jBadge.textContent = String(activeCnt); jBadge.classList.toggle("hide", activeCnt === 0); }
    const box = document.getElementById("jobsList");
    if (!jobs.length) { box.innerHTML = `<span style="color:var(--subtle);font-size:12.5px">No active jobs yet.</span>`; return; }
    box.innerHTML = jobs.slice(0, 12).map((j) => {
      const logHtml = j.logs.length
        ? `<details class="job-details"${j.status === "error" ? " open" : ""}><summary>Show log (${j.logs.length})</summary><div class="job-logs">${esc(j.logs.slice(-8).join("\n"))}</div></details>`
        : "";
      return `<div class="job-card ${esc(j.status)}">
        <div class="job-top"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(j.label)}</span><span class="badge ${j.status==='done'?'ok':(j.status==='error'?'miss':'')}">${esc(j.status)}</span></div>
        <div class="job-stage">${esc(j.stage)} · <span class="num">${j.progress}%</span></div>
        <div class="bar"><div style="width:${j.progress}%"></div></div>
        ${(j.status==='running'||j.status==='queued')?`<button class="btn danger sm" style="margin-top:7px" onclick="cancelJob('${j.id}')">Cancel</button>`:""}
        ${logHtml}
      </div>`;
    }).join("");
    for (const j of jobs) {
      if (PENDING_SCORE_JOBS.has(j.id) && (j.status === "done" || j.status === "error")) {
        const srel = PENDING_SCORE_JOBS.get(j.id);
        PENDING_SCORE_JOBS.delete(j.id);
        SCORING_RELS.delete(srel);
        if (j.status === "done") {
          LAST_DONE.add(j.id);
          await loadMeta();
          toast(`Scored: ${j.stage}`);
          openScoreModal(srel);
        } else {
          toast(`Score failed: ${j.stage || "check Jobs log"}`, 5000);
          renderClientHub();
        }
      }
    }
    const doneAny = jobs.find((j) => (j.client === "system" || j.label.startsWith("Start Edit") || j.label.startsWith("Final Export") || j.label.startsWith("Generate Thumbnails") || j.label.startsWith("Merge ") || j.label.startsWith("Learn Style") || j.label.startsWith("Score Video")) && j.status === "done" && !LAST_DONE.has(j.id));
    if (doneAny) {
      LAST_DONE.add(doneAny.id);
      toast(`Ready: ${doneAny.label}`);
      loadMeta();
      if (!document.getElementById("modalThumbs").classList.contains("hide")) refreshThumbsModal();
      if (!document.getElementById("modalClientStyle").classList.contains("hide")) refreshClientStyleModal();
    }
    const pipe = jobs.find((j) => j.result && Array.isArray(j.result.stages));
    if (pipe) {
      for (const st of pipe.result.stages) {
        const el = document.querySelector(`#chPipelineBar .stage[data-s="${st.num}"]`);
        if (el) { el.className = "stage " + st.status; el.querySelector("span").textContent = st.status.toUpperCase(); }
      }
      if (pipe.status === "done" && !LAST_DONE.has(pipe.id)) { LAST_DONE.add(pipe.id); toast(`Finished: ${pipe.label}`); loadMeta(); }
    }
  } catch {}
}

async function installDep(dep) {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  try {
    const d = await apiFetch("/api/install-dep", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dep }) });
    toast(`Installing '${dep}' in background (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

async function createDesktopIcon() {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/create-icon", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    toast(d.ok ? "Desktop icon 'Open Video Studio' created!" : "Failed to create icon");
  } catch (e) { toast(e.message, 4500); }
}

/* System & Background Updates + Optional Free/Local AI Config (v5.7.0) */
let AI_PROVIDERS = {};

/* System & Background Updates + Tabs + Already-Updated State */
let SYS_SHOW_DETAILS = false;
let AI_LAST_CONFIG = null;
let AI_FILTER = "all";
const AI_RECOMMENDED = new Set(["local_builtin", "gemini_free", "groq_free", "nvidia_free", "openrouter_free"]);

function setSystemTab(tab) {
  document.querySelectorAll("[data-st]").forEach((b) => b.classList.toggle("active", b.dataset.st === tab));
  ["updates", "ai", "maint"].forEach((t) => {
    const el = document.getElementById(`st-${t}`);
    if (el) el.classList.toggle("hide", t !== tab);
  });
  // Load AI providers instantly (~10ms) instead of waiting 5s for slow tool version checks!
  if (tab === "ai") { loadAiConfigFast(); loadStockConfigFast(); }
  if (tab === "maint") loadToolchainStatus();
}

let STOCK_LAST_CONFIG = null;
async function loadStockConfigFast() {
  if (location.protocol === "file:") return;
  try {
    const cfg = await apiFetch("/api/stock/config");
    _applyStockConfigToUi(cfg);
  } catch (e) {
    const g = document.getElementById("stockGrid");
    if (g) g.innerHTML = `<div class="sys-status err">${esc(e.message)}</div>`;
  }
}

function _applyStockConfigToUi(cfg) {
  STOCK_LAST_CONFIG = cfg;
  const entries = cfg.entries || {};
  const badge = document.getElementById("stockCountBadge");
  if (badge) {
    badge.className = cfg.active_count > 0 ? "badge ok" : "badge";
    badge.textContent = `${cfg.active_count || 0} Active`;
  }
  const grid = document.getElementById("stockGrid");
  if (!grid) return;
  const activeList = Object.entries(entries).filter(([, e]) => e.enabled && (e.has_key || !e.requires_key));
  grid.innerHTML = activeList.map(([pid, ent]) => {
    const noKey = !ent.requires_key;
    const statusTxt = ent.cooldown_sec > 0
      ? `Cooldown ${ent.cooldown_sec}s`
      : (noKey ? "Built-in · No Key" : `Ready · ${ent.api_key_masked}`);
    const statusCls = ent.cooldown_sec > 0 ? "badge miss" : "badge ok";
    return `
    <div class="ai-card active">
      <div class="ai-card-head">
        <span class="ai-card-title">${esc(ent.name)}</span>
        <span class="${statusCls}">${esc(statusTxt)}</span>
      </div>
      <div class="sys-sub">Limit: ${esc(ent.free_limit)} · Auto-cached in <code>assets/broll/</code></div>
      <div class="ai-card-foot">
        <button class="btn sec sm" onclick="testStockProvider('${pid}')">Test</button>
        ${noKey
          ? `<span class="badge">Auto-Enabled</span>`
          : `<button class="btn sec sm" onclick="openAddStockModal('${pid}')">Edit Key</button>
             <button class="btn danger sm" onclick="clearStockKey('${pid}')">Remove</button>`}
      </div>
    </div>`;
  }).join("") + `<div class="ai-add-tile" onclick="openAddStockModal()">
      <div style="font-size:22px;font-weight:700;color:var(--primary);line-height:1">+</div>
      <div style="font-size:13px;font-weight:800;color:var(--text);margin-top:4px">Add Stock API</div>
      <div class="sys-sub" style="margin-top:2px">Coverr (HD/4K Video) &amp; Unsplash (Free Photos)</div>
    </div>`;
}

function _onStockPicked(pid) {
  renderAddStockForm(pid);
}

async function openAddStockModal(preselectPid = "") {
  if (!STOCK_LAST_CONFIG) {
    try { STOCK_LAST_CONFIG = await apiFetch("/api/stock/config"); } catch (e) { toast(e.message, 4000); return; }
  }
  const entries = STOCK_LAST_CONFIG.entries || {};
  const list = Object.entries(entries);
  const pick = preselectPid && entries[preselectPid]
    ? preselectPid
    : (entries.coverr && !entries.coverr.has_key ? "coverr" : (list.find(([, e]) => e.requires_key && !e.has_key && !e.paused)?.[0] || list[0]?.[0] || "coverr"));

  const groupsMap = new Map();
  for (const [pid, ent] of list) {
    const g = ent.group || "Optional Free API Keys";
    if (!groupsMap.has(g)) groupsMap.set(g, []);
    let badge = "Free", badgeCls = "blue";
    if (!ent.requires_key) { badge = "No Key"; badgeCls = "ok"; }
    else if (ent.has_key) { badge = "Connected"; badgeCls = "ok"; }
    else if (ent.paused) { badge = "Paused"; badgeCls = "warn"; }
    groupsMap.get(g).push({ value: pid, label: ent.name, badge, badgeCls });
  }
  const ddGroups = Array.from(groupsMap.entries()).map(([label, items]) => ({ label, items }));
  _renderCustomDd("addStockDd", "addStockSel", ddGroups, pick, "_onStockPicked", { disabled: Boolean(preselectPid) });
  document.getElementById("addStockTitle").textContent = preselectPid ? `Edit ${entries[preselectPid]?.name || preselectPid}` : "Add Stock Media API";
  document.getElementById("addStockStatus").className = "sys-status hide";
  renderAddStockForm(pick);
  openModal("modalAddStock");
}

function renderAddStockForm(pid) {
  const box = document.getElementById("addStockFormBody");
  const ent = STOCK_LAST_CONFIG?.entries?.[pid];
  const btn = document.getElementById("addStockSubmitBtn");
  if (!box || !ent) return;
  if (btn) btn.textContent = ent.requires_key ? "Save & Connect" : "Test Built-In Source";
  if (!ent.requires_key) {
    box.innerHTML = `
      <div class="sys-status ok" style="margin-bottom:10px">No API key required — <strong>${esc(ent.name)}</strong> is built in and enabled by default.</div>
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px">
        <span class="sys-sub">Limit: ${esc(ent.free_limit)}</span>
        <a class="btn ghost sm" style="border:1px solid var(--border);text-decoration:none" href="${esc(ent.key_url)}" target="_blank" rel="noopener">Visit Site ↗</a>
      </div>
      <details class="ai-steps" open>
        <summary>How it works</summary>
        <ol>${(ent.key_steps || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
      </details>`;
    return;
  }
  box.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px">
      <label class="fl" style="margin:0">Paste API Key (${esc(ent.free_limit)})</label>
      <a class="btn ghost sm" style="border:1px solid var(--border);text-decoration:none" href="${esc(ent.key_url)}" target="_blank" rel="noopener">Get Free Key ↗</a>
    </div>
    <input id="addStockApiKey" type="password" autocomplete="off" placeholder="${ent.has_key ? `Saved (${ent.api_key_masked}) — paste to replace` : 'Paste your free stock API key'}" />
    <details class="ai-steps" open style="margin-top:10px">
      <summary>How to generate key</summary>
      <ol>${(ent.key_steps || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
    </details>`;
}

async function submitAddStock() {
  const pid = document.getElementById("addStockSel")?.value;
  const ent = STOCK_LAST_CONFIG?.entries?.[pid];
  const st = document.getElementById("addStockStatus");
  if (!pid || !ent) return;
  if (!ent.requires_key) {
    st.textContent = `Testing built-in ${ent.name}...`;
    st.className = "sys-status ok";
    try {
      const tr = await apiFetch("/api/stock/test", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: pid }),
      });
      closeModal("modalAddStock");
      toast(tr.message || `${pid}: Connected!`);
    } catch (te) {
      st.textContent = te.message;
      st.className = "sys-status err";
    }
    return;
  }
  const api_key = (document.getElementById("addStockApiKey")?.value || "").trim();
  if (!api_key) {
    st.textContent = "Please paste your API key first.";
    st.className = "sys-status err";
    return;
  }
  st.textContent = "Saving & testing connection...";
  st.className = "sys-status ok";
  try {
    const saved = await apiFetch("/api/stock/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries: { [pid]: { enabled: true, api_key } } }),
    });
    _applyStockConfigToUi(saved.config);
    try {
      const tr = await apiFetch("/api/stock/test", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: pid }),
      });
      closeModal("modalAddStock");
      toast(tr.message || `${pid}: Connected!`);
    } catch (te) {
      st.textContent = `Saved, but test failed: ${te.message}`;
      st.className = "sys-status err";
    }
  } catch (e) {
    st.textContent = e.message;
    st.className = "sys-status err";
  }
}

async function testStockProvider(pid) {
  const sb = document.getElementById("stockStatusBox");
  if (sb) { sb.textContent = `Testing ${pid}...`; sb.className = "sys-status ok"; }
  try {
    const d = await apiFetch("/api/stock/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider: pid }) });
    if (sb) { sb.textContent = d.message || `${pid}: Connected!`; sb.className = "sys-status ok"; }
    toast(d.message || `${pid}: Connected!`);
  } catch (e) {
    if (sb) { sb.textContent = `${pid}: ${e.message}`; sb.className = "sys-status err"; }
    toast(`${pid}: ${e.message}`, 4500);
  }
}

async function clearStockKey(pid) {
  try {
    const d = await apiFetch("/api/stock/clear-key", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider: pid }) });
    _applyStockConfigToUi(d.config);
    toast(`Removed ${pid}.`);
  } catch (e) { toast(e.message, 4000); }
}

async function loadToolchainStatus() {
  if (!LIVE) return;
  const grid = document.getElementById("toolchainGrid");
  const badge = document.getElementById("tcCountBadge");
  if (!grid) return;
  try {
    const d = await apiFetch("/api/toolchain/status");
    if (badge) {
      badge.className = "badge ok";
      badge.textContent = `${d.installed_count} / ${d.total_count} Installed`;
    }
    grid.innerHTML = (d.items || []).map((t) => `
      <div class="tc-row${t.installed ? ' ok' : ''}">
        <div>
          <strong>${esc(t.name)}</strong> <span class="tc-kind">${esc(t.kind)}</span>
          <div class="sys-sub">${esc(t.role)}</div>
        </div>
        <span class="badge ${t.installed ? 'ok' : 'miss'}">${t.installed ? 'Ready' : (t.tier === 'optional' ? 'Optional' : 'Missing')}</span>
      </div>`).join("");
  } catch (e) {
    grid.innerHTML = `<div class="sys-status err">${esc(e.message)}</div>`;
  }
}

function setAiFilter(flt, btn) {
  AI_FILTER = flt;
  document.querySelectorAll("#aiFilterChips .chip").forEach((c) => c.classList.toggle("active", c === btn));
  if (AI_LAST_CONFIG) _applyAiConfigToUi(AI_LAST_CONFIG);
}

async function loadAiConfigFast() {
  if (location.protocol === "file:") return;
  try {
    const cfg = await apiFetch("/api/ai/config");
    _applyAiConfigToUi(cfg);
  } catch (e) {
    const grid = document.getElementById("aiModelsGrid");
    if (grid) grid.innerHTML = `<div class="sys-status err" style="grid-column:1/-1">Failed to load AI providers: ${esc(e.message)}</div>`;
  }
}
function toggleUpdateDetails() {
  SYS_SHOW_DETAILS = !SYS_SHOW_DETAILS;
  loadSystemStatus();
}

async function loadSystemStatus() {
  if (!LIVE) return;
  try {
    const s = await apiFetch("/api/system/status");
    const badge = document.getElementById("sysVerBadge");
    const utdCard = document.getElementById("sysAllUpToDateCard");
    const updCard = document.getElementById("sysUpdatesCard");
    const hideBtn = document.getElementById("sysHideDetailsBtn");
    const isUpToDate = Boolean(s.all_up_to_date && !s.update_available);

    if (isUpToDate) {
      utdCard.classList.remove("hide");
      document.getElementById("sysUtdMeta").textContent =
        `v${s.current_version} · Latest GitHub: ${s.latest_tag}${s.last_updated_at ? ` · Last checked: ${s.last_updated_at}` : ""}`;
      updCard.classList.toggle("hide", !SYS_SHOW_DETAILS);
      hideBtn.classList.toggle("hide", !SYS_SHOW_DETAILS);
      badge.className = "badge ok";
      badge.textContent = `v${s.current_version} · Up to Date`;
    } else {
      utdCard.classList.add("hide");
      updCard.classList.remove("hide");
      hideBtn.classList.add("hide");
      badge.className = s.update_available ? "badge miss" : "badge ok";
      badge.textContent = s.update_available
        ? `Update: v${s.current_version} → ${s.latest_tag}`
        : `v${s.current_version} · Ready`;
    }

    document.getElementById("sysRepoInfo").textContent = s.is_git_repo
      ? `Git connected · Current v${s.current_version} · Latest tag: ${s.latest_tag}`
      : `Local copy (not a git clone) · v${s.current_version}`;
    document.getElementById("sysPyInfo").textContent = Object.entries(s.deps || {}).map(([k, v]) => `${k}: ${v ? "OK" : "missing"}`).join(" · ");
    document.getElementById("sysHfInfo").textContent = `HyperFrames: ${s.tools?.hyperframes || "not found"} · Node: ${s.tools?.node || "not found"}`;
    document.getElementById("sysToolsInfo").textContent = `yt-dlp: ${s.tools?.yt_dlp || "not found"} · FFmpeg: ${(s.tools?.ffmpeg || "").split(" ").slice(0, 3).join(" ")}`;
    document.getElementById("sysModelsInfo").textContent = `YuNet face: ${s.models?.yunet ? "OK" : "missing"} · RNNoise: ${s.models?.rnnoise ? "OK" : "missing"}`;

    if (s.ai) {
      // Never wipe an API key field while the user is actively typing/pasting inside AI Models!
      const grid = document.getElementById("aiModelsGrid");
      const hasTyping = grid && Array.from(grid.querySelectorAll("input[type='password']")).some((el) => el.value.trim().length > 0);
      const hasFocus = grid && grid.contains(document.activeElement) && document.activeElement?.tagName === "INPUT";
      if (!hasTyping && !hasFocus) _applyAiConfigToUi(s.ai);
    }
  } catch (e) {
    toast(e.message, 4000);
  }
}

async function triggerSystemUpdate(target) {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/system/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target }),
    });
    toast(`Running silent background update: ${target} (${d.job_id})`);
    refreshJobs();
  } catch (e) {
    toast(e.message, 4500);
  }
}

/* Start Edit / Changes (Prompt Director), Final It, & Thumbnail Picker (v5.9.0) */
let SE_CTX = null;
let SE_ATTACHMENTS = [];
let FIN_CTX = null;
let TH_CTX = null;

let CREATIVE_PRESETS = null;
async function ensureCreativePresets() {
  if (CREATIVE_PRESETS || location.protocol === "file:") return CREATIVE_PRESETS;
  try { CREATIVE_PRESETS = await apiFetch("/api/creative/presets"); } catch {}
  return CREATIVE_PRESETS;
}
function _renderSeStyleDropdowns(capPick = "auto", camPick = "auto", txPick = "auto", placePick = "auto") {
  const cp = CREATIVE_PRESETS || { caption_styles: [], caption_placements: [], camera_styles: [], transition_styles: [] };
  const capGroups = new Map();
  for (const x of (cp.caption_styles || [])) {
    const g = x.group || "Styles";
    if (!capGroups.has(g)) capGroups.set(g, []);
    capGroups.get(g).push({ value: x.id, label: x.label, badge: x.badge || "", badgeCls: x.badge === "HOT" ? "warn" : (x.badge === "NEW" ? "blue" : (x.badge === "AUTO" ? "ok" : "")) });
  }
  const plGroups = new Map();
  for (const x of (cp.caption_placements || [])) {
    const g = x.group || "Positions";
    if (!plGroups.has(g)) plGroups.set(g, []);
    plGroups.get(g).push({ value: x.id, label: x.label, badge: x.badge || "", badgeCls: x.badge === "HOT" ? "warn" : (x.badge === "NEW" ? "blue" : (x.badge === "AUTO" ? "ok" : "")) });
  }
  _renderCustomDd("seCapDd", "seCapStyle", Array.from(capGroups.entries()).map(([label, items]) => ({ label, items })), capPick, "_refreshSeStylePreviews");
  _renderCustomDd("sePlaceDd", "sePlaceStyle", Array.from(plGroups.entries()).map(([label, items]) => ({ label, items })), placePick, "_refreshSeStylePreviews");
  _renderCustomDd("seCamDd", "seCamStyle", [{
    label: "Camera Movement",
    items: (cp.camera_styles || []).map((x) => ({ value: x.id, label: x.label, badge: x.id === "auto" ? "AUTO" : "", badgeCls: "ok" })),
  }], camPick, "_refreshSeStylePreviews");
  _renderCustomDd("seTxDd", "seTxStyle", [{
    label: "Optical Transitions",
    items: (cp.transition_styles || []).map((x) => ({ value: x.id, label: x.label, badge: x.id === "auto" ? "AUTO" : "", badgeCls: "ok" })),
  }], txPick, "_refreshSeStylePreviews");
  _refreshSeStylePreviews();
}
const _ACTOR_SIL_SVG = `<svg class="sp-actor-svg" viewBox="0 0 120 120" aria-hidden="true">
  <defs><linearGradient id="ovSil" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#475569"/><stop offset="100%" stop-color="#0f172a"/></linearGradient></defs>
  <ellipse cx="60" cy="40" rx="19" ry="22" fill="url(#ovSil)"/>
  <path d="M22 122 C24 82, 42 70, 60 70 C78 70, 96 82, 98 122 Z" fill="url(#ovSil)"/>
</svg>`;
function _capDemoHtml(id) {
  const s = id || "editorial_frameless";
  if (s === "karaoke_highlight") return `<div class="cap-demo karaoke_highlight"><span class="kw w1">Watch</span> <span class="kw w2">This</span> <span class="kw w3">Now</span></div>`;
  if (s === "stacked_punch") return `<div class="cap-demo ${esc(s)}"><span>MAKE IT</span><b>VIRAL</b></div>`;
  if (s === "beast_bold") return `<div class="cap-demo ${esc(s)}"><b>WIN</b> BIG</div>`;
  if (s === "outline_ghost") return `<div class="cap-demo outline_ghost">IMPACT</div>`;
  if (s === "typewriter_doc") return `<div class="cap-demo ${esc(s)}">Case file #04</div>`;
  if (s === "minimal_mono") return `<div class="cap-demo ${esc(s)}">&gt; precision_4k</div>`;
  return `<div class="cap-demo ${esc(s)}">Edit <b>Smarter</b></div>`;
}
function _curvedSvgDemo(invert = false, uid = "a") {
  const d = invert ? "M 22 68 Q 100 108 178 68" : "M 22 44 Q 100 2 178 44";
  return `<svg class="sp-curved-svg" viewBox="0 0 200 100" aria-hidden="true">
    <defs><path id="arc_${uid}" d="${d}"/></defs>
    <text fill="#facc15" stroke="#000" stroke-width="2.2" paint-order="stroke" font-family="Impact,Arial Black,sans-serif" font-size="18" font-weight="900" letter-spacing="1.5">
      <textPath href="#arc_${uid}" startOffset="50%" text-anchor="middle">WATCH THIS</textPath>
    </text>
  </svg>`;
}
function _actorStageHtml(capId, placeId, uid = "p") {
  const pl = placeId || "safe_bottom";
  const inner = (pl === "curved_arc")
    ? _curvedSvgDemo(false, uid)
    : (pl === "curved_under" ? _curvedSvgDemo(true, uid) : _capDemoHtml(capId));
  return `<div class="sp-actor-stage">
    <div class="sp-actor-bg-glow"></div>
    <div class="sp-cap-layer pos-${esc(pl)}">${inner}</div>
    ${_ACTOR_SIL_SVG}
  </div>`;
}
function _refreshSeStylePreviews() {
  const row = document.getElementById("seLivePreviewRow");
  if (!row) return;
  const cap = document.getElementById("seCapStyle")?.value || "auto";
  const pl = document.getElementById("sePlaceStyle")?.value || "auto";
  const cam = document.getElementById("seCamStyle")?.value || "auto";
  const tx = document.getElementById("seTxStyle")?.value || "auto";
  row.innerHTML = `
    <div class="sp-mini-card" onclick="openStylePreviewModal('caption')" title="Browse all 15 caption styles">
      <div class="sp-mini-stage">${_actorStageHtml(cap, pl === 'auto' ? 'safe_bottom' : pl, 'm1')}</div>
      <div class="sp-mini-foot"><span>Style</span><b>All 15 ↗</b></div>
    </div>
    <div class="sp-mini-card" onclick="openStylePreviewModal('placement')" title="Browse all 12 placements (Behind Actor, Curved, Above Head...)">
      <div class="sp-mini-stage">${_actorStageHtml(cap === 'auto' ? 'hormozi_pop' : cap, pl === 'auto' ? 'behind_actor' : pl, 'm2')}</div>
      <div class="sp-mini-foot"><span>Placement</span><b>All 12 ↗</b></div>
    </div>
    <div class="sp-mini-card" onclick="openStylePreviewModal('camera')" title="Browse all 7 camera motion previews">
      <div class="sp-mini-stage"><div class="cam-scene ${esc(cam)}"><div class="cam-grid-ov"></div><div class="cam-face-box"></div></div></div>
      <div class="sp-mini-foot"><span>Camera</span><b>All 7 ↗</b></div>
    </div>
    <div class="sp-mini-card" onclick="openStylePreviewModal('tx')" title="Browse all 18 unique transition previews">
      <div class="sp-mini-stage"><div class="tx-stage"><div class="tx-a">A</div><div class="tx-b ${esc(tx)}">B</div></div></div>
      <div class="sp-mini-foot"><span>Transition</span><b>All 18 ↗</b></div>
    </div>`;
}
let SP_TAB = "caption";
async function openStylePreviewModal(tab = "caption") {
  await ensureCreativePresets();
  SP_TAB = tab;
  openModal("modalStylePreview");
  setStylePreviewTab(tab);
}
function setStylePreviewTab(tab) {
  SP_TAB = tab;
  document.querySelectorAll("[data-sp-tab]").forEach((b) => b.classList.toggle("active", b.dataset.spTab === tab));
  const grid = document.getElementById("spGalleryGrid");
  const cp = CREATIVE_PRESETS || { caption_styles: [], caption_placements: [], camera_styles: [], transition_styles: [] };
  if (!grid) return;
  const curCap = document.getElementById("seCapStyle")?.value || "auto";
  const curPl = document.getElementById("sePlaceStyle")?.value || "auto";
  const curCam = document.getElementById("seCamStyle")?.value || "auto";
  const curTx = document.getElementById("seTxStyle")?.value || "auto";
  if (tab === "caption") {
    grid.innerHTML = (cp.caption_styles || []).map((x, i) => `
      <button type="button" class="sp-card${curCap === x.id ? ' sel' : ''}" onclick="pickStyleFromGallery('caption','${esc(x.id)}')">
        <div class="sp-mini-stage">${_actorStageHtml(x.id, curPl === 'auto' ? 'safe_bottom' : curPl, 'c' + i)}</div>
        <div class="sp-card-meta">
          <div class="sp-card-title"><span>${esc(x.label)}</span>${x.badge ? `<span class="badge ${x.badge==='HOT'?'miss':'ok'}">${esc(x.badge)}</span>` : ""}</div>
          <div class="sp-card-desc">${esc(x.group || '')}</div>
        </div>
      </button>`).join("");
  } else if (tab === "placement") {
    grid.innerHTML = (cp.caption_placements || []).map((x, i) => `
      <button type="button" class="sp-card${curPl === x.id ? ' sel' : ''}" onclick="pickStyleFromGallery('placement','${esc(x.id)}')">
        <div class="sp-mini-stage">${_actorStageHtml(x.id === 'behind_actor' ? 'hormozi_pop' : (curCap === 'auto' ? 'hormozi_pop' : curCap), x.id, 'p' + i)}</div>
        <div class="sp-card-meta">
          <div class="sp-card-title"><span>${esc(x.label)}</span>${x.badge ? `<span class="badge ${x.badge==='HOT'?'miss':'ok'}">${esc(x.badge)}</span>` : ""}</div>
          <div class="sp-card-desc">${esc(x.desc || '')}</div>
        </div>
      </button>`).join("");
  } else if (tab === "camera") {
    grid.innerHTML = (cp.camera_styles || []).map((x) => `
      <button type="button" class="sp-card${curCam === x.id ? ' sel' : ''}" onclick="pickStyleFromGallery('camera','${esc(x.id)}')">
        <div class="sp-mini-stage"><div class="cam-scene ${esc(x.id)}"><div class="cam-grid-ov"></div><div class="cam-face-box"></div></div></div>
        <div class="sp-card-meta">
          <div class="sp-card-title"><span>${esc(x.label)}</span></div>
          <div class="sp-card-desc">${esc(x.desc || '')}</div>
        </div>
      </button>`).join("");
  } else {
    grid.innerHTML = (cp.transition_styles || []).map((x) => `
      <button type="button" class="sp-card${curTx === x.id ? ' sel' : ''}" onclick="pickStyleFromGallery('tx','${esc(x.id)}')">
        <div class="sp-mini-stage"><div class="tx-stage"><div class="tx-a">SCENE A</div><div class="tx-b ${esc(x.id)}">SCENE B</div></div></div>
        <div class="sp-card-meta">
          <div class="sp-card-title"><span>${esc(x.label)}</span></div>
          <div class="sp-card-desc">${x.xfade ? `Optical xfade: ${esc(x.xfade)}` : 'Smart rhythm / crisp cut'}</div>
        </div>
      </button>`).join("");
  }
}
function pickStyleFromGallery(tab, id) {
  const cap = tab === "caption" ? id : (document.getElementById("seCapStyle")?.value || "auto");
  const pl = tab === "placement" ? id : (document.getElementById("sePlaceStyle")?.value || "auto");
  const cam = tab === "camera" ? id : (document.getElementById("seCamStyle")?.value || "auto");
  const tx = tab === "tx" ? id : (document.getElementById("seTxStyle")?.value || "auto");
  _renderSeStyleDropdowns(cap, cam, tx, pl);
  closeModal("modalStylePreview");
  toast(`Selected: ${id.replace(/_/g, " ")}`);
}
function applySeBlueprint(bpId) {
  const bp = (CREATIVE_PRESETS?.blueprints || []).find((x) => x.id === bpId);
  if (!bp) return;
  document.getElementById("sePrompt").value = bp.prompt;
  _renderSeStyleDropdowns(bp.caption_style || "auto", bp.camera_style || "auto", bp.transition_style || "auto");
  toast(`Applied "${bp.name}" blueprint!`);
}
async function openInDesktopEditor(rel, editor) {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/open-in-editor", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: rel, editor }) });
    toast(`Opened ${d.file} in ${d.editor}`);
  } catch (e) { toast(e.message, 4500); }
}

function openStartEditModal(rel, name, cli, ep, isChange = false, prevPrompt = "") {
  SE_CTX = { rel, name, cli, ep, isChange };
  SE_ATTACHMENTS = [];
  renderSeAttachments();
  const _card = (META.client_cards || []).find((c) => c.slug === cli);
  const _ls = _card?.learned_style;
  const _txNorm = { crisp_hard_cut: "hard_cut", clean_cut: "hard_cut", smooth_dissolve: "dissolve" };
  const preCap = (_ls?.has_style && _ls.caption_style) ? _ls.caption_style : "auto";
  const preCam = (_ls?.has_style && _ls.camera_style) ? _ls.camera_style : "auto";
  const preTx = (_ls?.has_style && _ls.transition_style) ? (_txNorm[_ls.transition_style] || _ls.transition_style) : "auto";
  ensureCreativePresets().then(() => _renderSeStyleDropdowns(preCap, preCam, preTx));
  document.getElementById("seHeading").textContent = isChange ? "Prompt Director — Request Changes" : "Prompt Director — Start Edit";
  document.getElementById("seThumb").innerHTML = `<img src="${thumbUrl(rel)}" alt="" />`;
  document.getElementById("seVideoName").textContent = name;
  document.getElementById("seVideoMeta").textContent = `${cli} / ${ep}`;
  const pn = document.getElementById("sePrevNote");
  if (isChange && prevPrompt) { pn.textContent = `Previous direction: "${prevPrompt}"`; pn.classList.remove("hide"); }
  else pn.classList.add("hide");
  document.getElementById("sePrompt").value = isChange ? prevPrompt : "";
  document.getElementById("sePlanBox").classList.add("hide");
  const card = (META.client_cards || []).find((c) => c.slug === cli);
  const bz = document.getElementById("seBizBox");
  if (card?.has_profile && card.business_summary) {
    bz.classList.remove("hide");
    document.getElementById("seBizTxt").textContent = card.business_summary;
  } else {
    bz.classList.add("hide");
  }
  const ls = card?.learned_style;
  const lb = document.getElementById("seLearnedBox");
  if (ls?.has_style) {
    lb.classList.remove("hide");
    document.getElementById("seApplyStyle").checked = true;
    document.getElementById("seLearnedTxt").textContent = ls.auto_summary || `${ls.lut} · ${ls.pacing} · ${ls.target_lufs} LUFS`;
  } else {
    lb.classList.add("hide");
    document.getElementById("seApplyStyle").checked = false;
  }
  const aiTxt = document.getElementById("seAiBrainTxt");
  if (aiTxt) {
    aiTxt.textContent = "Script Engine: Local Whisper + Script Matcher (checking external AI...)";
    if (LIVE) {
      apiFetch("/api/ai/config").then((cfg) => {
        const extras = Object.entries(cfg?.entries || {}).filter(([k, v]) => k !== "local_builtin" && v?.enabled);
        if (extras.length) {
          aiTxt.innerHTML = `<strong>Script Engine:</strong> AI Active (${extras.map(([k, v]) => esc(`${k} · ${v.model}`)).join(", ")}) + Local Whisper`;
        } else {
          aiTxt.innerHTML = `<strong>Script Engine:</strong> Local Whisper + Smart Script Matcher (optional: connect <b>Gemini Free</b> or <b>Ollama</b> for deeper Antigravity-level planning)`;
        }
      }).catch(() => {});
    }
  }
  const hp = document.getElementById("seHistPreview");
  hp.classList.add("hide");
  hp.innerHTML = "";
  if (LIVE && rel) {
    apiFetch(`/api/video/history?path=${encodeURIComponent(rel)}`).then((hd) => {
      if (hd?.items?.length) {
        hp.innerHTML = `<strong>Previous Changes (${hd.count}):</strong> ` + hd.items.slice(0, 3).map((x) => `<span class="se-hist-chip">${esc(x.action)}: ${esc((x.detail || '').slice(0, 68))}</span>`).join(" ");
        hp.classList.remove("hide");
      }
    }).catch(() => {});
  }
  openModal("modalStartEdit");
  setTimeout(() => document.getElementById("sePrompt").focus(), 60);
}
function setSePreset(txt) { document.getElementById("sePrompt").value = txt; }

async function previewStartEditPlan() {
  if (!LIVE) { toast("Backend offline"); return; }
  const prompt = val("sePrompt") || "Clean modern video with crisp clarity";
  try {
    const d = await apiFetch("/api/direct", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, client: SE_CTX?.cli || ACTIVE_CLIENT }) });
    const box = document.getElementById("sePlanBox");
    box.textContent = JSON.stringify(d.plan, null, 2);
    box.classList.remove("hide");
    toast(`Plan ready (${(d.plan.ai_models_enabled || ["local_builtin"]).length} AI model(s))`);
  } catch (e) { toast(e.message, 4500); }
}

function renderSeAttachments() {
  const box = document.getElementById("seAttachChips");
  if (!box) return;
  if (!SE_ATTACHMENTS.length) {
    box.classList.add("hide");
    box.innerHTML = "";
    return;
  }
  box.classList.remove("hide");
  box.innerHTML = SE_ATTACHMENTS.map((a, i) => `
    <span class="se-att-chip">
      ${a.kind === "image" ? `<img src="${mediaUrl(a.rel)}" alt="" />` : ""}
      <span>${esc(a.name)}</span>
      <button type="button" onclick="SE_ATTACHMENTS.splice(${i},1);renderSeAttachments()" aria-label="Remove">×</button>
    </span>`).join("");
}

document.getElementById("seAttachInput")?.addEventListener("change", async (e) => {
  const files = Array.from(e.target.files || []);
  if (!files.length || !SE_CTX) return;
  for (const f of files) {
    const low = f.name.toLowerCase();
    const isImg = /\.(jpg|jpeg|png|webp)$/.test(low);
    const isVid = /\.(mp4|mov|mkv|webm|m4v)$/.test(low);
    const isAud = /\.(mp3|wav|m4a)$/.test(low);
    const bucket = isAud ? "music" : ((isImg || isVid) ? "broll" : "brief");
    try {
      const up = await uploadOne(f, SE_CTX.cli, SE_CTX.ep, bucket);
      SE_ATTACHMENTS.push({
        name: f.name,
        rel: up.rel || `clients/${SE_CTX.cli}/assets/broll/${f.name}`,
        kind: isImg ? "image" : (isVid ? "video" : (isAud ? "audio" : "doc")),
      });
      renderSeAttachments();
    } catch (err) {
      toast(`Attach failed (${f.name}): ${err.message}`, 4500);
    }
  }
  toast(`Attached ${files.length} file(s) to prompt!`);
  e.target.value = "";
});

async function submitStartEdit() {
  if (!LIVE || !SE_CTX) return;
  const prompt = val("sePrompt") || "Clean modern video with crisp clarity and balanced audio";
  try {
    const d = await apiFetch("/api/start-edit", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        path: SE_CTX.rel, client: SE_CTX.cli, folder: SE_CTX.ep, prompt,
        agentic_mode: true,
        apply_learned_style: document.getElementById("seApplyStyle").checked,
        attachments: SE_ATTACHMENTS,
        split_scenes: true,
        pacing: "auto",
        caption_style: document.getElementById("seCapStyle")?.value || "auto",
        caption_placement: document.getElementById("sePlaceStyle")?.value || "auto",
        camera_style: document.getElementById("seCamStyle")?.value || "auto",
        transition_style: document.getElementById("seTxStyle")?.value || "auto",
        music_track: "auto",
        enable_elements: true,
        enable_broll: true,
        enable_sfx: true,
        enable_captions: true,
        enable_progress_bar: true,
        fix_exposure: true,
      }) });
    closeModal("modalStartEdit");
    toast(`Producing v${d.version} ${d.agentic_mode ? "Agentic Crew" : ""} Preview${d.learned_applied ? " (aligned to brand style)" : ""} (${d.job_id})`);
    refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

/* Client Self-Learning Brand Style Modal (v6.0.0) */
async function openClientStyleModal() {
  if (!LIVE || !ACTIVE_CLIENT) { toast("Select a client first"); return; }
  document.getElementById("csTitle").textContent = `Brand Style — ${ACTIVE_CLIENT}`;
  document.getElementById("csRefHint").textContent = `Saves into clients/${ACTIVE_CLIENT}/assets/style_references/ (100% private & local)`;
  openModal("modalClientStyle");
  await refreshClientStyleModal();
}
async function refreshClientStyleModal() {
  if (!ACTIVE_CLIENT) return;
  try {
    const d = await apiFetch(`/api/style/status?client=${encodeURIComponent(ACTIVE_CLIENT)}`);
    const grid = document.getElementById("csRefsGrid");
    if (!d.refs?.length) {
      grid.innerHTML = `<div style="color:var(--subtle);font-size:12.5px;grid-column:1/-1">No reference videos uploaded yet. Upload a sample above (or click <b>Learn Style</b> on any Final Export video).</div>`;
    } else {
      grid.innerHTML = d.refs.map((r) => `
        <div class="media-card">
          <div class="thumb-wrap" onclick="openPlayer('${esc(r.rel)}','${esc(r.name)}')">
            <img src="${thumbUrl(r.rel)}" loading="lazy" alt="${esc(r.name)}" />
            <span class="thumb-tag preview">REF</span>
          </div>
          <div class="media-info">
            <div class="media-name" title="${esc(r.name)}">${esc(r.name)}</div>
            <div class="media-actions">
              <button class="act-btn" onclick="learnStyleFromVideo('${esc(r.rel)}','${esc(ACTIVE_CLIENT)}')">Learn This</button>
              <button class="act-btn del" style="margin-left:auto" onclick="confirmDeleteOne('${esc(r.rel)}','${esc(r.name)}')">Trash</button>
            </div>
          </div>
        </div>`).join("");
    }
    const prefs = d.style?.preferences || {};
    const pc = document.getElementById("csProfileCard");
    if (prefs.lut || prefs.auto_summary) {
      pc.classList.remove("hide");
      document.getElementById("csUpdatedAt").textContent = d.style.updated_at || "Learned";
      document.getElementById("csSummary").textContent = prefs.auto_summary || "Style profile ready.";
      document.getElementById("csChips").innerHTML = [
        prefs.vision_used ? `<span class="mpill style-on">Vision AI (${esc(prefs.vision_model || 'Gemini')})</span>` : "",
        prefs.lut ? `<span class="mpill style-on">LUT: ${esc(prefs.lut.replace('.cube',''))}</span>` : "",
        prefs.caption_style ? `<span class="mpill preview">Captions: ${esc(prefs.caption_style.replace(/_/g,' '))}</span>` : "",
        prefs.camera_style ? `<span class="mpill cuts">Camera: ${esc(prefs.camera_style.replace(/_/g,' '))}</span>` : "",
        prefs.transition_style ? `<span class="mpill cuts">TX: ${esc(prefs.transition_style.replace(/_/g,' '))}</span>` : "",
        prefs.pacing ? `<span class="mpill raw">Pacing: ${esc(prefs.pacing.replace(/_/g,' '))} (${prefs.avg_shot_sec}s/shot)</span>` : "",
        prefs.clarity ? `<span class="mpill">Clarity: ${prefs.clarity}</span>` : "",
        prefs.target_lufs ? `<span class="mpill preview">${prefs.target_lufs} LUFS</span>` : "",
        prefs.bpm ? `<span class="mpill final">${prefs.bpm} BPM</span>` : "",
      ].filter(Boolean).join("");
    } else {
      pc.classList.add("hide");
    }
    document.getElementById("csNotes").value = d.style?.custom_notes || "";
  } catch (e) { toast(e.message, 4500); }
}
document.getElementById("csRefInput")?.addEventListener("change", async (e) => {
  const files = e.target.files; if (!files?.length || !ACTIVE_CLIENT) return;
  const wrap = document.getElementById("csProgWrap"); wrap.classList.remove("hide");
  let ok = 0;
  for (const f of files) {
    document.getElementById("csLabel").textContent = `Uploading ${f.name}...`;
    try {
      await new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${API}/api/upload?client=${encodeURIComponent(ACTIVE_CLIENT)}&folder=style_ref&bucket=style_ref&file=${encodeURIComponent(f.name)}`);
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) {
            const pct = Math.round((ev.loaded / ev.total) * 100);
            document.getElementById("csPct").textContent = `${pct}%`;
            document.getElementById("csBar").style.width = `${pct}%`;
          }
        };
        xhr.onload = () => xhr.status < 300 ? resolve() : reject(new Error(`HTTP ${xhr.status}`));
        xhr.onerror = () => reject(new Error("Network error"));
        xhr.send(f);
      });
      ok++;
    } catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  wrap.classList.add("hide"); e.target.value = "";
  if (ok) { toast(`Uploaded ${ok} reference video(s)! Click Learn Style Now.`); await refreshClientStyleModal(); await loadMeta(); }
});
async function runLearnClientStyle() {
  if (!LIVE || !ACTIVE_CLIENT) return;
  try {
    const d = await apiFetch("/api/style/learn", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: ACTIVE_CLIENT, custom_notes: val("csNotes") }) });
    toast(`Learning style from references (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}
async function learnStyleFromVideo(rel, cli) {
  if (!LIVE) return;
  try {
    const d = await apiFetch("/api/style/learn", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: cli, path: rel }) });
    toast(`Learning style from video in background (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}
async function saveClientStyleNotes() {
  if (!LIVE || !ACTIVE_CLIENT) return;
  try {
    await apiFetch("/api/style/save-notes", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: ACTIVE_CLIENT, custom_notes: val("csNotes") }) });
    toast("Style notes saved!"); await refreshClientStyleModal(); await loadMeta();
  } catch (e) { toast(e.message, 4500); }
}
async function clearClientStyle() {
  if (!LIVE || !ACTIVE_CLIENT) return;
  try {
    await apiFetch("/api/style/clear", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: ACTIVE_CLIENT }) });
    toast("Client learned style reset."); await refreshClientStyleModal(); await loadMeta();
  } catch (e) { toast(e.message, 4500); }
}

/* Multi-Scene Breakdown Viewer (v6.4.0) */
function _fmtSec(sec) {
  const s = Math.max(0, Math.round(+sec || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}
async function openScenesModal(rel, name) {
  if (!rel) return;
  document.getElementById("scenesTitle").textContent = `Scenes — ${name || rel.split("/").pop()}`;
  document.getElementById("scenesMeta").textContent = "Loading scenes breakdown...";
  const grid = document.getElementById("scenesGrid");
  grid.innerHTML = "";
  openModal("modalScenes");
  try {
    const d = await apiFetch(`/api/video/scenes?path=${encodeURIComponent(rel)}`);
    if (!d.scene_count || !d.scenes?.length) {
      document.getElementById("scenesMeta").textContent = "No multi-scene breakdown generated for this video yet.";
      grid.innerHTML = `<div class="empty" style="grid-column:1/-1;padding:24px"><h3>Not split into scenes yet</h3><p>Click <b>Start Edit</b> or <b>Changes</b> with <b>Split into scenes</b> checked to automatically generate distinct scenes with framing &amp; transitions.</p></div>`;
      return;
    }
    const m = d.manifest || {};
    const ca = m.creative_applied || {};
    document.getElementById("scenesMeta").textContent =
      `${d.scene_count} scenes · Method: ${(m.method || "beats").replace(/_/g, " ")} · Avg ${m.avg_sec || 0}s/scene · ${m.resolution || ""} ${m.fps || ""}p · LUT: ${m.lut || "auto"} · Transitions: ${(m.transitions_used || []).join(", ") || "hard cut"}`;
    const cStrip = document.getElementById("scenesCreative");
    const pills = [];
    if (ca.plan_engine) pills.push(`Engine: ${ca.plan_engine.startsWith("ai:") ? "AI " + ca.plan_engine.slice(3) : "Local Script Matcher"}`);
    if (ca.script_segments) pills.push(`Script: ${ca.script_segments} sentences`);
    if (ca.music_track) pills.push(`Music: ${ca.music_track}`);
    if (ca.sfx_count) pills.push(`SFX: ${ca.sfx_count} cues`);
    if (ca.broll_used?.length) pills.push(`Script B-Roll: ${ca.broll_used.join(", ")}`);
    else pills.push(`Script B-Roll: 0 unrelated skipped`);
    if (ca.elements_added?.length) pills.push(`Elements: ${ca.elements_added.length} animated`);
    if (ca.captions_groups) pills.push(`Captions: ${ca.captions_groups} (${ca.captions_style || 'auto'})`);
    if (ca.captions_placement) pills.push(`Placement: ${ca.captions_placement.replace(/_/g, ' ')}`);
    if (ca.dynamic_auto_mix) pills.push(`Dynamic Auto Multi-Mix`);
    if (ca.camera_style) pills.push(`Camera: ${ca.camera_style.replace(/_/g, ' ')}`);
    if (ca.progress_bar) pills.push(`Progress Bar: ON`);
    if (ca.lut) pills.push(`LUT: ${ca.lut}`);
    if (ca.tools_used?.length) pills.push(`Tools Used: ${ca.tools_used.join(" · ")}`);
    if (pills.length) {
      cStrip.innerHTML = pills.map((p) => `<span class="creative-pill">${esc(p)}</span>`).join("");
      cStrip.classList.remove("hide");
    } else {
      cStrip.classList.add("hide");
    }
    const agBox = document.getElementById("scenesAgentBox");
    const ar = d.agent_report;
    if (agBox && ar && Array.isArray(ar.trace) && ar.trace.length) {
      agBox.innerHTML = `<div class="agent-trace-head">
          <span>7-Agent Crew Trace</span>
          <span class="badge ${ar.passed_all_gates ? 'ok' : 'miss'}">${ar.passed_all_gates ? 'All Gates Passed' : 'Auto-Patched'} · ${ar.passes_run || 1} pass${ar.passes_run === 1 ? '' : 'es'}</span>
          ${ar.vision_score != null ? `<span class="badge ok">Vision ${ar.vision_score}/100</span>` : ""}
          ${ar.lufs != null ? `<span class="badge">${ar.lufs} LUFS</span>` : ""}
          <span class="sys-sub" style="margin-left:auto">${ar.elapsed_sec || 0}s</span>
        </div>
        ${ar.vision_summary ? `<div style="margin-bottom:6px;color:#14532d"><strong>Critic:</strong> ${esc(ar.vision_summary)}</div>` : ""}
        <div class="agent-trace-list">${ar.trace.map((st) => `<div class="agent-step ${esc(st.status || 'ok')}"><span class="agent-role">${esc(st.agent)}</span><span>${esc(st.message)}</span></div>`).join("")}</div>`;
      agBox.classList.remove("hide");
    } else if (agBox) {
      agBox.classList.add("hide");
    }
    grid.innerHTML = d.scenes.map((sc) => `
      <div class="scene-card" onclick="closeModal('modalScenes');openPlayer('${esc(sc.clip_rel)}','Scene ${sc.index}: ${esc(sc.role)}')">
        <div class="scene-thumb">
          ${sc.thumb_rel ? `<img src="${mediaUrl(sc.thumb_rel)}" loading="lazy" alt="Scene ${sc.index}" />` : `<span class="mono" style="color:#94a3b8;font-size:12px">S${String(sc.index).padStart(2, "0")}</span>`}
          <span class="scene-idx">S${String(sc.index).padStart(2, "0")}</span>
          <span class="scene-time">${_fmtSec(sc.start_sec)} – ${_fmtSec(sc.end_sec)}</span>
        </div>
        <div class="scene-body">
          <div class="scene-role">${esc(sc.role || `Scene ${sc.index}`)}</div>
          <div class="scene-detail">${esc(sc.framing || "Wide")} · ${Number(sc.duration_sec || 0).toFixed(1)}s</div>
          ${(sc.cap_style || sc.cap_place) ? `<div style="display:flex;gap:4px;flex-wrap:wrap;margin:3px 0">
            ${sc.cap_style ? `<span class="mpill" style="font-size:9.5px;padding:1px 5px">${esc(sc.cap_style.replace(/_/g,' '))}</span>` : ""}
            ${sc.cap_place ? `<span class="mpill cuts" style="font-size:9.5px;padding:1px 5px">${esc(sc.cap_place.replace(/_/g,' '))}</span>` : ""}
          </div>` : ""}
          ${sc.script_text ? `<div class="scene-script" title="${esc(sc.script_text)}">"${esc(sc.script_text.slice(0, 58))}${sc.script_text.length > 58 ? '…' : ''}"</div>` : ""}
          <div class="scene-tx">${sc.transition_in && sc.transition_in !== "none" ? `In: ${esc(sc.transition_in.replace(/_/g, " "))}` : "Opening shot"}${sc.broll ? ` · + ${esc(sc.broll)}` : (sc.callout ? ` · ${esc(sc.callout)}` : "")}</div>
        </div>
      </div>`).join("");
  } catch (e) {
    document.getElementById("scenesMeta").textContent = "";
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1">${esc(e.message)}</div>`;
  }
}

/* Per-Video Change History Timeline (v6.3.0) */
let HIST_CTX = null;
async function openHistoryModal(rel, name) {
  if (!rel) return;
  HIST_CTX = { rel, name: name || rel.split("/").pop() };
  document.getElementById("histTitle").textContent = `Change History — ${HIST_CTX.name}`;
  document.getElementById("histNoteInput").value = "";
  openModal("modalHistory");
  await refreshHistoryModal();
}
async function refreshHistoryModal() {
  if (!HIST_CTX) return;
  const tl = document.getElementById("histTimeline");
  try {
    const d = await apiFetch(`/api/video/history?path=${encodeURIComponent(HIST_CTX.rel)}`);
    document.getElementById("histSummary").textContent = d.count
      ? `${d.count} change${d.count === 1 ? "" : "s"} recorded for this file (tracks edits, previews, scores, renames & moves)`
      : "No changes recorded yet. Actions like Upload, Start Edit, Changes, Preview, Final It, Reopen, Score, Rename & Move are logged automatically.";
    if (!d.items?.length) {
      tl.innerHTML = `<div class="empty" style="padding:22px"><h3>No history yet</h3><p>Add a manual note above or run an action on this video.</p></div>`;
      return;
    }
    tl.innerHTML = d.items.map((it) => `
      <div class="hist-item">
        <span class="hist-dot ${esc(it.action || 'note')}"></span>
        <div class="hist-meta">
          <span class="hist-act">${esc(it.action || 'change')}</span>
          <span class="hist-time">${esc(it.at || '')}</span>
        </div>
        <div class="hist-detail">${esc(it.detail || '')}</div>
      </div>`).join("");
  } catch (e) { tl.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
}
async function submitHistoryNote() {
  if (!HIST_CTX) return;
  const note = val("histNoteInput"); if (!note) return;
  try {
    await apiFetch("/api/video/history/note", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: HIST_CTX.rel, note }),
    });
    document.getElementById("histNoteInput").value = "";
    toast("Note added to video history!");
    await refreshHistoryModal();
    await loadMeta();
  } catch (e) { toast(e.message, 4500); }
}

/* Send Final Export back to Cuts or Preview (if finalized by mistake) */
let RO_CTX = null;
function openReopenModal(rel, name, cli, ep) {
  RO_CTX = { rel, name, cli, ep };
  document.getElementById("roName").textContent = name;
  openModal("modalReopen");
}
async function submitReopen(stage) {
  if (!LIVE || !RO_CTX) return;
  try {
    const d = await apiFetch("/api/final/reopen", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: RO_CTX.rel, client: RO_CTX.cli, folder: RO_CTX.ep, stage }),
    });
    closeModal("modalReopen");
    toast(`Moved to ${stage === "preview" ? "Preview (Watermark)" : "Cuts"}!`);
    await loadMeta();
    openClientEpisodes(RO_CTX.cli, RO_CTX.ep, d.stage);
  } catch (e) { toast(e.message, 4500); }
}

function openFinalizeModal(rel, cli, ep) {
  FIN_CTX = { rel, cli, ep };
  document.getElementById("finTitle").value = ep.replace(/_/g, " ").toUpperCase();
  document.getElementById("finSub").value = "";
  openModal("modalFinalize");
}
async function submitFinalize() {
  if (!LIVE || !FIN_CTX) return;
  try {
    const d = await apiFetch("/api/finalize-preview", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: FIN_CTX.rel, client: FIN_CTX.cli, folder: FIN_CTX.ep, title: val("finTitle"), subtitle: val("finSub") }) });
    closeModal("modalFinalize");
    toast(`Exporting Final + 3 Thumbnails (${d.job_id})`);
    refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

async function openThumbsModal(videoRel, cli, ep) {
  TH_CTX = { videoRel, cli, ep };
  document.getElementById("thModalTitle").value = ep.replace(/_/g, " ").toUpperCase();
  document.getElementById("thModalSub").value = "";
  openModal("modalThumbs");
  await refreshThumbsModal();
}
async function refreshThumbsModal() {
  if (!TH_CTX) return;
  const grid = document.getElementById("thModalGrid");
  try {
    const d = await apiFetch(`/api/thumbnails/list?client=${encodeURIComponent(TH_CTX.cli)}&folder=${encodeURIComponent(TH_CTX.ep)}`);
    if (!d.items?.length) {
      grid.innerHTML = `<div class="empty" style="grid-column:1/-1"><h3>No thumbnails yet</h3><p>Click <b>Regenerate 3</b> or <b>Upload Custom</b> above.</p></div>`;
      return;
    }
    grid.innerHTML = d.items.map((it) => `
      <div class="th-card${it.is_cover ? ' cover' : ''}">
        <img src="${mediaUrl(it.rel)}&t=${Date.now()}" alt="${esc(it.name)}" onclick="openPlayer('${esc(it.rel)}','${esc(it.name)}')" />
        <div class="th-foot">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(it.name)}">${esc(it.name)}</span>
          ${it.is_cover ? `<span class="badge ok">Cover</span>` : `<button class="btn sec sm" onclick="selectEpisodeThumb('${esc(it.rel)}')">Set Cover</button>`}
        </div>
      </div>`).join("");
  } catch (e) { grid.innerHTML = `<div class="empty" style="grid-column:1/-1">${esc(e.message)}</div>`; }
}
async function selectEpisodeThumb(rel) {
  if (!TH_CTX) return;
  try {
    await apiFetch("/api/thumbnails/select", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: rel, client: TH_CTX.cli, folder: TH_CTX.ep }) });
    toast("Episode thumbnail updated!");
    await refreshThumbsModal();
    await loadMeta();
  } catch (e) { toast(e.message, 4500); }
}
async function regenEpisodeThumbs() {
  if (!TH_CTX) return;
  try {
    const d = await apiFetch("/api/thumbnails/generate", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: TH_CTX.videoRel, client: TH_CTX.cli, folder: TH_CTX.ep, title: val("thModalTitle"), subtitle: val("thModalSub") }) });
    toast(`Generating 3 thumbnails (${d.job_id})`);
    refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}
document.getElementById("thCustomInput")?.addEventListener("change", async (e) => {
  const f = e.target.files?.[0]; if (!f || !TH_CTX) return;
  try {
    await uploadOne(f, TH_CTX.cli, TH_CTX.ep, "thumbs");
    await apiFetch("/api/thumbnails/select", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: `clients/${TH_CTX.cli}/03_final_deliveries/${TH_CTX.ep}/thumbnails/${f.name}`, client: TH_CTX.cli, folder: TH_CTX.ep }) });
    toast("Custom thumbnail uploaded & set as cover!");
    await refreshThumbsModal();
    await loadMeta();
  } catch (err) { toast(err.message, 4500); }
  e.target.value = "";
});

function _fmtTok(n) {
  const x = Number(n || 0);
  return x >= 1000 ? `${(x / 1000).toFixed(1)}k` : `${x}`;
}

function _renderUsageHtml(ent) {
  const u = ent.usage;
  if (!u || (!ent.has_key && ent.kind !== "local")) return "";
  const q = u.quota || {};
  const calls = Number(u.today_requests || 0);
  const toks = Number(u.today_tokens_total || 0);
  const estMark = u.tokens_estimated ? "~" : "";
  const latTxt = u.last_latency_ms ? ` · ${(u.last_latency_ms / 1000).toFixed(1)}s` : "";
  const stBadge = u.last_status === "429 LIMIT"
    ? `<span class="ai-u-tag err">429 Limit</span>`
    : (u.last_status === "OK" ? `<span class="ai-u-tag ok">OK</span>` : "");

  // Case 1: OpenRouter exact credit balance API
  if (q.source === "exact_api" && q.credits_limit !== null && q.credits_limit !== undefined) {
    const used = Number(q.credits_used || 0);
    const lim = Math.max(0.0001, Number(q.credits_limit || 0));
    const left = Math.max(0, Number(q.credits_remaining ?? (lim - used)));
    const pct = Math.min(100, Math.round((used / lim) * 100));
    const cls = pct >= 85 ? "err" : (pct >= 60 ? "warn" : "ok");
    return `<div class="ai-usage-box">
      <div class="ai-usage-top"><span>Used: <b>$${used.toFixed(4)}</b> / $${lim.toFixed(2)} · Left: <b>$${left.toFixed(4)}</b></span><span class="ai-u-tag ok">Exact</span></div>
      <div class="ai-u-bar"><div class="ai-u-fill ${cls}" style="width:${pct}%"></div></div>
    </div>`;
  }
  // Case 2: Exact rate-limit headers from provider (Groq / Cerebras / Mistral / SambaNova / etc.)
  if (q.source === "exact_header" && q.limit_req && q.remaining_req !== null && q.remaining_req !== undefined) {
    const lim = Number(q.limit_req);
    const rem = Math.max(0, Number(q.remaining_req));
    const used = Math.max(0, lim - rem);
    const pct = Math.min(100, Math.round((used / Math.max(1, lim)) * 100));
    const cls = pct >= 85 ? "err" : (pct >= 60 ? "warn" : "ok");
    const rst = q.reset_req ? ` · resets ${esc(q.reset_req)}` : "";
    return `<div class="ai-usage-box">
      <div class="ai-usage-top"><span>Used: <b>${used}</b> / ${lim} req · Left: <b>${rem}</b>${rst}</span><span class="ai-u-tag ok">Exact</span></div>
      <div class="ai-u-bar"><div class="ai-u-fill ${cls}" style="width:${pct}%"></div></div>
    </div>`;
  }
  // Case 3: Local tracking (Gemini / NVIDIA don't return remaining daily quota headers)
  const cooledKeys = Object.keys(ent.cooldowns || {});
  const leftNote = cooledKeys.length ? `Cooldown (${cooledKeys.length} model)` : "Provider-managed";
  return `<div class="ai-usage-box">
    <div class="ai-usage-top">
      <span>Today: <b>${calls}</b> call${calls === 1 ? "" : "s"} · <b>${estMark}${_fmtTok(toks)}</b> tok${latTxt} · Left: <b>${esc(leftNote)}</b></span>
      <span>${stBadge} <span class="ai-u-tag">Local</span></span>
    </div>
  </div>`;
}

/* Custom SaaS Dropdown Widget (replaces ugly native Windows <select> popups) */
function _renderCustomDd(hostId, inputId, groups, curVal, onPickFnName, { disabled = false, placeholder = "Select..." } = {}) {
  const host = document.getElementById(hostId);
  if (!host) return;
  let curLabel = placeholder;
  let curBadge = "";
  for (const g of groups) {
    for (const it of g.items) {
      if (it.value === curVal) {
        curLabel = it.label;
        curBadge = it.badge || "";
      }
    }
  }
  const menuHtml = groups.filter((g) => g.items.length).map((g) => `
    ${g.label ? `<div class="cdd-group">${esc(g.label)}</div>` : ""}
    ${g.items.map((it) => {
      const sel = it.value === curVal;
      const bCls = it.badgeCls || "";
      return `<button type="button" class="cdd-opt${sel ? " sel" : ""}" data-val="${esc(it.value)}" onclick="_pickCustomDd('${esc(hostId)}','${esc(inputId)}',this.dataset.val,'${esc(onPickFnName)}')">
        <span class="cdd-opt-main">
          <span class="cdd-chk">${sel ? '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>' : ""}</span>
          <span class="cdd-opt-txt">${esc(it.label)}</span>
        </span>
        ${it.badge ? `<span class="cdd-badge ${esc(bCls)}">${esc(it.badge)}</span>` : ""}
      </button>`;
    }).join("")}
  `).join("");
  host.innerHTML = `
    <div class="cdd${disabled ? " dis" : ""}" id="${hostId}_wrap">
      <button type="button" class="cdd-btn" ${disabled ? "disabled" : ""} onclick="event.stopPropagation();_toggleCustomDd('${esc(hostId)}_wrap')">
        <span class="cdd-btn-txt">${esc(curLabel)}</span>
        ${curBadge ? `<span class="cdd-badge">${esc(curBadge)}</span>` : ""}
        <svg class="cdd-chev" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
      </button>
      <div class="cdd-menu hide">${menuHtml}</div>
    </div>`;
  const hid = document.getElementById(inputId);
  if (hid) hid.value = curVal;
}

function _toggleCustomDd(wrapId) {
  const wrap = document.getElementById(wrapId);
  if (!wrap || wrap.classList.contains("dis")) return;
  const menu = wrap.querySelector(".cdd-menu");
  const isOpen = !menu.classList.contains("hide");
  document.querySelectorAll(".cdd-menu").forEach((m) => m.classList.add("hide"));
  document.querySelectorAll(".cdd.open").forEach((w) => w.classList.remove("open"));
  if (!isOpen) {
    menu.classList.remove("hide");
    wrap.classList.add("open");
  }
}

function _pickCustomDd(hostId, inputId, val, onPickFnName) {
  const hid = document.getElementById(inputId);
  if (hid) hid.value = val;
  document.querySelectorAll(".cdd-menu").forEach((m) => m.classList.add("hide"));
  document.querySelectorAll(".cdd.open").forEach((w) => w.classList.remove("open"));
  // Update button label immediately
  const wrap = document.getElementById(`${hostId}_wrap`);
  if (wrap) {
    const opt = Array.from(wrap.querySelectorAll(".cdd-opt")).find((b) => b.dataset.val === val);
    if (opt) {
      wrap.querySelectorAll(".cdd-opt").forEach((b) => {
        const isMe = b === opt;
        b.classList.toggle("sel", isMe);
        const chk = b.querySelector(".cdd-chk");
        if (chk) chk.innerHTML = isMe ? '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>' : "";
      });
      const txt = opt.querySelector(".cdd-opt-txt")?.textContent || val;
      const bt = wrap.querySelector(".cdd-btn-txt");
      if (bt) bt.textContent = txt;
    }
  }
  if (onPickFnName && typeof window[onPickFnName] === "function") window[onPickFnName](val, inputId);
}

document.addEventListener("click", (e) => {
  if (!e.target?.closest?.(".cdd")) {
    document.querySelectorAll(".cdd-menu").forEach((m) => m.classList.add("hide"));
    document.querySelectorAll(".cdd.open").forEach((w) => w.classList.remove("open"));
  }
});

function _onCardModelPicked(val, inputId) {
  const pid = inputId.replace("aim_mod_", "");
  handleAiModelSelect(pid, val);
  if (val !== "__custom__") saveSingleAi(pid, true);
}

function _onAddProviderPicked(pid) {
  renderAddAiProviderForm(pid);
}

function _onAddModelPicked(val) {
  document.getElementById("addAiModelCustom")?.classList.toggle("hide", val !== "__custom__");
}

function _applyAiConfigToUi(ai) {
  AI_LAST_CONFIG = ai;
  const entries = ai.entries || {};
  const activeCount = (ai.active_providers || ["local_builtin"]).length;
  const badge = document.getElementById("aiSavedBadge");
  if (badge) {
    badge.className = "badge ok";
    badge.textContent = `${activeCount} Active`;
  }
  const luBadge = document.getElementById("aiLastUsedBadge");
  if (luBadge) {
    luBadge.textContent = ai.last_used?.provider
      ? `Last: ${ai.last_used.provider} · ${ai.last_used.model}`
      : "Last: local_builtin";
  }
  const todayBadge = document.getElementById("aiTodayUsageBadge");
  if (todayBadge && ai.usage_summary) {
    const us = ai.usage_summary;
    todayBadge.textContent = `Today: ${us.total_calls_today || 0} calls · ${_fmtTok(us.total_tokens_today || 0)} tok`;
  }

  const grid = document.getElementById("aiModelsGrid");
  if (!grid) return;
  // Show ONLY connected / enabled models (plus Built-in Local Engine)!
  const rows = Object.entries(entries).filter(([pid, ent]) => {
    if (ent.always_on) return true;
    return Boolean(ent.enabled || ent.has_key);
  });
  if (rows.length <= 1) {
    // Only Built-in Local Engine connected — prompt user cleanly to click + Add Model
  }
  grid.innerHTML = rows.map(([pid, ent]) => {
    const isRec = AI_RECOMMENDED.has(pid) && !ent.always_on;
    const statusTag = ent.always_on
      ? `<span class="badge ok">ALWAYS ON</span>`
      : (ent.has_key ? `<span class="badge ok">Ready · ${esc(ent.api_key_masked)}</span>` : (ent.kind === "local" ? `<span class="badge ok">Local</span>` : `<span class="badge miss">No Key</span>`));
    const chain = (ent.fallback_models || []).filter(Boolean);
    const cooled = ent.cooldowns || {};
    const cooledTxt = Object.keys(cooled).length
      ? ` · Cooldown: ${Object.entries(cooled).map(([m, s]) => `${esc(m)} (${Math.ceil(s/60)}m)`).join(", ")}`
      : "";
    const curModel = ent.model || "";
    const allModels = Array.from(new Set([curModel, ...chain].filter(Boolean)));
    const detailsHtml = chain.length > 1
      ? `<details class="ai-steps"><summary>Auto-failover chain · ${chain.length} models</summary><div class="ai-chain-line">${chain.map((m) => `<code>${esc(m)}</code>`).join(" → ")}${cooledTxt}</div></details>`
      : "";
    const fields = ent.always_on
      ? `<div class="sys-sub" style="margin-top:6px">OpenCV YuNet, RNNoise, PySceneDetect, Whisper &amp; Story Brain — always active offline as your final fallback.</div>`
      : `
      <div>
        <label class="fl">Primary Model (${allModels.length} available)</label>
        <div style="display:flex;gap:6px;align-items:center">
          <div id="aim_mod_dd_${pid}" style="flex:1;min-width:0"></div>
          <input type="hidden" id="aim_mod_${pid}" value="${esc(curModel)}" />
          ${ent.refreshable ? `<button class="btn sec sm" style="flex-shrink:0" onclick="refreshLatestAiModels('${pid}')" title="Fetch latest free models">Latest</button>` : ''}
        </div>
        <input id="aim_mod_custom_${pid}" class="hide" style="margin-top:6px" placeholder="Enter custom model ID" />
      </div>
      <div class="ai-card-foot">
        <button class="btn sec sm" onclick="testSingleAi('${pid}')">Test</button>
        <button class="btn sec sm" onclick="openAddAiModelModal('${pid}')">Edit Key</button>
        <button class="btn danger sm" onclick="clearSingleAiKey('${pid}')">Remove</button>
        <span id="aist_${pid}" class="ai-inline-st"></span>
      </div>
      ${_renderUsageHtml(ent)}
      ${detailsHtml}`;
    return `<div class="ai-card active" id="airow_${pid}">
      <div class="ai-card-head">
        <label class="chk" style="margin:0;min-width:0;flex:1">
          <input type="checkbox" id="aim_en_${pid}" checked ${ent.always_on ? "disabled" : ""} onchange="toggleAiEnabled('${pid}', this.checked)" />
          <span class="ai-card-title">${esc(ent.name)}</span>
        </label>
        <div style="display:flex;align-items:center;gap:5px;flex-shrink:0">${statusTag}</div>
      </div>
      ${fields}
    </div>`;
  }).join("") + `<div class="ai-add-tile" onclick="openAddAiModelModal()">
    <div style="font-size:22px;font-weight:700;color:var(--primary);line-height:1">+</div>
    <div style="font-size:13px;font-weight:800;color:var(--text);margin-top:4px">Add AI Model</div>
    <div class="sys-sub" style="margin-top:2px">Gemini, Groq, NVIDIA, OpenRouter, Ollama &amp; more</div>
  </div>`;
  // Hydrate gorgeous custom dropdowns on every connected card
  rows.forEach(([pid, ent]) => {
    if (ent.always_on) return;
    const ch = (ent.fallback_models || []).filter(Boolean);
    const cur = ent.model || "";
    const allM = Array.from(new Set([cur, ...ch].filter(Boolean)));
    const cooledM = ent.cooldowns || {};
    _renderCustomDd(`aim_mod_dd_${pid}`, `aim_mod_${pid}`, [
      {
        label: `Available Models (${allM.length})`,
        items: allM.map((m, idx) => ({
          value: m,
          label: m,
          badge: cooledM[m] ? "Cooldown" : (idx === 0 ? "Primary" : ""),
          badgeCls: cooledM[m] ? "warn" : "ok",
        })),
      },
      { label: "Other", items: [{ value: "__custom__", label: "Custom model ID..." }] },
    ], cur, "_onCardModelPicked");
  });
}

async function toggleAiEnabled(pid, enabled) {
  if (!LIVE || pid === "local_builtin") return;
  try {
    const d = await apiFetch("/api/ai/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries: { [pid]: { enabled } } }),
    });
    _applyAiConfigToUi(d.config);
    toast(enabled ? `${pid} enabled` : `${pid} paused`);
  } catch (e) { toast(e.message, 4000); }
}

async function openAddAiModelModal(preselectPid = "") {
  if (!AI_LAST_CONFIG) {
    try { AI_LAST_CONFIG = await apiFetch("/api/ai/config"); } catch (e) { toast(e.message, 4000); return; }
  }
  const entries = AI_LAST_CONFIG.entries || {};
  const configurable = Object.entries(entries).filter(([pid, ent]) => !ent.always_on);
  const pick = preselectPid && entries[preselectPid] ? preselectPid : (configurable.find(([, e]) => !e.has_key)?.[0] || configurable[0]?.[0] || "");
  const toGroup = (label, list, defBadge, defCls) => ({
    label,
    items: list.map(([pid, ent]) => ({
      value: pid,
      label: ent.name,
      badge: ent.has_key ? "Connected" : defBadge,
      badgeCls: ent.has_key ? "ok" : defCls,
    })),
  });
  const groups = [
    toGroup("Recommended Free", configurable.filter(([p]) => AI_RECOMMENDED.has(p)), "Free", "blue"),
    toGroup("More Free Cloud APIs", configurable.filter(([p, e]) => !AI_RECOMMENDED.has(p) && e.kind === "free_api"), "Free", "blue"),
    toGroup("Local / Offline", configurable.filter(([p, e]) => e.kind === "local"), "Offline", ""),
    toGroup("Paid / BYO Credits", configurable.filter(([p, e]) => e.kind === "byok"), "Paid", "warn"),
  ];
  _renderCustomDd("addAiProviderDd", "addAiProviderSel", groups, pick, "_onAddProviderPicked", { disabled: Boolean(preselectPid) });
  document.getElementById("addAiTitle").textContent = preselectPid ? `Edit ${entries[preselectPid]?.name || preselectPid}` : "Add AI Model";
  const st = document.getElementById("addAiStatus");
  st.className = "sys-status hide";
  renderAddAiProviderForm(pick);
  openModal("modalAddAiModel");
}

function renderAddAiProviderForm(pid) {
  const box = document.getElementById("addAiFormBody");
  const ent = AI_LAST_CONFIG?.entries?.[pid];
  if (!box || !ent) return;
  const chain = (ent.fallback_models || []).filter(Boolean);
  const curModel = ent.model || "";
  const allModels = Array.from(new Set([curModel, ...chain].filter(Boolean)));
  const keyLink = ent.key_url
    ? `<a class="btn ghost sm" style="border:1px solid var(--border);text-decoration:none" href="${esc(ent.key_url)}" target="_blank" rel="noopener">Get Free Key ↗</a>`
    : "";
  const stepsHtml = ent.key_steps?.length
    ? `<details class="ai-steps" open style="margin-top:10px"><summary>How to generate key</summary><ol>${ent.key_steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol></details>`
    : "";
  box.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:10px">
      <div>
        <label class="fl">Model (${allModels.length} available)</label>
        <div style="display:flex;gap:6px;align-items:center">
          <div id="addAiModelDd" style="flex:1;min-width:0"></div>
          <input type="hidden" id="addAiModelSel" value="${esc(curModel)}" />
          ${ent.refreshable ? `<button type="button" class="btn sec sm" onclick="refreshAddAiLatest()">Latest</button>` : ""}
        </div>
        <input id="addAiModelCustom" class="hide" style="margin-top:6px" placeholder="Enter custom model ID" />
      </div>
      ${ent.needs_url ? `<div><label class="fl">Base URL</label><input id="addAiBaseUrl" value="${esc(ent.base_url || "")}" /></div>` : ""}
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px">
          <label class="fl" style="margin:0">${ent.needs_key ? "Paste API Key" : "Optional API Key"}</label>
          ${keyLink}
        </div>
        <input id="addAiApiKey" type="password" autocomplete="off" placeholder="${ent.has_key ? `Saved (${ent.api_key_masked}) — paste to replace` : "Paste your key here"}" />
      </div>
    </div>
    ${stepsHtml}`;
  _renderCustomDd("addAiModelDd", "addAiModelSel", [
    {
      label: `Available Models (${allModels.length})`,
      items: allModels.map((m, idx) => ({ value: m, label: m, badge: idx === 0 ? "Best" : "", badgeCls: "ok" })),
    },
    { label: "Other", items: [{ value: "__custom__", label: "Custom model ID..." }] },
  ], curModel, "_onAddModelPicked");
}

async function refreshAddAiLatest() {
  const pid = document.getElementById("addAiProviderSel")?.value;
  if (!pid) return;
  const st = document.getElementById("addAiStatus");
  st.textContent = "Fetching latest models...";
  st.className = "sys-status ok";
  const key = (document.getElementById("addAiApiKey")?.value || "").trim();
  if (key) {
    await apiFetch("/api/ai/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries: { [pid]: { enabled: true, api_key: key } } }),
    });
  }
  const d = await apiFetch("/api/ai/refresh-models", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider: pid, auto_select: true }),
  });
  _applyAiConfigToUi(d.config);
  renderAddAiProviderForm(pid);
  const cnt = (d.updated?.[pid] || []).length;
  st.textContent = cnt ? `Updated! ${cnt} latest models loaded.` : (d.errors?.[pid] || "Using latest default models.");
  st.className = "sys-status " + (cnt ? "ok" : "err");
}

async function submitAddAiModel() {
  const pid = document.getElementById("addAiProviderSel")?.value;
  if (!pid) return;
  const entMeta = AI_LAST_CONFIG?.entries?.[pid] || {};
  const mSel = document.getElementById("addAiModelSel")?.value || "";
  const mCus = (document.getElementById("addAiModelCustom")?.value || "").trim();
  const model = mSel === "__custom__" ? mCus : mSel;
  const base_url = document.getElementById("addAiBaseUrl")?.value?.trim();
  const api_key = (document.getElementById("addAiApiKey")?.value || "").trim();
  const st = document.getElementById("addAiStatus");

  if (entMeta.needs_key && !api_key && !entMeta.has_key) {
    st.textContent = "Please paste your API key first.";
    st.className = "sys-status err";
    return;
  }
  const entry = { enabled: true };
  if (model) entry.model = model;
  if (base_url) entry.base_url = base_url;
  if (api_key) entry.api_key = api_key;

  st.textContent = "Saving & testing connection...";
  st.className = "sys-status ok";
  try {
    const saved = await apiFetch("/api/ai/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries: { [pid]: entry } }),
    });
    _applyAiConfigToUi(saved.config);
    // Immediately test connection so user sees instant confirmation!
    try {
      const tr = await apiFetch("/api/ai/test", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: pid }),
      });
      if (tr.config) _applyAiConfigToUi(tr.config);
      closeModal("modalAddAiModel");
      _setAiStatus(tr.message || `${pid}: Connected!`, true);
      toast(tr.message || `${pid}: Connected!`);
    } catch (te) {
      st.textContent = `Saved, but test returned: ${te.message}`;
      st.className = "sys-status err";
      _setAiStatus(`${pid} saved (${te.message})`, false);
    }
  } catch (e) {
    st.textContent = e.message;
    st.className = "sys-status err";
  }
}

function _setAiStatus(msg, ok = true) {
  const box = document.getElementById("aiStatusBox");
  box.textContent = msg;
  box.className = "sys-status " + (ok ? "ok" : "err");
}

function handleAiModelSelect(pid, val) {
  const customEl = document.getElementById(`aim_mod_custom_${pid}`);
  if (!customEl) return;
  if (val === "__custom__") {
    customEl.classList.remove("hide");
    customEl.focus();
  } else {
    customEl.classList.add("hide");
  }
}

function _collectAiEntry(pid) {
  const cb = document.getElementById(`aim_en_${pid}`);
  const modEl = document.getElementById(`aim_mod_${pid}`);
  const modCustomEl = document.getElementById(`aim_mod_custom_${pid}`);
  const urlEl = document.getElementById(`aim_url_${pid}`);
  const keyEl = document.getElementById(`aim_key_${pid}`);
  const typedKey = keyEl ? keyEl.value.trim() : "";
  // Auto-enable provider whenever user pastes a new API key!
  const enabled = pid === "local_builtin" ? true : (typedKey ? true : Boolean(cb?.checked));
  const e = { enabled };
  if (modEl) {
    const picked = modEl.value.trim();
    const effModel = picked === "__custom__" ? (modCustomEl?.value || "").trim() : picked;
    if (effModel) e.model = effModel;
  }
  if (urlEl) e.base_url = urlEl.value.trim();
  if (typedKey) e.api_key = typedKey;
  return e;
}

function _setCardAiStatus(pid, msg, ok = true) {
  const el = document.getElementById(`aist_${pid}`);
  if (el) {
    el.textContent = msg;
    el.style.color = ok ? "#059669" : "#dc2626";
  }
}

async function saveSingleAi(pid, silent = false) {
  if (!LIVE) { toast("Backend offline"); return null; }
  const entry = _collectAiEntry(pid);
  try {
    const d = await apiFetch("/api/ai/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries: { [pid]: entry } }),
    });
    _applyAiConfigToUi(d.config);
    const saved = d.config.entries?.[pid];
    const okMsg = saved?.has_key ? `Saved (${saved.api_key_masked}) & Enabled!` : "Saved!";
    _setCardAiStatus(pid, okMsg, true);
    if (!silent) {
      _setAiStatus(`${pid}: ${okMsg}`, true);
      toast(`${pid}: ${okMsg}`);
    }
    return d.config;
  } catch (e) {
    _setCardAiStatus(pid, e.message, false);
    _setAiStatus(`${pid}: ${e.message}`, false);
    toast(e.message, 4500);
    return null;
  }
}

async function saveAllAiModels() {
  if (!LIVE) { toast("Backend offline"); return; }
  const entries = {};
  document.querySelectorAll("[id^='aim_en_']").forEach((cb) => {
    const pid = cb.id.replace("aim_en_", "");
    entries[pid] = _collectAiEntry(pid);
  });
  try {
    const d = await apiFetch("/api/ai/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ entries }) });
    _applyAiConfigToUi(d.config);
    _setAiStatus(`Saved! Active models (${d.config.active_count}): ${d.config.active_providers.join(", ")}`, true);
    toast(`Saved! ${d.config.active_count} AI model(s) active.`);
  } catch (e) { _setAiStatus(e.message, false); toast(e.message, 4500); }
}

async function clearSingleAiKey(pid) {
  if (!LIVE) return;
  try {
    const d = await apiFetch("/api/ai/clear-key", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider: pid }) });
    _applyAiConfigToUi(d.config);
    _setAiStatus(`Cleared saved key for ${pid}.`, true);
    toast(`Cleared key for ${pid}.`);
  } catch (e) { _setAiStatus(e.message, false); }
}

async function testSingleAi(pid) {
  if (!LIVE) return;
  // Save any typed key / model / URL FIRST so clicking Test right after pasting ALWAYS works!
  const typedKey = (document.getElementById(`aim_key_${pid}`)?.value || "").trim();
  if (typedKey) {
    await saveSingleAi(pid, true);
  }
  _setAiStatus(`Testing ${pid}...`, true);
  _setCardAiStatus(pid, "Testing...", true);
  try {
    const d = await apiFetch("/api/ai/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider: pid }) });
    if (d.config) _applyAiConfigToUi(d.config);
    const msg = d.message || `${pid}: OK`;
    _setAiStatus(msg, true);
    _setCardAiStatus(pid, `Connected (${d.model || 'OK'})`, true);
    toast(msg);
  } catch (e) {
    _setAiStatus(`${pid}: ${e.message}`, false);
    _setCardAiStatus(pid, e.message.slice(0, 60), false);
    toast(`${pid}: ${e.message}`, 5000);
  }
}

async function testAllAiModels() {
  if (!LIVE) return;
  // Auto-save any newly pasted keys before testing all!
  const hasUnsaved = Array.from(document.querySelectorAll("[id^='aim_key_']")).some((el) => el.value.trim().length > 0);
  if (hasUnsaved) await saveAllAiModels();
  _setAiStatus("Testing all active AI models in parallel...", true);
  try {
    const d = await apiFetch("/api/ai/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    _setAiStatus(d.message || "All active models ready!", true);
    toast(d.message || "All active models ready!");
  } catch (e) { _setAiStatus(e.message, false); toast(e.message, 5000); }
}

async function refreshAiUsageQuota() {
  if (!LIVE) return;
  _setAiStatus("Refreshing live provider quota...", true);
  try {
    const d = await apiFetch("/api/ai/usage/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (d.config) _applyAiConfigToUi(d.config);
    const msg = d.refreshed?.length
      ? `Live quota updated for: ${d.refreshed.join(", ")}`
      : "Local usage counters up to date (Gemini/NVIDIA track usage locally).";
    _setAiStatus(msg, true);
    toast(msg);
  } catch (e) { _setAiStatus(e.message, false); }
}

async function resetAiUsageStats() {
  if (!LIVE) return;
  try {
    const d = await apiFetch("/api/ai/usage/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (d.config) _applyAiConfigToUi(d.config);
    _setAiStatus("Local AI usage counters reset to 0.", true);
    toast("Usage counters reset!");
  } catch (e) { _setAiStatus(e.message, false); }
}

async function refreshLatestAiModels(pid = "") {
  if (!LIVE) { toast("Backend offline"); return; }
  // Save any newly pasted key first so live model refresh immediately uses it!
  if (pid) {
    const tk = (document.getElementById(`aim_key_${pid}`)?.value || "").trim();
    if (tk) await saveSingleAi(pid, true);
  } else {
    const hasUnsaved = Array.from(document.querySelectorAll("[id^='aim_key_']")).some((el) => el.value.trim().length > 0);
    if (hasUnsaved) await saveAllAiModels();
  }
  _setAiStatus(pid ? `Fetching latest free models for ${pid}...` : "Fetching latest free models from live APIs...", true);
  try {
    const d = await apiFetch("/api/ai/refresh-models", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider: pid, auto_select: true }),
    });
    _applyAiConfigToUi(d.config);
    const updKeys = Object.keys(d.updated || {});
    const errKeys = Object.entries(d.errors || {}).map(([k, v]) => `${k}: ${v}`);
    const parts = [];
    if (updKeys.length) parts.push(`Updated: ${updKeys.map((k) => `${k} (${d.updated[k][0]}, ${d.updated[k].length} models)`).join(" | ")}`);
    if (errKeys.length) parts.push(errKeys.join(" | "));
    _setAiStatus(parts.join(" · ") || "Already using latest default free models.", updKeys.length > 0 || !errKeys.length);
    if (updKeys.length) toast(`Refreshed latest models for ${updKeys.join(", ")}!`);
  } catch (e) { _setAiStatus(e.message, false); }
}

async function detectOllamaModels() {
  const base_url = (document.getElementById("aim_url_ollama")?.value || "http://127.0.0.1:11434").trim();
  try {
    const d = await apiFetch("/api/ai/ollama-models", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ base_url }) });
    if (d.ok && d.models?.length) {
      document.getElementById("aiModelList").innerHTML = d.models.map((m) => `<option value="${esc(m)}"></option>`).join("");
      document.getElementById("aim_mod_ollama").value = d.models[0];
      _setAiStatus(`Found ${d.models.length} local Ollama model(s): ${d.models.join(", ")}`, true);
    } else {
      _setAiStatus(d.error || "No local Ollama models found. Run: ollama pull llama3.2", false);
    }
  } catch (e) { _setAiStatus(e.message, false); }
}

function renderModules() {
  const mods = window.OVS_MODULES || [];
  document.getElementById("modCount").textContent = String(mods.length);
  const cats = ["All", ...new Set(mods.map((m) => m.cat))];
  document.getElementById("modChips").innerHTML = cats.map((c) => `<button class="chip ${c===ACTIVE_CAT?'active':''}" onclick="ACTIVE_CAT='${c}';renderModules()">${c}</button>`).join("");
  const q = val("modSearch").toLowerCase();
  const list = mods.filter((m) => (ACTIVE_CAT === "All" || m.cat === ACTIVE_CAT) && (!q || m.id.includes(q) || m.title.toLowerCase().includes(q) || m.desc.toLowerCase().includes(q)));
  document.getElementById("modGrid").innerHTML = list.map((m) => {
    const ok = (META.deps || {})[m.dep] !== false;
    const badge = !LIVE ? `<span class="badge">offline</span>` : (ok ? `<span class="badge ok">ready</span>` : `<span class="badge miss">missing: ${esc(m.dep)}</span>`);
    const actBtn = (LIVE && !ok)
      ? `<button class="btn sm" onclick="installDep('${esc(m.dep)}')">Install Tool</button>`
      : `<button class="btn sec sm" onclick="switchView('${esc(m.view)}')">Open</button>`;
    return `<div class="mod-card"><div class="mod-head"><span class="mod-cmd">${esc(m.id)}</span>${badge}</div><div class="mod-title">${esc(m.title)}</div><div class="mod-desc">${esc(m.desc)}</div>${actBtn}</div>`;
  }).join("");
}

function openPalette() { openModal("palette"); document.getElementById("palSearch").focus(); renderPalette(); }
function closePalette() { closeModal("palette"); }
function renderPalette() {
  const q = val("palSearch").toLowerCase();
  const hits = (window.OVS_MODULES || []).filter((m) => !q || m.id.includes(q) || m.title.toLowerCase().includes(q)).slice(0, 14);
  document.getElementById("palList").innerHTML = hits.map((m) => `<div class="pal-item" onclick="switchView('${esc(m.view)}');closePalette()"><strong>${esc(m.title)}</strong><span class="mod-cmd">${esc(m.id)}</span></div>`).join("");
}
document.getElementById("quFileInput").addEventListener("change", async (e) => {
  if (!LIVE) { toast("Backend offline"); return; }
  let target;
  try { target = await _ensureUploadTarget("qu"); }
  catch (err) { toast(err.message, 4500); e.target.value = ""; return; }
  const { cli, ep, bucket } = target;
  const wrap = document.getElementById("quProgWrap"); wrap.classList.remove("hide");
  let ok = 0;
  for (const f of e.target.files) {
    document.getElementById("quLabel").textContent = `Uploading ${f.name}...`;
    try { await uploadOne(f, cli, ep, bucket, "qu"); ok++; }
    catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  wrap.classList.add("hide"); e.target.value = "";
  if (ok) {
    closeModal("modalQuickUpload");
    ACTIVE_CLIENT = cli; ACTIVE_PROJECT = ep;
    toast(`Uploaded ${ok} file(s) to ${cli}/${ep}/${bucket}`);
    await loadMeta();
    openClientEpisodes(cli, ep, bucket);
  }
});

document.addEventListener("keydown", (e) => {
  const tag = (e.target?.tagName || "").toLowerCase();
  const typing = tag === "input" || tag === "textarea" || tag === "select";
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); return; }
  if (e.key === "Escape") {
    closePalette(); closePlayer(); closeCompare();
    ["modalNewClient", "modalNewEpisode", "modalQuickUpload", "modalRename", "modalMove", "modalDelete", "modalStartEdit", "modalFinalize", "modalThumbs", "modalClientStyle", "modalDeleteClient", "modalScore", "modalReopen", "modalHistory", "modalScenes", "modalAddAiModel", "modalAddStock", "modalStylePreview"].forEach(closeModal);
    return;
  }
  const pv = document.getElementById("plVid");
  if (!typing && pv && !document.getElementById("modalPlayer").classList.contains("hide")) {
    if (e.key === " " || e.key.toLowerCase() === "k") { e.preventDefault(); if (pv.paused) pv.play(); else pv.pause(); }
    else if (e.key === "ArrowLeft" || e.key.toLowerCase() === "j") { e.preventDefault(); pv.currentTime = Math.max(0, pv.currentTime - 5); }
    else if (e.key === "ArrowRight" || e.key.toLowerCase() === "l") { e.preventDefault(); pv.currentTime = Math.min(pv.duration || 1e9, pv.currentTime + 5); }
    else if (e.key.toLowerCase() === "f") { e.preventDefault(); pv.requestFullscreen?.(); }
  }
});

loadMeta();
setInterval(() => { if (LIVE) refreshJobs(); else loadMeta(); }, 2500);
