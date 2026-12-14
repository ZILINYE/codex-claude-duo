//! Duo desktop shell. All logic stays in duo-core (duo.py frozen with PyInstaller):
//! short calls go to one long-lived `duo-core serve` process; long jobs (run, apply,
//! resume, doctor) are child processes whose output is streamed to the page.
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::time::Duration;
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

/// The long-lived `duo-core serve` process: requests go out as JSON lines, replies come back by id,
/// and pushed events (run progress) are forwarded to the page as `core-event`.
struct CoreProc {
    child: Child,
    stdin: ChildStdin,
    pending: Pending,
}
type Pending = Arc<Mutex<HashMap<u64, mpsc::Sender<Result<Value, String>>>>>;
struct Core {
    proc: Mutex<Option<CoreProc>>,
    next: AtomicU64,
}

fn spawn_core(app: &AppHandle) -> Result<CoreProc, String> {
    let mut cmd = core(app)?;
    cmd.arg("serve").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    let mut child = cmd.spawn().map_err(|e| format!("无法启动 duo-core：{e}"))?;
    let stdin = child.stdin.take().ok_or("stdin 不可用")?;
    let stdout = child.stdout.take().ok_or("stdout 不可用")?;
    let pending: Pending = Arc::new(Mutex::new(HashMap::new()));
    let waiting = pending.clone();
    let app = app.clone();
    std::thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            let Ok(line) = line else { break };
            let Ok(msg) = serde_json::from_str::<Value>(&line) else { continue };
            if msg.get("event").is_some() {
                let _ = app.emit("core-event", msg);
            } else if let Some(id) = msg.get("id").and_then(Value::as_u64) {
                let reply = match msg.get("error") {
                    Some(e) => Err(e.as_str().unwrap_or("duo-core 执行失败").to_string()),
                    None => Ok(msg.get("result").cloned().unwrap_or(Value::Null)),
                };
                if let Some(tx) = waiting.lock().ok().and_then(|mut p| p.remove(&id)) {
                    let _ = tx.send(reply);
                }
            }
        }
        if let Ok(mut p) = waiting.lock() {
            for (_, tx) in p.drain() {
                let _ = tx.send(Err("duo-core 已退出，请重试。".into()));
            }
        }
        let _ = app.emit("core-exit", ());
    });
    Ok(CoreProc { child, stdin, pending })
}

/// One request to duo-core: `method` with JSON `params`; returns the result or the error text.
#[tauri::command]
async fn call(app: AppHandle, method: String, params: Option<Value>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<Core>();
        let id = state.next.fetch_add(1, Ordering::Relaxed);
        let (tx, rx) = mpsc::channel();
        {
            let mut guard = state.proc.lock().map_err(|e| e.to_string())?;
            let alive = guard.as_mut().map_or(false, |p| matches!(p.child.try_wait(), Ok(None)));
            if !alive {
                *guard = Some(spawn_core(&app)?);
            }
            let proc = guard.as_mut().ok_or("duo-core 不可用")?;
            proc.pending.lock().map_err(|e| e.to_string())?.insert(id, tx);
            let line = json!({ "id": id, "method": method, "params": params.unwrap_or_else(|| json!({})) }).to_string();
            if let Err(e) = writeln!(proc.stdin, "{line}").and_then(|_| proc.stdin.flush()) {
                *guard = None;
                return Err(format!("无法连接 duo-core：{e}"));
            }
        }
        rx.recv_timeout(Duration::from_secs(900)).map_err(|_| "duo-core 没有响应。".to_string())?
    })
    .await
    .map_err(|e| e.to_string())?
}

/// Open a GitHub page (PR, Actions, Releases) in the default browser.
#[tauri::command]
fn open_url(app: AppHandle, url: String) -> Result<(), String> {
    if !url.starts_with("https://github.com/") {
        return Err("只能打开 GitHub 页面".into());
    }
    app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())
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
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .manage(Running(Mutex::new(None)))
        .manage(Core { proc: Mutex::new(None), next: AtomicU64::new(1) })
        .invoke_handler(tauri::generate_handler![call, start, stop, busy, open_dir, open_url, state_dir, initial_project])
        .run(tauri::generate_context!())
        .expect("error while running Duo");
}
