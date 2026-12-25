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
let CH_FILTER = "all";
let LAST_DONE = new Set();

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
function closePlayer() { document.getElementById("playerBox").innerHTML = ""; closeModal("modalPlayer"); }

function switchView(name) {
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hide", v.id !== `view-${name}`));
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  if (name === "library") renderEpisodes();
  if (name === "clients") renderClients();
  if (name === "media") renderInspectGrid();
  if (name === "modules") renderModules();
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
    fillSelect("pipeLut", [""].concat(META.luts || []), (x) => x || "(Auto / Default)");
    fillSelect("chLut", [""].concat(META.luts || []), (x) => x || "(Auto / Default)");
    fillSelect("adBlueprint", META.blueprints || [], (x) => x.name, (x) => x.id);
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
function openClientEpisodes(slug) {
  onSelectClient(slug);
  document.getElementById("libClientFilter").value = slug;
  CH_TAB = "videos";
  renderClientHub();
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hide", v.id !== "view-client-hub"));
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === "clients"));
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
function setClientMediaFilter(f, btn) {
  CH_FILTER = f;
  btn.parentElement.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
  btn.classList.add("active");
  renderClientHub();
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
  fillSelect("chEpSelect", eps.map((e) => e.name), (x) => x, (x) => x, ACTIVE_PROJECT);
  document.getElementById("chProdTarget").textContent = `${ACTIVE_CLIENT} / ${ACTIVE_PROJECT || "(create episode)"}`;
  document.getElementById("chAdTarget").textContent = `${ACTIVE_CLIENT} / ${ACTIVE_PROJECT || "(create episode)"}`;
  if (!val("chAdBiz")) document.getElementById("chAdBiz").value = card.name;
  if (!val("chThAccent")) document.getElementById("chThAccent").value = card.accent || "#2563eb";

  // Videos & Episodes grid inside client hub
  const vb = document.getElementById("chVideosBody");
  let html = "";
  for (const ep of eps) {
    const cards = [];
    if (CH_FILTER === "all" || CH_FILTER === "raw") {
      for (const f of ep.files || []) if (f.kind === "video" || f.kind === "image") cards.push(_mediaCardHtml(f, "raw", "RAW", ACTIVE_CLIENT, ep.name));
    }
    if (CH_FILTER === "all" || CH_FILTER === "edited") {
      for (const f of ep.outputs || []) if (f.kind === "video" && !f.rel.toLowerCase().includes("/ads/")) cards.push(_mediaCardHtml(f, "ed", "EDITED", ACTIVE_CLIENT, ep.name));
    }
    if (CH_FILTER === "all" || CH_FILTER === "ad") {
      for (const f of ep.outputs || []) if (f.kind === "video" && f.rel.toLowerCase().includes("/ads/")) cards.push(_mediaCardHtml(f, "ad", "AD", ACTIVE_CLIENT, ep.name));
    }
    if (CH_FILTER === "all" || CH_FILTER === "thumb") {
      for (const f of ep.thumbs || []) cards.push(_mediaCardHtml(f, "th", "THUMB", ACTIVE_CLIENT, ep.name));
    }
    html += `<div class="card">
      <div class="card-title">
        <span><strong>${esc(ep.name)}</strong> · ${ep.raw_videos} raw · ${ep.edited_videos} edited · ${ep.thumb_count} thumbs</span>
        <div class="btn-row">
          <button class="btn sec sm" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','${esc(ep.name)}')">+ Add Video</button>
          <button class="btn sm" onclick="ACTIVE_PROJECT='${esc(ep.name)}';setClientTab('produce');renderClientHub()">Produce</button>
        </div>
      </div>
      ${cards.length ? `<div class="media-grid">${cards.join("")}</div>` : `<div style="color:var(--subtle);font-size:12.5px">No files in this filter yet. Click <b>+ Add Video</b>.</div>`}
    </div>`;
  }
  vb.innerHTML = html || `<div class="empty"><h3>No episodes yet for ${esc(card.name)}</h3><p style="margin-bottom:12px">Add your first episode or upload a video straight away.</p><button class="btn" onclick="openAddVideoModal('${esc(ACTIVE_CLIENT)}','episode_01')">+ Add First Video</button></div>`;

  // Proofs & Thumbnails for active episode inside client hub
  const curEp = eps.find((e) => e.name === ACTIVE_PROJECT);
  const cp = document.getElementById("chProofChips");
  cp.innerHTML = (curEp?.proofs || []).map((p) => `<button class="chip" onclick="inlinePreview('${esc(p.rel)}','chProofBox')">${esc(p.name)}</button>`).join("") || `<span style="color:var(--subtle);font-size:12.5px">No proofs yet.</span>`;
  const ts = (curEp?.thumbs || []).find((t) => t.name.includes("THUMBNAIL_SHEET.png"));
  if (ts) inlinePreview(ts.rel, "chThumbBox");
  setClientTab(CH_TAB);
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

function _mediaCardHtml(item, badgeCls, badgeTxt, epClient, epName) {
  const isVisual = item.kind === "video" || item.kind === "image";
  const imgSrc = isVisual ? thumbUrl(item.rel) : "";
  return `
    <div class="media-card">
      <div class="thumb-wrap" onclick="openPlayer('${esc(item.rel)}','${esc(item.name)}')">
        ${imgSrc ? `<img src="${imgSrc}" loading="lazy" alt="${esc(item.name)}" />` : `<span class="mono" style="color:var(--subtle);font-size:12px">${esc(item.name.split('.').pop().toUpperCase())}</span>`}
        <span class="thumb-tag ${badgeCls}">${badgeTxt}</span>
        ${item.kind === "video" ? `<div class="play-overlay"><div class="play-circle"><svg class="ico" viewBox="0 0 24 24"><polygon points="7 4 20 12 7 20 7 4" fill="#fff" stroke="none"/></svg></div></div>` : ""}
      </div>
      <div class="media-info">
        <div class="media-name" title="${esc(item.name)}">${esc(item.name)}</div>
        <div class="media-sub"><span>${fmtSize(item.size)}</span><span class="mono">${esc(epClient)}</span></div>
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
              <button class="btn sm" onclick="onSelectClient('${esc(c)}');onSelectProject('${esc(ep.name)}');switchView('edit')">Edit Episode</button>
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
  const cur = ((META.client_projects || {})[ACTIVE_CLIENT] || []).find((e) => e.name === ACTIVE_PROJECT);
  const pChips = document.getElementById("proofChips");
  if (!cur) { pChips.innerHTML = ""; return; }
  pChips.innerHTML = (cur.proofs || []).map((p) => `<button class="chip" onclick="inlinePreview('${esc(p.rel)}','proofPreview')">${esc(p.name)}</button>`).join("") || `<span style="color:var(--subtle);font-size:12.5px">No proofs yet — run Cine Score, QA, or Style Gallery.</span>`;
  const ts = (cur.thumbs || []).find((t) => t.name.includes("THUMBNAIL_SHEET.png"));
  if (ts) inlinePreview(ts.rel, "thumbPreview");
  const sg = (cur.proofs || []).find((p) => p.name === "STYLE_GALLERY.png");
  if (sg) inlinePreview(sg.rel, "galleryPreview");
}

function inlinePreview(rel, targetId) {
  const box = document.getElementById(targetId); if (!box) return;
  box.innerHTML = `<img src="${mediaUrl(rel)}&t=${Date.now()}" alt="proof" />`;
}

function openPlayer(rel, title) {
  document.getElementById("playerTitle").textContent = title;
  const box = document.getElementById("playerBox");
  const low = rel.toLowerCase();
  const url = `${mediaUrl(rel)}&t=${Date.now()}`;
  if (/\.(mp4|mov|mkv|webm|m4v)$/.test(low)) box.innerHTML = `<video src="${url}" controls autoplay preload="metadata"></video>`;
  else if (/\.(png|jpg|jpeg|webp)$/.test(low)) box.innerHTML = `<img src="${url}" alt="${esc(title)}" />`;
  else if (/\.(wav|mp3|m4a)$/.test(low)) box.innerHTML = `<audio src="${url}" controls autoplay style="width:90%"></audio>`;
  else box.innerHTML = `<a class="btn" href="${url}" target="_blank">Open File</a>`;
  openModal("modalPlayer");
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
    closeModal("modalNewEpisode"); ACTIVE_CLIENT = cli; ACTIVE_PROJECT = ep; toast(`Created episode '${ep}'`); await loadMeta(); switchView("media");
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
    if (d.plan?.color_grading?.lut) document.getElementById("pipeLut").value = d.plan.color_grading.lut;
    if (d.plan?.edit_style) document.getElementById("storyStyle").value = d.plan.edit_style;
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

async function runPipeline() {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  try {
    const d = await apiFetch("/api/pipeline", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client: ACTIVE_CLIENT, folder: ACTIVE_PROJECT, title: val("epTitle"),
        story_style: val("storyStyle"), camera_mode: val("camMode"),
        resolution: val("pipeRes"), lut: val("pipeLut"), clarity: +val("pipeClarity") || 0.14,
        director_prompt: val("pipePrompt"),
        auto_repair_audio: document.getElementById("optRepair").checked,
        fix_exposure: document.getElementById("optExposure").checked,
        actor_restore: document.getElementById("optRestore").checked,
        trim_silence: document.getElementById("optTrim").checked,
      }) });
    toast(`Started 8-Stage Pipeline (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

function adPayload() {
  return {
    client: ACTIVE_CLIENT, folder: ACTIVE_PROJECT,
    business_name: val("adBiz"), blueprint: val("adBlueprint"),
    hook_a: val("adHookA"), hook_b: val("adHookB"), key_benefit: val("adBenefit"),
    offer: val("adOffer"), trust_fact: val("adTrust"), cta: val("adCta"),
    formats: val("adFormats"), variants: +val("adVars") || 2,
    allow_placeholders: document.getElementById("adAllowPh").checked,
  };
}
async function previewAdCopy() {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/preview-ad-copy", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(adPayload()) });
    const el = document.getElementById("adCopyOut"); el.textContent = JSON.stringify(d.copy, null, 2); el.classList.remove("hide");
    toast("Ad copy verified — zero fabricated claims");
  } catch (e) { toast(e.message, 5000); }
}
async function runAd() {
  if (!LIVE) { toast("Backend offline"); return; }
  try {
    const d = await apiFetch("/api/run-ad", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(adPayload()) });
    toast(`Queued 4K Ads (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 5000); }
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
        const el = document.querySelector(`.stage[data-s="${st.num}"]`);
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
  if (ok) { closeModal("modalQuickUpload"); ACTIVE_CLIENT = cli; ACTIVE_PROJECT = ep; toast(`Uploaded ${ok} file(s) to ${cli}/${ep}`); await loadMeta(); openClientEpisodes(cli); }
});

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
  if (e.key === "Escape") { closePalette(); closePlayer(); closeModal("modalNewClient"); closeModal("modalNewEpisode"); closeModal("modalQuickUpload"); }
});

loadMeta();
setInterval(() => { if (LIVE) refreshJobs(); else loadMeta(); }, 2500);
