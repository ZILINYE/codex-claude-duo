# Duo · Codex + Claude Code pair worker

[中文](README.md) | English

One project folder, one stage task, one acceptance command. Codex writes the code or docs, Claude reviews it independently, and a Python script runs the loop and decides whether the result may be delivered. Duo does not need to be installed inside your project, and the project does not need to be a Git repository. It suits stage-by-stage delivery of source code, tests, technical docs and data scripts.

[Setup guide](DEPLOY.en.md) · [Task template](TASK.en.md) · [Offline tests](test_duo.py) · [Security](SECURITY.md) · [Desktop app](desktop/README.md) · MIT License

Duo works on a copy of your project. After the tests pass, Claude reads the task and the diff and either asks for fixes or approves. Approved work is tested again and kept for you to inspect. Results are written back to your project only when you pass `--apply`.

> The command-line output of Duo is in Chinese. Commands, options and config keys are the same in every language.

## 1  Install

On Linux or macOS with Python 3.10+, Git and curl, one command clones Duo and runs setup:

```sh
curl -fsSL https://raw.githubusercontent.com/ZILINYE/codex-claude-duo/v1.1/install.sh | sh
```

The script clones the pinned version v1.1 into ~/codex-claude-duo (change it with DUO_SRC) and runs setup.sh. Run it again to upgrade; pick a version with DUO_VERSION. On Windows, clone manually as shown below.

You can also clone manually; no GitHub sign-in is needed. If you download the ZIP instead, unpack it and open the folder that contains `duo.py`.

```sh
git clone https://github.com/ZILINYE/codex-claude-duo.git
cd codex-claude-duo
```

Python 3.10 or later is required; Node.js is not. Linux and macOS also need curl.

Linux or macOS

```sh
sh setup.sh
duo doctor
```

Windows PowerShell or Command Prompt

```powershell
.\setup.cmd
duo doctor
```

Both launchers run `duo.py setup --login`, which does three things: creates the `duo` command in ~/.local/bin (duo.cmd on Windows; an existing program of the same name is never overwritten); runs the official native installers for Codex and Claude Code if either is missing, installing into your user folder without admin rights; and reuses existing sign-ins or opens the official sign-in flow. CLIs that are already installed are reused. If an official installer fails and Node.js LTS is installed, setup falls back to npm and installs into ~/.atlas-duo/tools. To avoid automatic installs, install both CLIs yourself and then run doctor.

If `duo` is not found, add ~/.local/bin to PATH as setup suggests and open a new terminal. Until then, use `python3 duo.py` (`py -3 duo.py` on Windows) instead of `duo`. The `duo` command points at this folder's duo.py, so run setup again if you move the folder.

doctor sends no model requests. It checks the CLIs, the subscription sign-in method, required options and one offline sandbox command. A local sign-in can look valid after the cloud session has expired; demo is the real end-to-end check. Never put API keys in commands, task files or projects. ChatGPT and Claude subscriptions are used and their quotas are consumed. Duo never sets up pay-as-you-go API billing, but watch for any overage billing you have enabled on your accounts.

## 2  First live run

Use an empty folder (on Windows write the path as ..\duo-example). demo uses a small amount of model quota, so do not treat it as a free connectivity check.

```sh
duo demo "../duo-example" --rounds 1 --effort medium --apply
```

When it passes, the folder contains answer.txt with 42 and a newline. To check the orchestration fully offline, run `python3 -B test_duo.py -q`, which uses simulated model responses.

## 3  Use it on your own projects

Generate a config once per project:

```sh
duo init "../my-app"
```

init creates .duo/config.json and .duo/TASK.md in the project and suggests an acceptance command from pytest, unittest or the test script in package.json; it leaves the command empty if it finds none. The .duo folder is never copied or sent to the models. Edit TASK.md, check `check` and `only` in config.json, then run:

```sh
duo run "../my-app"
```

Inside the project folder, plain `duo run` works. Config keys match the command-line options: task_file (relative to .duo), only, exclude, check, review_only, python, rounds, effort, codex_model, claude_model, timeout, test_timeout. Write `check` as an array with one argument per item; a relative command with a path is resolved against the project folder. `python` sets the interpreter used for @python, for example the project's .venv/bin/python. Command-line options override the config. Automatic write-back still needs an explicit `--apply` on the command line. Wrong types or misspelled keys stop with an error. See the full example in the [setup guide](DEPLOY.en.md#4-connect-a-real-project).

You can also skip the config and pass everything on the command line. The test command must come last, with each argument passed separately; do not wrap the whole command in one string. When running from source, `@python` defaults to the interpreter that started Duo. To use `@python` with the standalone executable, install Python on your system or set `python` in the config. Use --python to override the interpreter. Keep the quotes in PowerShell. Only use acceptance programs you trust and have reviewed.

**Python project**  Allow changes to src and tests/unit and keep independent acceptance tests in tests/acceptance. The example assumes these folders exist; use your own paths otherwise. If tests need third-party packages, point --python or the `python` config key at a virtual environment.

```sh
duo run "../my-app" --task-file "./TASK.md" --only src --only tests/unit --exclude customer-data --rounds 3 --check "@python" -B -m unittest discover -s tests/acceptance -v
```

**Windows PowerShell**

```powershell
duo run "..\my-app" --task-file ".\TASK.md" --only src --only tests/unit --rounds 3 --check "@python" -B -m unittest discover -s tests/acceptance -v
```

**Node project**  Uses Node's built-in test runner and allows automatic write-back. If the project depends on node_modules, prepare a separate trusted test environment first: Duo does not copy dependency folders into its copy.

```sh
duo run "../node-app" --task "Fix the week number when a date crosses the new year; keep the API compatible" --only src --apply --check node --test tests/calendar.test.js
```

**Docs task**  Generate and review only. Nothing is claimed as tested, and automatic write-back is not allowed.

```sh
duo run "../doc-example" --task "Write README.md describing the CSV-to-JSON field mapping, empty-value rules and examples" --only README.md --review-only
```

## 4  How one stage runs unattended

1. Your project is copied into the run's base and work folders, including uncommitted text changes. Codex works only in work, with workspace writes, web search disabled and network limited to the workspace. No sandbox-bypass options are used.
2. Actual changes are checked against --only; without it, the whole copied project may change. The check always compares with the starting files. --only limits what can be delivered, not what can be read. --exclude matches file or folder names at every level and can be repeated.
3. The acceptance command runs in a fresh temporary copy inside the Codex sandbox. On failure, a limited amount of test output goes back to Codex for another fix. Files created by the test run are never delivered.
4. Claude receives the task, acceptance command, test status and every deliverable text diff, including new files, in a separate empty folder, with built-in tools and external MCP servers disabled and a structured reply required. Claude does not see unchanged source in full, which limits the review.
5. Fixes Claude asks for go back to Codex. After approval, the acceptance command runs again and file hashes are verified. Any timeout, error, exhausted quota or exceeded round limit stops the run with exit code 2. Success exits with 0.
6. Up to 3 rounds by default. Codex uses its CLI default model and Claude uses sonnet, both at high effort; use --effort medium for quick changes. Choose models available on your accounts with --codex-model and --claude-model. --timeout defaults to 1200 seconds per model call and --test-timeout to 180 seconds per acceptance run. A round limit is not a spending limit.
7. Keep the terminal running. On a remote Linux machine, run `tmux new -s duo` first, start the task, press Ctrl+B then D to detach, and `tmux attach -t duo` to return. Duo installs no scheduled jobs or background services.

## 5  Results, resuming and recovery

Each run prints its ID and path, by default .atlas-duo/runs/RUN_ID in your home folder. work holds the result and base the original copy, plus per-round logs, diffs and review JSON. A passing run writes receipt.json, including token usage on both sides.

While running, the terminal shows live what Codex runs and edits, token usage on both sides and how long each step takes, and prints a summary box at the end. Colour is off outside a terminal or when NO_COLOR is set. The same information goes into the run folder: events.jsonl holds one event per line (summaries only; likely secrets are hidden), and status.json holds the current phase, round, action and token totals. `duo runs` uses them to show `运行中 · 审查 2/3` (running · review 2/3) or `已中断` (interrupted). These files are for viewing only and play no part in deciding whether to write back.

 With --apply, text that passed testing and review is written back automatically; otherwise inspect it and write it back yourself. `duo runs` lists recent runs and their status. Without an ID, apply and resume act on the newest run; if that run does not qualify they refuse, and never fall back to an older run.

```sh
duo runs
duo apply            # or: duo apply RUN_ID
```

Before writing back, Duo re-checks the files in your project and in the work copy. Any change in the original project blocks the write-back. Duo never deletes files, commits, pushes or deploys. Each file is replaced on its own, so a multi-file write is not a transaction; a disk failure or simultaneous edits can leave a partial write. Protect important projects with Git or a backup first. To recover, restore selectively from base and receipt.json and handle new files separately. Never use apply or resume on a run folder whose origin you do not know.

If Claude's review was interrupted and pending.json remains, sign in again and resume. Resuming re-runs the tests, does not repeat the finished first Codex round, and never writes back automatically. Only resume runs you created yourself, because resume runs the saved acceptance command again.

```sh
duo login claude
duo resume           # or: duo resume RUN_ID
duo apply
```

If Codex's sign-in expires, run `duo login codex`. For other interruptions, inspect the work copy and logs, then run again. If the sandbox fails, check versions, system setup and permissions. If the native Windows sandbox cannot be enabled, install and sign in to both CLIs inside WSL2. Duo never falls back to running without isolation.

### JSON API for graphical clients

`duo api` writes one line of UTF-8 JSON to stdout. Success exits with code 0. Errors return `{"error":"reason"}` and exit with code 2.

- `duo api version` returns `{"api":1}`.
- `duo api doctor` runs the same checks as `doctor` without installing tools or signing in. It returns `ok`, the output lines in `lines`, and `error`. On success, `error` is `null`. If a check fails, `ok` is `false`, `error` gives the reason, and `lines` retains the output so far.
- `duo api init <project>` initializes the project like `init` and returns `{"ok":true,"check":null}` without logs. If Duo detects an acceptance command, `check` contains its argument array.
- `duo api config-get <project>` returns `project`, `initialized`, `config`, `task` and `memory` (the content of `.duo/MEMORY.md`). It fills in defaults and preserves relative paths. An uninitialized project returns the defaults and an empty task. The task is also empty if the file is missing or outside `.duo`.
- `duo api config-set <project>` reads a JSON object such as `{"config":{"task_file":"TASK.md","rounds":3},"task":"Update the docs"}` from stdin. You can pass back the `config` from `config-get` unchanged. Duo creates `.duo` if needed, saves the configuration and returns `{"ok":true}`. It writes nonempty tasks only inside `.duo`, converting CRLF to LF. An empty task leaves the file unchanged.
- `duo api runs [--project <project>] [--limit N]` returns an array ordered newest first. The limit applies after filtering. Each entry contains `id`, `state`, `project`, `round`, `rounds`, `tokens` and `files`.
- `duo api run-detail <RUN_ID|last>` adds the latest round's `review` and `diff` to those fields. Missing values default to `null` and `[]` respectively. Use `last` for the newest run.
- `duo api status <RUN_ID|last>` returns one summary from `runs` plus the original contents of `status.json` in `status`. A missing file gives `null`.
- `duo api events <RUN_ID|last> [--after N]` returns the events after line N of `events.jsonl` in `events` and the total number of lines read in `next`. N defaults to 0 and must be nonnegative. Invalid lines count toward `next` but are skipped. A missing file returns `{"events":[],"next":0}`. Pass `next` to `--after` on the next poll.

`duo api call <method>` reads a parameter object from standard input and calls the same methods as `duo serve`. Besides the commands above, these are: `projects`, `project-open`, `project-forget`, `agents`, `agent-save`, `agent-delete`, `setting-get`, `setting-set`, `git-status`, `git-branch`, `git-commit`, `git-pr`, `release-info` and `release`. `config-set` also accepts `memory`, which it writes to `.duo/MEMORY.md`.

`duo serve` is the long-running service the desktop app uses. It reads one request per line, such as `{"id":1,"method":"agents","params":{}}`. It answers with `{"id":1,"result":…}` or `{"id":1,"error":"reason"}`. After `watch`, it pushes new events and status changes of that run as `{"event":"run-event"|"run-status",…}`.

#### Drafting requirements in a conversation

Open the project directory with `project-open {project}` first. Both `duo api call` and `duo serve` support the methods below. Pass the directory path as `project` and a session ID from that project as `session`. Duo stores sessions and messages locally in `duo.db`.

| Method and parameters | Result and behavior |
| --- | --- |
| `chat-new {project, title?}` | Returns `{id, title, state:"open", created_at}`. The default title is “新需求”. Duo checks the full title for suspected secrets before keeping the first 80 characters. A suspected secret prevents creation. |
| `chat-list {project}` | Returns sessions by creation time, newest first. Each entry contains `id, title, state, created_at, updated_at`. |
| `chat-get {project, session}` | Returns those session fields plus `messages` in conversation order. Each message contains `id, role, text, card, created_at`. The card is `null` for a `user` message and the full structured response for an `assistant` message. |
| `chat-send {project, session, text}` | Saves the user message, calls Claude and returns the new assistant message. If the call fails or the response is invalid, the user message stays in the conversation. |
| `chat-accept {project, session}` | Writes the latest card with `ready=true` and a `spec` to the task file inside `.duo` (default `TASK.md`), marks the session `accepted` and returns the Markdown in `{task}`. Fails if no card qualifies. Start the run separately. |
| `chat-delete {project, session}` | Deletes the session and all its messages. Returns `{"ok":true}`. |

The `card` contains `reply` (in Chinese, up to 2000 characters), `questions` (up to five), `ready` and `spec`. When ready, the question list must be empty and the spec must include `title, goal, changes, acceptance, out_of_scope`. The last three fields are arrays of strings. During clarification, `spec` may be `null`.

Duo rejects user messages over 8000 UTF-8 bytes or containing suspected secrets. Each session holds up to 40 messages and each send requires room for both messages. Claude receives the history, project memory, current task and up to 400 relative file paths filtered by the same exclusions as a run. If the history exceeds 60000 bytes, Duo omits the oldest whole messages from the prompt and keeps them locally.

### Agent profiles and project memory

- Agent profiles are stored in `~/.atlas-duo/duo.db` and shared by all projects. Each profile names a CLI (codex or claude), a model and an effort. The built-in `codex` and `claude` profiles can be edited but not deleted.
- Choose profiles in `config.json` with `implementer` and `reviewer`. You can also choose them for one run with `--implementer` and `--reviewer`. The `--codex-model`, `--claude-model` and `--effort` options take precedence over profiles.
- `.duo/MEMORY.md` is project memory. It can hold up to 8000 bytes and is sent to both agents with the task in every round. A run is refused if the memory looks like it contains a secret.
- The desktop app's version iteration page uses `base_branch` (default `main`) and `release`, for example `{"file":"duo.py","pattern":"__version__ = \"([^\"]+)\""}`.

## 6  Scope and privacy

- Use only on trusted projects. Each CLI sends the task and related material to its model service. Do not hand projects with customer data, production data or secrets to the tool; prepare a sanitized copy first. Common secret file names and some formats are blocked, but not every secret can be caught.
- .gitignore rules are not read. Built-in exclusions cover .git, .claude, .codex, .env files, common credentials, caches, dependency and build folders, links and more; see duo.py for the full list. Add your own with --exclude. Copies and logs stay in your home folder; clean them up as needed.
- New and modified text files are supported. Deletions, renames, permission changes and binary changes are never delivered. Defaults: up to 4000 files, 80 MB, 800 KB per changed file, 180 KB of review JSON. Exclude folders you cannot read. Split large projects into modules and stages.
- This is a command-line workflow, not an isolated virtual machine. The sandbox may still be able to read outside the project. Never pass untrusted repositories, unknown test programs or unclear commands. Do not run as root or administrator.
- The Windows launcher is a .cmd that finds py or python; the duo.cmd that setup creates uses the interpreter from setup time. Models are called through their native executables or Node entry points. Use real executables as acceptance programs, not shell aliases, pipes or batch strings. Writing back new files needs a local file system with hard links, such as NTFS.
- Orchestration has been verified with simulated responses on macOS and Debian. A Debian container also completed one live two-model demo. The live run on macOS covered only Codex and the first acceptance. Windows has only had its launch logic reviewed and the npm entry path simulated; it has not been tested on a real machine. The duo command, init, config files and runs were tested end to end on Linux with simulated CLIs. The official native installer path in setup has not been tested on a real machine.

[Codex CLI](https://developers.openai.com/codex/cli/) · [Codex Windows sandbox](https://developers.openai.com/codex/windows/) · [Install Claude Code](https://code.claude.com/docs/en/setup) · [Claude Code CLI](https://code.claude.com/docs/en/cli-reference)
