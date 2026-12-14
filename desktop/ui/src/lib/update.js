// In-app update: signed packages from GitHub Releases (latest.json), verified before install.
import { check } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";
import { app, notice } from "./app.svelte.js";
import { call } from "./core.js";

let pending = null;

export async function autoUpdateEnabled() {
  try { return (await call("setting-get", { key: "update.auto" })).value !== false; } catch { return true; }
}

export async function checkUpdate({ quiet = false } = {}) {
  app.update = { state: "checking" };
  try {
    pending = await check();
  } catch (e) {
    const text = /valid release JSON|404/.test(String(e)) ? "暂时没有可用的更新信息" : String(e);
    app.update = { state: "error", error: text };
    if (!quiet) notice("检查更新失败：" + text);
    return;
  }
  if (!pending) {
    app.update = { state: "latest" };
    if (!quiet) notice("已是最新版本。", "info");
    return;
  }
  app.update = { state: "available", version: pending.version, notes: pending.body || "" };
}

export async function installUpdate() {
  if (!pending) return;
  if (app.job) { notice("有任务正在运行，结束后再更新。"); return; }
  let total = 0, done = 0;
  app.update = { ...app.update, state: "downloading", progress: 0 };
  try {
    await pending.downloadAndInstall((ev) => {
      if (ev.event === "Started") total = ev.data.contentLength || 0;
      else if (ev.event === "Progress") { done += ev.data.chunkLength; app.update.progress = total ? done / total : 0; }
      else if (ev.event === "Finished") app.update.state = "installing";
    });
    await relaunch();
  } catch (e) {
    app.update = { ...app.update, state: "available" };
    notice("更新失败：" + e);
  }
}
