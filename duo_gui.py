#!/usr/bin/env python3
"""Duo desktop window. tkinter from the standard library; no pip dependencies.

The window edits .duo/TASK.md and .duo/config.json, starts `duo.py run` as a child process,
and follows status.json / events.jsonl. Every decision about writing back stays in duo.py:
the window only starts the same commands you would type, and asks before `apply`.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import queue
import re
import signal
import subprocess as sp
import sys
import threading

import duo

HERE = Path(__file__).resolve().parent
DUO = HERE / "duo.py"
WIN = os.name == "nt"
ARG = re.compile(r'"([^"]*)"|(\S+)')

# ---------------------------------------------------------------- pure helpers (tested)

def split_args(text):
    """Split a command line: spaces separate, double quotes group. Backslashes are kept as-is."""
    return [m.group(1) if m.group(1) is not None else m.group(2) for m in ARG.finditer(text or "")]

def join_args(args):
    return " ".join(f'"{a}"' if not a or re.search(r"\s", a) else a for a in args or [])

def config_to_form(cfg):
    c = {**duo.DEFAULTS, "task_file": "TASK.md", **(cfg or {})}
    return dict(task_file=c["task_file"], only="\n".join(c["only"]), exclude="\n".join(c["exclude"]),
                mode="review" if c["review_only"] else "test", check=join_args(c["check"]),
                python=c["python"] or "", rounds=int(c["rounds"]), effort=c["effort"],
                codex_model=c["codex_model"] or "", claude_model=c["claude_model"],
                timeout=int(c["timeout"]), test_timeout=int(c["test_timeout"]))

def form_to_config(form):
    lines = lambda text: [x.strip() for x in str(text).splitlines() if x.strip()]
    review = form["mode"] == "review"
    check = None if review else (split_args(form["check"]) or None)
    return dict(task_file=str(form["task_file"]).strip() or "TASK.md", only=lines(form["only"]),
                exclude=lines(form["exclude"]), check=check, review_only=review,
                python=str(form["python"]).strip() or None, rounds=int(form["rounds"]),
                effort=str(form["effort"]), codex_model=str(form["codex_model"]).strip() or None,
                claude_model=str(form["claude_model"]).strip() or "sonnet",
                timeout=int(form["timeout"]), test_timeout=int(form["test_timeout"]))

def python_exe():
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file():
        return str(exe.with_name("python.exe"))
    return str(exe)

def run_argv(project=None, apply=False, action="run", run_id=None):
    argv = [python_exe(), "-B", str(DUO), action]
    if action == "run":
        argv.append(str(project))
        if apply:
            argv.append("--apply")
    elif run_id:
        argv.append(run_id)
    return argv

def latest_diff(run):
    """Lines of the newest round's diff, each with a colour tag."""
    found = sorted(run.glob("*-diff.json"), key=lambda p: int(p.name.split("-")[0]) if p.name.split("-")[0].isdigit() else 0)
    if not found:
        return []
    try:
        parts = duo.read(found[-1])
    except (OSError, ValueError):
        return []
    out = []
    for part in parts if isinstance(parts, list) else []:
        out.append((f"━━ {part.get('path')}{'  (新文件)' if part.get('new') else ''}\n", "head"))
        for line in part.get("diff") or []:
            line = line if line.endswith("\n") else line + "\n"
            tag = ("meta" if line.startswith(("+++", "---")) else "hunk" if line.startswith("@@")
                   else "add" if line.startswith("+") else "del" if line.startswith("-") else "")
            out.append((line, tag))
        out.append(("\n", ""))
    return out

def latest_review(run):
    found = sorted(run.glob("*-review.json"), key=lambda p: int(p.name.split("-")[0]) if p.name.split("-")[0].isdigit() else 0)
    try:
        return duo.read(found[-1]) if found else None
    except (OSError, ValueError):
        return None

class Tail:
    """Read only the complete new lines appended to a JSONL file since the last call."""
    def __init__(self, path):
        self.path, self.offset = Path(path), 0
    def read(self):
        try:
            with open(self.path, "rb") as f:
                f.seek(self.offset)
                data = f.read()
        except OSError:
            return []
        end = data.rfind(b"\n") + 1
        self.offset += end
        events = []
        for line in data[:end].splitlines():
            try:
                e = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(e, dict):
                events.append(e)
        return events

def quiet(fn, *args):
    """Call a duo.py function whose log() output is not needed (pythonw has no stdout)."""
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)

def settings_file():
    return duo.ROOT / "gui.json"

# ---------------------------------------------------------------- window

EVENT_LABEL = {**duo.KIND_LABEL, "phase": "阶段", "start": "开始"}
AGENTS = (("codex", "Codex · 实现"), ("check", "验收 · 沙盒测试"), ("claude", "Claude · 审查"))
PHASE_STEP = dict(start=0, implement=0, check=0.25, review=0.5, final=0.75)
COLORS = dict(codex="#0b7285", claude="#862e9c", check="#a15c00", duo="#1c5fb8",
              ok="#2b8a3e", bad="#c92a2a", wait="#868e96", busy="#1c5fb8")

def launch(project=None):
    """`duo gui`: on Windows reopen with pythonw so no console window stays behind."""
    if WIN and Path(sys.executable).name.lower() == "python.exe" and not os.environ.get("DUO_GUI_FOREGROUND"):
        pyw = Path(sys.executable).with_name("pythonw.exe")
        if pyw.is_file():
            sp.Popen([str(pyw), str(HERE / "duo_gui.py")] + ([str(project)] if project else []),
                     creationflags=sp.DETACHED_PROCESS | sp.CREATE_NEW_PROCESS_GROUP, close_fds=True)
            print("已打开 Duo 窗口。")
            return
    main(project)

def main(project=None):
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print("当前 Python 没有 tkinter。Windows 请用 python.org 的安装包（默认包含 tcl/tk）；Linux 安装 python3-tk。")
        sys.exit(2)
    if WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App(project).mainloop()

def App(project=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    class Window(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title("Duo · Codex + Claude Code")
            self.geometry("1120x780")
            self.minsize(940, 640)
            self.proc, self.lines, self.run_id, self.tail, self.job = None, queue.Queue(), None, None, ""
            self.project = None
            self.style_setup()
            self.build()
            last = project
            if not last:
                try:
                    last = duo.read(settings_file()).get("project")
                except Exception:
                    last = None
            if last and Path(last).is_dir():
                self.set_project(Path(last))
            else:
                self.notify("请先选择项目文件夹。")
            self.after(400, self.poll)

        # ---------- look
        def style_setup(self):
            st = ttk.Style(self)
            if "vista" not in st.theme_names():
                st.theme_use("clam")
            base = ("Microsoft YaHei UI", 10) if WIN else ("TkDefaultFont", 10)
            self.mono = ("Consolas", 10) if WIN else ("DejaVu Sans Mono", 10)
            self.option_add("*Font", base)
            st.configure("TNotebook.Tab", padding=(16, 6))
            st.configure("Accent.TButton", font=(base[0], 10, "bold"), padding=(14, 6))
            st.configure("Title.TLabel", font=(base[0], 11, "bold"))
            st.configure("Hint.TLabel", foreground="#6c757d")
            st.configure("Card.TLabelframe.Label", font=(base[0], 10, "bold"))

        def text(self, parent, height=10, mono=False, wrap="word"):
            frame = ttk.Frame(parent)
            t = tk.Text(frame, height=height, wrap=wrap, undo=True, relief="solid", borderwidth=1,
                        font=self.mono if mono else None, padx=8, pady=6)
            sb = ttk.Scrollbar(frame, command=t.yview)
            t.configure(yscrollcommand=sb.set)
            t.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            return frame, t

        # ---------- layout
        def build(self):
            top = ttk.Frame(self, padding=(12, 10, 12, 4))
            top.pack(fill="x")
            ttk.Label(top, text="项目", style="Title.TLabel").pack(side="left")
            self.project_var = tk.StringVar()
            e = ttk.Entry(top, textvariable=self.project_var)
            e.pack(side="left", fill="x", expand=True, padx=8)
            e.bind("<Return>", lambda _e: self.set_project(Path(self.project_var.get())))
            ttk.Button(top, text="浏览…", command=self.browse).pack(side="left")
            self.init_btn = ttk.Button(top, text="初始化项目", command=self.init_project)
            self.init_btn.pack(side="left", padx=(6, 0))
            ttk.Separator(top, orient="vertical").pack(side="left", fill="y", padx=10)
            self.env_label = ttk.Label(top, text="环境：未检查", style="Hint.TLabel")
            self.env_label.pack(side="left")
            ttk.Button(top, text="检查环境", command=self.doctor).pack(side="left", padx=(8, 0))
            login = ttk.Menubutton(top, text="登录")
            menu = tk.Menu(login, tearoff=0)
            menu.add_command(label="登录 Codex（ChatGPT）", command=lambda: self.login("codex"))
            menu.add_command(label="登录 Claude Code", command=lambda: self.login("claude"))
            login["menu"] = menu
            login.pack(side="left", padx=(6, 0))

            self.tabs = ttk.Notebook(self)
            self.tabs.pack(fill="both", expand=True, padx=12, pady=6)
            self.build_task()
            self.build_config()
            self.build_run()
            self.build_history()

            self.status = ttk.Label(self, text="", anchor="w", padding=(12, 2, 12, 6), style="Hint.TLabel")
            self.status.pack(fill="x")

        def build_task(self):
            f = ttk.Frame(self.tabs, padding=12)
            self.tabs.add(f, text="① 任务")
            ttk.Label(f, text="写清楚本阶段要交付什么、怎样算完成、哪些事不能做。一次只交付一项可验收的工作。",
                      style="Hint.TLabel").pack(anchor="w", pady=(0, 6))
            box, self.task_text = self.text(f, height=20)
            box.pack(fill="both", expand=True)
            bar = ttk.Frame(f)
            bar.pack(fill="x", pady=(8, 0))
            ttk.Button(bar, text="保存任务", style="Accent.TButton", command=self.save_task).pack(side="left")
            ttk.Button(bar, text="插入模板", command=self.task_template).pack(side="left", padx=8)
            ttk.Button(bar, text="下一步：配置 →", command=lambda: self.tabs.select(1)).pack(side="right")

        def build_config(self):
            f = ttk.Frame(self.tabs, padding=12)
            self.tabs.add(f, text="② 配置")
            self.v = {k: tk.StringVar() for k in ("check", "python", "effort", "codex_model", "claude_model", "task_file")}
            self.v["mode"] = tk.StringVar(value="test")
            self.v["rounds"] = tk.IntVar(value=3)
            self.v["timeout"] = tk.IntVar(value=1200)
            self.v["test_timeout"] = tk.IntVar(value=180)

            acc = ttk.Labelframe(f, text="验收方式", padding=10, style="Card.TLabelframe")
            acc.pack(fill="x")
            ttk.Radiobutton(acc, text="运行测试命令（推荐）", value="test", variable=self.v["mode"],
                            command=self.mode_changed).grid(row=0, column=0, sticky="w")
            ttk.Radiobutton(acc, text="仅审查，不跑测试（文档类任务，只能手动写回）", value="review",
                            variable=self.v["mode"], command=self.mode_changed).grid(row=0, column=1, columnspan=2, sticky="w")
            ttk.Label(acc, text="测试命令").grid(row=1, column=0, sticky="w", pady=(8, 0))
            self.check_entry = ttk.Entry(acc, textvariable=self.v["check"], font=self.mono)
            self.check_entry.grid(row=1, column=1, sticky="we", pady=(8, 0), padx=6)
            ttk.Button(acc, text="自动识别", command=self.detect).grid(row=1, column=2, pady=(8, 0))
            ttk.Label(acc, text="@python 表示下面的解释器；参数用空格分隔，含空格的参数加双引号。例：@python -B -m unittest discover -s tests -v",
                      style="Hint.TLabel").grid(row=2, column=1, columnspan=2, sticky="w")
            ttk.Label(acc, text="Python 解释器").grid(row=3, column=0, sticky="w", pady=(8, 0))
            ttk.Entry(acc, textvariable=self.v["python"]).grid(row=3, column=1, sticky="we", pady=(8, 0), padx=6)
            ttk.Button(acc, text="选择…", command=self.pick_python).grid(row=3, column=2, pady=(8, 0))
            ttk.Label(acc, text="留空使用运行 Duo 的 Python；项目有虚拟环境时可选 .venv 里的 python。相对路径按项目目录解析。",
                      style="Hint.TLabel").grid(row=4, column=1, columnspan=2, sticky="w")
            acc.columnconfigure(1, weight=1)

            scope = ttk.Labelframe(f, text="改动范围", padding=10, style="Card.TLabelframe")
            scope.pack(fill="x", pady=10)
            ttk.Label(scope, text="允许修改（每行一个相对路径，留空=整个项目）").grid(row=0, column=0, sticky="w")
            ttk.Label(scope, text="忽略（每行一个文件或目录名，任何层级生效）").grid(row=0, column=1, sticky="w", padx=(12, 0))
            b1, self.only_text = self.text(scope, height=4, mono=True, wrap="none")
            b2, self.exclude_text = self.text(scope, height=4, mono=True, wrap="none")
            b1.grid(row=1, column=0, sticky="nsew")
            b2.grid(row=1, column=1, sticky="nsew", padx=(12, 0))
            scope.columnconfigure(0, weight=1)
            scope.columnconfigure(1, weight=1)

            mdl = ttk.Labelframe(f, text="模型、轮次与超时", padding=10, style="Card.TLabelframe")
            mdl.pack(fill="x")
            ttk.Label(mdl, text="最多轮次").grid(row=0, column=0, sticky="w")
            ttk.Spinbox(mdl, from_=1, to=8, width=6, textvariable=self.v["rounds"]).grid(row=0, column=1, sticky="w", padx=6)
            ttk.Label(mdl, text="思考强度").grid(row=0, column=2, sticky="w", padx=(18, 0))
            ttk.Combobox(mdl, values=["low", "medium", "high"], state="readonly", width=10,
                         textvariable=self.v["effort"]).grid(row=0, column=3, sticky="w", padx=6)
            ttk.Label(mdl, text="Codex 模型").grid(row=1, column=0, sticky="w", pady=(8, 0))
            ttk.Entry(mdl, textvariable=self.v["codex_model"], width=24).grid(row=1, column=1, sticky="w", padx=6, pady=(8, 0))
            ttk.Label(mdl, text="留空=CLI 默认", style="Hint.TLabel").grid(row=1, column=2, sticky="w", padx=(18, 0), pady=(8, 0))
            ttk.Label(mdl, text="Claude 模型").grid(row=2, column=0, sticky="w", pady=(8, 0))
            ttk.Combobox(mdl, values=["sonnet", "opus", "haiku"], width=22,
                         textvariable=self.v["claude_model"]).grid(row=2, column=1, sticky="w", padx=6, pady=(8, 0))
            ttk.Label(mdl, text="单次模型调用超时（秒）").grid(row=3, column=0, sticky="w", pady=(8, 0))
            ttk.Spinbox(mdl, from_=60, to=7200, increment=60, width=8, textvariable=self.v["timeout"]).grid(row=3, column=1, sticky="w", padx=6, pady=(8, 0))
            ttk.Label(mdl, text="单次验收超时（秒）").grid(row=3, column=2, sticky="w", padx=(18, 0), pady=(8, 0))
            ttk.Spinbox(mdl, from_=10, to=3600, increment=10, width=8, textvariable=self.v["test_timeout"]).grid(row=3, column=3, sticky="w", padx=6, pady=(8, 0))

            bar = ttk.Frame(f)
            bar.pack(fill="x", pady=(10, 0))
            ttk.Button(bar, text="保存配置", style="Accent.TButton", command=self.save_config).pack(side="left")
            ttk.Button(bar, text="还原", command=self.load_project_files).pack(side="left", padx=8)
            ttk.Button(bar, text="下一步：运行 →", command=lambda: self.tabs.select(2)).pack(side="right")

        def build_run(self):
            f = ttk.Frame(self.tabs, padding=12)
            self.tabs.add(f, text="③ 运行")
            bar = ttk.Frame(f)
            bar.pack(fill="x")
            self.start_btn = ttk.Button(bar, text="▶  开始运行", style="Accent.TButton", command=self.start_run)
            self.start_btn.pack(side="left")
            self.stop_btn = ttk.Button(bar, text="■  停止", command=self.stop, state="disabled")
            self.stop_btn.pack(side="left", padx=8)
            self.apply_var = tk.BooleanVar(value=False)
            ttk.Checkbutton(bar, text="通过测试和审查后自动写回项目", variable=self.apply_var).pack(side="left", padx=8)
            self.run_label = ttk.Label(bar, text="", style="Hint.TLabel")
            self.run_label.pack(side="right")

            prog = ttk.Frame(f)
            prog.pack(fill="x", pady=(10, 4))
            self.phase_label = ttk.Label(prog, text="空闲", style="Title.TLabel", width=16)
            self.phase_label.pack(side="left")
            self.progress = ttk.Progressbar(prog, maximum=100)
            self.progress.pack(side="left", fill="x", expand=True, padx=8)
            self.elapsed_label = ttk.Label(prog, text="", style="Hint.TLabel", width=10)
            self.elapsed_label.pack(side="left")

            cards = ttk.Frame(f)
            cards.pack(fill="x", pady=6)
            self.cards = {}
            for col, (key, title) in enumerate(AGENTS):
                lf = ttk.Labelframe(cards, text=title, padding=10, style="Card.TLabelframe")
                lf.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
                cards.columnconfigure(col, weight=1)
                state = ttk.Label(lf, text="● 空闲", foreground=COLORS["wait"], anchor="w")
                state.pack(fill="x")
                action = ttk.Label(lf, text="", wraplength=300, style="Hint.TLabel")
                action.pack(fill="x", pady=(4, 0))
                tokens = ttk.Label(lf, text="", font=self.mono)
                tokens.pack(fill="x", pady=(4, 0))
                self.cards[key] = (state, action, tokens)

            pane = ttk.Panedwindow(f, orient="vertical")
            pane.pack(fill="both", expand=True, pady=(6, 0))
            ev = ttk.Frame(pane)
            self.events = ttk.Treeview(ev, columns=("t", "agent", "kind", "summary"), show="headings", height=10)
            for col, title, w in (("t", "时间", 80), ("agent", "角色", 70), ("kind", "类型", 70), ("summary", "内容", 700)):
                self.events.heading(col, text=title, anchor="w")
                self.events.column(col, width=w, stretch=col == "summary", anchor="w")
            for k in ("codex", "claude", "check", "duo"):
                self.events.tag_configure(k, foreground=COLORS[k])
            self.events.tag_configure("error", foreground=COLORS["bad"])
            sb = ttk.Scrollbar(ev, command=self.events.yview)
            self.events.configure(yscrollcommand=sb.set)
            self.events.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            pane.add(ev, weight=3)
            out, self.output = self.text(pane, height=8, mono=True, wrap="none")
            self.output.configure(background="#1e1e1e", foreground="#d4d4d4", insertbackground="#d4d4d4")
            pane.add(out, weight=2)

        def build_history(self):
            f = ttk.Frame(self.tabs, padding=12)
            self.tabs.add(f, text="④ 历史与写回")
            bar = ttk.Frame(f)
            bar.pack(fill="x")
            self.only_mine = tk.BooleanVar(value=True)
            ttk.Checkbutton(bar, text="只看当前项目", variable=self.only_mine, command=self.refresh_history).pack(side="left")
            ttk.Button(bar, text="刷新", command=self.refresh_history).pack(side="left", padx=8)
            self.open_btn = ttk.Button(bar, text="打开运行目录", command=self.open_run, state="disabled")
            self.open_btn.pack(side="right")
            self.resume_btn = ttk.Button(bar, text="续审", command=self.resume, state="disabled")
            self.resume_btn.pack(side="right", padx=8)
            self.apply_btn = ttk.Button(bar, text="写回项目…", style="Accent.TButton", command=self.apply, state="disabled")
            self.apply_btn.pack(side="right")

            pane = ttk.Panedwindow(f, orient="vertical")
            pane.pack(fill="both", expand=True, pady=(8, 0))
            top = ttk.Frame(pane)
            self.runs = ttk.Treeview(top, columns=("id", "state", "round", "tokens", "project"), show="headings", height=8)
            for col, title, w in (("id", "运行 ID", 200), ("state", "状态", 150), ("round", "轮次", 60),
                                  ("tokens", "Token（Codex / Claude）", 220), ("project", "项目", 400)):
                self.runs.heading(col, text=title, anchor="w")
                self.runs.column(col, width=w, stretch=col == "project", anchor="w")
            self.runs.tag_configure("ok", foreground=COLORS["ok"])
            self.runs.tag_configure("bad", foreground=COLORS["bad"])
            self.runs.tag_configure("busy", foreground=COLORS["busy"])
            self.runs.bind("<<TreeviewSelect>>", lambda _e: self.show_run())
            sb = ttk.Scrollbar(top, command=self.runs.yview)
            self.runs.configure(yscrollcommand=sb.set)
            self.runs.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            pane.add(top, weight=2)
            box, self.detail = self.text(pane, height=14, mono=True, wrap="none")
            for tag, color in (("add", "#2b8a3e"), ("del", "#c92a2a"), ("hunk", "#1c5fb8"), ("meta", "#868e96")):
                self.detail.tag_configure(tag, foreground=color)
            self.detail.tag_configure("head", font=(self.mono[0], 10, "bold"), spacing1=6)
            self.detail.tag_configure("title", font=(self.mono[0], 11, "bold"), spacing1=4, spacing3=4)
            pane.add(box, weight=3)

        # ---------- project
        def notify(self, msg):
            self.status.configure(text=msg)

        def browse(self):
            d = filedialog.askdirectory(title="选择项目文件夹", initialdir=self.project_var.get() or str(Path.home()))
            if d:
                self.set_project(Path(d))

        def set_project(self, path):
            path = path.expanduser().resolve()
            if not path.is_dir():
                messagebox.showerror("Duo", f"文件夹不存在：\n{path}")
                return
            try:
                duo.check_project(path)
            except duo.Stop as ex:
                messagebox.showerror("Duo", str(ex))
                return
            self.project = path
            self.project_var.set(str(path))
            try:
                duo.ROOT.mkdir(parents=True, exist_ok=True)
                duo.save(settings_file(), {"project": str(path)})
            except OSError:
                pass
            self.load_project_files()
            self.refresh_history()

        def duo_dir(self):
            return self.project / ".duo" if self.project else None

        def load_project_files(self):
            if not self.project:
                return
            has = (self.duo_dir() / "config.json").is_file()
            self.init_btn.configure(state="disabled" if has else "normal")
            try:
                cfg = duo.read(self.duo_dir() / "config.json") if has else {}
                if not isinstance(cfg, dict):
                    raise ValueError
            except (OSError, ValueError):
                messagebox.showwarning("Duo", "config.json 无法读取，已显示默认值。保存时会覆盖。")
                cfg = {}
            form = config_to_form({k: v for k, v in cfg.items() if k in duo.CONFIG})
            for k, var in self.v.items():
                var.set(form[k])
            for widget, key in ((self.only_text, "only"), (self.exclude_text, "exclude")):
                widget.delete("1.0", "end")
                widget.insert("1.0", form[key])
            self.mode_changed()
            task = self.duo_dir() / form["task_file"]
            self.task_text.delete("1.0", "end")
            if task.is_file():
                self.task_text.insert("1.0", task.read_text(encoding="utf-8-sig"))
            self.task_text.edit_modified(False)
            self.notify(f"已载入 {self.project}" if has else "这个项目还没有初始化。点击「初始化项目」生成配置和任务模板。")

        def init_project(self):
            if not self.project:
                return self.browse()
            try:
                quiet(duo.init_project, self.project)
            except duo.Stop as ex:
                messagebox.showerror("Duo", str(ex))
                return
            self.load_project_files()
            self.notify("已初始化。先在「任务」页写清楚目标，再到「配置」页核对测试命令。")
            self.tabs.select(0)

        def require_project(self):
            if not self.project:
                messagebox.showinfo("Duo", "请先选择项目文件夹。")
                return False
            if not (self.duo_dir() / "config.json").is_file():
                if messagebox.askyesno("Duo", "这个项目还没有初始化，现在初始化吗？"):
                    self.init_project()
                return (self.duo_dir() / "config.json").is_file()
            return True

        # ---------- task & config
        def task_template(self):
            tpl = HERE / "TASK.md"
            if tpl.is_file() and (not self.task_text.get("1.0", "end").strip() or
                                  messagebox.askyesno("Duo", "用模板替换当前内容？")):
                self.task_text.delete("1.0", "end")
                self.task_text.insert("1.0", tpl.read_text(encoding="utf-8"))

        def save_task(self, silent=False):
            if not self.require_project():
                return False
            text = self.task_text.get("1.0", "end").rstrip() + "\n"
            if not text.strip():
                messagebox.showwarning("Duo", "任务内容为空。")
                return False
            path = self.duo_dir() / (self.v["task_file"].get().strip() or "TASK.md")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            self.task_text.edit_modified(False)
            if not silent:
                self.notify(f"任务已保存：{path}")
            return True

        def mode_changed(self):
            self.check_entry.configure(state="normal" if self.v["mode"].get() == "test" else "disabled")

        def detect(self):
            if not self.project:
                return
            found = duo.detect(self.project)
            if found:
                self.v["check"].set(join_args(found))
                self.notify("已识别测试命令，请确认后保存。")
            else:
                messagebox.showinfo("Duo", "没有识别到 pytest、unittest 或 npm test。请手动填写测试命令。")

        def pick_python(self):
            types = [("Python", "python.exe")] if WIN else []
            p = filedialog.askopenfilename(title="选择 Python 解释器", initialdir=str(self.project or Path.home()),
                                           filetypes=types + [("所有文件", "*")])
            if p:
                try:
                    p = Path(p).relative_to(self.project).as_posix() if self.project else p
                except ValueError:
                    pass
                self.v["python"].set(str(p))

        def form(self):
            form = {k: var.get() for k, var in self.v.items()}
            form["only"] = self.only_text.get("1.0", "end")
            form["exclude"] = self.exclude_text.get("1.0", "end")
            return form

        def save_config(self, silent=False):
            if not self.require_project():
                return False
            try:
                cfg = form_to_config(self.form())
                duo.validate_config(self.project, cfg)
                if cfg["check"] is None and not cfg["review_only"]:
                    raise duo.Stop("请填写测试命令，或选择「仅审查」。")
            except (ValueError, duo.Stop, tk.TclError) as ex:
                messagebox.showerror("Duo · 配置有误", str(ex) or "数值格式不正确。")
                return False
            path = self.duo_dir() / "config.json"
            try:
                old = duo.read(path)
                cfg.update({k: v for k, v in old.items() if k not in cfg}) if isinstance(old, dict) else None
            except (OSError, ValueError):
                pass
            duo.save(path, cfg)
            if not silent:
                self.notify(f"配置已保存：{path}")
            return True

        # ---------- processes
        def spawn(self, argv, job):
            if self.proc:
                messagebox.showinfo("Duo", "已有任务在运行，请先等待或停止。")
                return False
            env = dict(os.environ, NO_COLOR="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8", DUO_GUI_FOREGROUND="1")
            opts = ({"creationflags": sp.CREATE_NO_WINDOW | sp.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True})
            try:
                self.proc = sp.Popen(argv, cwd=str(HERE), env=env, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, **opts)
            except OSError as ex:
                messagebox.showerror("Duo", f"无法启动：{ex}")
                return False
            self.job = job
            self.output.delete("1.0", "end")
            self.say("$ duo " + " ".join(argv[3:]) + "\n")
            threading.Thread(target=self.pump, args=(self.proc,), daemon=True).start()
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal" if job in ("run", "resume") else "disabled")
            return True

        def pump(self, proc):
            for raw in iter(proc.stdout.readline, b""):
                self.lines.put(raw.decode("utf-8", "replace"))
            proc.wait()
            self.lines.put(None)

        def say(self, text):
            self.output.insert("end", text)
            self.output.see("end")

        def start_run(self):
            if not self.require_project():
                return
            if not (self.save_task(silent=True) and self.save_config(silent=True)):
                return
            self.reset_live()
            if self.spawn(run_argv(self.project, apply=self.apply_var.get()), "run"):
                self.notify("运行中。可以切换到其他页签，进度会继续更新。")

        def stop(self):
            if not self.proc or not messagebox.askyesno("Duo", "停止当前运行？已完成的副本会保留，不会写回。"):
                return
            if WIN:
                sp.run(["taskkill.exe", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True,
                       creationflags=sp.CREATE_NO_WINDOW)
            else:
                try:
                    os.killpg(self.proc.pid, signal.SIGINT)
                except (ProcessLookupError, PermissionError):
                    pass
            self.notify("正在停止…")

        def doctor(self):
            self.env_label.configure(text="环境：检查中…")
            if self.spawn(run_argv(action="doctor"), "doctor"):
                self.tabs.select(2)

        def login(self, cli):
            if WIN:
                sp.Popen([python_exe(), "-B", str(DUO), "login", cli], cwd=str(HERE), creationflags=sp.CREATE_NEW_CONSOLE)
                self.notify(f"已在新窗口打开 {cli} 登录。完成后点「检查环境」。")
            else:
                messagebox.showinfo("Duo", f"请在终端运行：\n\nduo login {cli}\n\n完成后点「检查环境」。")

        # ---------- live updates
        def reset_live(self):
            self.run_id, self.tail = None, None
            self.events.delete(*self.events.get_children())
            self.progress.configure(value=0)
            self.phase_label.configure(text="准备中")
            self.elapsed_label.configure(text="")
            self.run_label.configure(text="")
            for state, action, tokens in self.cards.values():
                state.configure(text="● 等待", foreground=COLORS["wait"])
                action.configure(text="")
                tokens.configure(text="")

        def poll(self):
            try:
                while True:
                    line = self.lines.get_nowait()
                    if line is None:
                        self.finished()
                        break
                    self.say(line)
                    if self.job == "run" and not self.run_id:
                        m = re.search(r"运行 (" + duo.RUNID.pattern + ")", line)
                        if m:
                            self.run_id = m.group(1)
                            self.tail = Tail(duo.ROOT / "runs" / self.run_id / "events.jsonl")
                            self.run_label.configure(text="运行 ID " + self.run_id)
                    if self.job == "doctor" and "环境就绪" in line:
                        self.env_label.configure(text="环境：✓ 就绪", foreground=COLORS["ok"])
            except queue.Empty:
                pass
            if self.run_id:
                self.update_live()
            self.after(400, self.poll)

        def update_live(self):
            run = duo.ROOT / "runs" / self.run_id
            for e in self.tail.read() if self.tail else []:
                tag = "error" if e.get("kind") == "error" else e.get("agent", "")
                kind = EVENT_LABEL.get(e.get("kind"), e.get("kind", ""))
                self.events.insert("", "end", values=(str(e.get("t", ""))[11:19], e.get("agent", ""), kind, e.get("summary", "")), tags=(tag,))
                kids = self.events.get_children()
                if len(kids) > 800:
                    self.events.delete(kids[0])
                self.events.see(self.events.get_children()[-1])
            try:
                st = duo.read(run / "status.json")
            except (OSError, ValueError):
                return
            rounds, rnd, phase, running = st.get("rounds") or 1, st.get("round") or 0, st.get("phase"), st.get("state") == "running"
            done = st.get("state") in ("passed", "reviewed_only")
            value = 100 if done else max(0, ((max(rnd, 1) - 1) + PHASE_STEP.get(phase, 0)) / rounds * 100)
            self.progress.configure(value=value)
            name = duo.PHASES.get(phase, phase or "")
            self.phase_label.configure(text=f"{name} {rnd}/{rounds}" if running else
                                       ("✓ 通过" if done else "✗ " + (name or "停止")))
            if "elapsed" in st:
                self.elapsed_label.configure(text=duo.took(st["elapsed"]))
            tok = st.get("tokens") or {}
            cx, cl = tok.get("codex") or {}, tok.get("claude") or {}
            for key, (state, action, tokens) in self.cards.items():
                active = running and st.get("agent") == key
                if active:
                    state.configure(text="● 工作中", foreground=COLORS["busy"])
                    action.configure(text=st.get("action", ""))
                elif not running:
                    state.configure(text="● 完成" if done else "● 已停止", foreground=COLORS["ok"] if done else COLORS["bad"])
                elif str(state.cget("text")) == "● 工作中":
                    state.configure(text="● 等待", foreground=COLORS["wait"])
            self.cards["codex"][2].configure(text=f"输入 {cx.get('input', 0):,}  缓存 {cx.get('cached', 0):,}\n输出 {cx.get('output', 0):,}")
            self.cards["claude"][2].configure(text=f"输入 {cl.get('input', 0):,}  输出 {cl.get('output', 0):,}\n费用 ${cl.get('cost_usd', 0):.4f}")
            if not running and st.get("reason"):
                self.cards["check"][1].configure(text="")
                self.notify("停止原因：" + st["reason"])

        def finished(self):
            proc, job = self.proc, self.job
            self.proc, self.job = None, ""
            rc = proc.returncode if proc else None
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            if self.run_id:
                self.update_live()
            self.refresh_history()
            if job == "doctor":
                if rc != 0:
                    self.env_label.configure(text="环境：✗ 有问题，见下方输出", foreground=COLORS["bad"])
                return
            if job == "run":
                if rc == 0:
                    msg = "已通过测试和审查，并已写回项目。" if self.apply_var.get() else "已通过测试和审查。到「历史与写回」页查看差异，确认后写回。"
                    self.notify(msg)
                    if messagebox.showinfo("Duo · 完成", msg) and not self.apply_var.get():
                        self.tabs.select(3)
                else:
                    self.notify("运行未通过或已停止，详情见输出和「历史与写回」页。")
            elif job in ("apply", "resume"):
                self.notify(("完成。" if rc == 0 else "未完成，见「运行」页输出。"))
                if rc == 0 and job == "apply":
                    messagebox.showinfo("Duo", "已写回项目。工具不会提交 Git，请自行检查后提交。")

        # ---------- history
        def refresh_history(self):
            selected = self.runs.selection()
            self.runs.delete(*self.runs.get_children())
            for run in reversed(duo.run_dirs()[-200:]):
                info = duo.run_summary(run)
                if self.only_mine.get() and self.project and info["project"] != str(self.project):
                    continue
                tok = info["tokens"] or {}
                cx, cl = tok.get("codex") or {}, tok.get("claude") or {}
                tokens = f"{cx.get('input', 0)+cx.get('output', 0):,} / {cl.get('input', 0)+cl.get('output', 0):,}" if tok else "-"
                tag = "ok" if info["applied"] or info["approved"] else "busy" if info["state"].startswith("运行中") else "bad"
                rounds = f"{info['round']}/{info['rounds']}" if info["rounds"] else str(info["round"] or "-")
                self.runs.insert("", "end", iid=info["id"], values=(info["id"], info["state"], rounds, tokens, info["project"]), tags=(tag,))
            if selected and self.runs.exists(selected[0]):
                self.runs.selection_set(selected[0])
            else:
                self.show_run()

        def selected_run(self):
            sel = self.runs.selection()
            return duo.ROOT / "runs" / sel[0] if sel else None

        def show_run(self):
            run = self.selected_run()
            self.detail.delete("1.0", "end")
            for b in (self.apply_btn, self.resume_btn, self.open_btn):
                b.configure(state="disabled")
            if not run:
                self.detail.insert("end", "选择上方的一次运行，查看审查意见和差异。", "meta")
                return
            info = duo.run_summary(run)
            self.open_btn.configure(state="normal")
            if info["approved"] and not info["applied"]:
                self.apply_btn.configure(state="normal")
            if info["resumable"]:
                self.resume_btn.configure(state="normal")
            self.detail.insert("end", f"{info['id']}  ·  {info['state']}\n", "title")
            if info["reason"]:
                self.detail.insert("end", f"原因：{info['reason']}\n", "del")
            if info["files"]:
                self.detail.insert("end", "改动文件：" + "、".join(info["files"]) + "\n")
            review = latest_review(run)
            if review:
                self.detail.insert("end", f"\nClaude 审查：{'批准' if review.get('status') == 'approved' else '要求修复'}\n", "title")
                for x in review.get("findings") or []:
                    self.detail.insert("end", f"  ✗ {x}\n", "del")
                for x in review.get("notes") or []:
                    self.detail.insert("end", f"  · {x}\n", "meta")
            lines = latest_diff(run)
            if lines:
                self.detail.insert("end", "\n差异\n", "title")
                for text, tag in lines:
                    self.detail.insert("end", text, tag or ())

        def apply(self):
            run = self.selected_run()
            if not run:
                return
            info = duo.run_summary(run)
            files = "\n".join("  • " + f for f in info["files"][:30]) + ("\n  …" if len(info["files"]) > 30 else "")
            if messagebox.askyesno("Duo · 确认写回",
                                   f"把 {len(info['files'])} 个文件写回到：\n{info['project']}\n\n{files}\n\n"
                                   "写回前会再次核对项目文件；原项目有变化时会拒绝。不会提交 Git。\n\n确定写回？", icon="warning"):
                if self.spawn(run_argv(action="apply", run_id=run.name), "apply"):
                    self.tabs.select(2)

        def resume(self):
            run = self.selected_run()
            if run and messagebox.askyesno("Duo", "重新测试并续审这次运行？续审完成后仍需手动写回。"):
                self.reset_live()
                if self.spawn(run_argv(action="resume", run_id=run.name), "resume"):
                    self.run_id, self.tail = run.name, Tail(run / "events.jsonl")
                    self.tail.read()
                    self.tabs.select(2)

        def open_run(self):
            run = self.selected_run()
            if not run:
                return
            if WIN:
                os.startfile(str(run))  # noqa: S606 - opens Explorer on the user's own folder
            else:
                sp.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(run)])

    return Window()

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
