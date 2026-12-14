# Duo 桌面版 · Desktop app

中文 | [English](#english)

Duo 桌面版是 Tauri 2 窗口加上打包好的 duo-core（不需要安装 Python）。所有逻辑仍在 duo-core 里：界面通过 `duo-core api …` 读写配置和运行记录，通过子进程启动运行、写回和续审。是否允许写回仍由 duo-core 判断；界面里的写回需要你在确认框里再确认一次。

## 安装

在 [Releases](https://github.com/ZILINYE/codex-claude-duo/releases) 下载对应平台的安装包：Windows 用 `.exe` 安装程序，macOS 用 `.dmg`，Linux 用 `.AppImage` 或 `.deb`。安装包目前没有代码签名：Windows 可能弹出 SmartScreen 提示，点「更多信息 → 仍要运行」；macOS 首次打开时请右键选择「打开」。

第一次使用前仍需安装并登录 Codex 和 Claude Code，可在终端运行 `duo-core setup --login`，或安装 Python 版后运行 `duo setup --login`。

## 使用

1. 选择项目文件夹。还没有配置时点「初始化项目」。
2. 在「任务」里写清楚本阶段要交付什么。
3. 在「配置」里核对测试命令、允许修改的路径、两边的模型和轮次。
4. 在「运行」里点「开始运行」。上方的接力条显示每一轮的实现、验收、审查和复测；下方两栏分别是 Codex 和 Claude 的实时动作与用量。
5. 在「历史与写回」里查看审查意见和改动，确认后写回。Duo 不会提交 Git。

也可以在命令行带上项目路径启动，窗口会直接打开这个项目。

## 开发

需要 Python 3.10+、Node.js 22、Rust，Linux 另需 WebKitGTK 开发包。

```sh
python -m pip install pyinstaller
python packaging/build_core.py      # 生成 dist/duo-core，安装包会带上它
cd desktop
npm ci
npx tauri dev                       # 开发运行；正式构建用 npx tauri build
```

没有 `dist/duo-core` 时，开发运行会退回仓库里的 `duo.py`。也可以用环境变量 `DUO_CORE` 指定 duo-core 的路径。CI（`.github/workflows/desktop.yml`）会在三个平台构建安装包，推送 `v*` 标签时发布到 Releases。

---

<a id="english"></a>

## English

Duo desktop is a Tauri 2 window around a bundled duo-core (no Python needed). All logic stays in duo-core: the window reads and writes settings and run records through `duo-core api …` and starts runs, write-backs and resumed reviews as child processes. Whether work may be written back is still decided by duo-core; writing back from the window asks you to confirm first. The interface text is in Chinese.

**Install** from [Releases](https://github.com/ZILINYE/codex-claude-duo/releases): the `.exe` installer on Windows, `.dmg` on macOS, `.AppImage` or `.deb` on Linux. Builds are not code-signed yet: on Windows choose "More info → Run anyway" in SmartScreen; on macOS right-click the app and choose Open the first time. You still need Codex and Claude Code installed and signed in; run `duo-core setup --login` once in a terminal.

**Use**: pick a project folder (initialize it if needed), write the task, check the settings, start a run and watch the relay bar and the two live lanes, then review the diff in History and write back. Duo never commits to Git. You can also pass a project folder on the command line to open it directly.

**Develop**: Python 3.10+, Node.js 22, Rust, and WebKitGTK headers on Linux. Run `python packaging/build_core.py`, then in `desktop/` run `npm ci` and `npx tauri dev` (or `npx tauri build`). Without `dist/duo-core` the dev build falls back to `duo.py`; `DUO_CORE` overrides the path. CI builds installers on all three platforms and attaches them to Releases on `v*` tags.
