# Duo 命令行部署教程

以下命令均以普通用户运行。从零开始时先完成第 1 至 3 步，再选择是否发起真实模型任务。工具目录与目标项目请分开放置。

## 1. 准备环境

| 组件 | 用途 |
| --- | --- |
| [Python 3.10 或更新版本](https://www.python.org/downloads/) | 运行脚本和离线测试，无需 pip 安装依赖 |
| [Git](https://git-scm.com/downloads) | 克隆、更新本私有仓库。下载 ZIP 可跳过克隆 |
| [Node.js LTS 与 npm](https://nodejs.org/) | 仅在需要 setup 补装缺失 CLI 时使用 |
| ChatGPT 与 Claude 账号 | 分别在官方 Codex 和 Claude Code 中完成订阅登录 |

登录具有本仓库读取权限的 GitHub 账号。下文使用 HTTPS 克隆。如果你已经安装 GitHub CLI，也可用 `gh auth login` 完成登录，再执行 `gh repo clone ZILINYE/codex-claude-duo`。不要将访问令牌写入克隆地址。

## 2. 克隆并初始化

### Linux 或 macOS

```sh
git clone https://github.com/ZILINYE/codex-claude-duo.git
cd codex-claude-duo
python3 --version
sh setup.sh
python3 duo.py doctor
```

### Windows PowerShell

```powershell
git clone https://github.com/ZILINYE/codex-claude-duo.git
cd codex-claude-duo
py -3 --version
.\setup.cmd
py -3 duo.py doctor
```

如果没有 py 启动器，请把 `py -3` 换成 `python`。如果下载 ZIP，先解压并进入解压目录，跳过上面的克隆和切换目录命令。

两个入口均调用 `duo.py setup --login`。默认使用用户主目录下的 `.atlas-duo`，缺少 CLI 时通过 npm 安装到该目录下的 tools。已有 CLI 会直接复用。按官方登录界面完成授权。若希望避免自动补装，先手动安装 [Codex](https://developers.openai.com/codex/cli/) 和 [Claude Code](https://code.claude.com/docs/en/setup)，再执行 doctor。

看到两个 CLI 的版本、登录状态和“独立验收沙盒可用”后再继续。doctor 不调用模型，无法单独证明云端会话仍有效。

## 3. 验证工具

以下示例使用 Linux 和 macOS 的命令前缀。在 Windows 中将 `python3` 替换为 `py -3`。

**离线验证**　先运行 12 项模拟测试，不使用模型额度。预期结尾为 `OK`。

```sh
python3 -B test_duo.py -q
```

**可选的真实联调**　使用一个新的空目录。此操作会使用两边的订阅额度，只有在审查和复测通过后才会写回样例。

```sh
python3 duo.py demo "../duo-example" --rounds 1 --effort medium --apply
```

打开相邻目录的 `duo-example/answer.txt`，应只有一行 `42`。再次运行 demo 时请选择另一个空目录。

## 4. 接入实际项目

复制 [TASK.md](TASK.md)，将目标、可修改路径、验收标准和禁止事项写进任务文件。先用已脱敏的项目练习。下例需要目标项目已有可运行的 tests/acceptance 目录。

```sh
python3 duo.py run "../my-project" --task-file "./TASK.md" --only src --only tests/unit --rounds 3 --effort high --check "@python" -B -m unittest discover -s tests/acceptance -v
```

- 把 `--check` 放在最后，后面的参数全部传给验收程序。请预先核对命令及测试内容，确保实际发现并运行了测试。
- 默认只在副本中生成改动。打开终端打印的运行目录，查看 work、差异、审查结果和 receipt.json。
- 确定写回时，将下面的 RUN_ID 换成终端显示的编号。写回前会重新核对项目与副本内容。工具不会替你提交 Git 或推送。

```sh
python3 duo.py apply RUN_ID
```

更多场景、模型参数、数据范围和限制见 [README](README.md)。

## 5. 常见问题与更新

| 现象 | 处理 |
| --- | --- |
| GitHub 提示找不到仓库 | 核对当前 GitHub 账号和私有仓库访问权限 |
| 提示找不到 npm | 安装 Node.js LTS，重开终端后重试；也可先安装两个原生 CLI |
| 本地显示已登录，Claude 审查仍提示过期 | 执行 `python3 duo.py login claude`。有 pending.json 时运行 `python3 duo.py resume RUN_ID`，续审后需手动写回 |
| Codex 需要重新登录 | 执行 `python3 duo.py login codex` |
| 沙盒自检失败 | 查看用户目录下的 `.atlas-duo/sandbox.log`，检查 CLI 版本及系统权限。Windows 可参考 [原生沙盒说明](https://developers.openai.com/codex/windows/) 或在 WSL2 内独立安装和登录 |
| 项目超出限制 | 选择单个模块作为目标，使用 `--exclude` 排除数据、缓存或依赖，注意不会读取 .gitignore 规则 |

在仓库目录执行 `git pull --ff-only` 即可同步已发布的脚本。更新后重新运行 doctor 和离线测试。日志和副本留在用户目录，仅应由你自己访问，切勿提交到仓库。
