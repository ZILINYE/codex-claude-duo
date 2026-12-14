// Bridge to the Rust shell. Short requests go to the long-lived `duo-core serve`;
// long jobs (run, apply, resume, doctor) are separate processes with streamed output.
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { ask, open as openDialog } from "@tauri-apps/plugin-dialog";

export const call = (method, params = {}) => invoke("call", { method, params });
export const startJob = (args) => invoke("start", { args });
export const stopJob = () => invoke("stop");
export const isBusy = () => invoke("busy").catch(() => false);
export const openDir = (path) => invoke("open_dir", { path });
export const openUrl = (url) => invoke("open_url", { url });
export const stateDir = () => invoke("state_dir");
export const initialProject = () => invoke("initial_project").catch(() => null);
export { listen, ask };

export async function pickFolder(defaultPath) {
  const dir = await openDialog({ directory: true, title: "选择项目文件夹", defaultPath: defaultPath || undefined });
  return Array.isArray(dir) ? dir[0] : dir;
}

export const RUNID = /\b(\d{8}-\d{6}-[a-f0-9]{8})\b/;
export const esc = (s) => String(s ?? "");
export const fmt = (n) => (Number(n) || 0).toLocaleString("en-US");
export const baseName = (p) => String(p || "").split(/[\\/]/).filter(Boolean).pop() || p;

// Command-line arguments in one text field (same quoting rules as duo.py).
export function splitArgs(text) {
  const out = [];
  for (const m of String(text || "").matchAll(/"([^"]*)"|(\S+)/g)) out.push(m[1] !== undefined ? m[1] : m[2]);
  return out;
}
export const joinArgs = (args) => (args || []).map((a) => (!a || /\s/.test(a) ? `"${a}"` : a)).join(" ");
export const lines = (text) => String(text || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
