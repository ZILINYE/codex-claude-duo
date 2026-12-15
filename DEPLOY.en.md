# Duo setup guide

[中文](DEPLOY.md) | English

Run every command as a normal user. Starting from scratch, finish steps 1 to 3 before connecting a real project. Keep the Duo folder and your target projects in separate places.

## 1. Prepare your environment

| Component | Purpose |
| --- | --- |
| [Python 3.10 or later](https://www.python.org/downloads/) | Runs the script and offline tests; no pip packages needed |
| [Git](https://git-scm.com/downloads) | Clones and updates this repository. Skip it if you download the ZIP |
| curl | Downloads the official installers on Linux and macOS. Windows uses its built-in PowerShell |
| ChatGPT and Claude accounts | For the subscription sign-ins in the official Codex and Claude Code CLIs |

Node.js is no longer required. Only if an official installer fails does setup fall back to npm (needs Node.js LTS) and install the CLI into `~/.atlas-duo/tools`.

This repository is public: cloning and the one-line install need no GitHub sign-in.

## 2. Clone and set up

### One-line install (Linux or macOS)

```sh
curl -fsSL https://raw.githubusercontent.com/ZILINYE/codex-claude-duo/v1.1/install.sh | sh
```

The script clones a pinned version into `~/codex-claude-duo` and runs setup.sh, the same as the manual steps below. Use `DUO_SRC` to change the folder and `DUO_VERSION` to pick a version. Run it again to upgrade.

### Linux or macOS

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

If you download the ZIP, unpack it, open the unpacked folder and skip the clone and cd commands.

Both launchers run `duo.py setup --login`, which does three things in order:

1. Creates the `duo` command in `~/.local/bin` (`duo.cmd` on Windows), so you can type `duo` from any folder. An existing program with the same name is never overwritten.
2. Runs the official native installer for Codex or Claude Code if either is missing. Both install into your user folder without admin rights: Claude Code into `~/.local/bin`; Codex into `~/.local/bin` on Linux and macOS and into `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin` on Windows. The installers may add these folders to your shell profile or user PATH. CLIs that are already installed are reused.
3. Opens the official sign-in flow.

If the terminal cannot find `duo`, add `~/.local/bin` to PATH as setup suggests and open a new terminal. Until then, use `python3 duo.py` instead of `duo` (`py -3 duo.py` on Windows). The `duo` command records the absolute path of this folder, so run setup again if you move it.

Continue once you see both CLI versions, their sign-in status and the line confirming that the acceptance sandbox works. doctor does not call the models, so it cannot prove that the cloud sessions are still valid. The native CLIs update themselves; after an update, run `duo doctor` to confirm the required options still exist.

## 3. Verify the tool

**Offline check**  Run the 75 simulated tests first. They use no model quota. The output should end with `OK`. On Windows replace `python3` with `py -3`.

```sh
python3 -B test_duo.py -q
```

**Optional live run**  Use a new empty folder. This uses quota on both subscriptions, and the sample is written back only after review and re-testing pass.

```sh
duo demo "../duo-example" --rounds 1 --effort medium --apply
```

Open `duo-example/answer.txt` in the neighbouring folder; it should contain the single line `42`. Use a different empty folder for each demo run.

## 4. Connect a real project

Practise on a sanitized project first. Generate a config for it:

```sh
duo init "../my-project"
```

init creates `.duo/config.json` and `.duo/TASK.md` in the project and suggests an acceptance command from pytest, unittest or the test script in package.json. The `.duo` folder is never copied or sent to the models.

1. In `.duo/TASK.md`, write the goal, acceptance criteria and what must not be done. See [TASK.en.md](TASK.en.md) for an English template.
2. In `.duo/config.json`, check `check` and `only`. A complete example:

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

- `check`: the acceptance command, one argument per array item. `@python` means the interpreter set in `python`, or the one running Duo if unset. A relative command with a path (such as `.venv/bin/python`) is resolved against the project folder. Check the command and the tests beforehand to make sure tests are actually found and run.
- `only`, `exclude`: same as `--only` and `--exclude` on the command line.
- `task_file`: path relative to the `.duo` folder.
- `review_only`: set to `true` for docs tasks without tests; use either this or `check`.
- Optional `timeout` and `test_timeout`, in seconds. Command-line options override the config. Automatic write-back still needs `--apply` on the command line.

Then run:

```sh
duo run "../my-project"
duo runs
duo apply
```

- Inside the project folder, plain `duo run` works.
- By default, changes are made only in a copy. Open the run folder printed in the terminal to inspect work, the diffs, the review results and receipt.json.
- `duo runs` lists recent runs and their status.
- `duo apply` writes back the newest run; `duo apply RUN_ID` picks a specific one. If the newest run did not pass, write-back is refused. Duo re-checks the project and the copy before writing, and never commits or pushes for you.

You can also skip the config and pass every option on the command line, with `--check` last:

```sh
duo run "../my-project" --task-file "./TASK.md" --only src --only tests/unit --rounds 3 --effort high --check "@python" -B -m unittest discover -s tests/acceptance -v
```

See the [README](README.en.md) for more scenarios, model options, data scope and limits.

## 5. Troubleshooting and updates

| Symptom | Fix |
| --- | --- |
| One-line install cannot find the version | Check the spelling of `DUO_VERSION`; available versions are on the repository's Releases page |
| `duo` command not found | Add `~/.local/bin` to PATH and open a new terminal, or use `python3 duo.py` |
| Official installer fails | Usually a network or proxy block. Install both CLIs by hand from their official docs and run `duo doctor`, or install Node.js LTS and run setup again to use npm |
| Signed in locally, but Claude's review says the session expired | Run `duo login claude`. If pending.json exists, run `duo resume`, then write back by hand |
| Codex needs a new sign-in | Run `duo login codex` |
| Sandbox self-check fails | Read `.atlas-duo/sandbox.log` in your home folder and check the CLI version and system permissions. On Windows see the [native sandbox notes](https://developers.openai.com/codex/windows/), or install and sign in separately inside WSL2 |
| On Windows, Codex reports a read-only sandbox and blocked commands | Duo reads `[windows] sandbox` (or `[features] prefer_mxc`) from `~/.codex/config.toml` and passes it to Codex, using `unelevated` when unset. Set it with the `DUO_CODEX_WINDOWS_SANDBOX` environment variable (for example `elevated`); `duo doctor` shows the mode in use |
| Invalid config key | Fix the named key in `.duo/config.json`; key types are listed in step 4 |
| Project exceeds the limits | Target a single module, and exclude data, caches or dependencies with `--exclude` or the `exclude` key. .gitignore rules are not read |

For a manual clone, run `git pull --ff-only` in the folder to update. For the one-line install, run the install command again (optionally with `DUO_VERSION=<new version>`). The `duo` command uses the updated version immediately. Afterwards, run doctor and the offline tests again. Logs and copies stay in your home folder; keep them private and never commit them to a repository.
