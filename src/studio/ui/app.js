/* Open Video Studio v5.0.0 — Unified SPA Client (Live Backend + Offline index.html Preview) */
const isFile = location.protocol === "file:";
const API = isFile ? "http://127.0.0.1:8765" : "";
let LIVE = false;
let META = { clients: [], client_projects: {}, luts: [], blueprints: [], deps: { core: true } };
let ACTIVE_CAT = "All";
let LAST_DONE = new Set();

const val = (id) => (document.getElementById(id)?.value || "").trim();
const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg, ms = 3200) {
  const el = document.getElementById("toast");
  el.textContent = msg; el.classList.remove("hide");
  clearTimeout(window._tt);
  window._tt = setTimeout(() => el.classList.add("hide"), ms);
}

function switchView(name) {
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hide", v.id !== `view-${name}`));
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
}
document.querySelectorAll(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));

function setConn(ok) {
  LIVE = ok;
  const pill = document.getElementById("connPill");
  const txt = document.getElementById("connText");
  const banner = document.getElementById("offlineBanner");
  pill.className = "pill " + (ok ? "live" : "offline");
  txt.textContent = ok ? "Connected — Live Backend" : "Offline Preview (Start_Video_Studio.bat)";
  banner.classList.toggle("hide", ok);
}

async function apiFetch(path, opts = {}) {
  const r = await fetch(API + path, opts);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  return d;
}

async function loadMeta() {
  try {
    META = await apiFetch("/api/meta");
    setConn(true);
    document.getElementById("statClients").textContent = String((META.clients || []).length);
    const cl = document.getElementById("clientList");
    cl.innerHTML = (META.clients || []).map((c) => `<option value="${esc(c)}"></option>`).join("");
    if (META.clients.length && !val("clientInput")) document.getElementById("clientInput").value = META.clients[0];
    fillSelect("pipeLut", [""].concat(META.luts || []), (x) => x || "(Auto / None)");
    fillSelect("adBlueprint", META.blueprints || [], (x) => x.name, (x) => x.id);
    refreshProjectLists();
    renderModules();
  } catch {
    setConn(false);
    document.getElementById("statClients").textContent = "—";
    renderModules();
  }
}

function fillSelect(id, items, labelFn = (x) => x, valFn = (x) => x) {
  const el = document.getElementById(id); if (!el) return;
  el.innerHTML = items.map((x) => `<option value="${esc(valFn(x))}">${esc(labelFn(x))}</option>`).join("");
}

function refreshProjectLists() {
  const cli = val("clientInput");
  const projs = (META.client_projects || {})[cli] || [];
  document.getElementById("projectList").innerHTML = projs.map((p) => `<option value="${esc(p.name)}"></option>`).join("");
  if (projs.length && !projs.find((p) => p.name === val("projectInput"))) {
    document.getElementById("projectInput").value = projs[0].name;
  }
  const cur = projs.find((p) => p.name === val("projectInput"));
  const clipList = document.getElementById("clipList");
  const outList = document.getElementById("outputList");
  const proofChips = document.getElementById("proofChips");
  if (!cur) {
    clipList.innerHTML = `<span style="color:var(--muted)">No clips yet in clients/${esc(cli)}/01_raw_uploads/${esc(val("projectInput"))}/</span>`;
    outList.innerHTML = `<span style="color:var(--muted)">No exports yet for this episode.</span>`;
    proofChips.innerHTML = "";
    return;
  }
  clipList.innerHTML = (cur.files || []).map((f) =>
    `<div class="clip-row"><span>${esc(f.name)}</span><button class="btn sec sm" onclick="previewMedia('${esc(f.rel)}','mediaPreview')">Preview</button></div>`
  ).join("") || `<span style="color:var(--muted)">Drop clips above to upload.</span>`;
  outList.innerHTML = (cur.outputs || []).map((f) =>
    `<div class="clip-row"><span>${esc(f.name)}</span><button class="btn sec sm" onclick="previewMedia('${esc(f.rel)}','thumbPreview')">View</button></div>`
  ).join("") || `<span style="color:var(--muted)">No exports yet for this episode.</span>`;
  const ts = cur.outputs.find((x) => x.name.endsWith("THUMBNAIL_SHEET.png"));
  if (ts) previewMedia(ts.rel, "thumbPreview");
  const sg = (cur.proofs || []).find((x) => x.name === "STYLE_GALLERY.png");
  if (sg) previewMedia(sg.rel, "galleryPreview");
  proofChips.innerHTML = (cur.proofs || []).map((p) =>
    `<button class="chip" onclick="previewMedia('${esc(p.rel)}','proofPreview')">${esc(p.name)}</button>`
  ).join("");
}
document.getElementById("clientInput").addEventListener("change", refreshProjectLists);
document.getElementById("projectInput").addEventListener("change", refreshProjectLists);

function previewMedia(rel, targetId) {
  const box = document.getElementById(targetId); if (!box) return;
  const url = `${API}/api/media?path=${encodeURIComponent(rel)}&t=${Date.now()}`;
  const low = rel.toLowerCase();
  if (/\.(mp4|mov|mkv|webm|m4v)$/.test(low)) {
    box.innerHTML = `<video src="${url}" controls preload="metadata"></video>`;
  } else if (/\.(png|jpg|jpeg|webp)$/.test(low)) {
    box.innerHTML = `<img src="${url}" alt="preview" />`;
  } else if (/\.(wav|mp3|m4a)$/.test(low)) {
    box.innerHTML = `<audio src="${url}" controls style="width:92%"></audio>`;
  } else {
    box.innerHTML = `<a class="btn sec sm" href="${url}" target="_blank">Open ${esc(rel.split('/').pop())}</a>`;
  }
}

/* Drag-and-Drop 2 GB Streaming Upload */
const dz = document.getElementById("dropZone");
const fi = document.getElementById("fileInput");
["dragover", "dragenter"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("over"); }));
dz.addEventListener("drop", (e) => uploadFiles(e.dataTransfer.files));
fi.addEventListener("change", (e) => uploadFiles(e.target.files));

async function uploadFiles(files) {
  if (!LIVE) { toast("Start backend first (Start_Video_Studio.bat)"); return; }
  const cli = val("clientInput") || "default_client";
  const proj = val("projectInput") || "episode_01";
  let ok = 0;
  for (const f of files) {
    try {
      await apiFetch(`/api/upload?client=${encodeURIComponent(cli)}&folder=${encodeURIComponent(proj)}&file=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
      ok++;
    } catch (err) { toast(`${f.name}: ${err.message}`, 4500); }
  }
  if (ok) { toast(`Uploaded ${ok} file(s)`); loadMeta(); }
}

async function createClient() {
  if (!LIVE) { toast("Backend offline — start Start_Video_Studio.bat"); return; }
  try {
    const slug = val("newClientSlug") || "new_client";
    await apiFetch("/api/client/init", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: slug, name: val("newClientName") || slug, accent: val("newClientAccent") || "#d9a441" }) });
    document.getElementById("clientInput").value = slug;
    toast(`Client '${slug}' created`); loadMeta();
  } catch (e) { toast(e.message, 4500); }
}

async function openFolder(which) {
  if (!LIVE) { toast("Backend offline"); return; }
  await apiFetch("/api/open-folder", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client: val("clientInput"), folder: val("projectInput"), which }) }).catch((e) => toast(e.message));
}

async function runDirector(inputId) {
  if (!LIVE) { toast("Backend offline"); return; }
  const prompt = val(inputId); if (!prompt) { toast("Type a creative direction first"); return; }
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
  if (!LIVE) { toast("Backend offline — double-click Start_Video_Studio.bat"); return; }
  try {
    const d = await apiFetch("/api/action", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, client: val("clientInput"), folder: val("projectInput"), ...extra }) });
    toast(`Queued: ${action} (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

async function runPipeline() {
  if (!LIVE) { toast("Backend offline — double-click Start_Video_Studio.bat"); return; }
  try {
    const d = await apiFetch("/api/pipeline", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client: val("clientInput"), folder: val("projectInput"),
        title: val("epTitle"), story_style: val("storyStyle"), camera_mode: val("camMode"),
        resolution: val("pipeRes"), lut: val("pipeLut"), clarity: +val("pipeClarity") || 0.14,
        director_prompt: val("pipePrompt"),
        auto_repair_audio: document.getElementById("optRepair").checked,
        fix_exposure: document.getElementById("optExposure").checked,
        actor_restore: document.getElementById("optRestore").checked,
        trim_silence: document.getElementById("optTrim").checked,
      }) });
    toast(`Started 8-Stage Auto-Produce (${d.job_id})`); refreshJobs();
  } catch (e) { toast(e.message, 4500); }
}

function adPayload() {
  return {
    client: val("clientInput"), folder: val("projectInput"),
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
    const el = document.getElementById("adCopyOut");
    el.textContent = JSON.stringify(d.copy, null, 2); el.classList.remove("hide");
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
  toast("Cancellation requested"); refreshJobs();
}

async function refreshJobs() {
  if (!LIVE) return;
  try {
    const { jobs } = await apiFetch("/api/jobs");
    const box = document.getElementById("jobsList");
    if (!jobs.length) { box.innerHTML = `<span style="color:var(--muted);font-size:12px">No jobs yet.</span>`; return; }
    box.innerHTML = jobs.slice(0, 10).map((j) => `
      <div class="job-card">
        <div class="job-top"><span>${esc(j.label)}</span><span class="badge ${j.status==='done'?'ok':(j.status==='error'?'miss':'')}">${esc(j.status)}</span></div>
        <div class="job-stage">${esc(j.stage)} · <span class="num">${j.progress}%</span></div>
        <div class="bar"><div style="width:${j.progress}%"></div></div>
        ${(j.status==='running'||j.status==='queued')?`<button class="btn danger sm" style="margin-top:6px" onclick="cancelJob('${j.id}')">Cancel</button>`:""}
        ${j.logs.length?`<div class="job-logs">${esc(j.logs.slice(-6).join("\n"))}</div>`:""}
      </div>`).join("");

    // Update 8-stage pipeline bar from latest pipeline job
    const pipe = jobs.find((j) => j.result && Array.isArray(j.result.stages));
    if (pipe) {
      for (const st of pipe.result.stages) {
        const el = document.querySelector(`.stage[data-s="${st.num}"]`);
        if (el) {
          el.className = "stage " + st.status;
          el.querySelector("span").textContent = st.status.toUpperCase();
        }
      }
      if (pipe.status === "done" && !LAST_DONE.has(pipe.id)) {
        LAST_DONE.add(pipe.id); toast(`Finished: ${pipe.label}`, 4500); loadMeta();
      }
    }
  } catch {}
}

/* All 51 Modules Hub */
function renderModules() {
  const mods = window.OVS_MODULES || [];
  document.getElementById("modCount").textContent = String(mods.length);
  document.getElementById("statMods").textContent = String(mods.length);
  const cats = ["All", ...new Set(mods.map((m) => m.cat))];
  document.getElementById("modChips").innerHTML = cats.map((c) =>
    `<button class="chip ${c===ACTIVE_CAT?'active':''}" onclick="ACTIVE_CAT='${c}';renderModules()">${c}</button>`).join("");
  const q = val("modSearch").toLowerCase();
  const filtered = mods.filter((m) => (ACTIVE_CAT === "All" || m.cat === ACTIVE_CAT) &&
    (!q || m.id.includes(q) || m.title.toLowerCase().includes(q) || m.desc.toLowerCase().includes(q)));
  document.getElementById("modGrid").innerHTML = filtered.map((m) => {
    const depOk = (META.deps || {})[m.dep] !== false;
    const badge = !LIVE ? `<span class="badge">offline</span>` : (depOk ? `<span class="badge ok">ready</span>` : `<span class="badge miss">opt: ${esc(m.dep)}</span>`);
    return `<div class="mod-card">
      <div class="mod-head"><span class="mod-cmd">${esc(m.id)}</span>${badge}</div>
      <div class="mod-title">${esc(m.title)}</div>
      <div class="mod-desc">${esc(m.desc)}</div>
      <button class="btn sec sm" onclick="switchView('${esc(m.view)}')">Open Workspace</button>
    </div>`;
  }).join("");
}

/* Command Palette (Ctrl+K) */
function openPalette() { document.getElementById("palette").classList.remove("hide"); document.getElementById("palSearch").focus(); renderPalette(); }
function closePalette() { document.getElementById("palette").classList.add("hide"); }
function renderPalette() {
  const q = val("palSearch").toLowerCase();
  const hits = (window.OVS_MODULES || []).filter((m) => !q || m.id.includes(q) || m.title.toLowerCase().includes(q)).slice(0, 14);
  document.getElementById("palList").innerHTML = hits.map((m) =>
    `<div class="pal-item" onclick="switchView('${esc(m.view)}');closePalette()"><strong>${esc(m.title)}</strong><span class="mod-cmd">${esc(m.id)}</span></div>`
  ).join("");
}
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
  if (e.key === "Escape") closePalette();
});

loadMeta();
setInterval(() => { if (LIVE) refreshJobs(); else loadMeta(); }, 2500);
