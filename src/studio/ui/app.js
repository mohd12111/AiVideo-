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
  raw:    { label: "Raw Videos",    badge: "RAW",    cls: "raw", openWhich: "raw",    sub: (ep) => `01_raw_uploads/${ep}/` },
  edited: { label: "Edited Videos", badge: "EDITED", cls: "ed",  openWhich: "edited", sub: (ep) => `03_final_deliveries/${ep}/` },
  ads:    { label: "Ads",           badge: "AD",     cls: "ad",  openWhich: "ads",    sub: (ep) => `03_final_deliveries/${ep}/ads/` },
  thumbs: { label: "Thumbnails",    badge: "THUMB",  cls: "th",  openWhich: "thumbs", sub: (ep) => `03_final_deliveries/${ep}/thumbnails/` },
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

const CLIENT_TAB_MAP = { edit: "produce", creative: "creative", audio: "creative", quality: "creative", ads: "ads", deliver: "deliver" };

function switchView(name) {
  if (name === "home") name = "clients";
  if (CLIENT_TAB_MAP[name]) {
    if (!ACTIVE_CLIENT && (META.clients || []).length) ACTIVE_CLIENT = META.clients[0];
    if (ACTIVE_CLIENT) {
      openClientEpisodes(ACTIVE_CLIENT, ACTIVE_PROJECT || "");
      setClientTab(CLIENT_TAB_MAP[name]);
      return;
    }
    name = "clients";
  }
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hide", v.id !== `view-${name}`));
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  if (name === "library") renderEpisodes();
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
  if (!ok) {
    document.getElementById("clientSelect").innerHTML = `<option value="">Start server first</option>`;
    document.getElementById("projectSelect").innerHTML = `<option value="">No episode</option>`;
  }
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

    fillSelect("clientSelect", META.clients || [], (x) => x, (x) => x, ACTIVE_CLIENT);
    fillSelect("libClientFilter", ["__all__"].concat(META.clients || []), (x) => x === "__all__" ? "All Clients" : x, (x) => x, ACTIVE_CLIENT || "__all__");
    fillSelect("projectSelect", eps.map((e) => e.name), (x) => x, (x) => x, ACTIVE_PROJECT);
    fillSelect("chLut", [""].concat(META.luts || []), (x) => x || "(Auto / Default)");
    fillSelect("chAdBlueprint", META.blueprints || [], (x) => x.name, (x) => x.id);
    fillSelect("quClient", META.clients || [], (x) => x, (x) => x, ACTIVE_CLIENT);
    syncQuEpisodes();

    const cards = META.client_cards || [];
    document.getElementById("navClientsCount").textContent = String(cards.length);
    document.getElementById("kpiClients").textContent = String(cards.length);
    document.getElementById("kpiEpisodes").textContent = String(cards.reduce((a, c) => a + c.episode_count, 0));
    document.getElementById("kpiRaw").textContent = String(cards.reduce((a, c) => a + c.raw_video_count, 0));
    document.getElementById("kpiEdited").textContent = String(cards.reduce((a, c) => a + c.edited_video_count, 0));
    document.getElementById("dropHint").textContent = `Saves straight into clients/${ACTIVE_CLIENT}/01_raw_uploads/${ACTIVE_PROJECT || "episode_01"}/`;

    renderClients();
    renderEpisodes();
    renderInspectGrid();
    renderProofsAndThumbs();
    renderModules();
    if (!document.getElementById("view-client-hub").classList.contains("hide")) renderClientHub();
  } catch {
    setConn(false);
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
  document.getElementById("clientSelect").value = ACTIVE_CLIENT;
  fillSelect("projectSelect", eps.map((e) => e.name), (x) => x, (x) => x, ACTIVE_PROJECT);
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
    const ps = document.getElementById("projectSelect");
    if (ps) ps.value = epName;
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
  const ps = document.getElementById("projectSelect");
  if (ps) ps.value = epName;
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
function openAddVideoModal(slug, ep) {
  if (!LIVE) { toast("Double-click Open Video Studio on Desktop to start backend first."); return; }
  if (slug) onSelectClient(slug);
  fillSelect("quClient", META.clients || [], (x) => x, (x) => x, slug || ACTIVE_CLIENT);
  syncQuEpisodes();
  document.getElementById("quEpisode").value = ep || ACTIVE_PROJECT || "episode_01";
  openModal("modalQuickUpload");
}
function syncQuEpisodes() {
  const c = val("quClient") || ACTIVE_CLIENT;
  const eps = (META.client_projects || {})[c] || [];
  document.getElementById("quEpList").innerHTML = eps.map((e) => `<option value="${esc(e.name)}"></option>`).join("");
}

/* All-in-One Client Hub (stay inside this client tab for Videos, Edit, Ads, Creative, Audio & Thumbs!) */
function setClientTab(tab) {
  CH_TAB = tab;
  document.querySelectorAll(".subtab").forEach((b) => b.classList.toggle("active", b.dataset.ct === tab));
  ["videos", "produce", "ads", "creative", "deliver"].forEach((t) => {
    document.getElementById(`ct-${t}`).classList.toggle("hide", t !== tab);
  });
}
function _epBuckets(ep) {
  const raw = (ep.files || []).filter((f) => f.kind === "video" || f.kind === "image");
  const edited = (ep.outputs || []).filter((f) => f.kind === "video" && !f.rel.toLowerCase().includes("/ads/"));
  const ads = (ep.outputs || []).filter((f) => f.kind === "video" && f.rel.toLowerCase().includes("/ads/"));
  const thumbs = (ep.thumbs || []);
  return { raw, edited, ads, thumbs };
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
  document.getElementById("chStats").textContent = `${card.episode_count} episode(s) · ${card.raw_video_count} raw · ${card.edited_video_count} edited`;
  const eps = (META.client_projects || {})[ACTIVE_CLIENT] || [];
  if (CH_EP && !eps.some((e) => e.name === CH_EP)) { CH_EP = ""; CH_FOLDER = ""; }
  const epSelect = document.getElementById("chEpSelect");
  if (epSelect) {
    epSelect.innerHTML = `<option value="">All Episode Folders (${eps.length})</option>` + eps.map((e) => `<option value="${esc(e.name)}">${esc(e.name)}</option>`).join("");
    epSelect.value = CH_EP || "";
  }
  document.getElementById("chProdTarget").textContent = `${ACTIVE_CLIENT} / ${ACTIVE_PROJECT || "(create episode)"}`;
  document.getElementById("chAdTarget").textContent = `${ACTIVE_CLIENT} / ${ACTIVE_PROJECT || "(create episode)"}`;
  if (!val("chAdBiz")) document.getElementById("chAdBiz").value = card.name;
  if (!val("chThAccent")) document.getElementById("chThAccent").value = card.accent || "#2563eb";

  renderClientVideosExplorer(card, eps);

  // Proofs & Thumbnails for active episode inside client hub
  const curEp = eps.find((e) => e.name === (CH_EP || ACTIVE_PROJECT));
  const cp = document.getElementById("chProofChips");
  cp.innerHTML = (curEp?.proofs || []).map((p) => `<button class="chip" onclick="inlinePreview('${esc(p.rel)}','chProofBox')">${esc(p.name)}</button>`).join("") || `<span style="color:var(--subtle);font-size:12.5px">No proofs yet.</span>`;
  const ts = (curEp?.thumbs || []).find((t) => t.name.includes("THUMBNAIL_SHEET.png"));
  if (ts) inlinePreview(ts.rel, "chThumbBox");
  setClientTab(CH_TAB);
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
        const total = b.raw.length + b.edited.length + b.ads.length + b.thumbs.length;
        return `<div class="folder-card" onclick="openEpisodeFolder('${esc(ep.name)}')" ondragover="folderDragOver(event)" ondragleave="folderDragLeave(event)" ondrop="folderDropUpload(event,'${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')">
          ${_folderPreviewHtml(ep.poster_rel, "ep", "EPISODE", "ep", `${total} item${total===1?'':'s'}`)}
          <div class="folder-body">
            <div class="folder-title-row">
              <div class="folder-title" title="${esc(ep.name)}">${esc(ep.name)}</div>
            </div>
            <div class="meta-pills">
              <span class="mpill raw">${b.raw.length} raw</span>
              <span class="mpill ed">${b.edited.length} edited</span>
              ${b.ads.length ? `<span class="mpill ad">${b.ads.length} ad${b.ads.length===1?'':'s'}</span>` : ""}
              ${b.thumbs.length ? `<span class="mpill th">${b.thumbs.length} thumb${b.thumbs.length===1?'':'s'}</span>` : ""}
            </div>
            <div class="folder-foot">
              <button class="btn sm" onclick="event.stopPropagation();openEpisodeFolder('${esc(ep.name)}')">Open Episode</button>
              <button class="btn sec sm" onclick="event.stopPropagation();openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')">+ Add Raw</button>
            </div>
          </div>
        </div>`;
      }).join("")}</div>`;
    return;
  }

  const ep = eps.find((e) => e.name === CH_EP);
  if (!ep) { CH_EP = ""; CH_FOLDER = ""; renderClientVideosExplorer(card, eps); return; }
  const b = _epBuckets(ep);

  // Level 3: Inside Episode -> Separate Folders for Raw Videos, Edited Videos, Ads, Thumbnails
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
        ${b.raw.some((x)=>x.kind==='video') && b.edited.some((x)=>x.kind==='video') ? `<button class="btn sec sm" onclick="openCompareModal('${esc(ep.name)}')">Compare Raw vs Edited</button>` : ""}
        <button class="btn sec sm" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')">+ Add Raw Video</button>
        <button class="btn sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';setClientTab('produce');renderClientHub()">Auto-Produce</button>
      </div>`;

    const defs = [
      { key: "raw",    items: b.raw,    desc: "Original camera uploads & reference clips" },
      { key: "edited", items: b.edited, desc: "Final edited masters & exports" },
      { key: "ads",    items: b.ads,    desc: "4K ad variations for Meta, Reels & YouTube" },
      { key: "thumbs", items: b.thumbs, desc: "Episode cover thumbnails & contact sheets" },
    ];
    bodyEl.innerHTML = `<div class="folder-section-title"><span>Folders inside ${esc(ep.name)}</span><span>Raw &amp; Edited kept separate</span></div>
      <div class="folders-grid">${defs.map((d) => {
        const m = FOLDER_META[d.key];
        const firstVisual = d.items.find((x) => x.kind === "video" || x.kind === "image");
        const sz = _sumBytes(d.items);
        return `<div class="folder-card" onclick="openSubFolder('${d.key}')">
          ${_folderPreviewHtml(firstVisual ? firstVisual.rel : "", m.cls, m.badge, m.cls, `${d.items.length} file${d.items.length===1?'':'s'}`)}
          <div class="folder-body">
            <div class="folder-title-row">
              <div class="folder-title">${esc(m.label)}</div>
              ${d.items.length ? `<span class="mono" style="font-size:11px;color:var(--subtle)">${fmtSize(sz)}</span>` : ""}
            </div>
            <div class="folder-path mono">${esc(m.sub(ep.name))}</div>
            <div style="font-size:12px;color:var(--muted)">${esc(d.desc)}</div>
            <div class="folder-foot">
              <button class="btn sm" onclick="event.stopPropagation();openSubFolder('${d.key}')">Open Folder</button>
              <button class="btn sec sm" onclick="event.stopPropagation();ACTIVE_PROJECT='${esc(ep.name)}';openFolder('${m.openWhich}')">PC Folder</button>
            </div>
          </div>
        </div>`;
      }).join("")}</div>`;
    return;
  }

  // Level 4: Inside a specific folder (Raw Videos / Edited Videos / Ads / Thumbnails)
  const m = FOLDER_META[CH_FOLDER] || FOLDER_META.raw;
  let items = (b[CH_FOLDER] || []).slice();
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
      ${b.raw.some((x)=>x.kind==='video') && b.edited.some((x)=>x.kind==='video') ? `<button class="btn sec sm" onclick="openCompareModal('${esc(ep.name)}')">Compare</button>` : ""}
      <button class="btn sec sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';openFolder('${m.openWhich}')">Open Folder on PC</button>
      ${CH_FOLDER === "raw" ? `<button class="btn sm" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')">+ Add Raw Video</button>` : ""}
      ${CH_FOLDER === "edited" ? `<button class="btn sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';setClientTab('produce');renderClientHub()">Auto-Produce</button>` : ""}
      ${CH_FOLDER === "ads" ? `<button class="btn sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';setClientTab('ads');renderClientHub()">Create 4K Ad</button>` : ""}
      ${CH_FOLDER === "thumbs" ? `<button class="btn sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';setClientTab('deliver');renderClientHub()">Generate Thumbs</button>` : ""}
    </div>`;

  const dropStrip = CH_FOLDER === "raw"
    ? `<div class="drop-strip" ondragover="folderDragOver(event)" ondragleave="folderDragLeave(event)" ondrop="folderDropUpload(event,'${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')">Drop raw videos right here (or click to browse) — uploads directly to <b>${esc(m.sub(ep.name))}</b></div>`
    : "";

  const toolbar = `<div class="folder-toolbar">
    <input id="chFileSearchInput" placeholder="Filter files..." value="${esc(FILE_SEARCH)}" oninput="FILE_SEARCH=this.value;const pos=this.selectionStart;renderClientHub();const ni=document.getElementById('chFileSearchInput');if(ni){ni.focus();ni.setSelectionRange(pos,pos);}" />
    <select onchange="FILE_SORT=this.value;renderClientHub()">
      <option value="name" ${FILE_SORT==='name'?'selected':''}>Sort: Name (1→2→3)</option>
      <option value="newest" ${FILE_SORT==='newest'?'selected':''}>Sort: Newest</option>
      <option value="size" ${FILE_SORT==='size'?'selected':''}>Sort: Largest</option>
      <option value="res" ${FILE_SORT==='res'?'selected':''}>Sort: Highest Res</option>
    </select>
    <div class="spacer"></div>
    ${selList.length ? `<span class="badge ok">${selList.length} selected</span>` : ""}
    ${CH_FOLDER === "raw" && selList.length >= 2 ? `<button class="btn sm" onclick="mergeSelectedClips()">Merge ${selList.length} Clips</button>` : ""}
    ${selList.length ? `<button class="btn danger sm" onclick="confirmDeleteBatch()">Trash Selected</button>` : ""}
    ${items.length ? `<button class="btn sec sm" onclick="toggleSelectAllVisible()">${selList.length === items.length && items.length ? 'Clear' : 'Select All'}</button>` : ""}
  </div>`;

  if (!items.length) {
    const emptyMsg = {
      raw:    `No raw videos in <b>${esc(m.sub(ep.name))}</b> yet. Drop videos above or click <b>+ Add Raw Video</b>.`,
      edited: `No edited masters yet. Click <b>Auto-Produce</b> to render the final video for <b>${esc(ep.name)}</b>.`,
      ads:    `No ads generated yet. Click <b>Create 4K Ad</b> to build converting ad variations.`,
      thumbs: `No thumbnails yet. Click <b>Generate Thumbs</b> to extract the 3 best face-scored frames.`,
    }[CH_FOLDER] || "This folder is empty.";
    bodyEl.innerHTML = `${dropStrip}${FILE_SEARCH ? toolbar : ""}<div class="empty"><h3>${esc(m.label)} folder is empty</h3><p>${emptyMsg}</p></div>`;
    return;
  }

  bodyEl.innerHTML = `${dropStrip}${toolbar}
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
  const actionsHtml = withActions ? `
    <div class="media-actions">
      <button class="act-btn" onclick="openRenameModal('${esc(item.rel)}','${esc(item.name)}')" title="Rename">Rename</button>
      <button class="act-btn" onclick="openMoveModal('${esc(item.rel)}','${esc(epClient)}','${esc(epName)}','${esc(CH_FOLDER||'raw')}')" title="Move">Move</button>
      <a class="act-btn" href="${mediaUrl(item.rel)}&download=1" download style="text-decoration:none" title="Download">Save</a>
      <button class="act-btn del" style="margin-left:auto" onclick="confirmDeleteOne('${esc(item.rel)}','${esc(item.name)}')" title="Move to Trash">Trash</button>
    </div>` : "";
  return `
    <div class="media-card${checked ? ' selected' : ''}">
      <div class="thumb-wrap" onclick="openPlayer('${esc(item.rel)}','${esc(item.name)}')">
        ${imgSrc ? `<img src="${imgSrc}" loading="lazy" alt="${esc(item.name)}" />` : `<span class="mono" style="color:var(--subtle);font-size:12px">${esc(item.name.split('.').pop().toUpperCase())}</span>`}
        <span class="thumb-tag ${badgeCls}">${badgeTxt}</span>
        ${mb ? `<span class="thumb-meta">${esc(mb)}</span>` : ""}
        ${withActions ? `<input type="checkbox" class="card-sel" ${checked ? 'checked' : ''} onclick="event.stopPropagation();toggleSelectRel('${esc(item.rel)}',this.checked)" aria-label="Select ${esc(item.name)}" />` : ""}
        ${item.kind === "video" ? `<div class="play-overlay"><div class="play-circle"><svg class="ico" viewBox="0 0 24 24"><polygon points="7 4 20 12 7 20 7 4" fill="#fff" stroke="none"/></svg></div></div>` : ""}
      </div>
      <div class="media-info">
        <div class="media-name" title="${esc(item.name)}">${esc(item.name)}</div>
        <div class="media-sub"><span>${fmtSize(item.size)}</span><span class="mono">${esc(epClient)}</span></div>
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

function renderProofsAndThumbs() {
  const cur = ((META.client_projects || {})[ACTIVE_CLIENT] || []).find((e) => e.name === (CH_EP || ACTIVE_PROJECT));
  const pChips = document.getElementById("chProofChips");
  if (!pChips) return;
  if (!cur) { pChips.innerHTML = ""; return; }
  pChips.innerHTML = (cur.proofs || []).map((p) => `<button class="chip" onclick="inlinePreview('${esc(p.rel)}','chProofBox')">${esc(p.name)}</button>`).join("") || `<span style="color:var(--subtle);font-size:12.5px">No proofs yet — run Cine Score, QA, or Style Gallery.</span>`;
  const ts = (cur.thumbs || []).find((t) => t.name.includes("THUMBNAIL_SHEET.png"));
  if (ts) inlinePreview(ts.rel, "chThumbBox");
}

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
  if (/\.(mp4|mov|mkv|webm|m4v)$/.test(low)) box.innerHTML = `<video id="plVid" src="${url}" controls autoplay preload="metadata"></video>`;
  else if (/\.(png|jpg|jpeg|webp)$/.test(low)) box.innerHTML = `<img src="${url}" alt="${esc(PLAYER_TITLE)}" />`;
  else if (/\.(wav|mp3|m4a)$/.test(low)) box.innerHTML = `<audio src="${url}" controls autoplay style="width:90%"></audio>`;
  else box.innerHTML = `<a class="btn" href="${url}" target="_blank">Open File</a>`;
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

/* Raw <-> Edited Side-by-Side Compare */
function openCompareModal(epName) {
  const eps = (META.client_projects || {})[ACTIVE_CLIENT] || [];
  const ep = eps.find((e) => e.name === epName); if (!ep) return;
  const raws = (ep.files || []).filter((x) => x.kind === "video");
  const eds = (ep.outputs || []).filter((x) => x.kind === "video");
  fillSelect("cmpRawSel", raws, (x) => x.name, (x) => x.rel);
  fillSelect("cmpEdSel", eds, (x) => x.name, (x) => x.rel);
  loadCompareVideos();
  openModal("modalCompare");
}
function loadCompareVideos() {
  const r = val("cmpRawSel"), e = val("cmpEdSel");
  document.getElementById("cmpRawVid").src = r ? `${mediaUrl(r)}` : "";
  document.getElementById("cmpEdVid").src = e ? `${mediaUrl(e)}` : "";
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
async function folderDropUpload(e, cli, ep) {
  e.preventDefault(); e.currentTarget.classList.remove("drop-over", "over");
  if (!LIVE) { toast("Start backend first"); return; }
  const files = e.dataTransfer?.files; if (!files?.length) return;
  let ok = 0;
  toast(`Uploading ${files.length} file(s) to ${cli}/${ep}...`);
  for (const f of files) {
    try { await uploadOne(f, cli, ep); ok++; }
    catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  if (ok) { toast(`Added ${ok} file(s) to ${ep}/Raw Videos`); await loadMeta(); openClientEpisodes(cli, ep, "raw"); }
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

function uploadOne(file, cli, ep) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API}/api/upload?client=${encodeURIComponent(cli)}&folder=${encodeURIComponent(ep)}&file=${encodeURIComponent(file.name)}`);
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable) {
        const pct = Math.round((ev.loaded / ev.total) * 100);
        document.getElementById("uploadPct").textContent = `${pct}%`;
        document.getElementById("uploadBar").style.width = `${pct}%`;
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
  const cli = ACTIVE_CLIENT || "default_client";
  const ep = ACTIVE_PROJECT || "episode_01";
  const wrap = document.getElementById("uploadProgWrap");
  wrap.classList.remove("hide");
  let ok = 0;
  for (const f of files) {
    document.getElementById("uploadLabel").textContent = `Uploading ${f.name}...`;
    try { await uploadOne(f, cli, ep); ok++; }
    catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  setTimeout(() => wrap.classList.add("hide"), 800);
  if (ok) { toast(`Uploaded ${ok} file(s) to ${cli}/${ep}`); loadMeta(); }
}

async function submitNewClient() {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  const slug = val("mcSlug"); if (!slug) { toast("Enter a client slug"); return; }
  try {
    await apiFetch("/api/client/init", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: slug, name: val("mcName") || slug, accent: val("mcAccent"), preset: val("mcPreset") }) });
    closeModal("modalNewClient"); ACTIVE_CLIENT = slug; toast(`Created client '${slug}'`); loadMeta();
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

async function runDirector(id) {
  if (!LIVE) { toast("Backend offline"); return; }
  const prompt = val(id); if (!prompt) { toast("Enter a creative direction"); return; }
  try {
    const d = await apiFetch("/api/direct", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt }) });
    const out = document.getElementById("directorOut");
    out.textContent = JSON.stringify(d.plan, null, 2); out.classList.remove("hide");
    if (d.plan?.color_grading?.lut && document.getElementById("chLut")) document.getElementById("chLut").value = d.plan.color_grading.lut;
    if (d.plan?.edit_style && document.getElementById("chStoryStyle")) document.getElementById("chStoryStyle").value = d.plan.edit_style;
    toast(`Director applied: ${d.plan.label}`);
  } catch (e) { toast(e.message, 4000); }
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

async function refreshJobs() {
  if (!LIVE) return;
  try {
    const { jobs } = await apiFetch("/api/jobs");
    const box = document.getElementById("jobsList");
    if (!jobs.length) { box.innerHTML = `<span style="color:var(--subtle);font-size:12.5px">No active jobs yet.</span>`; return; }
    box.innerHTML = jobs.slice(0, 10).map((j) => `
      <div class="job-card">
        <div class="job-top"><span>${esc(j.label)}</span><span class="badge ${j.status==='done'?'ok':(j.status==='error'?'miss':'')}">${esc(j.status)}</span></div>
        <div class="job-stage">${esc(j.stage)} · <span class="num">${j.progress}%</span></div>
        <div class="bar"><div style="width:${j.progress}%"></div></div>
        ${(j.status==='running'||j.status==='queued')?`<button class="btn danger sm" style="margin-top:7px" onclick="cancelJob('${j.id}')">Cancel</button>`:""}
        ${j.logs.length?`<div class="job-logs">${esc(j.logs.slice(-6).join("\n"))}</div>`:""}
      </div>`).join("");
    const doneInstall = jobs.find((j) => j.client === "system" && j.status === "done" && !LAST_DONE.has(j.id));
    if (doneInstall) { LAST_DONE.add(doneInstall.id); toast(`Ready: ${doneInstall.label}`); loadMeta(); }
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

async function loadSystemStatus() {
  if (!LIVE) return;
  try {
    const s = await apiFetch("/api/system/status");
    const badge = document.getElementById("sysVerBadge");
    if (s.update_available) {
      badge.className = "badge miss";
      badge.textContent = `Update: v${s.current_version} -> ${s.latest_tag}`;
    } else {
      badge.className = "badge ok";
      badge.textContent = `v${s.current_version} · Up to Date (${s.latest_tag})`;
    }
    document.getElementById("sysRepoInfo").textContent = s.is_git_repo
      ? `Git connected · Current v${s.current_version} · Latest tag: ${s.latest_tag}`
      : `Not a git clone — update manually or clone from GitHub`;
    document.getElementById("sysPyInfo").textContent = Object.entries(s.deps || {}).map(([k, v]) => `${k}: ${v ? "OK" : "missing"}`).join(" · ");
    document.getElementById("sysHfInfo").textContent = `HyperFrames: ${s.tools?.hyperframes || "not found"} · Node: ${s.tools?.node || "not found"}`;
    document.getElementById("sysToolsInfo").textContent = `yt-dlp: ${s.tools?.yt_dlp || "not found"} · FFmpeg: ${(s.tools?.ffmpeg || "").split(" ").slice(0, 3).join(" ")}`;
    document.getElementById("sysModelsInfo").textContent = `YuNet face: ${s.models?.yunet ? "OK" : "missing"} · RNNoise: ${s.models?.rnnoise ? "OK" : "missing"}`;

    if (s.ai) _applyAiConfigToUi(s.ai);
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

function _applyAiConfigToUi(ai) {
  AI_PROVIDERS = ai.providers || {};
  document.getElementById("aiProvider").value = ai.provider || "local_builtin";
  document.getElementById("aiModel").value = ai.model || "";
  document.getElementById("aiBaseUrl").value = ai.base_url || "";
  document.getElementById("aiApiKey").value = "";
  const badge = document.getElementById("aiSavedBadge");
  const pMeta = AI_PROVIDERS[ai.provider] || {};
  if (ai.provider === "local_builtin") {
    badge.className = "badge ok";
    badge.textContent = "Local Default (Zero API)";
  } else if (ai.has_key) {
    badge.className = "badge ok";
    badge.textContent = `Key Saved (${ai.api_key_masked})`;
  } else if (pMeta.kind === "local") {
    badge.className = "badge ok";
    badge.textContent = "Local Model";
  } else {
    badge.className = "badge miss";
    badge.textContent = "Paste API Key";
  }
  document.getElementById("aiClearKeyBtn").classList.toggle("hide", !ai.has_key);
  onAiProviderChange(true);
}

function onAiProviderChange(keepValues = false) {
  const prov = val("aiProvider") || "local_builtin";
  const meta = AI_PROVIDERS[prov] || {};
  const needsUrl = prov === "ollama" || prov === "lmstudio";
  const needsKey = prov !== "local_builtin";
  document.getElementById("aiUrlWrap").classList.toggle("hide", !needsUrl);
  document.getElementById("aiKeyWrap").classList.toggle("hide", !needsKey);
  document.getElementById("aiDetectBtn").classList.toggle("hide", prov !== "ollama");
  if (!keepValues && meta.default_url) document.getElementById("aiBaseUrl").value = meta.default_url;
  if (!keepValues && meta.default_model) document.getElementById("aiModel").value = meta.default_model;
  document.getElementById("aiApiKey").placeholder = prov === "ollama" || prov === "lmstudio"
    ? "Optional (leave blank for local)"
    : "Paste your free-tier API key here";
}

function _setAiStatus(msg, ok = true) {
  const box = document.getElementById("aiStatusBox");
  box.textContent = msg;
  box.className = "sys-status " + (ok ? "ok" : "err");
}

async function saveAiConfig() {
  if (!LIVE) { toast("Backend offline"); return; }
  const payload = {
    provider: val("aiProvider"),
    base_url: val("aiBaseUrl"),
    model: val("aiModel"),
  };
  const k = val("aiApiKey");
  if (k) payload.api_key = k;
  try {
    const d = await apiFetch("/api/ai/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    _applyAiConfigToUi(d.config);
    _setAiStatus(`Saved locally (${d.config.provider} · ${d.config.model}).`, true);
    toast("AI settings saved locally!");
  } catch (e) {
    _setAiStatus(e.message, false);
  }
}

async function clearAiKey() {
  if (!LIVE) return;
  try {
    const d = await apiFetch("/api/ai/clear-key", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    _applyAiConfigToUi(d.config);
    _setAiStatus("Saved API key removed from this PC.", true);
  } catch (e) { _setAiStatus(e.message, false); }
}

async function testAiConfig() {
  if (!LIVE) { toast("Backend offline"); return; }
  _setAiStatus("Testing connection...", true);
  try {
    const d = await apiFetch("/api/ai/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    _setAiStatus(d.message || "Connected!", true);
  } catch (e) {
    _setAiStatus(e.message, false);
  }
}

async function detectOllamaModels() {
  const base_url = val("aiBaseUrl") || "http://127.0.0.1:11434";
  try {
    const d = await apiFetch("/api/ai/ollama-models", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ base_url }) });
    if (d.ok && d.models?.length) {
      document.getElementById("aiModelList").innerHTML = d.models.map((m) => `<option value="${esc(m)}"></option>`).join("");
      document.getElementById("aiModel").value = d.models[0];
      _setAiStatus(`Found ${d.models.length} local Ollama model(s): ${d.models.join(", ")}`, true);
    } else {
      _setAiStatus(d.error || "No local Ollama models found. Run: ollama pull llama3.2", false);
    }
  } catch (e) {
    _setAiStatus(e.message, false);
  }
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
  const cli = val("quClient") || ACTIVE_CLIENT;
  const ep = val("quEpisode") || "episode_01";
  const wrap = document.getElementById("quProgWrap"); wrap.classList.remove("hide");
  let ok = 0;
  for (const f of e.target.files) {
    document.getElementById("quLabel").textContent = `Uploading ${f.name}...`;
    try {
      await new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${API}/api/upload?client=${encodeURIComponent(cli)}&folder=${encodeURIComponent(ep)}&file=${encodeURIComponent(f.name)}`);
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) {
            const pct = Math.round((ev.loaded / ev.total) * 100);
            document.getElementById("quPct").textContent = `${pct}%`;
            document.getElementById("quBar").style.width = `${pct}%`;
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
  if (ok) { closeModal("modalQuickUpload"); ACTIVE_CLIENT = cli; ACTIVE_PROJECT = ep; toast(`Uploaded ${ok} file(s) to ${cli}/${ep}`); await loadMeta(); openClientEpisodes(cli, ep, "raw"); }
});

document.addEventListener("keydown", (e) => {
  const tag = (e.target?.tagName || "").toLowerCase();
  const typing = tag === "input" || tag === "textarea" || tag === "select";
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); return; }
  if (e.key === "Escape") {
    closePalette(); closePlayer(); closeCompare();
    ["modalNewClient", "modalNewEpisode", "modalQuickUpload", "modalRename", "modalMove", "modalDelete"].forEach(closeModal);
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
