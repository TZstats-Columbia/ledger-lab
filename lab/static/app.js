// Ledger Lab front end. Plain JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const md = (s) => (window.marked ? marked.parse(s || "") : `<pre>${esc(s)}</pre>`);
const EST = ["PROVEN", "SHOWN", "CODE_FACT", "MEASURED", "DERIVED"];
const NOTEST = ["ASSERTED", "ASSUMED_EXPLICIT", "ASSUMED_IMPLICIT"];
const chipClass = (s) => (EST.includes(s) ? "est" : NOTEST.includes(s) ? "notest" : s === "CONTESTED" ? "cont" : "auth");

let CFG = null, CUR = null, ES = null, STATE = null, keyInfo = null;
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

// ------------------------------------------------------------------ key and model
async function init() {
  CFG = await api("/api/config");
  const sel = $("#model");
  sel.innerHTML = CFG.models.map((m) => `<option>${m}</option>`).join("");
  sel.value = store.get("model") || CFG.default_model;
  sel.onchange = () => store.set("model", sel.value);
  $("#key").value = store.get("key") || "";
  $("#key").oninput = () => { store.set("key", $("#key").value.trim()); keyPill(); };
  keyPill();
  $("#checkKey").onclick = checkKey;
  $("#newBtn").onclick = () => showHome();
  $("#vClose").onclick = () => $("#viewer").close();
  await loadProjects();
  renderQuota(); scheduleQuota(false);
  const pid = location.hash.slice(1);
  pid ? openProject(pid) : showHome();
}

function keyPill(text, cls) {
  const p = $("#keyStatus");
  if (text) { p.textContent = text; p.className = "pill " + cls; return; }
  const has = $("#key").value.trim() || CFG.key_in_env;
  const n = $("#key").value.trim().split(/[\s,;]+/).filter(Boolean).length;
  p.textContent = has ? (n ? (n > 1 ? `${n} keys entered` : "key entered")
    : (CFG.in_codespace ? (CFG.keys_in_env > 1 ? `${CFG.keys_in_env} keys from Codespace secrets` : "key from Codespace secret")
      : (CFG.keys_in_env > 1 ? `${CFG.keys_in_env} keys from .env` : "key from .env")))
    : (CFG.in_codespace ? "no key: add the GROQ_API_KEY secret or paste one" : "no key");
  p.className = "pill " + (has ? "muted" : "warn");
}

async function checkKey() {
  keyPill("checking…", "run");
  try {
    keyInfo = await api("/api/check-key", { method: "POST", json: { model: $("#model").value } });
    if (!keyInfo.ok) return keyPill("key rejected", "bad");
    const tpm = keyInfo.tpm ? `${(keyInfo.tpm / 1000).toFixed(0)}K tokens/min` : "limit unknown";
    if (!keyInfo.model_available) return keyPill(`model not on this key`, "bad");
    const nk = keyInfo.keys > 1 ? ` · ${keyInfo.keys} keys` : "";
    keyPill(keyInfo.free_tier_likely ? `free plan (${tpm}${nk}): lean mode` : `OK · ${tpm}${nk}`, keyInfo.free_tier_likely ? "warn" : "ok");
  } catch (e) { keyPill(e.message.slice(0, 60), "bad"); }
  renderQuota(); leanArms();
}

// ------------------------------------------------------------------ today's budget bars
const fmtK = (n) => (n >= 1000 ? (n / 1000).toFixed(n >= 100000 ? 0 : 1) + "K" : String(n));
async function renderQuota() {
  let q;
  try { q = await api("/api/quota"); } catch { return; }
  const rows = Object.entries(q.models).filter(([, m]) => m.seen_s_ago != null || m.used_today > 0);
  const el = $("#quotaBars");
  if (!rows.length) { el.innerHTML = "Check your key to see limits."; return; }
  el.className = "";
  el.innerHTML = rows.map(([name, m]) => {
    const short = name.replace("openai/", "").replace("qwen/", "");
    if (!m.daily_budget) {
      return `<div class="qm"><div class="qn"><span>${esc(short)}</span><span>paid plan</span></div>
        <div class="qsub"><span>${fmtK(m.used_today)} tokens today</span><span>${m.tpm ? fmtK(m.tpm) + "/min" : ""}</span></div></div>`;
    }
    const left = Math.max(0, m.daily_budget - m.used_today);
    const frac = left / m.daily_budget;
    const cls = frac < 0.15 ? "low" : frac < 0.4 ? "mid" : "";
    const reset = m.rpd_reset_s ? ` · resets in ${m.rpd_reset_s > 3600 ? (m.rpd_reset_s / 3600).toFixed(1) + " h" : Math.round(m.rpd_reset_s / 60) + " min"}` : "";
    return `<div class="qm" title="Daily tokens are counted by Ledger Lab (Groq sends no daily-token header); use of the same key elsewhere is not included.">
      <div class="qn"><span>${esc(short)}${m.keys > 1 ? ` <span class="muted">× ${m.keys} keys</span>` : ""}</span><span>${m.blocked_s > 0 ? "resting" : fmtK(left) + " left"}</span></div>
      <div class="qtrack"><div class="qfill ${cls}" style="width:${(100 * frac).toFixed(1)}%"></div></div>
      <div class="qsub"><span>${fmtK(m.used_today)} / ${fmtK(m.daily_budget)} today</span>
        <span>${m.rpd_left != null ? m.rpd_left + " req left" : ""}</span></div>
      <div class="qsub"><span>${m.tpm_left != null ? `this minute ${fmtK(m.tpm_left)} / ${fmtK(m.tpm)}` : ""}</span><span>${reset}</span></div>
    </div>`;
  }).join("") + `<div class="muted small">Daily counts are this app's own; Groq reports only the per-minute and per-day request limits.</div>`;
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
      <div>${esc(p.name || p.id)}</div>
      <div class="dots">${CFG.stages.map((s) => `<span class="dot ${p.stages[s] || ""}" title="${CFG.stage_titles[s]}: ${p.stages[s] || "pending"}"></span>`).join("")}</div>
    </li>`).join("") : `<li class="muted small">No projects yet.</li>`;
  $$("#projects li[data-id]").forEach((li) => (li.onclick = () => openProject(li.dataset.id)));
}

function showHome() {
  CUR = null; location.hash = ""; if (ES) ES.close();
  $("#main").innerHTML = ""; $("#main").append($("#tpl-home").content.cloneNode(true));
  $$("#projects li").forEach((li) => li.classList.remove("on"));
  $("#createForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    for (const k of ["paper", "code_zip", "ledger"]) { const f = fd.get(k); if (f && !f.name) fd.delete(k); }
    if (!fd.get("paper") && !fd.get("paper_url")) return ($("#createStatus").textContent = "Give the paper as a link or a PDF.");
    $("#createStatus").textContent = "Downloading and reading the paper…";
    $("button[type=submit]", ev.target).disabled = true;
    try {
      const r = await fetch("/api/projects", { method: "POST", body: fd });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail);
      await loadProjects(); openProject(j.id);
    } catch (e) { $("#createStatus").textContent = e.message; $("button[type=submit]", ev.target).disabled = false; }
  };
}

async function openProject(pid) {
  CUR = pid; location.hash = pid;
  $("#main").innerHTML = ""; $("#main").append($("#tpl-project").content.cloneNode(true));
  $$("#projects li").forEach((li) => li.classList.toggle("on", li.dataset.id === pid));
  $$("#tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  $$("[data-run]").forEach((b) => (b.onclick = () => runGroup(b.dataset.run)));
  $("#stopBtn").onclick = async () => { await api(`/api/projects/${pid}/stop`, { method: "POST" }); };
  $("#optGrader").innerHTML = `<option value="">none</option>` + CFG.models.map((m) => `<option>${m}</option>`).join("");
  $("#optArms").innerHTML = "Arms: " + Object.entries(CFG.arms).map(([a, l]) =>
    `<label style="display:inline-block;margin-right:10px" title="${esc(l)}"><input type="checkbox" class="arm" value="${a}" checked> ${a}</label>`).join("");
  leanArms();
  await refresh();
  startEvents();
}

// On the free plan, default to the three arms that matter most (each arm costs a share of the daily budget).
function leanArms() {
  if (!keyInfo?.free_tier_likely) return;
  $$(".arm").forEach((c) => (c.checked = ["closed", "summary", "ledger"].includes(c.value)));
}

async function refresh() {
  if (!CUR) return;
  STATE = await api(`/api/projects/${CUR}`);
  renderHeader(); renderStages();
  const active = $("#tabs button.on")?.dataset.tab;
  if (active && active !== "log") showTab(active);
}

function renderHeader() {
  const s = STATE;
  $("#pName").textContent = s.name;
  const links = (s.code_links_in_paper || []).length && !s.code_files ? ` · code links in the paper: ${s.code_links_in_paper.map(esc).join(", ")}` : "";
  $("#pMeta").innerHTML = `${(s.paper_chars || 0).toLocaleString()} characters of paper · ${s.code_files} code files · commit ${esc(s.commit)}${links}`;
  const t = (s.usage || {})._total || { usd: 0, prompt: 0, completion: 0 };
  $("#pCost").textContent = "$" + t.usd.toFixed(2);
  $("#pTokens").textContent = `${((t.prompt + t.completion) / 1000).toFixed(0)}K tokens`;
  $("#runState").textContent = s.running ? "running" : "idle";
  $("#runState").className = "pill " + (s.running ? "run" : "muted");
  $("#stopBtn").hidden = !s.running;
  $$("[data-run]").forEach((b) => (b.disabled = s.running));
}

function renderStages() {
  const card = (st) => {
    const x = STATE.stages[st] || {};
    const status = x.status || "pending";
    const sum = x.error ? `<span style="color:var(--danger)">${esc(x.error)}</span>` : esc(x.summary || (status === "pending" ? "not run" : status));
    return `<div class="stage ${status}"><div class="t"><span class="dot ${status}"></span>${CFG.stage_titles[st]}${x.minutes != null ? `<span class="muted small">${x.minutes} min</span>` : ""}</div>
      <div class="s" title="${esc(x.summary || x.error || "")}">${sum}</div>
      <button class="ghost re" data-stage="${st}" ${STATE.running ? "disabled" : ""}>run</button></div>`;
  };
  $("#buildStages").innerHTML = CFG.build_stages.map(card).join("");
  $("#evalStages").innerHTML = CFG.eval_stages.map(card).join("");
  $$(".stage .re").forEach((b) => (b.onclick = () => run([b.dataset.stage])));
}

function options() {
  return {
    max_turns: +$("#optTurns").value || 90,
    second_grader: $("#optGrader").value || null,
    rerun_answers: $("#optReanswer").checked,
    arms: $$(".arm:checked").map((c) => c.value),
    lean: $("#optHarness").value === "lean" ? true : $("#optHarness").value === "full" ? false
      : keyInfo ? keyInfo.free_tier_likely : (STATE.lean ?? null),
    router_models: keyInfo ? keyInfo.router_models : undefined,
    n_questions: +$("#optN").value || undefined,
  };
}

async function runGroup(g) {
  const stages = g === "build" ? CFG.build_stages : g === "questions" ? ["questions"] : ["answer", "grade"];
  if (g === "evaluate" && !STATE.questions_locked) {
    showTab("eval");
    return alert("Lock the test questions first (Evaluate tab), so every arm answers the same test.");
  }
  run(stages);
}

async function run(stages) {
  if (!$("#key").value.trim() && !CFG.key_in_env) return alert("Paste your Groq key at the top first.");
  const opts = options();
  if (opts.lean !== false) {
    try {
      const pl = await api(`/api/projects/${CUR}/plan`, { method: "POST", json: { stages, options: opts, router_models: opts.router_models } });
      if (!pl.fits && !confirm(`This needs about ${fmtK(pl.estimate.total)} tokens, but your key${pl.capacity.keys > 1 ? "s have" : " has"} about ` +
        `${fmtK(pl.capacity.left)} left today on the free plan.\n\nIt will pause when the budget runs out and resume where it stopped ` +
        `after the daily reset. A second key from another Groq organisation doubles the budget (paste both, separated by a comma).\n\nStart anyway?`)) return;
    } catch { /* the plan is advice only */ }
  }
  try {
    await api(`/api/projects/${CUR}/run`, { method: "POST", json: { stages, model: $("#model").value, options: opts } });
    showTab("log"); setTimeout(refresh, 600);
  } catch (e) { alert(e.message); }
}

// ------------------------------------------------------------------ live log
function startEvents() {
  if (ES) ES.close();
  $("#log").innerHTML = "";
  let wasRunning = null;
  ES = new EventSource(`/api/projects/${CUR}/events?offset=0`);
  ES.addEventListener("log", (e) => {
    const d = JSON.parse(e.data);
    const div = document.createElement("div");
    div.className = d.kind;
    div.innerHTML = `<span class="t">${d.t.slice(11)}</span> ${esc(d.msg)}`;
    const log = $("#log");
    if (!log) return;
    const atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
    log.append(div);
    if (atEnd) log.scrollTop = log.scrollHeight;
    if (d.kind === "stage" || d.kind === "error") refresh();
  });
  ES.addEventListener("tick", (e) => {
    const d = JSON.parse(e.data);
    if (wasRunning !== d.running) { scheduleQuota(d.running); renderQuota(); }
    if (wasRunning !== null && wasRunning !== d.running) { refresh(); loadProjects(); }
    if (d.running) refreshCost();
    wasRunning = d.running;
  });
}
let costTimer = 0;
async function refreshCost() {
  if (Date.now() - costTimer < 8000) return;
  costTimer = Date.now();
  STATE = await api(`/api/projects/${CUR}`); renderHeader();
}

// ------------------------------------------------------------------ tabs
function showTab(t) {
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
  $$(".tab").forEach((s) => s.classList.toggle("on", s.id === "tab-" + t));
  ({ ledger: tabLedger, authorq: tabAuthorQ, eval: tabEval, try: tabTry, files: tabFiles }[t] || (() => {}))();
}

async function tabLedger(which = "ledger.yaml") {
  const el = $("#tab-ledger");
  const h = STATE.health;
  if (!h) return (el.innerHTML = `<div class="empty">No ledger yet. Run <b>Build ledger</b>.</div>`);
  if (h.error) return (el.innerHTML = `<div class="empty">${esc(h.error)}</div>`);
  const L = await api(`/api/projects/${CUR}/ledger?which=${which}`);
  const items = [...(L.claims || []).map((c) => ({ ...c, _k: "claim" })), ...(L.assumptions || []).map((a) => ({ ...a, _k: "assumption" }))];
  const maxN = Math.max(...Object.values(h.by_status), 1);
  const order = [...EST, "AUTHOR_ATTESTED", "AUTHOR_PROXY", ...NOTEST, "CONTESTED"];
  const statuses = order.filter((s) => h.by_status[s]);
  el.innerHTML = `
    <div class="metrics">
      ${metric(h.claims, "claims")}${metric(h.assumptions, "assumptions")}
      ${metric(Math.round(h.established_share * 100) + "%", "established")}
      ${metric(`${h.checks_passed}/${h.checks}`, "checks passed")}
      ${metric(h.challenges, "challenges")}${metric(h.author_questions, "author questions")}
      ${metric(h.valid ? "valid" : "invalid", "schema")}
    </div>
    ${h.evidence_problems.length ? `<div class="note" style="margin-bottom:10px"><b>Evidence problems</b><br>${h.evidence_problems.map(esc).join("<br>")}</div>` : ""}
    <div class="card bars"><h3 style="margin-top:0">Status of every claim and assumption</h3>
      ${statuses.map((s) => `<div class="row"><span class="name">${s}</span><div class="bar" style="width:${(100 * h.by_status[s]) / maxN}%;background:var(--${chipClass(s)})"></div><span>${h.by_status[s]}</span></div>`).join("")}
    </div>
    <div class="toolbar">
      <select id="lWhich"><option value="ledger.yaml">final ledger</option><option value="ledger-v1.yaml">v1 (before the adversary)</option></select>
      <select id="lStatus"><option value="">all statuses</option>${statuses.map((s) => `<option>${s}</option>`).join("")}</select>
      <input id="lSearch" placeholder="search text or id" style="flex:1;min-width:160px">
    </div>
    <table><thead><tr><th>id</th><th>status</th><th>kind</th><th>text</th></tr></thead><tbody id="lRows"></tbody></table>`;
  $("#lWhich").value = which;
  $("#lWhich").onchange = (e) => tabLedger(e.target.value);
  const draw = () => {
    const st = $("#lStatus").value, q = $("#lSearch").value.toLowerCase();
    $("#lRows").innerHTML = items.filter((x) => (!st || x.status === st) && (!q || (x.id + " " + x.text).toLowerCase().includes(q)))
      .map((x) => `<tr><td class="id">${esc(x.id)}</td><td><span class="chip ${chipClass(x.status)}">${esc(x.status)}</span></td>
        <td class="small muted">${esc(x.kind || x._k)}</td><td>${esc(x.text)}${x.qualifier ? `<div class="small muted">${esc(x.qualifier)}</div>` : ""}</td></tr>`).join("");
  };
  $("#lStatus").onchange = draw; $("#lSearch").oninput = draw; draw();
}
const metric = (v, l) => `<div class="metric"><div class="v">${esc(v)}</div><div class="l">${l}</div></div>`;

async function tabAuthorQ() {
  const el = $("#tab-authorq");
  if (!STATE.files.some((f) => f.path.endsWith("author-questions.md"))) return (el.innerHTML = `<div class="empty">Run the <b>Packet</b> step to write the author questions and the transfer card.</div>`);
  const [aq, tc] = await Promise.all([
    api(`/api/projects/${CUR}/file?path=output/knowledge/author-questions.md`),
    api(`/api/projects/${CUR}/file?path=output/knowledge/transfer-card.md`).catch(() => ""),
  ]);
  el.innerHTML = `<div class="md">${md(aq)}</div><h3>Transfer card</h3><div class="md">${md(tc)}</div>`;
}

// ------------------------------------------------------------------ evaluate
async function tabEval() {
  const el = $("#tab-eval");
  if (STATE.has["eval/report.json"]) return renderReport(el);
  if (!STATE.has["eval/questions.json"]) {
    return (el.innerHTML = `<div class="empty"><p><b>How the ledger is tested</b> (Study 1 of the paper)</p>
      <p>An independent agent that never sees the ledger writes the test (25 questions; 10 on the free plan) with gold answers: facts, stated vs. assumed, traps, escalation, visitor fit. You check the gold answers and lock them. Then the arms answer (on the free plan, the first three by default): <i>closed book</i>, an <i>unverified summary</i>, the <i>ledger v1</i>, the <i>final package</i>, and the <i>raw paper and code</i>. A blind grader scores each answer 0–2 and flags overclaims.</p>
      <button class="primary" id="goQ">Write the test</button></div>`), ($("#goQ").onclick = () => run(["questions"]));
  }
  const qs = JSON.parse(await api(`/api/projects/${CUR}/file?path=eval/questions.json`));
  const locked = STATE.questions_locked;
  el.innerHTML = `<div class="toolbar"><b>${qs.length} questions</b>
      <span class="pill ${locked ? "ok" : "warn"}">${locked ? "locked" : "not locked: review the gold answers"}</span>
      <span style="flex:1"></span>
      <button id="qSave" class="ghost">Save edits</button><button id="qLock" class="primary">${locked ? "Save and keep locked" : "Lock the test"}</button>
      ${locked ? `<button id="qGo" class="primary">Answer and grade</button>` : ""}</div>
    <p class="muted small">Check each gold answer against the paper. A wrong gold answer makes every score on that question meaningless. At least 15 questions should need this paper's specifics; questions anyone could answer from general knowledge cannot tell a good ledger from none.</p>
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
    catch (e) { alert(e.message); }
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
    <div class="card"><h3 style="margin-top:0">Scores (blind, 0–2 per question)</h3>
      <table><thead><tr><th>Arm</th><th style="width:40%">Score</th><th>Overclaims</th><th>Tokens</th><th>Cost</th></tr></thead><tbody>
      ${arms.map(([a, x]) => `<tr><td><b>${a}</b><div class="small muted">${esc(x.label)}</div></td>
        <td><div class="score"><div class="track"><div class="fill" style="width:${(100 * x.score) / x.max}%"></div></div><b>${x.score} / ${x.max}</b></div></td>
        <td>${x.overclaims ? `<span style="color:var(--danger);font-weight:600">${x.overclaims}</span> <span class="small muted">${x.overclaim_ids.join(", ")}</span>` : "0"}</td>
        <td>${(x.tokens / 1000).toFixed(0)}K</td><td>$${x.usd.toFixed(3)}</td></tr>`).join("")}
      </tbody></table>
      ${r.agreement ? `<p class="small muted">Two graders: ${r.agreement.equal}/${r.agreement.items} scores equal, ${r.agreement.within_1}/${r.agreement.items} within 1.</p>` : ""}
    </div>
    <div class="card"><h3 style="margin-top:0">What it means</h3><ul class="findings">${r.findings.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
      <p class="small muted">Questions, gold answers, ledger and grades come from models of the same family unless you edited the questions. Treat the scores as a screen; read the overclaims yourself.</p></div>
    <div class="card"><h3 style="margin-top:0">By category</h3><table><thead><tr><th>Arm</th>${CFG.categories.map((c) => `<th>${c.replace(/_/g, " ")}</th>`).join("")}</tr></thead><tbody>
      ${arms.map(([a, x]) => `<tr><td>${a}</td>${CFG.categories.map((c) => `<td>${x.by_category[c]} / ${x.max_by_category[c]}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <div class="card"><h3 style="margin-top:0">Every question</h3><p class="small muted">Green 2, orange 1, red 0; a dark outline marks an overclaim. Hover for the grader's note; click a question id for the gold answer.</p>
      <div class="heat" style="grid-template-columns:60px repeat(${arms.length},1fr)">
        <div></div>${arms.map(([a]) => `<div class="h">${a}</div>`).join("")}
        ${qids.map((id) => `<div class="q" data-q="${id}" style="cursor:pointer">${id}</div>` + arms.map(([a, x]) => {
          const g = x.per_question[id]; const s = g.score;
          const cls = s >= 2 ? "s2" : s >= 1.5 ? "shalf" : s >= 1 ? "s1" : s > 0 ? "shalf" : "s0";
          return `<div class="c ${cls} ${g.overclaim ? "oc" : ""}" title="${esc(g.notes.join(" | "))}">${s}</div>`;
        }).join("")).join("")}
      </div></div>
    <div class="toolbar"><button id="reGrade" class="ghost">Grade again</button><button id="reEdit" class="ghost">Edit questions (clears report view)</button>
      <a href="/api/projects/${CUR}/file?path=eval/report.md" target="_blank">report.md</a></div>`;
  $$(".heat .q").forEach((d) => (d.onclick = () => {
    const q = r.questions.find((x) => x.id === d.dataset.q);
    viewer(`${q.id} (${q.category})`, `${q.question}\n\nGOLD: ${q.gold}\n\nSTATUS: ${q.status}`);
  }));
  $("#reGrade").onclick = () => run(["grade"]);
  $("#reEdit").onclick = () => { STATE.has["eval/report.json"] = false; tabEval(); };
}

// ------------------------------------------------------------------ try it
function tabTry() {
  const el = $("#tab-try");
  if (!STATE.files.some((f) => f.path.endsWith("transfer-card.md"))) return (el.innerHTML = `<div class="empty">Build the ledger first: the transfer check reads its transfer card and method digest.</div>`);
  el.innerHTML = `<div class="card"><h3 style="margin-top:0">Does the method carry over to your problem?</h3>
    <p class="muted small">Describe your problem the way you would to a colleague: what data you have, what you know exactly, what you want. The consultant sees only the ledger's transfer card and digest, never the paper, and must label everything it carries over with its ledger status.</p>
    <textarea id="tScenario" placeholder="I fit a regression of household income on age and education in one state, and I want predictions for a second state..."></textarea>
    <button class="primary" id="tFrame">Get the framing</button> <span id="tStat" class="muted small"></span></div>
    <div id="tFraming"></div>`;
  $("#tFrame").onclick = async () => {
    $("#tStat").textContent = "thinking (30–90 s)…";
    try {
      const r = await api(`/api/projects/${CUR}/transfer`, { method: "POST", json: { scenario: $("#tScenario").value, model: $("#model").value } });
      $("#tStat").textContent = "";
      $("#tFraming").innerHTML = `<div class="md">${md(r.framing)}</div>
        <div class="card" style="margin-top:12px"><h3 style="margin-top:0">Your answers to its questions</h3><textarea id="tAnswers"></textarea>
        <button class="primary" id="tDesign">Get the design</button> <span id="tStat2" class="muted small"></span></div><div id="tDesignOut"></div>`;
      $("#tDesign").onclick = async () => {
        $("#tStat2").textContent = "thinking…";
        try {
          const d = await api(`/api/projects/${CUR}/transfer`, { method: "POST", json: { scenario: $("#tScenario").value, answers: $("#tAnswers").value, model: $("#model").value } });
          $("#tStat2").textContent = ""; $("#tDesignOut").innerHTML = `<div class="md">${md(d.design)}</div>`;
        } catch (e) { $("#tStat2").textContent = e.message; }
      };
    } catch (e) { $("#tStat").textContent = e.message; }
  };
}

// ------------------------------------------------------------------ files
function tabFiles() {
  const el = $("#tab-files");
  el.innerHTML = `<p class="muted small">Everything the run wrote. The authors' code is not listed. Click to view.</p>
    <ul class="filelist">${STATE.files.map((f) => `<li data-p="${esc(f.path)}">${esc(f.path)} <span class="muted">(${(f.size / 1024).toFixed(1)} KB)</span></li>`).join("")}</ul>`;
  $$(".filelist li").forEach((li) => (li.onclick = async () => {
    const p = li.dataset.p;
    if (p.endsWith(".pdf")) return window.open(`/api/projects/${CUR}/file?path=${encodeURIComponent(p)}`);
    try { viewer(p, await api(`/api/projects/${CUR}/file?path=${encodeURIComponent(p)}`)); } catch (e) { alert(e.message); }
  }));
}

function viewer(title, body) { $("#vTitle").textContent = title; $("#vBody").textContent = body; $("#viewer").showModal(); }

init();
