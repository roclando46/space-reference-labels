"use strict";
const $ = (id) => document.getElementById(id);
let state = { settings: null, sites: [] };
let buildingInfo = null;
let previewTimer = null;

const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private window */ } },
};

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch (e) { /* not json */ }
  if (!res.ok) { const err = new Error(data.error || `Request failed (${res.status})`); err.data = data; err.status = res.status; throw err; }
  return data;
}

function say(el, text, kind) { el.textContent = text || ""; el.className = "msg" + (kind ? " " + kind : ""); }
const msg = (t, k) => say($("msg"), t, k);
function setFieldError(id, text = "") {
  const field = $(id), error = $(`${id}Error`);
  if (!field || !error) return;
  error.textContent = text;
  error.hidden = !text;
  if (text) field.setAttribute("aria-invalid", "true");
  else field.removeAttribute("aria-invalid");
}
function clearFieldErrors() {
  ["site", "bld", "from", "to", "ref", "manualUrl", "manualSrc", "user"].forEach((id) => setFieldError(id));
}
function clearPreview(message) {
  $("preview").innerHTML = `<p class="hint">${message}</p>`;
  $("previewUrl").textContent = "";
  $("jobCount").textContent = "";
  $("jobRange").textContent = "";
  $("jobSize").textContent = "";
  $("jobPrinter").textContent = "";
  $("previewInfo").textContent = "";
}
const job = () => document.querySelector("input[name=job]:checked").value;
const site = () => $("site").value;
const bld = () => $("bld").value;
const pad5 = (n) => String(n).padStart(5, "0");
const fmtWhen = (s) => { if (!s) return ""; const [d, t] = s.split(" "); const [y, m, dd] = d.split("-"); return `${dd}/${m}/${y} ${t.slice(0, 5)}`; };

function fillSites(selectSite, selectBld) {
  const s = $("site");
  s.innerHTML = "";
  for (const x of state.sites) s.add(new Option(`${x.code}  ${x.name}`, x.code));
  if (selectSite) s.value = selectSite;
  fillBuildings(selectBld);
}

function fillBuildings(selectBld) {
  const b = $("bld");
  b.innerHTML = "";
  const s = state.sites.find((x) => x.code === site());
  for (const x of (s ? s.buildings : [])) b.add(new Option(`${x.code}  ${x.name}`, x.code));
  if (selectBld && s?.buildings.some((x) => x.code === selectBld)) b.value = selectBld;
  store.set("site", site());
  store.set("bld", bld());
  loadBuilding();
}

function fillSizes() {
  const sel = $("size");
  const keep = sel.value || store.get("size");
  sel.innerHTML = "";
  for (const s of state.settings.sizes) sel.add(new Option(`${s.name} (${s.w} x ${s.h} mm)`, s.name));
  if (keep && state.settings.sizes.some((s) => s.name === keep)) sel.value = keep;
}

function printerHint() {
  const p = state.settings.label_printer;
  $("printerHint").textContent = p
    ? `Configured printer: ${p}. In the print box, pick this printer, not My Print.`
    : "Set the label printer name in Settings, so the print page shows which printer to pick.";
}

async function loadBuilding() {
  buildingInfo = null;
  if (!site() || !bld()) {
    $("lastUsed").textContent = "Choose a building to see its next available number.";
    $("btnNextRange").disabled = true;
    clearPreview("Pick a site and building to see a label preview.");
    return;
  }
  try {
    buildingInfo = await api(`/api/buildings/${encodeURIComponent(site())}/${encodeURIComponent(bld())}`);
  } catch (e) { msg(e.message, "err"); return; }
  $("lastUsed").textContent = buildingInfo.last
    ? `Next available: ${site()}${bld()}${pad5(buildingInfo.next)}`
    : `First available: ${site()}${bld()}${pad5(buildingInfo.next)}`;
  $("btnNextRange").disabled = false;
  const tb = $("recent").tBodies[0];
  tb.innerHTML = "";
  for (const r of buildingInfo.recent) {
    const tr = tb.insertRow();
    [r.ref, r.n, fmtWhen(r.last), r.user || ""].forEach((v) => { tr.insertCell().textContent = v; });
  }
  if (!buildingInfo.recent.length) tb.insertRow().insertCell().textContent = "None yet";
  autofill();
}

function autofill() {
  if (!buildingInfo) return;
  const n = buildingInfo.next;
  if (job() === "Range") {
    const count = Math.min(100, state.settings.max_job, 100000 - n);
    $("from").value = n;
    $("to").value = n + count - 1;
    $("btnNextRange").textContent = `Use next ${count}`;
  }
  else if (job() === "Single new") { $("from").value = n; $("to").value = n; }
  else {
    const prefix = site() + bld();
    if (!$("ref").value.toUpperCase().startsWith(prefix)) $("ref").value = buildingInfo.last ? prefix + pad5(buildingInfo.last) : "";
  }
  onJobChange(false);
}

function useNextRange() {
  if (!buildingInfo) return;
  const count = Math.min(100, state.settings.max_job, 100000 - buildingInfo.next);
  document.querySelector('input[name="job"][value="Range"]').checked = true;
  $("from").value = buildingInfo.next;
  $("to").value = buildingInfo.next + count - 1;
  onJobChange(false);
}

function updatePrintButton() {
  const j = job();
  let label = "Print";
  if (j === "Replacement") label = "Print replacement";
  else if (j === "Single new") label = "Print 1 label";
  else {
    const from = Number($("from").value), to = Number($("to").value);
    if (Number.isInteger(from) && Number.isInteger(to) && from > 0 && to >= from) {
      const count = to - from + 1;
      label = `Print ${count.toLocaleString()} ${count === 1 ? "label" : "labels"}`;
    }
  }
  $("btnPrint").textContent = label;
}

function onJobChange(refill = true) {
  const j = job();
  $("repBox").hidden = j !== "Replacement";
  $("rangeBox").hidden = j === "Replacement";
  $("toRow").hidden = j !== "Range";
  $("btnNextRange").hidden = j !== "Range";
  $("manualWrap").hidden = j === "Range";
  if (j === "Range") { $("manualOn").checked = false; $("manualBox").hidden = true; }
  if (refill) autofill();
  else {
    updatePrintButton();
    schedulePreview();
  }
}

function request() {
  const j = job();
  const r = { site: site(), bld: bld(), job: j, size: $("size").value, user: $("user").value.trim() };
  if (j === "Replacement") r.ref = $("ref").value.trim();
  else { r.from = $("from").value; r.to = j === "Range" ? $("to").value : $("from").value; }
  if (j !== "Range" && $("manualOn").checked) { r.manual_url = $("manualUrl").value.trim(); r.manual_src = $("manualSrc").value.trim(); }
  return r;
}

function validatePrintRequest(r) {
  clearFieldErrors();
  const invalid = [];
  const fail = (id, text) => { setFieldError(id, text); invalid.push(id); };

  if (!r.site) fail("site", "Choose a site.");
  if (!r.bld) fail("bld", "Choose a building.");
  if (!r.user) fail("user", "Enter your name for the print log.");

  if (r.job === "Replacement") {
    const expected = `${r.site}${r.bld}`;
    if (!new RegExp(`^${expected}\\d{5}$`, "i").test(r.ref) || Number(r.ref.slice(-5)) < 1) {
      fail("ref", `Enter a space ref such as ${expected}00491.`);
    }
  } else {
    const from = Number(r.from), to = Number(r.to);
    if (!Number.isInteger(from) || from < 1 || from > 99999) {
      fail("from", "Enter a whole number from 1 to 99,999.");
    }
    if (r.job === "Range" && (!Number.isInteger(to) || to < 1 || to > 99999 || to < from)) {
      fail("to", "Enter a whole number up to 99,999 and not less than From.");
    }
    if (Number.isInteger(from) && Number.isInteger(to) && to >= from &&
        to - from + 1 > state.settings.max_job) {
      fail(r.job === "Range" ? "to" : "from",
        `Print up to ${state.settings.max_job.toLocaleString()} labels at a time.`);
    }
  }

  if (r.job !== "Range" && $("manualOn").checked) {
    const expectedRef = r.job === "Replacement" ? r.ref : `${r.site}${r.bld}${pad5(r.from)}`;
    if (!r.manual_url) fail("manualUrl", "Enter the manual QR URL.");
    else if (!/^https?:\/\/\S+$/i.test(r.manual_url) || !r.manual_url.toLowerCase().includes(expectedRef.toLowerCase())) {
      fail("manualUrl", `Use a URL that contains ${expectedRef}.`);
    }
    if (!r.manual_src) fail("manualSrc", "Enter the source of this URL change.");
  }
  return invalid;
}

function schedulePreview() { clearTimeout(previewTimer); previewTimer = setTimeout(preview, 200); }

async function preview() {
  if (!site() || !bld()) return;
  try {
    const p = await api("/api/preview", { method: "POST", body: request() });
    $("preview").innerHTML = p.svg;
    $("previewUrl").textContent = p.url;
    $("jobCount").textContent = `${p.count.toLocaleString()} ${p.count === 1 ? "label" : "labels"}`;
    $("jobRange").textContent = p.summary;
    $("jobSize").textContent = `${$("size").selectedOptions[0]?.textContent || ""}`;
    $("jobPrinter").textContent = state.settings.label_printer
      ? `Printer: ${state.settings.label_printer}`
      : "Printer: choose one in the print dialog";
    $("previewInfo").textContent = (p.count > 1 ? "Preview shows the first label. " : "") + p.info;
    updatePrintButton();
    msg("");
  } catch (e) {
    clearPreview("Check the print details to see a preview.");
    msg(e.message, "err");
  }
}

function askReprint(chk, isSingle) {
  return new Promise((resolve) => {
    const d = $("dlgReprint");
    if (isSingle) {
      $("rpTitle").textContent = "Print a replacement?";
      $("rpBody").textContent = `${chk.summary} was last printed on ${fmtWhen(chk.last_printed)} and has been printed ${chk.times} time${chk.times === 1 ? "" : "s"}.`;
      $("rpAll").textContent = "Print replacement";
    } else {
      $("rpTitle").textContent = "Some labels are already printed";
      $("rpBody").textContent = `${chk.printed.toLocaleString()} of ${chk.count.toLocaleString()} labels in this job are already printed (${chk.printed_summary}).`;
      $("rpAll").textContent = "Reprint all";
    }
    $("rpSkip").hidden = isSingle || chk.printed >= chk.count;
    const done = (v) => { d.close(); resolve(v); };
    d.querySelectorAll("button").forEach((b) => { b.onclick = () => done(b.dataset.v || null); });
    d.oncancel = () => resolve(null);
    d.showModal();
  });
}

async function onPrint() {
  const r = request();
  const invalid = validatePrintRequest(r);
  if (invalid.length) {
    msg("Review the highlighted fields before printing.", "err");
    $(invalid[0]).focus();
    return;
  }
  store.set("user", r.user);
  $("btnPrint").disabled = true;
  $("btnPrint").textContent = "Preparing print job…";
  try {
    const chk = await api("/api/check", { method: "POST", body: r });
    if (chk.printed) {
      const choice = await askReprint(chk, chk.count === 1);
      if (!choice) { msg("Nothing printed."); return; }
      r.reprint = choice;
    }
    const out = await api("/api/jobs", { method: "POST", body: r });
    window.location.href = out.print_url;
  } catch (e) {
    msg(e.message, "err");
  } finally {
    $("btnPrint").disabled = false;
    updatePrintButton();
  }
}

async function loadJobs() {
  const { jobs } = await api("/api/jobs");
  const tb = $("jobs").tBodies[0];
  tb.innerHTML = "";
  for (const j of jobs.slice(0, 8)) {
    const tr = tb.insertRow();
    const skippedDetail = j.skipped
      ? j.skipped_refs.length < j.skipped
        ? ` — Skipped: ${j.skipped_refs.length
          ? `${j.skipped_refs.join(", ")} (some references unavailable)`
          : "references unavailable for this older job"}`
        : ` — Skipped: ${j.skipped_refs.join(", ")}`
      : "";
    const labelDescription = `${j.label_refs.join(", ")} (${j.count})` +
      skippedDetail;
    const reprintDescription = j.source_job_id ? ` — reprint of job ${j.source_job_id}` : "";
    [fmtWhen(j.at), `${labelDescription}${reprintDescription}`, j.user, j.status].forEach((v, i) => {
      const c = tr.insertCell(); c.textContent = v; if (j.status === "Undone" && i < 2) c.className = "undone";
      if (i === 1) c.classList.add("job-label-refs");
    });
    const c = tr.insertCell();
    if (j.status !== "Undone") {
      const a = document.createElement("a"); a.href = `/print/${j.id}`; a.textContent = "Open"; c.append(a);
    }
  }
  if (!jobs.length) tb.insertRow().insertCell().textContent = "None yet";
}

// ---------- add site ----------
function openSite() {
  ["nsSite", "nsSiteName", "nsBld", "nsBldName"].forEach((id) => { $(id).value = ""; });
  say($("nsMsg"), "");
  $("dlgSite").showModal();
  $("nsSite").focus();
}

async function saveSite(ev) {
  ev.preventDefault();
  try {
    const out = await api("/api/sites", { method: "POST", body: {
      site: $("nsSite").value, site_name: $("nsSiteName").value, bld: $("nsBld").value, bld_name: $("nsBldName").value } });
    state.sites = out.sites;
    $("dlgSite").close();
    fillSites(out.site, out.bld);
    msg(`Added ${out.site}-${out.bld}.`, "ok");
  } catch (e) { say($("nsMsg"), e.message, "err"); }
}

// ---------- settings ----------
function sizeRow(s = { name: "", w: "", h: "" }) {
  const tr = document.createElement("tr");
  tr.innerHTML = `<td><input type="text" aria-label="Size name"></td><td><input type="number" step="0.5" aria-label="Width mm"></td>` +
    `<td><input type="number" step="0.5" aria-label="Height mm"></td><td><button type="button" class="link" aria-label="Remove size">Remove</button></td>`;
  const [n, w, h] = tr.querySelectorAll("input");
  n.value = s.name; w.value = s.w; h.value = s.h;
  tr.querySelector("button").onclick = () => tr.remove();
  return tr;
}

function baseExample() {
  let b = $("sBase").value.trim();
  if (b && !b.endsWith("/")) b += "/";
  $("sBaseEx").textContent = `Example QR: ${b}${site() || "ST"}${bld() || "050"}00491`;
}

function openSettings() {
  const s = state.settings;
  $("sBase").value = s.base_url;
  $("sPrinter").value = s.label_printer || "";
  $("sMax").value = s.max_job;
  const tb = $("sizeRows"); tb.innerHTML = "";
  s.sizes.forEach((x) => tb.append(sizeRow(x)));
  baseExample();
  say($("setMsg"), "");
  $("dlgSettings").showModal();
}

async function saveSettings(ev) {
  ev.preventDefault();
  const sizes = [...$("sizeRows").rows].map((tr) => {
    const [n, w, h] = tr.querySelectorAll("input"); return { name: n.value.trim(), w: w.value, h: h.value };
  }).filter((x) => x.name || x.w || x.h);
  try {
    const out = await api("/api/settings", { method: "POST", body: {
      base_url: $("sBase").value, label_printer: $("sPrinter").value, max_job: $("sMax").value, sizes } });
    state.settings = out.settings;
    $("dlgSettings").close();
    fillSizes(); printerHint(); schedulePreview();
    msg("Settings saved.", "ok");
  } catch (e) { say($("setMsg"), e.message, "err"); }
}

// ---------- start ----------
async function init() {
  state = await api("/api/state");
  $("user").value = store.get("user") || "";
  fillSizes();
  printerHint();
  const s0 = store.get("site"), b0 = store.get("bld");
  fillSites(state.sites.some((x) => x.code === s0) ? s0 : null, b0);
  loadJobs();

  $("site").onchange = () => { setFieldError("site"); fillBuildings(); };
  $("bld").onchange = () => { setFieldError("bld"); store.set("bld", bld()); loadBuilding(); };
  document.querySelectorAll("input[name=job]").forEach((r) => { r.onchange = () => onJobChange(true); });
  ["from", "to", "ref", "manualUrl", "manualSrc", "user"].forEach((id) => {
    $(id).oninput = () => {
      setFieldError(id);
      updatePrintButton();
      schedulePreview();
    };
  });
  $("size").onchange = () => { store.set("size", $("size").value); schedulePreview(); };
  $("manualOn").onchange = () => {
    $("manualBox").hidden = !$("manualOn").checked;
    if ($("manualOn").checked && !$("manualUrl").value && $("previewUrl").textContent) $("manualUrl").value = $("previewUrl").textContent;
    schedulePreview();
  };
  $("btnPrint").onclick = onPrint;
  $("btnNextRange").onclick = useNextRange;
  $("btnNewSite").onclick = openSite;
  $("siteForm").onsubmit = saveSite;
  $("btnSettings").onclick = openSettings;
  $("setForm").onsubmit = saveSettings;
  $("sBase").oninput = baseExample;
  $("btnUseFaultReportingBase").onclick = () => {
    $("sBase").value = $("btnUseFaultReportingBase").dataset.baseUrl;
    baseExample();
    $("sBase").focus();
  };
  $("btnAddSize").onclick = () => $("sizeRows").append(sizeRow());
  document.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => b.closest("dialog").close(); });
}

init().catch((e) => msg(e.message, "err"));
