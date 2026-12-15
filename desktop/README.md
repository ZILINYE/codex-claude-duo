# Duo 桌面版 · Desktop app

中文 | [English](#english)

Duo 桌面版是 Tauri 2 窗口加上打包好的 duo-core（不需要安装 Python）。所有逻辑仍在 duo-core 里：

- 窗口启动一个常驻的 `duo-core serve` 进程，通过它读写配置、Agent 配置档、项目列表和运行记录。
- 运行时，`duo-core serve` 把每个进度事件实时推给窗口。
- 运行、写回和续审由子进程完成。
- 是否允许写回仍由 duo-core 判断。在窗口里写回、发布版本前，都会先弹出确认框。

## 安装与更新

在 [Releases](https://github.com/ZILINYE/codex-claude-duo/releases) 下载对应平台的安装包：

- Windows：`.exe` 安装程序
- macOS：`.dmg`
- Linux：`.AppImage` 或 `.deb`

安装包目前没有代码签名。Windows 可能弹出 SmartScreen 提示，点「更多信息 → 仍要运行」。macOS 的安装包只有临时签名（ad-hoc），首次打开时请右键选择「打开」；如果提示「已损坏」，在终端运行 `xattr -dr com.apple.quarantine /Applications/Duo.app`。

从 2.0 起，应用内可以直接更新，不用重新下载安装包：

- 启动时会自动检查新版本，也可以在「设置」里手动检查。
- 更新包来自 GitHub Releases 的 `latest.json`，安装前会校验签名。
- `.deb` 安装的版本不支持应用内更新，请改用 AppImage，或手动下载新版本。

第一次使用前仍需安装并登录 Codex 和 Claude Code。可以在终端运行 `duo-core setup --login`，或安装 Python 版后运行 `duo setup --login`。

## 使用

左侧栏顶部可以切换最近打开的项目，或打开新的文件夹。

| 页面 | 做什么 |
|---|---|
| 需求 | 默认打开此页。与 Claude 对话，点选问题逐条回答。确认规格卡后可以写入任务，或写入并开始运行。继续追问并再次确认会覆盖原任务。 |
| 任务 | 编写任务（`.duo/TASK.md`）和项目记忆（`.duo/MEMORY.md`）。项目记忆每一轮都会发给两个 agent 作为背景，最多 8000 字节。 |
| 运行 | 显示 Codex 与 Claude 的「双星」轨道：正在工作的一方会亮起光环，交接时有一束光从一方飞向另一方，通过时两个圆环合成一个。下方是每一轮的阶段条和两侧的实时动作。 |
| 历史 | 查看审查意见和差异，确认后写回，也可以续审中断的运行。 |
| 版本迭代 | 处理 Git 项目：新建开发分支、提交并推送写回的文件、创建 Pull Request、发布版本（读取版本号，打标签并推送）。 |
| 项目配置 | 设置实现方和审查方、测试命令、可修改的路径、轮次与超时、基准分支和发版规则。 |
| Agent | 管理 Agent 配置档。每个配置档包含命令行工具、模型和推理强度，保存在本机，所有项目共用。 |
| 设置 | 检查更新、检查环境、打开本地数据目录。 |

创建 PR 时会使用本机的 `gh` 命令。没有安装 `gh` 时，会在浏览器里打开 GitHub 的创建页面。推送使用本机 Git 已有的登录信息。

## 用 Duo 迭代 Duo 自己

1. 把仓库克隆到本机。在「项目配置」里，发版规则的文件填 `duo.py`，匹配规则填 `__version__ = "([^"]+)"`。
2. 在「版本迭代」里新建分支，然后写任务、运行、写回、提交推送、创建 PR。
3. PR 合并后，点「发布版本」。CI 大约 6 分钟后会发布新版本，已安装的 Duo 会提示更新。

## 开发

需要 Python 3.10+、Node.js 22、Rust。Linux 另需 WebKitGTK 开发包。

```sh
python -m pip install pyinstaller
python packaging/build_core.py      # 生成 dist/duo-core，安装包会带上它
cd desktop
npm ci
npx tauri dev                       # 开发运行，界面热更新
```

- 界面在 `desktop/ui`，使用 Svelte 5 + Vite。所有颜色、字号和动效都在 `ui/src/tokens.css` 里定义。
- 没有 `dist/duo-core` 时，开发运行会退回仓库里的 `duo.py`。也可以用环境变量 `DUO_CORE` 指定 duo-core 的路径。
- 正式构建会生成更新包，需要设置 `TAURI_SIGNING_PRIVATE_KEY`。没有这个变量时，可以加上 `--config '{"bundle":{"createUpdaterArtifacts":false}}'` 跳过更新包。
- CI（`.github/workflows/desktop.yml`）会在三个平台构建安装包。推送 `v*` 标签后，会把安装包和 `latest.json` 发布到 Releases。

---

<a id="english"></a>

## English

Duo desktop is a Tauri 2 window around a bundled duo-core, so no Python is needed. All logic stays in duo-core:

- The window keeps one `duo-core serve` process running. It reads and writes settings, agent profiles, the project list and run records through it.
- During a run, `duo-core serve` pushes each progress event to the window as it happens.
- Runs, write-backs and resumed reviews run as child processes.
- Whether work may be written back is still decided by duo-core. The window asks you to confirm before it writes back or publishes a release.

The interface text is in Chinese.

**Install** from [Releases](https://github.com/ZILINYE/codex-claude-duo/releases):

- Windows: the `.exe` installer
- macOS: `.dmg`
- Linux: `.AppImage` or `.deb`

Builds are not code-signed yet. On Windows, choose "More info → Run anyway" in SmartScreen. The macOS app is only ad-hoc signed: right-click it and choose Open the first time. If macOS says it is damaged, run `xattr -dr com.apple.quarantine /Applications/Duo.app` in Terminal.

**Update in place.** From 2.0 the app updates itself:

- It checks for updates at start-up, or when you choose Settings → 检查更新.
- Signed packages come from `latest.json` on GitHub Releases. The signature is checked before anything is installed.
- `.deb` installs do not update in place. Use the AppImage instead, or download new versions manually.

You still need Codex and Claude Code installed and signed in. Run `duo-core setup --login` once in a terminal.

**Pages**

- **Requirements** (需求) opens by default. Discuss the task with Claude and select questions to answer them individually. Confirm the specification to save the task or save and start a run. You can keep chatting and confirm a revised specification to replace the task.
- **Task**: edit the task and the project memory (`.duo/MEMORY.md`). The memory is sent to both agents every round.
- **Run**: shows Codex and Claude as a binary star. The busy one glows, each hand-off sends a beam of light between them, and a pass merges the two rings. Under it are the stage bars for each round and the live activity of each side.
- **History**: shows the review and the diff. You can write back from here, or resume an interrupted review.
- **Version iteration** (版本迭代): for a Git project. Create a branch, commit and push the written-back files, open a pull request with `gh` (or in the browser), and publish a release by tagging the version found on the base branch.
- **Project config**: implementer and reviewer profiles, test command, allowed paths, rounds and timeouts, base branch and release rule.
- **Agents**: CLI, model and effort per profile. Profiles are stored locally and shared by all projects.
- **Settings**: check for updates, check the environment, and open the local data folder.

**Develop**: you need Python 3.10+, Node.js 22 and Rust, plus WebKitGTK headers on Linux.

1. Run `python packaging/build_core.py`.
2. In `desktop/`, run `npm ci`, then `npx tauri dev`.

The UI is Svelte 5 + Vite in `desktop/ui`. Every colour, size and motion token is in `ui/src/tokens.css`.

Release builds sign update packages with `TAURI_SIGNING_PRIVATE_KEY`. Without it, add `--config '{"bundle":{"createUpdaterArtifacts":false}}'` to skip them.

On `v*` tags, CI builds all three platforms and attaches the installers and `latest.json` to Releases.
