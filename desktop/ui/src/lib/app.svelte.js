// Shared application state (Svelte 5 runes) and the actions that change it.
import { call, startJob, stopJob, listen, ask, pickFolder, initialProject, isBusy, stateDir, RUNID } from "./core.js";

export const app = $state({
  view: "chat",
  version: "", frozen: true, stateDir: "",
  projects: [], project: null,          // project = {path, name, ...}
  config: null, task: "", memory: "", initialized: false, dirty: false,
  agents: [],
  job: null, starting: false, output: [], runId: null, events: [], status: null,
  notice: null,                          // {text, kind}
  env: { state: "idle", text: "检查环境", detail: "" },
  update: null,                          // {version, notes, progress, state}
});

let noticeTimer;
export function notice(text, kind = "error") {
  clearTimeout(noticeTimer);
  app.notice = text ? { text: String(text), kind } : null;
  if (text && kind === "info" && String(text).length < 16) noticeTimer = setTimeout(() => (app.notice = null), 3000);
}

export const go = (view) => (app.view = view);

export async function loadProjects() {
  try { app.projects = await call("projects"); } catch (e) { notice(e); }
}
export async function loadAgents() {
  try { app.agents = await call("agents"); } catch (e) { notice(e); }
}

export async function openProject(path) {
  try {
    const row = await call("project-open", { project: path });
    const data = await call("config-get", { project: row.path });
    Object.assign(app, { project: row, config: data.config, task: data.task, memory: data.memory,
      initialized: data.initialized, dirty: false });
    localStorage.setItem("duo.project", row.path);
    notice(null);
    await loadProjects();
  } catch (e) { notice(e); }
}

export async function chooseProject() {
  let dir;
  try { dir = await pickFolder(app.project?.path); } catch (e) { notice("无法打开文件夹选择窗口：" + e); return false; }
  if (dir) await openProject(dir);
  return !!dir;
}

export async function initProject() {
  try {
    const res = await call("init", { project: app.project.path });
    await openProject(app.project.path);
    notice(res.check ? "已初始化，并识别到测试命令。写好任务后可以直接运行。" : "已初始化。没有识别到测试命令，请到「项目配置」填写，或选择只审查。", "info");
  } catch (e) { notice(e); }
}

export async function saveProject({ quiet = false, requireTask = true } = {}) {
  if (!app.project && !(await chooseProject())) { notice("先选择项目文件夹。"); return false; }
  const cfg = app.config;
  if (requireTask && !app.task.trim()) { notice("任务还是空的。先写清楚要交付什么。"); go("task"); return false; }
  if (!cfg.check && !cfg.review_only) { notice("还没有测试命令。请在「项目配置」填写，或选择只审查。"); go("config"); return false; }
  try {
    await call("config-set", { project: app.project.path, config: cfg, task: app.task, memory: app.memory });
    app.initialized = true;
    app.dirty = false;
    if (!quiet) notice("已保存。", "info");
    return true;
  } catch (e) { notice("没有保存：" + e); return false; }
}

// ---------- long jobs and the live run
export async function runJob(args, job) {
  app.output = [];
  try { await startJob(args); app.job = job; return true; }
  catch (e) { notice(e); return false; }
}

export async function startRun(autoApply) {
  const project = app.project;
  if (!project || app.starting || app.job) return;
  app.starting = true;
  try {
    // Git is optional for running a task.
    const git = await call("git-status", { project: project.path }).catch(() => null);
    if (app.project !== project) return;
    if (git?.repo && git.branch === git.base) {
      const run = await ask(`当前在 ${git.base} 分支。建议先到「版本迭代」新建开发分支，再运行。仍要在 ${git.base} 上运行吗？`,
        { title: "开始运行", kind: "warning", okLabel: "仍要运行", cancelLabel: "去新建分支" });
      if (app.project !== project) return;
      if (!run) { go("iterate"); return; }
    }
    if (app.job || !(await saveProject({ quiet: true })) || app.project !== project) return;
    resetLive();
    const args = ["run", project.path];
    if (autoApply) args.push("--apply");
    if (await runJob(args, "run")) { notice(null); go("run"); }
  } catch (e) { notice(e); }
  finally { app.starting = false; }
}

export async function stopRun() {
  const ok = await ask("停止当前运行？已经生成的副本会保留，不会写回项目。", { title: "停止运行", kind: "warning", okLabel: "停止", cancelLabel: "继续运行" });
  if (ok) { try { await stopJob(); } catch (e) { notice(e); } }
}

export function resetLive() {
  Object.assign(app, { runId: null, events: [], status: null });
}

export async function watchRun(id) {
  app.runId = id;
  try { await call("watch", { id, after: 0 }); } catch (e) { notice(e); }
}

function onOutput(line) {
  app.output.push(line);
  if (app.output.length > 3000) app.output.splice(0, app.output.length - 3000);
  if ((app.job === "run" || app.job === "resume") && !app.runId && line.includes("运行")) {
    const m = line.match(RUNID);
    if (m) watchRun(m[1]);
  }
}

async function onExit(code) {
  const job = app.job;
  app.job = null;
  setTimeout(() => call("unwatch").catch(() => {}), 1500);
  const last = app.output.at(-1) || "";
  if (job === "run" || job === "resume") {
    if (code === 0) notice("已通过测试和审查。到「历史」查看改动并写回。", "info");
    else notice(app.status?.reason ? "没有通过：" + app.status.reason : "运行没有通过：" + last);
  } else if (job === "apply") {
    notice(code === 0 ? "已写回项目。到「版本迭代」提交并推送。" : "没有写回：" + last, code === 0 ? "info" : "error");
  }
}

export async function checkEnv() {
  app.env = { state: "busy", text: "正在检查…", detail: "" };
  try {
    const r = await call("doctor");
    app.env = { state: r.ok ? "ok" : "bad", text: r.ok ? "环境就绪" : "环境有问题", detail: (r.lines || []).join("\n") || r.error || "" };
    if (!r.ok) notice("环境检查没有通过：" + (r.error || "") + "。在终端运行 duo setup --login 修复。");
  } catch (e) { app.env = { state: "bad", text: "环境有问题", detail: String(e) }; }
}

export async function boot() {
  listen("duo-output", (e) => onOutput(e.payload));
  listen("duo-exit", (e) => onExit(e.payload));
  listen("core-event", (e) => {
    const m = e.payload;
    if (m.run !== app.runId) return;
    if (m.event === "run-event") app.events.push(m.data);
    else if (m.event === "run-status") app.status = m.data.status;
  });
  try { app.stateDir = await stateDir(); } catch {}
  try { const v = await call("version"); app.version = v.version; app.frozen = v.frozen; } catch (e) { notice(e); }
  if (await isBusy()) app.job = "run";
  await Promise.all([loadProjects(), loadAgents()]);
  const start = (await initialProject()) || localStorage.getItem("duo.project");
  if (start) await openProject(start);
}
