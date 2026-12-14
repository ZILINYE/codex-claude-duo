# Duo 命令行部署教程

中文 | [English](DEPLOY.en.md)

以下命令均以普通用户运行。从零开始时先完成第 1 至 3 步，再接入实际项目。工具目录与目标项目请分开放置。

## 1. 准备环境

| 组件 | 用途 |
| --- | --- |
| [Python 3.10 或更新版本](https://www.python.org/downloads/) | 运行脚本和离线测试，无需 pip 安装依赖 |
| [Git](https://git-scm.com/downloads) | 克隆、更新本仓库。下载 ZIP 可跳过克隆 |
| curl | Linux 和 macOS 下载官方安装器时使用。Windows 使用自带的 PowerShell |
| ChatGPT 与 Claude 账号 | 分别在官方 Codex 和 Claude Code 中完成订阅登录 |

不再需要 Node.js。只有官方安装器失败时，setup 才会改用 npm（需 Node.js LTS）把 CLI 安装到 `~/.atlas-duo/tools`。

本仓库公开，克隆和一行安装都不需要登录 GitHub。

## 2. 克隆并初始化

### 一行安装（Linux 或 macOS）

```sh
curl -fsSL https://raw.githubusercontent.com/ZILINYE/codex-claude-duo/v1.1/install.sh | sh
```

脚本把固定版本克隆到 `~/codex-claude-duo`，然后运行 setup.sh，效果等同下面的手动步骤。可用 `DUO_SRC` 改安装目录，用 `DUO_VERSION` 指定版本。重复运行即可升级。

### Linux 或 macOS

```sh
git clone https://github.com/ZILINYE/codex-claude-duo.git
cd codex-claude-duo
sh setup.sh
duo doctor
```

### Windows PowerShell

```powershell
git clone https://github.com/ZILINYE/codex-claude-duo.git
cd codex-claude-duo
.\setup.cmd
duo doctor
```

下载 ZIP 时，先解压并进入解压目录，跳过克隆和切换目录命令。

两个入口均执行 `duo.py setup --login`，依次完成三件事：

1. 在 `~/.local/bin` 创建 `duo` 命令（Windows 为 `duo.cmd`），之后在任何目录都能直接输入 `duo`。同名的其他程序不会被覆盖。
2. 缺少 Codex 或 Claude Code 时运行官方原生安装器。两者都装在用户目录，不请求管理员权限：Claude Code 装在 `~/.local/bin`；Codex 在 Linux 和 macOS 上装在 `~/.local/bin`，在 Windows 上装在 `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin`。安装器可能把这些目录写入 shell 配置或用户 PATH。已有 CLI 会直接复用。
3. 打开官方登录界面完成授权。

终端提示找不到 `duo` 时，按 setup 输出的提示把 `~/.local/bin` 加入 PATH，然后重开终端。在此之前，可用 `python3 duo.py` 代替 `duo`（Windows 用 `py -3 duo.py`）。`duo` 命令记录的是本仓库的绝对路径，移动仓库目录后需重新运行 setup。

看到两个 CLI 的版本、登录状态和“独立验收沙盒可用”后再继续。doctor 不调用模型，无法单独证明云端会话仍有效。原生版 CLI 会自动更新，更新后建议先运行 `duo doctor`，确认必需参数仍然存在。

## 3. 验证工具

**离线验证**　先运行 31 项模拟测试，不使用模型额度。预期结尾为 `OK`。Windows 中将 `python3` 替换为 `py -3`。

```sh
python3 -B test_duo.py -q
```

**可选的真实联调**　使用一个新的空目录。此操作会使用两边的订阅额度，只有在审查和复测通过后才会写回样例。

```sh
duo demo "../duo-example" --rounds 1 --effort medium --apply
```

打开相邻目录的 `duo-example/answer.txt`，应只有一行 `42`。再次运行 demo 时请选择另一个空目录。

## 4. 接入实际项目

先用已脱敏的项目练习。为项目生成配置：

```sh
duo init "../my-project"
```

init 会在项目中创建 `.duo/config.json` 和 `.duo/TASK.md`，并根据 pytest、unittest 或 package.json 的 test 脚本推荐验收命令。`.duo` 目录不会被复制，也不会发送给模型。

1. 在 `.duo/TASK.md` 中写明目标、验收标准和禁止事项，写法参考 [TASK.md](TASK.md)（英文模板见 [TASK.en.md](TASK.en.md)）。
2. 在 `.duo/config.json` 中核对 `check` 和 `only`。下面是一个完整示例：

```json
{
  "task_file": "TASK.md",
  "only": ["src", "tests/unit"],
  "exclude": ["customer-data"],
  "check": ["@python", "-B", "-m", "unittest", "discover", "-s", "tests/acceptance", "-v"],
  "review_only": false,
  "python": ".venv/bin/python",
  "rounds": 3,
  "effort": "high",
  "codex_model": null,
  "claude_model": "sonnet"
}
```

- `check`：验收命令，每个参数写成数组中的一项。`@python` 表示 `python` 字段指定的解释器，未指定时使用运行 Duo 的解释器。含路径的相对命令（如 `.venv/bin/python`）按项目目录解析。请预先核对命令及测试内容，确保实际发现并运行了测试。
- `only`、`exclude`：作用与命令行的 `--only`、`--exclude` 相同。
- `task_file`：相对 `.duo` 目录的路径。
- `review_only`：无测试的文档任务设为 `true`，与 `check` 二选一。
- 可选 `timeout`、`test_timeout`，单位为秒。命令行参数优先于配置文件。自动写回仍须在命令行加 `--apply`。

然后运行：

```sh
duo run "../my-project"
duo runs
duo apply
```

- 在项目目录内可直接运行 `duo run`。
- 默认只在副本中生成改动。打开终端打印的运行目录，查看 work、差异、审查结果和 receipt.json。
- `duo runs` 列出最近的运行及其状态。
- `duo apply` 写回最新一次运行，也可写 `duo apply RUN_ID`。最新一次运行未通过时会拒绝写回。写回前会重新核对项目与副本内容。工具不会替你提交 Git 或推送。

不建配置也可以，在命令行给出全部参数，`--check` 放在最后：

```sh
duo run "../my-project" --task-file "./TASK.md" --only src --only tests/unit --rounds 3 --effort high --check "@python" -B -m unittest discover -s tests/acceptance -v
```

更多场景、模型参数、数据范围和限制见 [README](README.md)。

## 5. 常见问题与更新

| 现象 | 处理 |
| --- | --- |
| 一行安装提示找不到版本 | 核对 `DUO_VERSION` 的拼写，可用的版本见仓库的 Releases 页面 |
| 找不到 `duo` 命令 | 把 `~/.local/bin` 加入 PATH 后重开终端，或改用 `python3 duo.py` |
| 官方安装器失败 | 多为网络或代理拦截。按官方文档手动安装两个 CLI 后运行 `duo doctor`；或安装 Node.js LTS，再运行 setup 改用 npm |
| 本地显示已登录，Claude 审查仍提示过期 | 执行 `duo login claude`。有 pending.json 时运行 `duo resume`，续审后需手动写回 |
| Codex 需要重新登录 | 执行 `duo login codex` |
| 沙盒自检失败 | 查看用户目录下的 `.atlas-duo/sandbox.log`，检查 CLI 版本及系统权限。Windows 可参考 [原生沙盒说明](https://developers.openai.com/codex/windows/) 或在 WSL2 内独立安装和登录 |
| Windows 上 Codex 说沙盒是只读、命令被拦截 | Duo 会读取 `~/.codex/config.toml` 里的 `[windows] sandbox`（或 `[features] prefer_mxc`）并传给 Codex，未设置时用 `unelevated`。可用环境变量 `DUO_CODEX_WINDOWS_SANDBOX`（如 `elevated`）指定，`duo doctor` 会显示实际使用的方式 |
| 配置项无效 | 按提示的字段名修正 `.duo/config.json`，字段类型见第 4 步 |
| 项目超出限制 | 选择单个模块作为目标，使用 `--exclude` 或配置中的 `exclude` 排除数据、缓存或依赖，注意不会读取 .gitignore 规则 |

手动克隆的仓库在目录内执行 `git pull --ff-only` 即可同步；用一行安装的，重新运行安装命令（可加 `DUO_VERSION=新版本`）。`duo` 命令会直接使用更新后的版本。更新后重新运行 doctor 和离线测试。日志和副本留在用户目录，仅应由你自己访问，切勿提交到仓库。
