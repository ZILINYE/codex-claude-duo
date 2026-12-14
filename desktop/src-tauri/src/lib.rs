//! Duo desktop shell. All logic stays in duo-core (duo.py frozen with PyInstaller):
//! short calls go through `duo-core api ...` and return one JSON line; long jobs
//! (run, apply, resume, doctor) are child processes whose output is streamed to the page.
use serde_json::Value;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_opener::OpenerExt;

#[cfg(windows)]
use std::os::windows::process::CommandExt;
#[cfg(unix)]
use std::os::unix::process::CommandExt as UnixCommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const EXE: &str = if cfg!(windows) { "duo-core.exe" } else { "duo-core" };

/// PID of the running long job, if any. Only one at a time.
struct Running(Mutex<Option<u32>>);

/// How to start duo-core: the DUO_CORE override, the bundled copy, or duo.py in a checkout (development).
fn core(app: &AppHandle) -> Result<Command, String> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(p) = std::env::var("DUO_CORE") {
        candidates.push(PathBuf::from(p));
    }
    if let Ok(dir) = app.path().resource_dir() {
        candidates.push(dir.join("duo-core").join(EXE));
    }
    let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    candidates.push(repo.join("dist").join("duo-core").join(EXE));
    candidates.push(repo.join("duo.py"));
    let found = candidates.into_iter().find(|p| p.is_file()).ok_or("找不到 duo-core。请重新安装 Duo。")?;
    let mut cmd = if found.extension().map_or(false, |e| e == "py") {
        let python = if cfg!(windows) { "python" } else { "python3" };
        let mut c = Command::new(python);
        c.arg("-B").arg(&found);
        c
    } else {
        Command::new(&found)
    };
    cmd.env("NO_COLOR", "1").env("PYTHONUTF8", "1").env("PYTHONIOENCODING", "utf-8");
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    Ok(cmd)
}

/// `duo-core api <args>` with optional stdin; returns the parsed JSON, or the error text.
#[tauri::command]
async fn api(app: AppHandle, args: Vec<String>, input: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut cmd = core(&app)?;
        cmd.arg("api").args(&args).stdout(Stdio::piped()).stderr(Stdio::piped());
        cmd.stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() });
        let mut child = cmd.spawn().map_err(|e| format!("无法启动 duo-core：{e}"))?;
        if let Some(text) = input {
            let mut stdin = child.stdin.take().ok_or("stdin 不可用")?;
            stdin.write_all(text.as_bytes()).map_err(|e| e.to_string())?;
        }
        let out = child.wait_with_output().map_err(|e| e.to_string())?;
        let stdout = String::from_utf8_lossy(&out.stdout);
        let line = stdout.lines().rev().find(|l| !l.trim().is_empty()).unwrap_or("");
        let value: Value = serde_json::from_str(line).map_err(|_| {
            format!("duo-core 返回了无法解析的内容：{}{}", stdout.trim(), String::from_utf8_lossy(&out.stderr).trim())
        })?;
        if !out.status.success() {
            return Err(value.get("error").and_then(Value::as_str).unwrap_or("duo-core 执行失败").to_string());
        }
        Ok(value)
    })
    .await
    .map_err(|e| e.to_string())?
}

fn pump<R: Read + Send + 'static>(app: AppHandle, reader: R) -> std::thread::JoinHandle<()> {
    std::thread::spawn(move || {
        let mut reader = BufReader::new(reader);
        let mut buf = Vec::new();
        while reader.read_until(b'\n', &mut buf).map_or(false, |n| n > 0) {
            let line = String::from_utf8_lossy(&buf).trim_end_matches(['\r', '\n']).to_string();
            let _ = app.emit("duo-output", line);
            buf.clear();
        }
    })
}

/// Start a long job (`run <project> [--apply]`, `apply <id>`, `resume <id>`, `doctor`).
/// Emits `duo-output` for each line and `duo-exit` with the exit code.
#[tauri::command]
fn start(app: AppHandle, state: State<Running>, args: Vec<String>) -> Result<u32, String> {
    let allowed = ["run", "apply", "resume", "doctor", "demo"];
    if !args.first().map_or(false, |a| allowed.contains(&a.as_str())) {
        return Err("不支持的命令".into());
    }
    let mut running = state.0.lock().map_err(|e| e.to_string())?;
    if running.is_some() {
        return Err("已有任务在运行，请等待或先停止。".into());
    }
    let mut cmd = core(&app)?;
    cmd.args(&args).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(unix)]
    cmd.process_group(0);
    let mut child = cmd.spawn().map_err(|e| format!("无法启动 duo-core：{e}"))?;
    let pid = child.id();
    *running = Some(pid);
    let err = pump(app.clone(), child.stderr.take().ok_or("stderr 不可用")?);
    let out = pump(app.clone(), child.stdout.take().ok_or("stdout 不可用")?);
    std::thread::spawn(move || {
        let _ = out.join();
        let _ = err.join();
        let code = child.wait().ok().and_then(|s| s.code());
        if let Some(st) = app.try_state::<Running>() {
            if let Ok(mut r) = st.0.lock() {
                *r = None;
            }
        }
        let _ = app.emit("duo-exit", code);
    });
    Ok(pid)
}

/// Stop the running job and its children (Codex, Claude, tests).
#[tauri::command]
fn stop(state: State<Running>) -> Result<(), String> {
    let pid = state.0.lock().map_err(|e| e.to_string())?.ok_or("没有运行中的任务")?;
    #[cfg(windows)]
    let status = Command::new("taskkill").args(["/F", "/T", "/PID", &pid.to_string()]).creation_flags(CREATE_NO_WINDOW).status();
    #[cfg(unix)]
    let status = Command::new("kill").args(["-INT", "--", &format!("-{pid}")]).status();
    status.map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
fn busy(state: State<Running>) -> bool {
    state.0.lock().map(|r| r.is_some()).unwrap_or(false)
}

/// Open a run folder or project folder in the system file manager.
#[tauri::command]
fn open_dir(app: AppHandle, path: String) -> Result<(), String> {
    if !PathBuf::from(&path).is_dir() {
        return Err(format!("文件夹不存在：{path}"));
    }
    app.opener().open_path(path, None::<&str>).map_err(|e| e.to_string())
}

/// Where duo-core keeps runs: DUO_HOME or ~/.atlas-duo.
#[tauri::command]
fn state_dir(app: AppHandle) -> Result<String, String> {
    if let Ok(p) = std::env::var("DUO_HOME") {
        return Ok(p);
    }
    let home = app.path().home_dir().map_err(|e| e.to_string())?;
    Ok(home.join(".atlas-duo").to_string_lossy().into_owned())
}

/// A project folder given on the command line (`duo-desktop <folder>`), opened at start.
#[tauri::command]
fn initial_project() -> Option<String> {
    std::env::args().skip(1).find(|a| !a.starts_with('-') && PathBuf::from(a).is_dir())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Running(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![api, start, stop, busy, open_dir, state_dir, initial_project])
        .run(tauri::generate_context!())
        .expect("error while running Duo");
}
