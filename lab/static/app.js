// Ledger Lab front end. Plain JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const md = (s) => (window.marked ? marked.parse(s || "") : `<pre>${esc(s)}</pre>`);
const EST = ["PROVEN", "SHOWN", "CODE_FACT", "MEASURED", "DERIVED"];
const NOTEST = ["ASSERTED", "ASSUMED_EXPLICIT", "ASSUMED_IMPLICIT"];
const chipClass = (s) => {
  s = String(s || "");
  if (EST.includes(s) || ["upheld_claim", "passed"].includes(s)) return "est";
  if (NOTEST.includes(s) || ["claim_narrowed", "open"].includes(s)) return "notest";
  if (["CONTESTED", "claim_downgraded", "failed", "crashed"].includes(s)) return "cont";
  return "auth";
};
// what each ledger code means, for chips and their tooltips (students meet these codes in the Ledger tab too)
const MEANS = {
  PROVEN: ["proved", "PROVEN: the paper proves it"], SHOWN: ["shown", "SHOWN: a figure, table or experiment in the paper shows it"],
  MEASURED: ["checked", "MEASURED: a check that ran the authors' code confirms it"], DERIVED: ["derived", "DERIVED: follows from other ledger items"],
  CODE_FACT: ["in the code", "CODE_FACT: what the authors' code actually does, with file and line"],
  ASSERTED: ["stated", "ASSERTED: the paper says it but gives no proof or evidence here"],
  ASSUMED_EXPLICIT: ["assumption", "ASSUMED_EXPLICIT: an assumption the paper states"],
  ASSUMED_IMPLICIT: ["hidden assumption", "ASSUMED_IMPLICIT: an assumption the paper relies on without stating it"],
  CONTESTED: ["contested", "CONTESTED: a challenge against it is unresolved"],
  upheld_claim: ["claim stands", "upheld_claim: the challenge failed; the claim stands as written"],
  claim_narrowed: ["claim narrowed", "claim_narrowed: the claim is true only in a narrower form, now written that way"],
  claim_downgraded: ["claim weakened", "claim_downgraded: the evidence is weaker than the claim's label; it gets a weaker status"],
  open: ["left open", "open: the paper and code cannot settle the challenge either way"],
  to_author: ["ask the authors", "to_author: only the authors can settle it; a question for them is recorded"],
  passed: ["passed", "the check ran the authors' code and the claim held"], failed: ["failed", "the check ran and the claim did not hold (a model wrote the check, so read it)"],
  crashed: ["crashed", "the check script broke before testing anything; this says nothing about the claim"],
  evidence_gap: ["missing evidence", "evidence_gap: the claim has less support than its label says"],
  scope_overreach: ["overreach", "scope_overreach: the claim says more than the evidence covers"],
  paper_code_divergence: ["paper vs code", "paper_code_divergence: the code does something different from the paper"],
  internal_inconsistency: ["inconsistent", "internal_inconsistency: two parts of the paper disagree"],
  numerical_mismatch: ["numbers differ", "numerical_mismatch: a number does not match what the code or a check gives"],
  unstated_dependency: ["unstated dependency", "unstated_dependency: it needs something the paper does not say"],
  reproducibility: ["reproducibility", "reproducibility: it may not be possible to reproduce as described"],
  underspecified: ["underspecified", "underspecified: too vague to check"],
};
const chipHtml = (code) => {
  const m = MEANS[code];
  return `<span class="chip ${chipClass(code)}" title="${esc(m ? m[1] : code)}">${esc(m ? m[0] : String(code || "").replace(/_/g, " "))}</span>`;
};
// cut long item text at a word, not mid-word
const clip = (t, n = 170) => { t = String(t || ""); if (t.length <= n) return t; const c = t.slice(0, n); return c.slice(0, Math.max(c.lastIndexOf(" "), n - 30)) + "…"; };
function closeSide() {
  $("#side")?.classList.remove("open");
  $("#sideToggle")?.setAttribute("aria-expanded", "false");
}
const fmtK = (n) => (n >= 1000 ? (n / 1000).toFixed(n >= 100000 ? 0 : 1) + "K" : String(n ?? 0));
const short = (m) => String(m || "").replace("openai/", "").replace("qwen/", "");

let CFG = null, CUR = null, ES = null, STATE = null, keyInfo = null, LIVE = null, TICK = null;
let EVENTS = [], REPLAY = null;          // a saved sample's events, and the replay in progress
const store = {
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch {} },
};

async function api(path, opts = {}) {
  const headers = opts.headers || {};
  const key = $("#key").value.trim();
  if (key) headers["X-Groq-Key"] = key;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(opts.json); }
  const r = await fetch(path, { ...opts, headers });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}

// ------------------------------------------------------------------ the pipeline, in plain words
// The build has four stages; the first one does three things, so the view shows six steps.
const NODES = [
  { id: "paper", stage: "extract", title: "Read the paper", tag: "READ",
    what: "An agent reads the paper part by part and records every claim and assumption, each with a short quote." },
  { id: "code", stage: "extract", title: "Read the code", tag: "CODE",
    what: "It reads the authors' code and records what the code really does, with file and line numbers." },
  { id: "checks", stage: "extract", title: "Run checks", tag: "CHECK",
    what: "It writes a short script that calls the authors' own functions, to test central claims." },
  { id: "attack", stage: "challenge", title: "Attack", tag: "ATTACK",
    what: "A second agent tries to break each claim: overreach, missing evidence, paper and code disagreeing." },
  { id: "settle", stage: "adjudicate", title: "Settle", tag: "SETTLE",
    what: "Each challenge is weighed against the evidence: the claim is upheld, narrowed, downgraded, or sent to the authors." },
  { id: "package", stage: "render", title: "Package the kit", tag: "PACK",
    what: "The ledger becomes a transfer card, a reuse checklist and a code map you can download." },
];
const PHASE_NODE = { paper: "paper", code: "code", checks: "checks", attack: "attack", settle: "settle", card: "package", kit: "package" };
const STAGE_START = {
  extract: "The agent starts reading. Each part of the paper becomes ledger items with quotes; then the code, then checks.",
  challenge: "A second agent now attacks the ledger, a few claims at a time, looking for claims the evidence does not carry.",
  adjudicate: "Each challenge is now settled against the paper, the code and the checks.",
  render: "The ledger is turned into the transfer kit.",
  questions: "An independent agent, which never sees the ledger, writes test questions with gold answers.",
  answer: "Each arm answers the same questions from its own material only.",
  grade: "A blind grader scores every answer from 0 to 2 and flags overclaims.",
};

function freshLive() {
  const nodes = {};
  NODES.forEach((n) => (nodes[n.id] = { status: "pending", i: 0, n: 0, line: "" }));
  return { nodes, counters: { claims: 0, assumptions: 0, checks: 0, checks_passed: 0, challenges: 0 },
    codeFacts: 0, verified: 0, resolutions: {}, now: "", think: null, waitEl: null, waits: 0, waitSecs: 0,
    curStage: null, runStart: null, lastT: null };
}

// ------------------------------------------------------------------ key and model
async function init() {
  CFG = await api("/api/config");
  const sel = $("#model");
  fillModels();
  sel.onchange = () => store.set("model", sel.value);
  $("#key").value = store.get("key") || "";
  $("#key").oninput = () => { store.set("key", $("#key").value.trim()); keyInfo = null; keyPill(); };
  // Another service's models are only known once its key is checked, so check it as soon as it is entered.
  $("#key").onchange = () => (hasKey() && provider() !== "groq" ? checkKey() : fillModels());
  keyPill();
  if (hasKey() && provider() !== "groq") checkKey();
  $("#checkKey").onclick = checkKey;
  $("#newBtn").onclick = () => { closeSide(); showHome(); };
  // narrow screens: the projects list and budget fold behind one button, and close once something is picked
  $("#sideToggle").onclick = () => {
    const open = !$("#side").classList.contains("open");
    $("#side").classList.toggle("open", open);
    $("#sideToggle").setAttribute("aria-expanded", String(open));
  };
  $("#projects").addEventListener("click", closeSide);
  $("#vClose").onclick = () => $("#viewer").close();
  await loadProjects();
  renderQuota(); scheduleQuota(false);
  const pid = location.hash.slice(1);
  pid ? openProject(pid) : showHome();
  window.addEventListener("hashchange", () => {
    const h = location.hash.slice(1);
    if (h && h !== CUR) openProject(h);
    else if (!h && CUR) showHome();
  });
}

// Which service a key belongs to, by how it starts (the server decides for real: lab/providers.py).
function provider() {
  const k = $("#key").value.trim();
  if (!k) return CFG.env_provider || "groq";
  return k.startsWith("sk-ant-") ? "anthropic" : k.startsWith("sk-or-") ? "openrouter" : k.startsWith("sk-") ? "openai"
    : k.startsWith("AIza") ? "gemini" : "groq";
}
const PROVIDERS = { groq: "Groq", openai: "OpenAI", anthropic: "Anthropic", gemini: "Gemini", openrouter: "OpenRouter", custom: "Your service" };

function fillModels() {
  const sel = $("#model"), groq = provider() === "groq";
  const ids = groq ? CFG.models : keyInfo?.ok ? keyInfo.models : [];
  sel.innerHTML = ids.length ? ids.map((m) => `<option>${esc(m)}</option>`).join("") : `<option value="">check the key to list models</option>`;
  const want = keyInfo?.model || store.get("model") || CFG.default_model;
  sel.value = ids.includes(want) ? want : ids[0] || "";
  $("#quotaTitle").textContent = groq ? "Today's Groq budget" : `${PROVIDERS[provider()]} use today`;
}

const hasKey = () => !!($("#key").value.trim() || CFG.key_in_env);

function keyPill(text, cls) {
  const p = $("#keyStatus");
  if (text) { p.textContent = text; p.className = "pill " + cls; return; }
  const has = hasKey();
  const n = $("#key").value.trim().split(/[\s,;]+/).filter(Boolean).length;
  p.textContent = has ? (n ? (n > 1 ? `${n} keys entered` : "key entered")
    : (CFG.in_codespace ? (CFG.keys_in_env > 1 ? `${CFG.keys_in_env} keys from Codespace secrets` : "key from Codespace secret")
      : (CFG.keys_in_env > 1 ? `${CFG.keys_in_env} keys from .env` : "key from .env")))
    : (CFG.in_codespace ? "no key: add a key as a Codespace secret or paste one" : "no key");
  p.className = "pill " + (has ? "muted" : "warn");
}

async function checkKey() {
  keyPill("checking…", "run");
  try {
    keyInfo = await api("/api/check-key", { method: "POST", json: { model: $("#model").value } });
    if (!keyInfo.ok) { keyPill("key rejected: " + (keyInfo.error || "").slice(0, 70), "bad"); banner(esc(keyInfo.error || ""), "bad"); fillModels(); return; }
    fillModels();
    if (keyInfo.provider !== "groq") {
      keyPill(keyInfo.chat_error ? `${keyInfo.provider_label}: model not usable` : `${keyInfo.provider_label} key OK · billed to your account`, keyInfo.chat_error ? "bad" : "ok");
      if (keyInfo.chat_error) banner(`${esc(short(keyInfo.model))} did not answer: ${esc(keyInfo.chat_error)}. Pick another model and click <b>Check key</b>.`, "warn");
      renderQuota(); leanArms();
      return;
    }
    const tpm = keyInfo.tpm ? `${(keyInfo.tpm / 1000).toFixed(0)}K tokens/min` : "limit unknown";
    if (!keyInfo.model_available) return keyPill(`model not on this key`, "bad");
    const nk = keyInfo.keys > 1 ? ` · ${keyInfo.keys} keys` : "";
    keyPill(keyInfo.free_tier_likely ? `free plan (${tpm}${nk}): runs in small steps` : `OK · ${tpm}${nk}`, keyInfo.free_tier_likely ? "warn" : "ok");
  } catch (e) { keyPill(e.message.slice(0, 60), "bad"); }
  renderQuota(); leanArms();
}

// ------------------------------------------------------------------ today's budget bars
async function renderQuota() {
  let q;
  try { q = await api("/api/quota"); } catch { return; }
  const rows = Object.entries(q.models).filter(([, m]) => m.seen_s_ago != null || m.used_today > 0);
  const el = $("#quotaBars");
  if (!rows.length) { el.innerHTML = "Check your key to see limits."; return; }
  el.className = "";
  el.innerHTML = rows.map(([name, m]) => {
    if (!m.daily_budget) {
      return `<div class="qm"><div class="qn"><span>${esc(short(name))}</span><span>${provider() === "groq" ? "paid plan" : "billed to your account"}</span></div>
        <div class="qsub"><span>${fmtK(m.used_today)} tokens today</span><span>${m.tpm ? fmtK(m.tpm) + "/min" : ""}</span></div></div>`;
    }
    const left = Math.max(0, m.daily_budget - m.used_today);
    const frac = left / m.daily_budget;
    const cls = frac < 0.15 ? "low" : frac < 0.4 ? "mid" : "";
    const reset = m.rpd_reset_s ? ` · resets in ${m.rpd_reset_s > 3600 ? (m.rpd_reset_s / 3600).toFixed(1) + " h" : Math.round(m.rpd_reset_s / 60) + " min"}` : "";
    return `<div class="qm" title="Daily tokens are counted by Ledger Lab (Groq sends no daily-token header); use of the same key elsewhere is not included.">
      <div class="qn"><span>${esc(short(name))}${m.keys > 1 ? ` <span class="muted">× ${m.keys} keys</span>` : ""}</span><span>${m.blocked_s > 0 ? "resting" : fmtK(left) + " left"}</span></div>
      <div class="qtrack"><div class="qfill ${cls}" style="width:${(100 * frac).toFixed(1)}%"></div></div>
      <div class="qsub"><span>${fmtK(m.used_today)} / ${fmtK(m.daily_budget)} today</span>
        <span>${m.rpd_left != null ? m.rpd_left + " req left" : ""}</span></div>
      <div class="qsub"><span>${m.tpm_left != null ? `this minute ${fmtK(m.tpm_left)} / ${fmtK(m.tpm)}` : ""}</span><span>${reset}</span></div>
    </div>`;
  }).join("") + `<div class="muted small">Daily counts are this app's own${provider() === "groq" ? "; Groq reports only the per-minute and per-day request limits" : ". See your account for the cost"}.</div>`;
}
let quotaTimer = null;
function scheduleQuota(fast) {
  clearInterval(quotaTimer);
  quotaTimer = setInterval(renderQuota, fast ? 8000 : 60000);
}

// ------------------------------------------------------------------ projects
async function loadProjects() {
  const ps = await api("/api/projects");
  $("#projects").innerHTML = ps.length ? ps.map((p) => `
    <li data-id="${p.id}" class="${CUR === p.id ? "on" : ""}">
      <div>${esc(p.name || p.id)}${p.sample ? ' <span class="pill muted tiny">sample</span>' : ""}</div>
      <div class="dots">${CFG.build_stages.map((s) => `<span class="dot ${p.stages[s] || ""}" title="${CFG.stage_titles[s]}: ${p.stages[s] || "pending"}"></span>`).join("")}</div>
    </li>`).join("") : `<li class="muted small">No projects yet.</li>`;
  $$("#projects li[data-id]").forEach((li) => (li.onclick = () => openProject(li.dataset.id)));
}

function showHome() {
  CUR = null; location.hash = ""; if (ES) ES.close(); clearInterval(TICK);
  $("#main").innerHTML = ""; $("#main").append($("#tpl-home").content.cloneNode(true));
  $$("#projects li").forEach((li) => li.classList.remove("on"));
  showSamples();
  const form = $("#createForm");
  // The form starts filled in with the class example; this empties it for another paper.
  $("#clearExample").onclick = () => {
    for (const n of ["name", "paper_url", "code_url"]) form.elements[n].value = "";
    $("#exampleHint").hidden = true;
    form.elements.paper_url.focus();
  };
  // A chosen file replaces the link beside it, so the example link is not used by mistake.
  form.elements.paper.onchange = (e) => { if (e.target.files.length) form.elements.paper_url.value = ""; };
  form.elements.code_zip.onchange = (e) => { if (e.target.files.length) form.elements.code_url.value = ""; };
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    for (const k of ["paper", "code_zip", "ledger"]) { const f = fd.get(k); if (f && !f.name) fd.delete(k); }
    if (!fd.get("paper") && !fd.get("paper_url")) return ($("#createStatus").textContent = "Give the paper as a link or a PDF.");
    const usingLedger = !!fd.get("ledger");
    $("#createStatus").textContent = "Downloading the paper and the code…";
    $("button[type=submit]", ev.target).disabled = true;
    try {
      const r = await fetch("/api/projects", { method: "POST", body: fd });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail);
      await loadProjects();
      await openProject(j.id);
      if (!usingLedger) {
        if (hasKey()) run(CFG.build_stages);
        else banner("Paste your API key at the top, then click <b>Build the ledger</b>.", "warn");
      }
    } catch (e) { $("#createStatus").textContent = e.message; $("button[type=submit]", ev.target).disabled = false; }
  };
}

async function showSamples() {
  let ss = [];
  try { ss = await api("/api/samples"); } catch { return; }
  if (!ss.length || !$("#samples")) return;
  $("#samples").hidden = false;
  $("#sampleList").innerHTML = ss.map((x) => {
    const m = x.summary || {};
    const facts = [m.claims != null && `${m.claims} claims`, m.assumptions != null && `${m.assumptions} assumptions`,
      m.challenges != null && `${m.challenges} challenges`, m.compression && `digest ${m.compression}× smaller than the paper and code`,
      m.minutes && `${Math.round(m.minutes)} minutes on one free key`].filter(Boolean).join(" · ");
    return `<div class="sample"><div><b>${esc(x.title)}</b><div class="muted small">${esc(facts)}</div></div>
      <button class="primary" data-sample="${esc(x.name)}">Open and replay</button></div>`;
  }).join("");
  $$("[data-sample]").forEach((b) => (b.onclick = async () => {
    b.disabled = true; b.textContent = "Opening…";
    try {
      const r = await api(`/api/samples/${encodeURIComponent(b.dataset.sample)}/open`, { method: "POST" });
      await loadProjects();
      await openProject(r.id, { replay: true });
    } catch (e) { b.disabled = false; b.textContent = "Open and replay"; $("#createStatus").textContent = e.message; }
  }));
}

async function openProject(pid, opts = {}) {
  stopReplay();
  CUR = pid; location.hash = pid;
  $("#main").innerHTML = ""; $("#main").append($("#tpl-project").content.cloneNode(true));
  window.scrollTo(0, 0);   // the new-paper form is long: start the project at its header, not where Build was clicked
  $$("#projects li").forEach((li) => li.classList.toggle("on", li.dataset.id === pid));
  $$("#tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  $$("#kitTabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.sub)));
  $("#buildBtn").onclick = () => run(CFG.build_stages);
  $("#stopBtn").onclick = async () => { await api(`/api/projects/${pid}/stop`, { method: "POST" }); };
  $("#showThink").onchange = () => {
    $("#feed").classList.toggle("nothink", !$("#showThink").checked);
    if (!$("#showThink").checked && $("#nowThink")) $("#nowThink").hidden = true;
  };
  $("#feed").classList.toggle("nothink", !$("#showThink").checked);
  $("#showRaw").onchange = () => { $("#log").hidden = !$("#showRaw").checked; $("#feed").hidden = $("#showRaw").checked; };
  $("#optGrader").innerHTML = `<option value="">none</option>` + CFG.models.map((m) => `<option>${m}</option>`).join("");
  $("#optArms").innerHTML = "Arms for the optional test: " + Object.entries(CFG.arms).map(([a, l]) =>
    `<label style="display:inline-block;margin-right:10px" title="${esc(l)}"><input type="checkbox" class="arm" value="${a}" checked> ${a}</label>`).join("");
  leanArms();
  LIVE = freshLive();
  buildFlow(); buildCounters();
  await refresh();
  clearInterval(TICK);
  TICK = setInterval(tickClock, 1000);
  if (STATE.sample) {
    if (ES) ES.close();
    const txt = await api(`/api/projects/${pid}/file?path=events.jsonl`);
    EVENTS = txt.split("\n").filter((x) => x.trim()).map((x) => JSON.parse(x));
    $("#replayBtn").onclick = () => replayRun();
    if (opts.replay) replayRun();
    else { EVENTS.forEach((d) => { rawLine(d); handle(d); }); syncFlowWithState(); }
    return;
  }
  startEvents();
}

// ------------------------------------------------------------------ replaying a saved sample
// How long each event stays before the next one appears: long enough to read it, plus a share of the real
// time that passed before the next event (so waits feel like waits), at about a fifth of real time overall.
const words = (x) => String(x || "").split(/\s+/).filter(Boolean).length;
function readMs(d) {
  const items = ((d.data || {}).items || []).slice(0, 6);
  const w = words(d.msg) + items.reduce((a, x) => a + words(x.text) + 2, 0);
  if (d.kind === "stage") return d.msg.startsWith("▶") ? 3200 : 700;
  if (d.kind === "result") return Math.max(4200, 900 + w * 70);
  if (d.kind === "step") return Math.max(1500, 700 + w * 55);
  if (d.kind === "think") return Math.max(1300, 500 + w * 35);
  if (d.kind === "wait") return 900;
  if (d.kind === "warn" || d.kind === "error") return 1800;
  return 500;
}
function paceMs(i) {
  const d = EVENTS[i], nx = EVENTS[i + 1];
  const gap = nx ? Math.max(0, (new Date(nx.t) - new Date(d.t)) / 1000) : 0;
  return readMs(d) + Math.min(gap, 40) * 45;
}
const fmtClock = (ms) => { const s = Math.round(ms / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
function stopReplay() { if (REPLAY) { clearTimeout(REPLAY.timer); REPLAY = null; } }
function replayRun() {
  stopReplay();
  LIVE = freshLive(); buildFlow(); buildCounters();
  $("#feed").innerHTML = ""; $("#log").innerHTML = "";
  showTab("activity");
  $("#now").hidden = false; $("#replayCtl").hidden = false; setNow("Replaying the saved run…");
  const t0 = EVENTS.length ? new Date(EVENTS[0].t).getTime() : 0;
  const plan = EVENTS.map((_, i) => paceMs(i));
  REPLAY = { i: 0, timer: null, t0, secs: 0, plan, total: plan.reduce((a, b) => a + b, 0), shown: 0, paused: false };
  $("#replayBtn").textContent = "Replay from the start";
  $("#pauseBtn").textContent = "Pause";
  $("#pauseBtn").onclick = () => {
    if (!REPLAY) return;
    REPLAY.paused = !REPLAY.paused;
    $("#pauseBtn").textContent = REPLAY.paused ? "Resume" : "Pause";
    if (!REPLAY.paused) next();
    else clearTimeout(REPLAY.timer);
  };
  const next = () => {
    if (!REPLAY || REPLAY.paused) return;
    if (REPLAY.i >= EVENTS.length) {
      $("#now").hidden = true; REPLAY = null; syncFlowWithState(); updateCounters(); paintRail();
      return;
    }
    const k = REPLAY.i++;
    const d = EVENTS[k];
    REPLAY.secs = (new Date(d.t).getTime() - t0) / 1000;
    rawLine(d); handle(d); updateCounters();
    REPLAY.shown += REPLAY.plan[k];
    const speed = parseFloat($("#speedSel")?.value || "1");
    $("#rFill").style.transform = `scaleX(${REPLAY.shown / REPLAY.total})`;
    $("#rTime").textContent = `replay ${fmtClock(REPLAY.shown * speed)} of ${fmtClock(REPLAY.total * speed)}`;
    REPLAY.timer = setTimeout(next, REPLAY.plan[k] * speed);
  };
  next();
}

function leanArms() {
  if (!keyInfo?.lean) return;
  $$(".arm").forEach((c) => (c.checked = ["closed", "summary", "ledger"].includes(c.value)));
}

async function refresh() {
  if (!CUR) return;
  STATE = await api(`/api/projects/${CUR}`);
  renderHeader(); syncFlowWithState(); updateCounters();
  const active = $("#tabs button.on")?.dataset.tab;
  if (active && active !== "activity") showTab(active);
  // a finished build opens on its kit: that is what the student came for
  const finished = !STATE.running && CFG.build_stages.every((x) => (STATE.stages[x] || {}).status === "done");
  document.body.classList.toggle("finished", finished);   // narrow screens fold the step cards away
  // the test questions wait for the student's review: say so, and open them
  const waiting = finished && STATE.has?.["eval/questions.json"] && !STATE.has["eval/report.json"];
  const review = waiting && !STATE.questions_locked;
  const want = waiting ? (review ? "_review" : "_locked") : null;
  if (want && LIVE.active !== want) {
    LIVE.active = want;
    if (review) announce("Your turn", "Check the test questions",
      "Fix any wrong gold answer under Test it, then lock the questions and run the rest of the test.", "review");
    else announce("Your turn", "Run the test",
      "The questions are locked. Click Answer and grade under Test it: each arm answers, then a blind grader scores them.", "ready");
  }
  if (!LIVE.openedOnce) {
    LIVE.openedOnce = true;
    if (finished && !STATE.sample) showTab(waiting ? "eval" : "kit");
  }
}

function banner(html, cls = "") {
  const b = $("#planNote");
  if (!b) return;
  b.innerHTML = html; b.className = "banner " + cls; b.hidden = !html;
}

function renderHeader() {
  const s = STATE;
  $("#pName").textContent = s.name;
  const links = (s.code_links_in_paper || []).length && !s.code_files ? ` · code links in the paper: ${s.code_links_in_paper.map(esc).join(", ")}` : "";
  $("#pMeta").innerHTML = `${(s.paper_chars || 0).toLocaleString()} characters of paper · ${s.code_files} code files · commit ${esc(s.commit)}${links}`;
  $("#runState").textContent = s.running ? "running" : "idle";
  $("#runState").className = "pill " + (s.running ? "run" : "muted");
  $("#stopBtn").hidden = !s.running;
  const st = (x) => (s.stages[x] || {}).status;
  const built = CFG.build_stages.every((x) => st(x) === "done");
  const started = CFG.build_stages.some((x) => st(x));
  const b = $("#buildBtn");
  $("#replayBtn").hidden = !s.sample;
  $("#sampleBadge").hidden = !s.sample;
  b.hidden = s.running || built || s.sample;
  b.textContent = started ? "Resume the build" : "Build the ledger";
  b.disabled = s.running;
  let dl = $("#kitBtn");
  if (built && !dl) {
    dl = document.createElement("a");
    dl.id = "kitBtn"; dl.className = "btn primary"; dl.textContent = "Download the kit (.zip)";
    dl.href = `/api/projects/${CUR}/kit.zip`;
    dl.title = "Includes two guided skills for Claude: use the method on your own problem, or reproduce a result. Open START-HERE.md in the zip.";
    $(".runctl").append(dl);
  }
  if (dl) dl.hidden = !built;
}

// ------------------------------------------------------------------ the flow diagram
function buildFlow() {
  $("#flow").innerHTML = NODES.map((n, k) => `
    <div class="node pending" id="node-${n.id}" title="${esc(n.what)}">
      <div class="nh"><span class="num" data-n="${k + 1}">${k + 1}</span><span class="nt">${n.title}</span><span class="ns"></span></div>
      <div class="nw">${n.what}</div>
      <div class="nbar"><div class="nfill"></div></div>
      <div class="nl muted small"></div>
    </div>${k < NODES.length - 1 ? '<div class="link"><span></span></div>' : ""}`).join("");
  $("#railDots").innerHTML = NODES.map((n, k) => `<span class="rdot" id="rdot-${n.id}" title="${n.title}">${k + 1}</span>`).join("");
  LIVE.painted = {}; LIVE.active = null;
  paintRail();
}

// the rail across the top fills to the active step; the banner under it names the step and says what it does
function paintRail() {
  const order = NODES.map((n) => n.id);
  const doneN = order.filter((id) => ["done", "skipped"].includes(LIVE.nodes[id].status)).length;
  const run = order.find((id) => LIVE.nodes[id].status === "running");
  const frac = run ? (order.indexOf(run) + 0.5) / order.length : doneN / order.length;
  const f = $("#railFill");
  if (f) f.style.transform = `scaleX(${Math.min(1, frac)})`;
  order.forEach((id) => {
    const d = $(`#rdot-${id}`);
    if (d) d.className = "rdot " + LIVE.nodes[id].status;
  });
  const all = doneN === order.length;
  const active = run || (all ? "_all" : null);
  if (active && active !== LIVE.active && !(LIVE.active === "_test" && (STATE?.running || LIVE.curStage)) && !["_review", "_locked"].includes(LIVE.active)) {   // a running test keeps its banner
    LIVE.active = active;
    if (active === "_all" && STATE?.has?.["eval/report.json"] && !REPLAY)
      announce("Done", "The kit is ready and the test is scored", "The scores for each arm are under Test it; the transfer card, checklist and code map are under Kit.", "tested");
    else if (active === "_all") announce("Done", "The transfer kit is ready", "The transfer card, reuse checklist and code map are under Kit, or download the whole kit.", "done");
    else {
      const k = order.indexOf(active), n = NODES[k];
      announce(`Step ${k + 1} of ${order.length}`, n.title, n.what, n.id);
    }
  }
}
function announce(step, title, what, cls) {
  const b = $("#stageBanner");
  if (!b) return;
  $("#sbStep").textContent = step; $("#sbTitle").textContent = title; $("#sbWhat").textContent = what;
  b.className = "stagebanner s-" + cls;
  const go = $("#sbGo");
  const target = { done: ["kit", "Open the kit"], review: ["eval", "Open the questions"], ready: ["eval", "Open the test"], tested: ["eval", "See the scores"] }[cls];
  if (go) { go.hidden = !target; if (target) { go.textContent = target[1]; go.onclick = () => showTab(target[0]); } }
  void b.offsetWidth;
  b.classList.add("enter");
}

function paintNode(id) {
  const x = LIVE.nodes[id], el = $(`#node-${id}`);
  if (!el) return;
  const was = (LIVE.painted || {})[id];
  el.className = "node " + x.status + (was && was !== "done" && x.status === "done" ? " justdone" : "")
    + (was !== "running" && x.status === "running" ? " justrun" : "");
  (LIVE.painted = LIVE.painted || {})[id] = x.status;
  const frac = x.status === "done" ? 1 : x.n ? x.i / x.n : x.status === "running" ? 0.04 : 0;
  $(".nfill", el).style.transform = `scaleX(${frac})`;
  $(".ns", el).textContent = { pending: "", running: x.n ? `${x.i}/${x.n}` : "working", done: "done", skipped: "skipped",
    error: "error", paused: "paused", stopped: "stopped" }[x.status] || "";
  $(".nl", el).textContent = x.line || "";
  const link = el.previousElementSibling;
  if (link && link.classList.contains("link")) link.classList.toggle("on", x.status !== "pending");
}
const paintFlow = () => { NODES.forEach((n) => paintNode(n.id)); paintRail(); };

function setNode(id, patch) {
  Object.assign(LIVE.nodes[id], patch);
}

// statuses the event stream cannot show (an error or pause found on reload) come from the project state
function syncFlowWithState() {
  if (!STATE) return;
  for (const s of CFG.build_stages) {
    const st = (STATE.stages[s] || {}).status;
    const ids = NODES.filter((n) => n.stage === s).map((n) => n.id);
    if (st === "done") ids.forEach((id) => { if (LIVE.nodes[id].status !== "skipped") setNode(id, { status: "done" }); });
    if (["error", "paused", "stopped"].includes(st)) {
      const cur = ids.find((id) => LIVE.nodes[id].status === "running") || ids.find((id) => LIVE.nodes[id].status !== "done") || ids[0];
      setNode(cur, { status: st, line: (STATE.stages[s].error || st).slice(0, 140) });
    }
  }
  if (STATE.code_files === 0 && LIVE.nodes.code.status === "pending") setNode("code", { status: "skipped", line: "no code given" });
  paintFlow();
  const bad = NODES.find((n) => ["error", "paused", "stopped"].includes(LIVE.nodes[n.id].status));
  if (bad && !STATE.running) {
    const st = LIVE.nodes[bad.id].status;
    const title = { error: "The build stopped on an error", paused: "The build is paused", stopped: "The build was stopped" }[st];
    const what = st === "paused" ? "Today's free budget ran out. Progress is saved; click Resume the build after the daily reset."
      : "Progress up to here is saved. Click Resume the build to carry on from this step. " + (LIVE.nodes[bad.id].line || "");
    announce(bad.title, title, what, "error");
    LIVE.active = null;
  }
}

// ------------------------------------------------------------------ counters
const COUNTERS = [
  ["claims", "claims"], ["assumptions", "assumptions"], ["checks", "checks passed"], ["challenges", "challenges"],
];
const LIVE_LINE = { tokens: "", elapsed: "" };
function buildCounters() {
  $("#counters").innerHTML = COUNTERS.map(([k, l]) => `<div class="ctr" id="ctr-${k}"><div class="v">0</div><div class="l">${l}</div></div>`).join("");
}
const REDUCED = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
function setCtr(k, v) {
  if (k in LIVE_LINE) {                         // elapsed time and tokens: one quiet line under the project name
    LIVE_LINE[k] = v;
    const el = $("#pLive");
    // while running, count only this run's stages, so the tokens compare with this run's plan
    const planned = STATE?.running && !REPLAY ? STATE?.plan?.estimate : null;
    const u = STATE?.usage || {};
    const inRun = (k) => { const st = k === "arm-build" ? "answer" : k.split(":")[0]; return k !== "_total" && st !== "model" && st in (planned.stages || {}); };
    const runTok = planned ? Object.entries(u).filter(([k]) => inRun(k)).reduce((a, [, v]) => a + (v.prompt || 0) + (v.completion || 0), 0) : 0;
    if (el) el.textContent = `${LIVE_LINE.elapsed || "0:00"} ${STATE?.running ? "elapsed" : "to build"} · `
      + (planned ? `${fmtK(runTok)} tokens of about ${fmtK(planned.total)} planned` : `${LIVE_LINE.tokens || 0} tokens in all`);
    return;
  }
  const el = $(`#ctr-${k} .v`);
  if (!el || el.dataset.v === String(v)) return;
  const from = parseFloat(el.dataset.v), to = parseFloat(v);
  el.dataset.v = String(v);
  el.parentElement.classList.remove("bump"); void el.offsetWidth; el.parentElement.classList.add("bump");
  // plain integers count up over 300 ms; anything else (12.3K, 1/3, 4:05) is set directly
  if (REDUCED || !/^\d+$/.test(String(v)) || isNaN(from) || to <= from) { el.textContent = v; return; }
  const t0 = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - t0) / 300);
    el.textContent = String(Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3))));
    if (p < 1 && el.dataset.v === String(v)) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function updateCounters() {
  // while a saved run replays, count from the replayed events, not from the finished ledger
  const h = !REPLAY && STATE?.health && !STATE.health.error ? STATE.health : null;
  const c = LIVE.counters;
  setCtr("claims", Math.max(c.claims, h?.claims || 0));
  setCtr("assumptions", Math.max(c.assumptions, h?.assumptions || 0));
  setCtr("checks", h ? `${h.checks_passed}/${h.checks}` : `${c.checks_passed}/${c.checks}`);
  setCtr("challenges", Math.max(c.challenges, h?.challenges || 0));
  const t = (STATE?.usage || {})._total || { prompt: 0, completion: 0 };
  const share = REPLAY && EVENTS.length ? REPLAY.i / EVENTS.length : 1;
  setCtr("tokens", fmtK(Math.round((t.prompt + t.completion) * share)));
  tickClock();
}
function tickClock() {
  if (!LIVE) return;
  let secs = 0;
  if (REPLAY) secs = REPLAY.secs;
  else if (STATE?.running && LIVE.runStart) secs = (Date.now() - LIVE.runStart) / 1000;
  else secs = CFG.build_stages.reduce((a, s) => a + 60 * ((STATE?.stages[s] || {}).minutes || 0), 0);
  setCtr("elapsed", secs ? `${Math.floor(secs / 60)}:${String(Math.floor(secs % 60)).padStart(2, "0")}` : "0:00");
}

// ------------------------------------------------------------------ the event stream
const titleToStage = () => Object.fromEntries(Object.entries(CFG.stage_titles).map(([k, v]) => [v, k]));

function startEvents() {
  if (ES) ES.close();
  $("#feed").innerHTML = ""; $("#log").innerHTML = "";
  let wasRunning = null, refreshT = 0;
  ES = new EventSource(`/api/projects/${CUR}/events?offset=0`);
  ES.addEventListener("log", (e) => {
    const d = JSON.parse(e.data);
    rawLine(d);
    handle(d);
    if ((d.kind === "stage" || d.kind === "error" || d.kind === "result") && Date.now() - refreshT > 1500) { refreshT = Date.now(); refresh(); }
  });
  ES.addEventListener("tick", (e) => {
    const d = JSON.parse(e.data);
    if (wasRunning !== d.running) { scheduleQuota(d.running); renderQuota(); }
    if (wasRunning !== null && wasRunning !== d.running) {
      refresh().then(() => {
        // the test questions are ready: open them, since the next step is the student's review
        if (wasRunning === false && STATE?.has?.["eval/questions.json"] && !STATE.questions_locked && !STATE.has["eval/report.json"]) showTab("eval");
      });
      loadProjects();
    }
    if (d.running) refreshCost();
    $("#now").hidden = !d.running;
    if ($("#replayCtl")) $("#replayCtl").hidden = true;
    wasRunning = d.running;
  });
}
let costTimer = 0;
async function refreshCost() {
  if (Date.now() - costTimer < 6000) return;
  costTimer = Date.now();
  STATE = await api(`/api/projects/${CUR}`); renderHeader(); updateCounters();
}

function rawLine(d) {
  const div = document.createElement("div");
  div.className = d.kind;
  div.innerHTML = `<span class="t">${d.t.slice(11)}</span> ${esc(d.msg)}`;
  $("#log")?.append(div);
}

function evTime(d) { return new Date(d.t).getTime(); }

function handle(d) {
  const feed = $("#feed");
  if (!feed || !LIVE) return;
  const T2S = titleToStage();
  const data = d.data || {};
  if (d.kind !== "wait") LIVE.waitEl = null;
  if (d.kind === "stage" && d.msg.startsWith("▶")) {
    const title = d.msg.slice(2).replace(" (resuming)", "").trim();
    const s = T2S[title];
    if (!s) return;
    if (!LIVE.runStart || LIVE.curStage === null) LIVE.runStart = evTime(d);
    LIVE.curStage = s;
    const ids = NODES.filter((n) => n.stage === s).map((n) => n.id);
    ids.forEach((id) => setNode(id, { status: "pending", i: 0, n: 0, line: "" }));
    if (ids.length) setNode(ids[0], { status: "running" });
    else if ((CFG.eval_stages || []).includes(s)) {
      const k = CFG.eval_stages.indexOf(s);
      announce(`Test ${k + 1} of ${CFG.eval_stages.length}`, title, STAGE_START[s] || "", "test");
      LIVE.active = "_test";
    }
    if (s === "extract") { LIVE.codeFacts = 0; }
    if (s === "adjudicate") LIVE.resolutions = {};
    paintFlow();
    addFeed(`<div class="ev stagehead"><div class="body"><b>${esc(title)}</b>${d.msg.includes("resuming") ? " (resuming)" : ""}<div class="muted small">${esc(STAGE_START[s] || "")}</div></div></div>`, d);
    setNow(`${title}: starting`);
    return;
  }
  if (d.kind === "stage" && d.msg.startsWith("✓")) {
    const title = d.msg.slice(2).split(":")[0].trim();
    const s = T2S[title];
    NODES.filter((n) => n.stage === s).forEach((n) => { if (LIVE.nodes[n.id].status !== "skipped") setNode(n.id, { status: "done" }); });
    if (s === "extract" && LIVE.nodes.code.status === "done" && !LIVE.nodes.code.n) setNode("code", { status: "skipped", line: "no code given" });
    paintFlow();
    if (s === CFG.build_stages[CFG.build_stages.length - 1] || ["questions", "grade"].includes(s)) LIVE.curStage = null;   // a run ends here
    return;
  }
  if (d.kind === "step") {
    if ($("#nowThink")) $("#nowThink").hidden = true;      // a note belongs to the step it was written in
    const node = PHASE_NODE[data.phase];
    if (node) {
      const order = NODES.map((n) => n.id);
      order.slice(0, order.indexOf(node)).forEach((id) => {
        const n = NODES.find((x) => x.id === id);
        if (n.stage === NODES.find((x) => x.id === node).stage && ["running", "pending"].includes(LIVE.nodes[id].status))
          setNode(id, { status: LIVE.nodes[id].n || id !== "code" ? "done" : "skipped" });
      });
      const patch = { status: "running" };
      if (data.n) Object.assign(patch, { i: data.i, n: data.n });
      if (data.claims != null) LIVE.counters.claims = data.claims;
      if (data.assumptions != null) LIVE.counters.assumptions = data.assumptions;
      if (data.challenges != null) LIVE.counters.challenges = data.challenges;
      if (data.verified != null) LIVE.verified = data.verified;
      const items = data.items || [];
      if (node === "paper") patch.line = `${LIVE.counters.claims} claims · ${LIVE.counters.assumptions} assumptions`;
      if (node === "code") { LIVE.codeFacts += items.length; patch.line = `${LIVE.codeFacts} code facts recorded`; }
      if (node === "checks") {
        if (items.length) {
          const pass = items.filter((x) => x.status === "passed").length;
          LIVE.counters.checks = items.length; LIVE.counters.checks_passed = pass;
          patch.line = `${pass} of ${items.length} model-written checks passed`;
        } else patch.line = "writing the check script";
      }
      if (node === "attack") patch.line = `${LIVE.counters.challenges} challenges · ${LIVE.verified} claims held`;
      if (node === "settle") {
        items.filter((x) => x.sec === "challenge").forEach((x) => (LIVE.resolutions[x.status] = (LIVE.resolutions[x.status] || 0) + 1));
        const R = LIVE.resolutions;
        patch.line = [["upheld_claim", "upheld"], ["claim_narrowed", "narrowed"], ["claim_downgraded", "downgraded"], ["to_author", "to authors"], ["open", "left open"]]
          .filter(([k]) => R[k]).map(([k, w]) => `${R[k]} ${w}`).join(" · ") || "weighing challenges";
      }
      if (node === "package") patch.line = data.phase === "kit" ? "kit ready" : "writing the transfer card";
      setNode(node, patch);
      paintFlow();
      updateCounters();
      setNow(d.msg.charAt(0).toUpperCase() + d.msg.slice(1), data.where);
    }
    const tag = NODES.find((n) => n.id === node)?.tag || "STEP";
    const items = (data.items || []).map((x) => `<li>${chipHtml(x.change && x.change !== "new" ? x.change : x.status || x.sec)}
      <code>${esc(x.id)}</code>${x.target ? ` <span class="muted">on ${esc(x.target)}</span>` : ""} ${esc(clip(x.text))}</li>`).join("")
      + (data.more ? `<li class="muted">…and ${data.more} more</li>` : "");
    addFeed(`<div class="ev step"><span class="tag t-${(node || "x")}">${tag}</span><div class="body"><div class="msg">${esc(d.msg)}</div>${items ? `<ul class="items">${items}</ul>` : ""}</div></div>`, d);
    return;
  }
  if (d.kind === "think") {
    LIVE.think = { text: d.msg, model: data.model };
    const nt = $("#nowThink");
    if (nt && $("#showThink")?.checked) { nt.hidden = false; nt.innerHTML = `<span class="tag t-think">THINKING</span> <b>${esc(short(data.model))}</b> ${esc(d.msg)}`; }
    addFeed(`<div class="ev think"><span class="tag t-think">THINK</span><div class="body"><span class="muted">${esc(short(data.model))}${data.what ? " · " + esc(data.what) : ""}:</span> ${esc(d.msg)}</div></div>`, d);
    return;
  }
  if (d.kind === "wait") {
    const secs = waitSecs(d.msg);
    if (LIVE.waitEl) {
      LIVE.waits += 1; LIVE.waitSecs += secs;
      LIVE.waitEl.innerHTML = waitHtml(d.msg);
    } else {
      LIVE.waits = 1; LIVE.waitSecs = secs;
      LIVE.waitEl = addFeed(`<div class="ev wait">${waitHtml(d.msg)}</div>`, d);
    }
    const s_ = Math.round(secs);
    setNow(/out of today's tokens/.test(d.msg)
      ? `Pausing ${s_ ? s_ + " s" : "briefly"}. One model has used up today's free budget on this key, so the run carries on with the others, a little slower.`
      : `Pausing ${s_ ? s_ + " s" : "briefly"} for the service's speed limit (on Groq's free plan, about 8K tokens a minute per model). This is normal; the run resumes on its own.`);
    return;
  }
  if (d.kind === "result") {
    const s = data.stage;
    addFeed(`<div class="ev result"><div class="body"><div class="rh">What happened · ${esc(CFG.stage_titles[s] || s)}</div><p>${esc(d.msg)}</p></div></div>`, d);
    if (s === "render") setNode("package", { status: "done", line: data.numbers?.compression ? `digest ${data.numbers.compression}× smaller than the source` : "kit ready" });
    if (s === "extract" && data.numbers) {
      Object.assign(LIVE.counters, { claims: data.numbers.claims, assumptions: data.numbers.assumptions });
    }
    paintFlow(); updateCounters();
    return;
  }
  if (["warn", "error"].includes(d.kind)) {
    addFeed(`<div class="ev ${d.kind}"><span class="tag t-${d.kind}">${d.kind === "warn" ? "NOTE" : "ERROR"}</span><div class="body">${esc(d.msg)}</div></div>`, d);
    return;
  }
  if (d.kind === "info") {
    addFeed(`<div class="ev info"><div class="body muted">${esc(d.msg)}</div></div>`, d);
  }
}

function waitSecs(msg) {
  const m = msg.match(/waiting (\d+(?:\.\d+)?)\s*(s|min|h)/) || msg.match(/resting it for (\d+(?:\.\d+)?)\s*(s|min|h)/);
  if (!m) return 0;
  return +m[1] * (m[2] === "min" ? 60 : m[2] === "h" ? 3600 : 1);
}
function waitHtml(msg) {
  const tot = LIVE.waitSecs >= 60 ? `${Math.round(LIVE.waitSecs / 60)} min` : `${Math.round(LIVE.waitSecs)} s`;
  return `<span class="tag t-wait">WAIT</span><div class="body"><span class="muted">Pausing for rate limits${LIVE.waits > 1 ? ` (${LIVE.waits} pauses, ${tot} so far)` : ""}. Latest: ${esc(msg)}</span></div>`;
}

function addFeed(html, d) {
  const feed = $("#feed");
  const atEnd = feed.scrollTop + feed.clientHeight >= feed.scrollHeight - 40;
  const wrap = document.createElement("div");
  wrap.innerHTML = html;
  const el = wrap.firstElementChild;
  const t = document.createElement("span");
  t.className = "t"; t.textContent = d.t.slice(11, 19);
  el.prepend(t);
  feed.append(el);
  if (atEnd) feed.scrollTop = feed.scrollHeight;
  return el;
}

function setNow(text, where) {
  const el = $("#nowText");
  if (!el) return;
  const v = text + (where ? ` (${where})` : "");
  if (el.textContent === v) return;
  el.textContent = v;
  el.classList.remove("swap"); void el.offsetWidth; el.classList.add("swap");
}

// ------------------------------------------------------------------ running
function options() {
  return {
    max_turns: +$("#optTurns").value || 90,
    second_grader: $("#optGrader").value || null,
    rerun_answers: $("#optReanswer").checked,
    arms: $$(".arm:checked").map((c) => c.value),
    lean: $("#optHarness").value === "lean" ? true : $("#optHarness").value === "full" ? false
      : keyInfo ? !!keyInfo.lean : (STATE?.lean ?? null),
    router_models: keyInfo ? keyInfo.router_models : undefined,
    n_questions: +$("#optN").value || undefined,
  };
}

async function run(stages) {
  if (!hasKey()) return banner("Paste your API key at the top first.", "warn");
  if (provider() !== "groq" && !keyInfo?.ok) { await checkKey(); if (!keyInfo?.ok) return; }
  const opts = options();
  banner("");
  if (opts.lean !== false) {
    try {
      const pl = await api(`/api/projects/${CUR}/plan`, { method: "POST", json: { stages, options: opts, router_models: opts.router_models } });
      if (!pl.fits) banner(`This needs about <b>${fmtK(pl.estimate.total)}</b> tokens and your key${pl.capacity.keys > 1 ? "s have" : " has"} about <b>${fmtK(pl.capacity.left)}</b> left today. ` +
        "It runs anyway: when the budget runs out it pauses, keeps its progress, and you can resume after the daily reset. A key from a second Groq organisation doubles the budget.", "warn");
    } catch { /* the plan is advice only */ }
  }
  try {
    await api(`/api/projects/${CUR}/run`, { method: "POST", json: { stages, model: $("#model").value, options: opts } });
    showTab("activity"); $("#now").hidden = false; setNow("Starting…");
    LIVE.runStart = Date.now(); LIVE.curStage = null;
    setTimeout(refresh, 600);
  } catch (e) { banner(esc(e.message), "bad"); }
}

// ------------------------------------------------------------------ tabs
const KIT_SUBS = ["card", "checklist", "codemap", "more", "overview"];
function showTab(t) {
  let sub = null;
  if (KIT_SUBS.includes(t)) { sub = t; t = "kit"; }
  if (t === "kit") sub = sub || $("#kitTabs button.on")?.dataset.sub || "card";
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
  $$(".tab").forEach((s) => s.classList.toggle("on", s.id === "tab-" + t));
  if (sub) {
    $$("#kitTabs button").forEach((b) => b.classList.toggle("on", b.dataset.sub === sub));
    $$("#tab-kit .sub").forEach((s) => s.classList.toggle("on", s.id === "tab-" + sub));
    t = sub;
  }
  ({ overview: tabOverview, card: () => tabMd("card", "transfer-card.md", "The transfer card"),
     checklist: () => tabMd("checklist", "reuse-checklist.md", "The reuse checklist"),
     codemap: () => tabMd("codemap", "code-map.md", "The code map"), ledger: tabLedger, more: tabMore,
     eval: tabEval, files: tabFiles }[t] || (() => {}))();
}

const kitHas = (f) => STATE.files.some((x) => x.path === `output/knowledge/${f}`);

async function tabMd(tab, file, label) {
  const el = $(`#tab-${tab}`);
  if (!kitHas(file)) return (el.innerHTML = `<div class="empty">${label} appears here when <b>Package the kit</b> finishes.</div>`);
  const txt = await api(`/api/projects/${CUR}/file?path=output/knowledge/${file}`);
  el.innerHTML = `<div class="toolbar"><a class="btn ghost" href="/api/projects/${CUR}/file?path=output/knowledge/${file}" download="${file}">Download ${file}</a>
    <a class="btn ghost" href="/api/projects/${CUR}/kit.zip">Download the whole kit</a></div><div class="md">${md(txt)}</div>`;
}

async function tabMore() {
  const el = $("#tab-more");
  if (!kitHas("method_digest.md")) return (el.innerHTML = `<div class="empty">The digest and the author questions appear when <b>Package the kit</b> finishes.</div>`);
  const [dg, aq] = await Promise.all([
    api(`/api/projects/${CUR}/file?path=output/knowledge/method_digest.md`),
    api(`/api/projects/${CUR}/file?path=output/knowledge/author-questions.md`).catch(() => ""),
  ]);
  el.innerHTML = `<p class="muted small">The method digest is the whole ledger as compact text: give it to an assistant with the paper and code, so it knows what matters and where to look. The author questions are what only the authors can settle.</p>
    <h3>Author questions</h3><div class="md">${md(aq)}</div><h3>Method digest</h3><div class="md">${md(dg)}</div>`;
}

async function tabOverview() {
  const el = $("#tab-overview");
  if (!STATE.health) return (el.innerHTML = `<div class="empty">The overview fills in as the build runs. Click <b>Build the ledger</b> to start.</div>`);
  let s;
  try { s = await api(`/api/projects/${CUR}/stats`); } catch (e) { return (el.innerHTML = `<div class="empty">${esc(e.message)}</div>`); }
  const h = s.ledger || {};
  const o = s.output_tokens || {};
  const sizes = [["Paper and code", s.input.tokens, "sz-src"], ["Ledger (YAML)", o["ledger.yaml"]], ["Method digest", o["method_digest.md"], "sz-dig"],
    ["Reuse checklist", o["reuse-checklist.md"]], ["Transfer card", o["transfer-card.md"], "sz-card"]].filter((r) => r[1]);
  const maxS = Math.max(...sizes.map((r) => r[1]), 1);
  const st = s.spent.by_stage, bs = CFG.build_stages.filter((x) => st[x]);
  const maxT = Math.max(...bs.map((x) => st[x]), 1);
  const mods = Object.entries(s.spent.by_model || {}).sort((a, b) => b[1] - a[1]);
  const maxM = Math.max(...mods.map((m) => m[1]), 1);
  const order = [...EST, "AUTHOR_ATTESTED", "AUTHOR_PROXY", ...NOTEST, "CONTESTED"];
  const statuses = order.filter((x) => (h.by_status || {})[x]);
  const maxN = Math.max(...statuses.map((x) => h.by_status[x]), 1);
  const c = s.compression;
  el.innerHTML = `
    <div class="metrics">
      ${metric(fmtK(s.input.tokens), "tokens of paper and code in")}
      ${metric(h.claims ?? 0, "claims")}${metric(h.assumptions ?? 0, "assumptions")}
      ${metric(Math.round((h.established_share || 0) * 100) + "%", "established")}
      ${metric(c.digest_vs_source ? c.digest_vs_source + "×" : "–", "smaller: digest vs source")}
      ${metric(fmtK(s.spent.build_tokens), "tokens to build")}
    </div>
    <div class="grid2">
      <div class="card bars"><h3 class="h0">Size: what went in, what came out</h3>
        ${sizes.map(([l, v, cls]) => `<div class="row"><span class="name">${l}</span><div class="bar sz ${cls || ""}" style="width:${Math.max(1, (100 * v) / maxS)}%"></div><span>${fmtK(v)}</span></div>`).join("")}
        <p class="small muted">Tokens, at about 4 characters per token. ${c.tokens_saved_per_read ? `An assistant that reads the digest first, and opens the paper or code only where it points, saves about <b>${fmtK(c.tokens_saved_per_read)}</b> tokens on each pass${c.reads_to_pay_back_build ? `, so the build pays for itself after about <b>${c.reads_to_pay_back_build}</b> passes` : ""}.` : ""}</p>
      </div>
      <div class="card bars"><h3 class="h0">Tokens spent, by step</h3>
        ${bs.map((x) => `<div class="row"><span class="name">${CFG.stage_titles[x]}</span><div class="bar" style="width:${(100 * st[x]) / maxT}%;background:var(--accent)"></div><span>${fmtK(st[x])}</span></div>`).join("") || `<p class="muted small">No tokens spent yet.</p>`}
        ${mods.length ? `<h3>By model</h3>` + mods.map(([m, v]) => `<div class="row"><span class="name">${esc(short(m))}</span><div class="bar" style="width:${(100 * v) / maxM}%;background:var(--auth)"></div><span>${fmtK(v)}</span></div>`).join("") : ""}
        <p class="small muted">${s.spent.calls} calls in all. Every request stays under the free plan's 8K tokens per minute.</p>
      </div>
    </div>
    <div class="card bars"><h3 class="h0">Status of every claim and assumption</h3>
      ${statuses.map((x) => `<div class="row"><span class="name">${x}</span><div class="bar" style="width:${(100 * h.by_status[x]) / maxN}%;background:var(--${chipClass(x)})"></div><span>${h.by_status[x]}</span></div>`).join("")}
      <p class="small muted">Green: established by a proof, the paper's experiment, a passing check or the code itself. Orange: stated or assumed without support. Red: contested.</p>
    </div>`;
}
const metric = (v, l) => `<div class="metric"><div class="v">${esc(v)}</div><div class="l">${l}</div></div>`;

async function tabLedger(which = "ledger.yaml") {
  const el = $("#tab-ledger");
  const h = STATE.health;
  if (!h) return (el.innerHTML = `<div class="empty">No ledger yet. Click <b>Build the ledger</b>.</div>`);
  if (h.error) return (el.innerHTML = `<div class="empty">${esc(h.error)}</div>`);
  const L = await api(`/api/projects/${CUR}/ledger?which=${which}`);
  const items = [...(L.claims || []).map((c) => ({ ...c, _k: "claim" })), ...(L.assumptions || []).map((a) => ({ ...a, _k: "assumption" }))];
  const order = [...EST, "AUTHOR_ATTESTED", "AUTHOR_PROXY", ...NOTEST, "CONTESTED"];
  const statuses = order.filter((s) => h.by_status[s]);
  el.innerHTML = `
    ${h.evidence_problems.length ? `<div class="note" style="margin-bottom:10px"><b>Evidence problems</b><br>${h.evidence_problems.map(esc).join("<br>")}</div>` : ""}
    <div class="toolbar">
      <select id="lWhich" aria-label="Which ledger"><option value="ledger.yaml">final ledger</option><option value="ledger-v1.yaml">v1 (before the attack)</option></select>
      <select id="lStatus" aria-label="Status filter"><option value="">all statuses</option>${statuses.map((s) => `<option>${s}</option>`).join("")}</select>
      <input id="lSearch" placeholder="search text or id" style="flex:1;min-width:160px" aria-label="Search the ledger">
      <a class="btn ghost" href="/api/projects/${CUR}/file?path=output/knowledge/${which}" download="${which}">Download ${which}</a>
    </div>
    <table><thead><tr><th>id</th><th>status</th><th>kind</th><th>text</th></tr></thead><tbody id="lRows"></tbody></table>`;
  $("#lWhich").value = which;
  $("#lWhich").onchange = (e) => tabLedger(e.target.value);
  const draw = () => {
    const st = $("#lStatus").value, q = $("#lSearch").value.toLowerCase();
    $("#lRows").innerHTML = items.filter((x) => (!st || x.status === st) && (!q || (x.id + " " + x.text).toLowerCase().includes(q)))
      .map((x) => `<tr><td class="id">${esc(x.id)}</td><td><span class="chip ${chipClass(x.status)}" title="${esc((MEANS[x.status] || [])[1] || "")}">${esc(x.status)}</span></td>
        <td class="small muted">${esc(x.kind || x._k)}</td><td>${esc(x.text)}${x.qualifier ? `<div class="small muted">${esc(x.qualifier)}</div>` : ""}</td></tr>`).join("");
  };
  $("#lStatus").onchange = draw; $("#lSearch").oninput = draw; draw();
}

// ------------------------------------------------------------------ the optional test
async function tabEval() {
  const el = $("#tab-eval");
  if (STATE.has["eval/report.json"]) return renderReport(el);
  if (!STATE.has["eval/questions.json"]) {
    el.innerHTML = `<div class="empty"><p><b>Optional: test whether the ledger helps</b> (Study 1 of the paper)</p>
      <p>An independent agent that never sees the ledger writes 10 questions with gold answers. You check the gold answers and lock them. Then each arm answers from its own material only: <i>closed book</i>, an <i>unverified summary</i> and the <i>ledger</i>. A blind grader scores every answer 0–2 and flags overclaims. It needs about 160K more tokens: on one free key a build and the test fit in the same day.</p>
      <button class="primary" id="goQ" ${STATE.health ? "" : "disabled"}>Write the test</button></div>`;
    $("#goQ").onclick = () => run(["questions"]);
    return;
  }
  const qs = JSON.parse(await api(`/api/projects/${CUR}/file?path=eval/questions.json`));
  const locked = STATE.questions_locked;
  el.innerHTML = `<div class="toolbar"><b>${qs.length} questions</b>
      <span class="pill ${locked ? "ok" : "warn"}">${locked ? "locked" : "not locked: review the gold answers"}</span>
      <span style="flex:1"></span>
      <button id="qSave" class="ghost">Save edits</button><button id="qLock" class="primary">${locked ? "Save and keep locked" : "Lock the test"}</button>
      ${locked ? `<button id="qGo" class="primary">Answer and grade</button>` : ""}</div>
    <p class="muted small">Check each gold answer against the paper. A wrong gold answer makes every score on that question meaningless.</p>
    <div id="qList">${qs.map((q, i) => `<div class="qcard" data-i="${i}">
      <div class="qh"><b class="id">${esc(q.id)}</b><select class="f-category">${CFG.categories.map((c) => `<option ${c === q.category ? "selected" : ""}>${c}</option>`).join("")}</select><span class="muted small">${esc(q.where || "")}</span></div>
      <div class="lab">question</div><textarea class="f-question">${esc(q.question)}</textarea>
      <div class="lab">gold answer</div><textarea class="f-gold">${esc(q.gold)}</textarea>
      <div class="two" style="margin:0"><div><div class="lab">status a full answer must convey</div><input class="f-status" style="width:100%" value="${esc(q.status)}"></div>
      <div><div class="lab">must contain (separate with ;)</div><input class="f-must" style="width:100%" value="${esc((q.must || []).join("; "))}"></div></div>
      <div class="lab" style="margin-top:4px">overclaim if</div><input class="f-overclaim_if" style="width:100%" value="${esc(q.overclaim_if || "")}">
    </div>`).join("")}</div>`;
  const collect = () => $$(".qcard").map((c, i) => ({ ...qs[i], category: $(".f-category", c).value, question: $(".f-question", c).value,
    gold: $(".f-gold", c).value, status: $(".f-status", c).value, must: $(".f-must", c).value.split(";").map((s) => s.trim()).filter(Boolean),
    overclaim_if: $(".f-overclaim_if", c).value }));
  const save = async (lock) => {
    try { await api(`/api/projects/${CUR}/questions`, { method: "PUT", json: { questions: collect(), lock } }); await refresh(); showTab("eval"); }
    catch (e) { banner(esc(e.message), "bad"); }
  };
  $("#qSave").onclick = () => save(locked);
  $("#qLock").onclick = () => save(true);
  if ($("#qGo")) $("#qGo").onclick = () => run(["answer", "grade"]);
}

async function renderReport(el) {
  const r = JSON.parse(await api(`/api/projects/${CUR}/file?path=eval/report.json`));
  const arms = Object.entries(r.arms);
  const vcls = r.verdict.split(":")[0];
  const qids = r.questions.map((q) => q.id);
  el.innerHTML = `
    <div class="verdict ${vcls}">Verdict: ${esc(r.verdict)}</div>
    <div class="card"><h3 class="h0">Scores (blind, 0–2 per question)</h3>
      <table><thead><tr><th>Arm</th><th style="width:40%">Score</th><th>Overclaims</th><th>Tokens</th></tr></thead><tbody>
      ${arms.map(([a, x]) => `<tr><td><b>${a}</b><div class="small muted">${esc(x.label)}</div></td>
        <td><div class="score"><div class="track"><div class="fill" style="width:${(100 * x.score) / x.max}%"></div></div><b>${x.score} / ${x.max}</b></div></td>
        <td>${x.overclaims ? `<span style="color:var(--danger);font-weight:600">${x.overclaims}</span> <span class="small muted">${x.overclaim_ids.join(", ")}</span>` : "0"}</td>
        <td>${(x.tokens / 1000).toFixed(0)}K</td></tr>`).join("")}
      </tbody></table>
      ${r.agreement ? `<p class="small muted">Two graders: ${r.agreement.equal}/${r.agreement.items} scores equal, ${r.agreement.within_1}/${r.agreement.items} within 1.</p>` : ""}
    </div>
    <div class="card"><h3 class="h0">What it means</h3><ul class="findings">${r.findings.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
      <p class="small muted">Questions, gold answers, ledger and grades come from models of the same family unless you edited the questions. Treat the scores as a screen; read the overclaims yourself.</p></div>
    <div class="card"><h3 class="h0">Every question</h3><p class="small muted">Green 2, orange 1, red 0; a dark outline marks an overclaim. Hover for the grader's note; click a question id for the gold answer.</p>
      <div class="heat" style="grid-template-columns:60px repeat(${arms.length},1fr)">
        <div></div>${arms.map(([a]) => `<div class="h">${a}</div>`).join("")}
        ${qids.map((id) => `<div class="q" data-q="${id}" style="cursor:pointer">${id}</div>` + arms.map(([, x]) => {
          const g = x.per_question[id]; const s = g.score;
          const cls = s >= 2 ? "s2" : s >= 1.5 ? "shalf" : s >= 1 ? "s1" : s > 0 ? "shalf" : "s0";
          return `<div class="c ${cls} ${g.overclaim ? "oc" : ""}" title="${esc(g.notes.join(" | "))}">${s}</div>`;
        }).join("")).join("")}
      </div></div>
    <div class="toolbar"><button id="reGrade" class="ghost">Grade again</button><button id="reEdit" class="ghost">Edit questions</button>
      <a href="/api/projects/${CUR}/file?path=eval/report.md" target="_blank">report.md</a></div>`;
  $$(".heat .q").forEach((d) => (d.onclick = () => {
    const q = r.questions.find((x) => x.id === d.dataset.q);
    viewer(`${q.id} (${q.category})`, `${q.question}\n\nGOLD: ${q.gold}\n\nSTATUS: ${q.status}`);
  }));
  $("#reGrade").onclick = () => run(["grade"]);
  $("#reEdit").onclick = () => { STATE.has["eval/report.json"] = false; tabEval(); };
}

// ------------------------------------------------------------------ files
function tabFiles() {
  const el = $("#tab-files");
  el.innerHTML = `<p class="muted small">Everything the run wrote. The authors' code is not listed. Click to view.</p>
    <ul class="filelist">${STATE.files.map((f) => `<li data-p="${esc(f.path)}">${esc(f.path)} <span class="muted">(${(f.size / 1024).toFixed(1)} KB)</span></li>`).join("")}</ul>`;
  $$(".filelist li").forEach((li) => (li.onclick = async () => {
    const p = li.dataset.p;
    if (p.endsWith(".pdf")) return window.open(`/api/projects/${CUR}/file?path=${encodeURIComponent(p)}`);
    try { viewer(p, await api(`/api/projects/${CUR}/file?path=${encodeURIComponent(p)}`)); } catch (e) { banner(esc(e.message), "bad"); }
  }));
}

function viewer(title, body) { $("#vTitle").textContent = title; $("#vBody").textContent = body; $("#viewer").showModal(); }

init();
