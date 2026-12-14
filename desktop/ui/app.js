// Duo desktop page. Everything goes through duo-core: short calls via `api`, long jobs via `start`.
const T = window.__TAURI__;
const invoke = T.core.invoke;
const dialog = T.dialog;
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const RUNID = /\b(\d{8}-\d{6}-[a-f0-9]{8})\b/;

const state = {
  project: localStorage.getItem("duo.project") || "",
  config: null, task: "", initialized: false,
  job: null, runId: null, after: 0, events: [], status: null, polling: null,
  stateDir: "", selected: null,
};

const api = (args, input) => invoke("api", { args, input: input ?? null });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (Number(n) || 0).toLocaleString("en-US");

let noticeTimer = null;
function notice(text, kind = "error") {
  const el = $("#notice");
  clearTimeout(noticeTimer);
  if (!text) { el.hidden = true; return; }
  el.textContent = text;
  el.className = "notice" + (kind === "info" ? " info" : "");
  el.hidden = false;
  // Short confirmations fade on their own; errors and next-step hints stay until replaced.
  if (kind === "info" && text.length < 12) noticeTimer = setTimeout(() => (el.hidden = true), 3000);
}

function show(view) {
  $$("nav button").forEach((b) => b.classList.toggle("on", b.dataset.view === view));
  $$(".view").forEach((v) => v.classList.toggle("on", v.id === "view-" + view));
  if (view === "history") loadRuns();
}

// ---------- command-line arguments in one text field (same rules as duo.py)
function splitArgs(text) {
  const out = [];
  for (const m of String(text || "").matchAll(/"([^"]*)"|(\S+)/g)) out.push(m[1] !== undefined ? m[1] : m[2]);
  return out;
}
const joinArgs = (args) => (args || []).map((a) => (!a || /\s/.test(a) ? `"${a}"` : a)).join(" ");
const lines = (text) => String(text || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean);

// ---------- project
async function pickProject() {
  let dir = null;
  try {
    dir = await dialog.open({ directory: true, title: "选择项目文件夹", defaultPath: state.project || undefined });
  } catch (e) {
    notice("无法打开文件夹选择窗口：" + e);
    return;
  }
  if (dir) await openProject(Array.isArray(dir) ? dir[0] : dir);
}

async function openProject(path) {
  notice("");
  try {
    const data = await api(["config-get", path]);
    state.project = data.project;
    state.config = data.config;
    state.task = data.task;
    state.initialized = data.initialized;
    localStorage.setItem("duo.project", state.project);
  } catch (e) {
    notice(String(e));
    return;
  }
  $("#project-name").textContent = state.project.split(/[\\/]/).filter(Boolean).pop() || state.project;
  $("#project-path").textContent = state.project;
  $("#open-project").hidden = false;
  $("#pick-btn").textContent = "更换项目…";
  $("#pick-btn").className = "ghost";
  $("#init-box").hidden = state.initialized;
  $("#task").value = state.task;
  $("#task-state").textContent = "";
  fillForm(state.config);
  if ($("#view-history").classList.contains("on")) loadRuns();
}

async function initProject() {
  try {
    const res = await api(["init", state.project]);
    await openProject(state.project);
    notice(res.check ? "已初始化，并识别到测试命令。先写好任务，再到「配置」核对。" : "已初始化。没有识别到测试命令，请到「配置」填写，或选择只审查。", "info");
  } catch (e) { notice(String(e)); }
}

// ---------- config form
function fillForm(cfg) {
  const f = $("#cfg");
  f.mode.value = cfg.review_only ? "review" : "test";
  f.check.value = joinArgs(cfg.check);
  f.python.value = cfg.python || "";
  f.only.value = (cfg.only || []).join("\n");
  f.exclude.value = (cfg.exclude || []).join("\n");
  f.codex_model.value = cfg.codex_model || "";
  f.claude_model.value = cfg.claude_model || "sonnet";
  f.effort.value = cfg.effort || "high";
  f.rounds.value = cfg.rounds ?? 3;
  f.timeout.value = cfg.timeout ?? 1200;
  f.test_timeout.value = cfg.test_timeout ?? 180;
  syncMode();
}

function readForm() {
  const f = $("#cfg");
  const review = f.mode.value === "review";
  const check = splitArgs(f.check.value);
  return {
    ...state.config,
    only: lines(f.only.value), exclude: lines(f.exclude.value),
    check: review || !check.length ? null : check, review_only: review,
    python: f.python.value.trim() || null, codex_model: f.codex_model.value.trim() || null,
    claude_model: f.claude_model.value.trim() || "sonnet", effort: f.effort.value,
    rounds: parseInt(f.rounds.value, 10), timeout: parseInt(f.timeout.value, 10), test_timeout: parseInt(f.test_timeout.value, 10),
  };
}

function syncMode() {
  const f = $("#cfg");
  f.check.disabled = f.mode.value === "review";
}

async function save({ quiet = false } = {}) {
  if (!state.project) {
    await pickProject();
    if (!state.project) { notice("先选择项目文件夹。"); return false; }
  }
  const config = readForm();
  const task = $("#task").value;
  if (!task.trim()) { notice("任务还是空的。先在「任务」里写清楚要交付什么。"); show("task"); return false; }
  if (!config.check && !config.review_only) { notice("还没有测试命令。请在「配置」填写，或选择只审查。"); show("config"); return false; }
  try {
    await api(["config-set", state.project], JSON.stringify({ config, task }));
    state.config = config;
    state.task = task;
    state.initialized = true;
    $("#init-box").hidden = true;
    if (!quiet) notice("已保存。", "info");
    $("#task-state").textContent = "已保存";
    return true;
  } catch (e) {
    notice("没有保存：" + e);
    return false;
  }
}

// ---------- long jobs
function setBusy(job) {
  state.job = job;
  $("#start").disabled = !!job;
  $("#stop").disabled = !(job === "run" || job === "resume");
  $$("#detail .acts button").forEach((b) => (b.disabled = !!job));
}

async function startJob(args, job) {
  $("#output").textContent = "";
  try {
    await invoke("start", { args });
    setBusy(job);
    return true;
  } catch (e) {
    notice(String(e));
    return false;
  }
}

async function startRun() {
  if (!(await save({ quiet: true }))) return;
  resetLive();
  const args = ["run", state.project];
  if ($("#auto-apply").checked) args.push("--apply");
  if (await startJob(args, "run")) {
    notice("");
    $("#run-meta").textContent = "启动中…";
  }
}

async function stopJob() {
  const ok = await dialog.ask("停止当前运行？已经生成的副本会保留，不会写回项目。", { title: "停止运行", kind: "warning", okLabel: "停止", cancelLabel: "继续运行" });
  if (ok) {
    try { await invoke("stop"); } catch (e) { notice(String(e)); }
  }
}

function onOutput(line) {
  const out = $("#output");
  out.textContent += line + "\n";
  out.scrollTop = out.scrollHeight;
  if ((state.job === "run" || state.job === "resume") && !state.runId && line.includes("运行")) {
    const m = line.match(RUNID);
    if (m) attachRun(m[1]);
  }
}

async function onExit(code) {
  const job = state.job;
  setBusy(null);
  if (state.runId) await poll();
  stopPolling();
  if (job === "run" || job === "resume") {
    const passed = code === 0;
    $("#run-meta").textContent = passed ? "已通过" : "已结束";
    if (passed) notice($("#auto-apply").checked && job === "run" ? "已通过测试和审查，并已写回项目。" : "已通过测试和审查。到「历史与写回」查看改动，确认后写回。", "info");
    else notice(state.status?.reason ? "没有通过：" + state.status.reason : "运行没有通过，详情见完整输出。");
  } else if (job === "apply") {
    notice(code === 0 ? "已写回项目。Duo 不会提交 Git，请检查后自行提交。" : "没有写回：" + lastLine(), code === 0 ? "info" : "error");
    loadRuns();
  } else if (job === "doctor") {
    envState(code === 0 ? "ok" : "bad", code === 0 ? "环境就绪" : "环境有问题");
    if (code !== 0) notice("环境检查没有通过：" + lastLine());
  }
}

const lastLine = () => $("#output").textContent.trim().split("\n").pop() || "";

// ---------- live run: relay + lanes
function resetLive() {
  stopPolling();
  Object.assign(state, { runId: null, after: 0, events: [], status: null });
  $("#relay-rows").innerHTML = '<p class="empty">等待 Duo 创建运行…</p>';
  $("#lane-codex").innerHTML = "";
  $("#lane-claude").innerHTML = "";
  $("#codex-tok").textContent = "";
  $("#claude-tok").textContent = "";
}

function attachRun(id) {
  state.runId = id;
  $("#run-meta").textContent = "运行 " + id;
  stopPolling();
  state.polling = setInterval(poll, 900);
  poll();
}

function stopPolling() {
  if (state.polling) clearInterval(state.polling);
  state.polling = null;
}

async function poll() {
  const id = state.runId;
  if (!id) return;
  try {
    const ev = await api(["events", id, "--after", String(state.after)]);
    state.after = ev.next;
    for (const e of ev.events) addEvent(e);
    const st = await api(["status", id]);
    state.status = st.status;
    renderRelay();
    renderTokens();
  } catch (e) {
    // An older duo-core without these api commands: the full output still shows progress.
  }
}

const LEGS = ["impl", "check", "review", "final"];
const LEG_LABEL = { impl: "实现中", check: "运行测试", review: "审查中", final: "复测中" };
const LEG_ROLE = { impl: "codex", check: "check", review: "claude", final: "check" };

function legOf(e) {
  if (e.agent === "codex") return "impl";
  if (e.agent === "claude") return "review";
  if (e.agent === "check") return String(e.summary).startsWith("复测") ? "final" : "check";
  return null;
}

function addEvent(e) {
  state.events.push(e);
  if (e.kind === "start") return;
  const lane = e.agent === "claude" ? "#lane-claude" : "#lane-codex";
  const cls = { command: "cmd", edit: "edit", error: "err", phase: "phase" }[e.kind] ||
    (e.kind === "result" ? (/退出码 0$|批准/.test(e.summary) ? "res-ok" : "res-bad") : "");
  const text = e.kind === "phase" ? "第 " + e.round + " 轮 · " + e.summary.replace(/\s*\d+\/\d+$/, "")
    : e.kind === "usage" ? "用量 " + e.summary : e.summary;
  const li = document.createElement("li");
  li.className = cls;
  li.innerHTML = `<time>${esc(String(e.t || "").slice(11, 19))}</time><p>${esc(text)}</p>`;
  const ol = $(lane);
  ol.append(li);
  while (ol.children.length > 400) ol.firstChild.remove();
  ol.scrollTop = ol.scrollHeight;
}

function renderRelay() {
  const rows = {};
  const row = (r) => (rows[r] ||= Object.fromEntries(LEGS.map((k) => [k, { st: "", text: "" }])));
  let current = null;
  for (const e of state.events) {
    const leg = legOf(e);
    if (!leg) continue;
    if (e.kind === "phase") {
      if (current && current.st === "active") current.st = "done";
      current = row(e.round)[leg];
      current.st = "active";
      current.text = LEG_LABEL[leg];
    } else if (e.kind === "result") {
      const cell = row(e.round)[leg];
      const ok = /退出码 0$|批准/.test(e.summary);
      cell.st = ok ? "done" : "fail";
      cell.text = ok ? (leg === "review" ? "批准" : "通过") : (leg === "review" ? e.summary : "未通过");
    } else if (e.kind === "usage" && leg === "impl") {
      const cell = row(e.round).impl;
      if (cell.st === "active") cell.text = "已提交改动";
    }
  }
  const st = state.status;
  if (st && st.state && st.state !== "running" && current && current.st === "active") {
    current.st = ["passed", "reviewed_only"].includes(st.state) ? "done" : "fail";
    if (current.st === "fail") current.text = "已停止";
  }
  const total = st?.rounds || Math.max(1, ...Object.keys(rows).map(Number));
  let html = "";
  for (let r = 1; r <= total; r++) {
    const cells = rows[r];
    html += `<div class="relay-row"><b>第 ${r} 轮</b>` + LEGS.map((k) => {
      const c = cells?.[k] || { st: "", text: "" };
      return `<div class="leg ${LEG_ROLE[k]} ${c.st}"><span>${esc(c.text)}</span></div>`;
    }).join("") + "</div>";
  }
  $("#relay-rows").innerHTML = html;
  if (st?.state === "running") {
    const phase = { implement: "Codex 实现", check: "沙盒验收", review: "Claude 审查", final: "复测" }[st.phase] || "准备";
    $("#run-meta").textContent = `第 ${st.round || 1} / ${st.rounds} 轮 · ${phase}`;
  }
}

function renderTokens() {
  const t = state.status?.tokens;
  if (!t) return;
  $("#codex-tok").textContent = `输入 ${fmt(t.codex?.input)} · 输出 ${fmt(t.codex?.output)}`;
  $("#claude-tok").textContent = `输入 ${fmt(t.claude?.input)} · 输出 ${fmt(t.claude?.output)} · $${(t.claude?.cost_usd || 0).toFixed(4)}`;
}

// ---------- history
function stateClass(s) {
  if (/^已写回|^通过|^仅审查/.test(s)) return s.startsWith("已写回") ? "ok" : "wait";
  if (s.startsWith("运行中")) return "run";
  return "bad";
}

async function loadRuns() {
  const args = ["runs", "--limit", "100"];
  if ($("#mine").checked && state.project) args.push("--project", state.project);
  let runs = [];
  try { runs = await api(args); } catch (e) { notice(String(e)); }
  const ul = $("#runs");
  if (!runs.length) {
    ul.innerHTML = '<li class="empty">还没有运行记录。到「运行」开始第一次运行。</li>';
    return;
  }
  ul.innerHTML = runs.map((r) => {
    const t = r.tokens || {};
    const tok = t.codex ? ` · Codex ${fmt((t.codex.input || 0) + (t.codex.output || 0))} · Claude $${(t.claude?.cost_usd || 0).toFixed(2)}` : "";
    return `<li><button data-id="${esc(r.id)}" class="${r.id === state.selected ? "on" : ""}">
      <span class="id">${esc(r.id)}</span><span class="st ${stateClass(r.state)}">${esc(r.state)}</span>
      <span class="sub">${r.files?.length ? r.files.length + " 个文件" : "无改动记录"} · 第 ${esc(r.round || 0)} 轮${tok}</span></button></li>`;
  }).join("");
  if (!state.selected || !runs.some((r) => r.id === state.selected)) state.selected = runs[0].id;
  showRun(state.selected);
}

async function showRun(id) {
  state.selected = id;
  $$("#runs button").forEach((b) => b.classList.toggle("on", b.dataset.id === id));
  let d;
  try { d = await api(["run-detail", id]); } catch (e) { notice(String(e)); return; }
  const canApply = /^通过|^仅审查/.test(d.state);
  const canResume = d.state.startsWith("审查中断");
  let html = `<h2>${esc(d.state)}</h2><div class="hint">运行 ${esc(d.id)} · ${esc(d.project)}</div>
    <div class="acts">
      ${canApply ? '<button class="primary" data-act="apply">写回项目…</button>' : ""}
      ${canResume ? '<button class="ghost" data-act="resume">续审</button>' : ""}
      <button class="ghost" data-act="open">打开运行文件夹</button>
    </div>`;
  if (d.files?.length) html += `<h3>改动的文件</h3><div class="mono">${d.files.map(esc).join("<br>")}</div>`;
  const rv = d.review;
  if (rv) {
    html += `<h3>Claude 审查：${rv.status === "approved" ? "批准" : "要求修复"}</h3>`;
    html += (rv.findings || []).map((x) => `<div class="finding">${esc(x)}</div>`).join("");
    html += (rv.notes || []).map((x) => `<p class="note">${esc(x)}</p>`).join("");
  }
  if (Array.isArray(d.diff) && d.diff.length) {
    html += "<h3>改动内容</h3>" + d.diff.map((p) => {
      const body = (p.diff || []).map((l) => {
        const cls = /^(\+\+\+|---)/.test(l) ? "meta" : l.startsWith("@@") ? "hunk" : l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "";
        return `<div class="${cls}">${esc(l.replace(/\n$/, ""))}</div>`;
      }).join("");
      return `<div class="diff"><div class="file">${esc(p.path)}${p.new ? "（新文件）" : ""}</div>${body}</div>`;
    }).join("<br>");
  }
  const el = $("#detail");
  el.innerHTML = html;
  el.querySelector('[data-act="apply"]')?.addEventListener("click", () => applyRun(d));
  el.querySelector('[data-act="resume"]')?.addEventListener("click", () => resumeRun(d.id));
  el.querySelector('[data-act="open"]')?.addEventListener("click", () => openRun(d.id));
  setBusy(state.job);
}

async function applyRun(d) {
  const list = (d.files || []).slice(0, 20).map((f) => "  • " + f).join("\n") + ((d.files || []).length > 20 ? "\n  …" : "");
  const ok = await dialog.ask(`把 ${(d.files || []).length} 个文件写回到：\n${d.project}\n\n${list}\n\n写回前会再次核对项目文件，项目有变化时会拒绝。Duo 不会提交 Git。`,
    { title: "写回项目", kind: "warning", okLabel: "写回", cancelLabel: "取消" });
  if (ok && (await startJob(["apply", d.id], "apply"))) notice("正在写回…", "info");
}

async function resumeRun(id) {
  const ok = await dialog.ask("重新测试并续审这次运行？续审完成后仍需手动写回。", { title: "续审", okLabel: "续审", cancelLabel: "取消" });
  if (!ok) return;
  resetLive();
  if (await startJob(["resume", id], "resume")) {
    show("run");
    attachRun(id);
  }
}

async function openRun(id) {
  const sep = state.stateDir.includes("\\") ? "\\" : "/";
  try { await invoke("open_dir", { path: state.stateDir + sep + "runs" + sep + id }); } catch (e) { notice(String(e)); }
}

// ---------- environment
function envState(kind, text) {
  const b = $("#env");
  b.className = "env " + kind;
  b.querySelector("span").textContent = text;
}

async function checkEnv() {
  envState("busy", "正在检查…");
  try {
    const r = await api(["doctor"]);
    envState(r.ok ? "ok" : "bad", r.ok ? "环境就绪" : "环境有问题");
    $("#env").title = (r.lines || []).join("\n") || r.error || "";
    if (!r.ok) notice("环境检查没有通过：" + (r.error || "") + "。在终端运行 duo setup --login 修复。");
  } catch (e) {
    // duo-core without `api doctor`: run the plain command and show its output.
    if (await startJob(["doctor"], "doctor")) show("run");
  }
}

// ---------- wiring
$$("nav button").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
$("#pick").addEventListener("click", pickProject);
$("#pick-btn").addEventListener("click", pickProject);
$("#open-project").addEventListener("click", () => invoke("open_dir", { path: state.project }).catch((e) => notice(String(e))));
$("#init").addEventListener("click", initProject);
$("#save-task").addEventListener("click", () => save());
$("#task").addEventListener("input", () => ($("#task-state").textContent = "有未保存的修改"));
$("#cfg").addEventListener("submit", (e) => { e.preventDefault(); save(); });
$("#cfg").addEventListener("change", (e) => { if (e.target.name === "mode") syncMode(); });
$("#reload").addEventListener("click", () => state.config && fillForm(state.config));
$("#start").addEventListener("click", startRun);
$("#stop").addEventListener("click", stopJob);
$("#mine").addEventListener("change", loadRuns);
$("#runs").addEventListener("click", (e) => { const b = e.target.closest("button[data-id]"); if (b) showRun(b.dataset.id); });
$("#env").addEventListener("click", checkEnv);

T.event.listen("duo-output", (e) => onOutput(e.payload));
T.event.listen("duo-exit", (e) => onExit(e.payload));

(async () => {
  try { state.stateDir = await invoke("state_dir"); } catch {}
  try { const v = await api(["version"]); $("#version").textContent = "Duo " + (v.version || "") + (v.frozen ? "" : " · 源码"); } catch {}
  if (await invoke("busy").catch(() => false)) setBusy("run");
  const given = await invoke("initial_project").catch(() => null);
  if (given) state.project = given;
  if (state.project) await openProject(state.project);
  else show("task");
})();
