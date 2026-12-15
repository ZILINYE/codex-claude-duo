# Duo · Codex 与 Claude Code 双模型协作器

中文 | [English](README.en.md)

一个项目目录、一项阶段任务、一条验收命令。Codex 写代码或文档，Claude 负责独立审查，Python 负责调度和判定是否允许交付。项目中不必预装 Duo，也不要求初始化 Git。适合逐阶段交付源码、测试、技术文档和数据处理脚本。

[从零部署](DEPLOY.md) · [阶段任务模板](TASK.md) · [离线测试](test_duo.py) · [安全说明](SECURITY.md) · [桌面版](desktop/README.md) · MIT 许可证

默认在项目副本中工作。测试通过后，Claude 根据任务和差异提出修改意见或批准。批准后再复测，默认保留结果供你检查。只有显式指定 `--apply` 才会自动写回。

## 1　准备与一键部署

Linux 或 macOS 已装好 Python 3.10+、Git 和 curl 时，可用一行命令完成克隆和 setup：

```sh
curl -fsSL https://raw.githubusercontent.com/ZILINYE/codex-claude-duo/v1.1/install.sh | sh
```

脚本把固定版本 v1.1 克隆到 ~/codex-claude-duo（可用 DUO_SRC 修改），再运行 setup.sh。重复运行即可升级；指定版本用 DUO_VERSION。Windows 请按下面的步骤手动克隆。

也可以手动克隆，无需登录 GitHub。如果选择下载 ZIP，解压后进入包含 `duo.py` 的目录即可。

```sh
git clone https://github.com/ZILINYE/codex-claude-duo.git
cd codex-claude-duo
```

需要 Python 3.10 或更高版本，不需要 Node.js。Linux 和 macOS 还需要 curl。

Linux 或 macOS

```sh
sh setup.sh
duo doctor
```

Windows PowerShell 或命令提示符

```powershell
.\setup.cmd
duo doctor
```

两个启动程序都等价于执行 duo.py setup --login，完成三件事：在 ~/.local/bin 创建 `duo` 命令（Windows 为 duo.cmd，不覆盖同名的其他程序）；缺少 CLI 时运行 Codex 与 Claude Code 的官方原生安装器，装到用户目录，不请求管理员权限；复用已有登录，否则打开官方登录界面。已有的 CLI 会直接复用。官方安装器失败时，若已安装 Node.js LTS，会改用 npm 把 CLI 装到 ~/.atlas-duo/tools。若不想自动安装，先手工安装两个 CLI，再用 doctor 检查。

找不到 `duo` 时，按 setup 的提示把 ~/.local/bin 加入 PATH 后重开终端；在此之前用 python3 duo.py（Windows 用 py -3 duo.py）代替 `duo`。`duo` 命令指向本仓库的 duo.py，移动仓库后需重新运行 setup。

doctor 不发模型请求。它检查 CLI、订阅登录方式、关键选项和一次无网络的沙盒命令。本地登录状态可能尚未反映云端过期，实际调用以 demo 为准。不要把 API Key 放进命令、任务文件或项目中。使用 ChatGPT 及 Claude 订阅会消耗各自的额度，工具不会主动配置按量 API，账号内另行开启的超额付费需自行留意。

## 2　第一次真实联调

使用空目录。Windows 把路径写成 ..\duo-example。demo 会消耗少量模型额度，请勿把它当作免费连通性检查。

```sh
duo demo "../duo-example" --rounds 1 --effort medium --apply
```

验收通过后目录内应有 answer.txt，内容为 42 和一个换行。想完全离线验证调度逻辑，可运行 python3 -B test_duo.py -q，使用模拟模型响应。

## 3　应用到其他项目

推荐为每个项目生成一次配置：

```sh
duo init "../my-app"
```

init 在项目中创建 .duo/config.json 和 .duo/TASK.md，并根据 pytest、unittest 或 package.json 的 test 脚本推荐验收命令，未识别时留空。.duo 目录不会被复制或发送给模型。编辑 TASK.md，核对 config.json 里的 check 与 only 后运行：

```sh
duo run "../my-app"
```

在项目目录内可直接 duo run。配置字段与命令行参数同名：task_file（相对 .duo 目录）、only、exclude、check、review_only、python、rounds、effort、codex_model、claude_model、timeout、test_timeout。check 写成数组，每个参数一项；含路径的相对命令按项目目录解析。python 指定 @python 使用的解释器，例如项目的 .venv/bin/python。命令行参数优先于配置。自动写回仍须在命令行显式加 --apply。字段类型错误或拼写错误会直接报错。完整示例见 [DEPLOY](DEPLOY.md#4-接入实际项目)。

也可以不建配置，全部用命令行参数。测试命令必须放在最后，参数逐个传递，勿把整条命令包成一个字符串。从源码运行时，`@python` 默认使用启动 Duo 的解释器，可用 --python 改为其他解释器，在 PowerShell 中请保留引号。使用可执行文件版的 `@python` 时，需要在系统中安装 Python，或在配置中设置 `python`。仅使用自己信任和审核过的验收程序。

**Python 项目**　允许改动 src 和 tests/unit，独立验收保留在 tests/acceptance。以下示例假设目标项目已经有验收测试。没有这些路径时换成自己的目录。需要第三方依赖时，用 --python 或配置中的 python 指定虚拟环境解释器。

```sh
duo run "../my-app" --task-file "./TASK.md" --only src --only tests/unit --exclude customer-data --rounds 3 --check "@python" -B -m unittest discover -s tests/acceptance -v
```

**Windows PowerShell**

```powershell
duo run "..\my-app" --task-file ".\TASK.md" --only src --only tests/unit --rounds 3 --check "@python" -B -m unittest discover -s tests/acceptance -v
```

**Node 项目**　使用现成的 Node 内建测试，示范允许自动写回。项目若依赖 node_modules，先准备独立、可信的测试环境。工具不会将依赖目录复制到副本。

```sh
duo run "../node-app" --task "修正日期跨年时周序号错误，保持接口兼容" --only src --apply --check node --test tests/calendar.test.js
```

**文档任务**　生成并审查，不宣称测试通过，禁止自动写回。

```sh
duo run "../doc-example" --task "写一份中文 README.md，介绍 CSV 转 JSON 的字段映射、空值规则和示例" --only README.md --review-only
```

## 4　如何无人值守跑完一个阶段

1. 将本地项目复制到本次运行目录的 base 和 work，保留未提交的文本改动。Codex 只在 work 中实现。默认工作区写入、禁用搜索、限制工作区联网，不使用绕过沙盒参数。
2. 按 --only 检查实际变更；未设置时允许整个已纳入副本的项目。检查始终以初始文件为基线。--only 限制交付范围，不能限制读取。--exclude 按文件名或目录名匹配所有层级，可重复指定。
3. 在全新临时副本中用 Codex 沙盒运行验收命令。失败会把有限长度的测试输出交给 Codex 继续修复。验收进程产生的文件不交付。
4. Claude 在独立空目录中接收任务、验收命令、测试状态、所有可交付的文本差异，包括新增文件。禁用内置工具与外部 MCP，要求结构化回复。Claude 看不到完整未改动源码，审查范围受此限制。
5. Claude 要求修复时反馈给 Codex。审查通过后再次执行验收并校验文件哈希。任一阶段超时、异常、额度耗尽或超过轮次时停止，退出码为 2。成功退出码为 0。
6. 默认最多 3 轮。CLI 默认模型负责实现，Claude 使用 sonnet，双方 high。快速修改用 --effort medium。可分别通过 --codex-model 与 --claude-model 指定自己账号可用的模型。--timeout 默认每次模型调用 1200 秒，--test-timeout 默认每次验收 180 秒。轮数限制不等于金额上限。
7. 终端需保持运行。远程 Linux 可先运行 tmux new -s duo，再执行任务，按 Ctrl+B 后按 D 离开，使用 tmux attach -t duo 返回。不会安装定时任务或常驻服务。

## 5　结果、续审和恢复

运行时打印 ID 和路径。默认位置为用户主目录的 .atlas-duo/runs/运行ID。work 是成果，base 是原始副本，另有每轮日志、差异和审查 JSON。通过后生成 receipt.json，内含两边的 token 用量。

运行中，终端会实时显示 Codex 执行的命令、改动的文件、两边的 token 用量，以及每一步的耗时；结束时打印汇总框。非终端环境或设置 NO_COLOR 时不带颜色。同样的信息写入运行目录：events.jsonl 每行一个事件（只存摘要，疑似密钥会被隐藏），status.json 保存当前阶段、轮次、当前动作和累计 token。duo runs 据此显示“运行中 · 审查 2/3”或“已中断”。这些文件只用于查看，不参与是否写回的判定。

使用 --apply 会自动写回通过测试和审查的文本。默认需检查后手工写回。duo runs 列出最近的运行与状态。不写编号时 apply 和 resume 作用于最新一次运行，最新一次不符合条件时直接拒绝，不会改用更早的运行。

```sh
duo runs
duo apply            # 或 duo apply RUN_ID
```

写回前会复核原目录和工作副本的文件内容。原项目发生变化会阻止写回。不自动删除文件、提交、推送或上线。每个文件单独替换，多文件写入不是一个事务。磁盘故障或同时编辑可能导致部分写入，请先用 Git 或备份保护重要项目。恢复时对照 base 和 receipt.json 选择性还原，新增文件另行处理。不要把来源不明的运行目录用于 apply 或 resume。

Claude 审查中断且留有 pending.json 时，可以重新登录并续审。续审会重新测试，不重复调用已经完成的首轮 Codex，也不会自动写回。只执行自己创建的任务，因为续审会再次运行已保存的验收命令。

```sh
duo login claude
duo resume           # 或 duo resume RUN_ID
duo apply
```

Codex 登录过期用 duo login codex。其他阶段中断可查看工作副本和日志后重新运行。若 sandbox 失败，检查版本、系统初始化和权限。Windows 原生环境无法启用沙盒时，可在 WSL2 的 Linux 环境安装和登录两边的 CLI。绝不自动降级为无隔离运行。

### 图形界面调用的 JSON 接口

`duo api` 使用 UTF-8，每次只向标准输出写一行 JSON。成功退出码为 0，失败返回 `{"error":"原因"}`，退出码为 2。

- `duo api version` 返回 `{"api":1}`。
- `duo api doctor` 执行与 `doctor` 相同的检查，不安装、不登录。返回 `ok`、逐行收集的输出 `lines` 和 `error`。检查通过时 `error` 为 `null`，失败时 `ok` 为 `false`，`error` 给出原因，`lines` 保留已输出的内容。
- `duo api init <项目>` 与 `init` 一样初始化项目，静默返回 `{"ok":true,"check":null}`。识别出验收命令时，`check` 为命令参数数组。
- `duo api config-get <项目>` 返回 `project`、`initialized`、`config`、`task` 和 `memory`（`.duo/MEMORY.md` 的内容）。配置补齐默认值，保留相对路径。未初始化时返回默认配置和空任务。任务文件不存在或位于 `.duo` 外时，任务也为空。
- `duo api config-set <项目>` 从标准输入读取 `{"config":{"task_file":"TASK.md","rounds":3},"task":"更新文档"}` 这样的 JSON 对象。可直接传回上一步的 `config`。命令按需创建 `.duo`，保存配置并返回 `{"ok":true}`。非空任务仅写入 `.duo` 内，换行从 CRLF 转为 LF。空任务保留原文件。
- `duo api runs [--project <项目>] [--limit N]` 按时间倒序返回数组，先筛选项目再限制条数。每项包含 `id`、`state`、`project`、`round`、`rounds`、`tokens` 和 `files`。
- `duo api run-detail <运行ID|last>` 返回上述字段和最新一轮的 `review` 与 `diff`，缺失时分别为 `null` 和 `[]`。`last` 指最近一次运行。
- `duo api status <运行ID|last>` 返回 `runs` 的单条摘要，并在 `status` 中附上 `status.json` 的原始内容。文件不存在时为 `null`。
- `duo api events <运行ID|last> [--after N]` 返回 `events.jsonl` 第 N 行之后的事件数组 `events` 和已读总行数 `next`。N 默认为 0，不能为负数。解析失败的行跳过但计数。文件不存在时返回 `{"events":[],"next":0}`。下次查询可将 `next` 传给 `--after`。

`duo api call <方法>` 从标准输入读取参数对象，调用与 `duo serve` 相同的方法：`projects`、`project-open`、`project-forget`、`agents`、`agent-save`、`agent-delete`、`setting-get`、`setting-set`、`git-status`、`git-branch`、`git-commit`、`git-pr`、`release-info`、`release`，以及上面的各条命令。`config-set` 可以额外带 `memory`，写入 `.duo/MEMORY.md`。

`duo serve` 是桌面版使用的常驻服务。它逐行读取 `{"id":1,"method":"agents","params":{}}` 这样的请求，返回 `{"id":1,"result":…}` 或 `{"id":1,"error":"原因"}`。发送 `watch` 后，所监视运行的新事件和状态变化会以 `{"event":"run-event"|"run-status",…}` 推送。

#### 对话式提需求

先用 `project-open {project}` 打开项目目录。以下方法可通过 `duo api call` 或 `duo serve` 调用。`project` 是目录路径，`session` 是该项目的会话 ID。会话和消息保存在本机的 `duo.db` 中。

| 方法与参数 | 返回值与行为 |
| --- | --- |
| `chat-new {project, title?}` | 返回 `{id, title, state:"open", created_at}`。标题默认为「新需求」。先检查完整标题，含疑似密钥时拒绝创建，否则最多保留前 80 个字符。 |
| `chat-list {project}` | 按创建时间从新到旧返回会话数组，每项含 `id, title, state, created_at, updated_at`。 |
| `chat-get {project, session}` | 返回上述会话字段和按发送顺序排列的 `messages`。每条消息含 `id, role, text, card, created_at`。`user` 的 `card` 为 `null`，`assistant` 的 `card` 为完整的结构化回复。 |
| `chat-send {project, session, text}` | 先保存用户消息，再调用 Claude 并返回新助手消息。调用失败或回复无效时，用户消息仍保留。 |
| `chat-accept {project, session}` | 将最后一张 `ready=true` 且带 `spec` 的规格卡写入 `.duo` 内的任务文件（默认 `TASK.md`），状态改为 `accepted`，返回 `{task}`，内容为 Markdown。没有可用卡片时返回错误。确认后仍需单独启动运行。 |
| `chat-delete {project, session}` | 删除该会话及其全部消息，返回 `{"ok":true}`。 |

`card` 包含 `reply`（中文回复，最多 2000 字）、`questions`（最多 5 个问题）、`ready` 和 `spec`。准备就绪时问题列表为空，`spec` 必须包含 `title, goal, changes, acceptance, out_of_scope`，后三项为字符串数组。澄清期间 `spec` 可以为 `null`。

每条用户消息最多 8000 个 UTF-8 字节，含疑似密钥时拒绝保存。每个会话最多 40 条消息，发送时要为双方各留一条。Claude 收到对话历史、项目记忆、当前任务和按运行时排除规则筛选的最多 400 个相对文件路径。历史超过 60000 字节时，发送前从最早的整条消息开始截去，本地记录保留。

### Agent 配置档与项目记忆

- Agent 配置档保存在 `~/.atlas-duo/duo.db`，所有项目共用。每个配置档包含命令行工具（codex 或 claude）、模型和推理强度。内置 `codex` 与 `claude` 两个配置档，可以修改，不能删除。
- 在 `config.json` 里用 `implementer` 和 `reviewer` 选择配置档。也可以在命令行用 `--implementer`、`--reviewer` 临时指定。命令行的 `--codex-model`、`--claude-model`、`--effort` 优先于配置档。
- `.duo/MEMORY.md` 是项目记忆，最多 8000 字节，每一轮都会随任务发给两个 agent。含疑似密钥时会拒绝运行。
- `base_branch`（默认 `main`）和 `release`（例如 `{"file":"duo.py","pattern":"__version__ = \"([^\"]+)\""}`）用于桌面版的「版本迭代」页面。

## 6　范围与隐私

- 仅在可信项目中使用。CLI 会向各自模型服务发送任务和相关材料。不要把含有客户资料、生产数据或密钥的项目直接交给工具。建议事先准备脱敏目录。常见密钥文件名和部分格式会被拦截，不能覆盖所有秘密。
- 不读取 .gitignore 的过滤规则。内置排除 .git、.claude、.codex、.env 系列、常见凭据、缓存、依赖与构建目录、链接等，完整清单见 duo.py。需要的排除项自行用 --exclude 增补。用户目录下保留副本与日志，请按需清理。
- 支持文本新增与修改，不自动交付删除、改名、文件权限变更或二进制改动。默认最多 4000 个文件、80 MB、单个变更文件 800 KB、审查 JSON 180 KB。无权访问的目录应提前排除。大项目按模块分阶段。
- 这是一套命令行工作流，不能替代隔离虚拟机。沙盒仍可能具有项目以外的读取能力。禁止传入不信任的仓库、未知测试程序或不明命令。不要以 root 或管理员身份运行。
- Windows 入口使用 .cmd，自动识别 py 或 python，setup 生成的 duo.cmd 固定使用安装时的解释器。模型调用以原生可执行文件或 Node 入口传参。自定义验收程序请用可执行文件，勿用 shell 别名、管道或批处理字符串。写回新文件需要支持硬链接的本地文件系统，例如 NTFS。
- macOS 和 Debian 已用模拟响应验证调度。Debian CT 还完成一次真实双模型小样。macOS 的真实联调仅完成 Codex 和首次验收。Windows 仅核对启动逻辑并模拟 npm 入口路径，尚未实机验证。duo 命令、init、配置文件与 runs 已在 Linux 用模拟 CLI 跑通全流程；setup 调用官方原生安装器的路径尚未实机验证。

[Codex CLI](https://developers.openai.com/codex/cli/) · [Codex Windows 沙盒](https://developers.openai.com/codex/windows/) · [Claude Code 安装](https://code.claude.com/docs/en/setup) · [Claude Code CLI](https://code.claude.com/docs/en/cli-reference)
