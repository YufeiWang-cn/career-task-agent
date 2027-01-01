# Installation, configuration and usage

[简体中文](usage.md) · **English** · [Home](../README.en.md)

## Choose a client

The [v0.4.2 standard installers](desktop-packages.en.md) launch Qt with switchable English and Simplified Chinese. Web runs from source and shares Qt’s local language choice. See [screenshots and startup](desktop-en.md). For source builds on any Mac or on ARM64 Ubuntu 22.04 and Debian 12, install [platform Qt dependencies](desktop-en.md#run-from-source) instead of the `desktop` extra below.

| Client | Setup |
| --- | --- |
| [Windows](windows.en.md) or [Mac and Linux](desktop-platforms.md#macos-and-linux-packages) | Open CareerTask, enter your key and choose a workspace and mode. Python is bundled. |
| Source Qt | Follow the platform instructions above. Elsewhere run `python -m pip install -e ".[desktop]"` at the repository root, then `python main.py`. This shares the installed app’s UI and local settings. |
| Developer clients | Start `python main.py cli` or `python main.py web` with process variables or a root `.env`. |
| Your own application | See [Python API and offline examples](developers.en.md). |

### Update the standard app

From v0.4.1 or earlier, save drafts, quit and manually install the matching v0.4.2 package. When another stable release arrives, use Check for updates in setup, the sidebar or About and follow [Update now](desktop-en.md#update-now).

### Remove the standard app

**macOS and Linux** offer [Uninstall options](desktop-platforms.md#optional-settings-cleanup-during-uninstall) in v0.4.2 setup and About. Personal settings are cleared only after opting in and successful removal. Direct system removal retains them. The v0.3.0 packages lack this option.

#### Windows

In v0.4.2, **Clear personal settings** starts unchecked. Quit, select CareerTask Agent in Installed apps and follow the wizard. Clearing requires selection, confirmation and verified removal of the executable. Cancellation, silent removal and in-place upgrades keep settings. The v0.3.0 installer lacks this option.

- Only `settings.json` and `language.txt` under `%LOCALAPPDATA%\CareerTask` are in scope. They include the saved key, mode, workspace path, developer options and language. The key stays valid at DeepSeek. Installed and source Qt share settings. Web shares language.
- Chats, career profiles, usage, logs, résumés and workspace files remain either way. After reinstalling with cleared settings, enter your key and select the original folder and mode.

### Qt desktop

First launch selects Career and `CareerTaskWorkspace` under your home directory. Qt ignores project `.env`. Installed Windows and source Qt share `%LOCALAPPDATA%\CareerTask`. Settings live in `settings.json` with the API key protected by the current Windows user’s DPAPI. `workspaces\<workspace ID>\data` separates sessions, projects and profiles. Return to the same folder and mode to resume.

Enable Developer mode in Settings to tune tool loading, steps, model calls, output per call and custom instructions. Save and switch, then use the run inspector after a task for statuses, schemas and usage. Developer options span workspaces. Custom instructions reach the model. Never include keys.

Career disables commands regardless of developer mode. General can use approved Git commands with Git installed. Source Qt can run local Python. The installed Windows app cannot. For Docker isolation use a project-configured client.

## Installation

### Source requirements

- Python 3.10 or later. See `.python-version` for the recommended version.
- Conda (recommended) or another virtual environment tool.
- Docker is an optional system dependency installed separately from `conda` and `pip`.

| Use | Docker required |
| --- | --- |
| Ordinary chat, file operations, search and calculations | No |
| `AGENT_COMMAND_EXECUTION_MODE=local` in a trusted workspace | No. Python keeps the current user’s privileges. |
| `AGENT_COMMAND_EXECUTION_MODE=docker` for isolated Python | Yes |
| Default `deepseek-agent-eval` end-to-end evaluation | Yes |
| `--allow-unsafe-local-commands` for fully trusted cases | No OS sandbox. |

### Option 1. Install a downloaded source archive

1. Download and extract the project.
2. Open the extracted folder containing `pyproject.toml`.
3. Right-click a blank area and open a terminal there.
4. Create the Conda environment once with the project file.

```bat
conda env create -f environment.yml
```

5. Activate it.

```bat
conda activate agent
```

`environment.yml` installs the project and runtime dependencies. The minimum and current recommendation are Python 3.10. `.python-version` holds the recommendation.

To synchronize an existing `agent` environment, run the following command. Repeat after updating core components because Conda can change Python while resolving individual packages.

```bat
conda env update -n agent -f environment.yml
```

### Option 2. Install with Git

```bat
git clone https://github.com/YufeiWang-cn/career-task-agent.git
cd career-task-agent
conda env create -f environment.yml
conda activate agent
```

### Install Qt dependencies

For the base installation use `python -m pip install -e .`. For the default desktop client add PySide6 in your active environment.

```bat
python -m pip install -e ".[desktop]"
python main.py --check
```

Diagnostics display interpreter, source location and dependency versions. `PySide6` showing `null` means desktop dependencies are absent. This opens no window and calls no model.

### Optional Docker isolation

Skip this for ordinary chat, file tools or trusted local commands. Install and start Docker before isolating model-requested Python or running default end-to-end evaluations.

On Windows, Docker Desktop with WSL 2 creates its own `docker-desktop` environment. A separate Ubuntu distribution is optional. Reopen VS Code and terminals after installation to update `PATH`.

Check the client, daemon and isolation image in a fresh terminal.

```bat
docker version
docker run --rm hello-world
docker pull python:3.10-slim
docker image inspect python:3.10-slim
```

Runtime never pulls images automatically. For reproducible deployments, set `AGENT_COMMAND_CONTAINER_IMAGE` to an audited digest-pinned image.

- If `docker` is missing, reopen VS Code and the terminal and check the CLI in `PATH`.
- If `docker version` shows only the client or a connection error, start Docker Desktop and wait for Docker Engine.
- If `python:3.10-slim` is missing, explicitly run `docker pull python:3.10-slim`.
- For WSL errors check virtualization and WSL 2. Docker Desktop can work without a separate Ubuntu installation.

### Project configuration for developer clients

These variables apply to `cli`, `web` and evaluations reading project configuration. Use Settings for Qt.

For a real model, copy `.env.example` to `.env` at the repository root and supply your own `DEEPSEEK_API_KEY`. Process variables take precedence. Keep keys and `.env` out of version control.

| Variable | Change required | Meaning |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | Yes | Replace `replace_with_your_api_key` with your own key. |
| `DEEPSEEK_BASE_URL` | Usually no | Keep the official default or specify a compatible provider endpoint. |
| `DEEPSEEK_MODEL` | Depends | Default `deepseek-v4-pro`. Select an available model for your account or compatible service. |
| `TAVILY_API_KEY` | For search and extraction | Disabled by default. Uncomment and provide your own key for `web_search` and `read_web_page`. |
| `AGENT_WEB_SEARCH_TIMEOUT` | No | Search timeout in seconds, default `20`. |
| `AGENT_WEB_SEARCH_MAX_RESULTS` | No | Default `unrestricted` result count, `1` to `10`. |
| `AGENT_WEB_SEARCH_MIN_SCORE` | No | Minimum relevance, default `0.25`, range `0` to `1`. Raising it can reduce results. |
| `AGENT_WEB_SEARCH_DEFAULT_SCOPE` | No | Default `balanced`. Also `domestic`, `international` or `unrestricted`. |
| `AGENT_WEB_SEARCH_DOMESTIC_RESULTS` | No | Domestic target, default `3`, range 1–10. |
| `AGENT_WEB_SEARCH_INTERNATIONAL_RESULTS` | No | International target, default `3`, range 1–10. |
| `AGENT_WEB_SEARCH_DOMESTIC_DOMAINS` | No | Comma-separated allowed domains without scheme or path. Blank allows any. |
| `AGENT_WEB_SEARCH_INTERNATIONAL_DOMAINS` | No | Same format for trusted international sources. |
| `AGENT_WEB_SEARCH_EXCLUDED_DOMAINS` | No | Comma-separated exclusions for all scopes. |
| `AGENT_WEB_SEARCH_AUTO_CALLS_PER_TURN` | No | Automatic requests, default `2`, range 0–5. Balanced uses two. Zero requires approval every time. |
| `AGENT_WEB_PAGE_TIMEOUT` | No | Page extraction timeout in seconds, default `20`. |
| `AGENT_WEB_PAGE_MAX_PAGES_PER_CALL` | No | Sources per check, default `4`, range 1–4. |
| `AGENT_WEB_PAGE_AUTO_PAGES_PER_TURN` | No | Automatic pages, default `4`, range 0–12. Repeat URLs still require approval. |
| `AGENT_WEB_PAGE_CHUNKS_PER_SOURCE` | No | Relevant passages per source, default `3`, range 1–5. |
| `AGENT_WEB_PAGE_EXTRACT_DEPTH` | No | Default `basic`. Complex dynamic pages can use `advanced` with higher latency and Tavily usage. |
| `AGENT_WEB_PAGE_MAX_CONTENT_CHARS` | No | Characters sent to the model per source, default `6000`, maximum `20000`. |
| `AGENT_WORKSPACE` | No | Uncomment and replace the entire sample with a real absolute path to limit work to a different directory. |
| `AGENT_MODE` | No | Default `general`. Choose `career` for job preparation. |
| `AGENT_CAREER_PROFILE_ID` | No | Default `default`. Changing the workspace alone keeps this profile. |
| `AGENT_TOOL_MODE` | No | `all` loads every available tool. `search` retrieves definitions on demand. |
| `AGENT_COMMAND_EXECUTION_MODE` | No | Default `local`. Choose `docker` for isolated Python commands. |
| `AGENT_COMMAND_CONTAINER_IMAGE` | No | The selected image must already exist locally. |

Replace placeholders such as `<ID>` without the angle brackets. Leave the evaluator’s `{python}` intact for interpreter substitution.

`DEEPSEEK_MAX_CONTEXT_TOKENS` sets the message allowance, default `8000`. Local estimates are approximate. DeepSeek reports billable usage.

Model requests time out after 60 seconds by default. Transient errors allow up to three retries after 1, 2 and 4 seconds. Adjust `DEEPSEEK_REQUEST_TIMEOUT`, `DEEPSEEK_MAX_RETRIES` and `DEEPSEEK_RETRY_BASE_DELAY` in `.env`.

Before automatic retries the app checks the session. A changed conversation or plan, or an unreadable file, stops further attempts and preserves usage and tool records. Renaming or moving alone allows retry.

`AGENT_MAX_MODEL_CALLS_PER_TURN` defaults to `20` including retries and finalization. Each attempt spends allowance before the call without refunds on failure. New user messages reset the turn allowance. `DEEPSEEK_MAX_OUTPUT_TOKENS` defaults to `4096` through the provider’s `max_tokens`. Truncation raises an error and incomplete tool calls cannot count as successful. Both settings take positive integers.

At `budget_exhausted` a local notice ends work without a model-generated summary. Completed actions and history remain. Qt indicates the call limit. The task may still be incomplete. This is a call count, with no precise monetary cap. Failed or interrupted calls missing provider usage are marked unknown while estimates for observed text remain. Check compatible endpoints independently for output-limit support.

### Search and verify source text

In source General mode, CLI and Web can use Tavily. Get a key from the [Tavily console](https://app.tavily.com), uncomment `TAVILY_API_KEY` in `.env`, supply your key and restart. CLI `/tools` then lists `web_search` and `read_web_page`. Without a key both stay disabled while offline features remain. Qt ignores this configuration.

> Queries, verification questions and URLs go to a third party. Exclude API keys, tokens, passwords, private details and sensitive workspace content.

Try “Compare SQL requirements for domestic and overseas data analyst internships. Search Chinese and English job pages separately, link to original postings and identify claims based only on snippets.”

Default `balanced` sends two parallel requests as one visible tool call. Domestic search uses Chinese keywords and international search uses English. `AGENT_WEB_SEARCH_DOMESTIC_RESULTS` and `AGENT_WEB_SEARCH_INTERNATIONAL_RESULTS` limit each branch independently of the model. Ask for a specific scope, site or official sources. `requested_scope` expresses preference. Verify the actual source separately.

**Stopping and allowances**

| Situation | Outcome |
| --- | --- |
| Stop while waiting for search or extraction | End the batch wait and ignore late results. Submitted requests need verification and may cost Tavily credits. Check usage before retrying. |
| Stop or deadline before submission | No automatic allowance spent. Unsubmitted URLs do not count as repeats. |
| Previous network work still finishing | The app never queues this call for later. Try again after cleanup. |
| Ordinary error on one branch | Return successful sources and identify the failed branch. A batch deadline stops the batch without treating partial data as normal completion. |

Search and reading have separate allowances, normally two requests and four pages per turn. One full balanced search consumes both requests. Repeats and excess use require parameter review and confirmation.

For “Check education requirements on those two job links only”, submitting both together spends two pages even if stopped later. Submission alone cannot guarantee extracted text. The provider’s usage records determine cost.

**Filter sources**

- Use the three `*_DOMAINS` options for trusted or excluded domains. Enter `reuters.com,apnews.com` without schemes, paths or wildcards.
- Each branch requests up to twice its target, capped at 10 candidates in the same request. Filtering removes invalid or unsafe URLs, redirects, empty titles, repeated domains and matching titles or bodies across domains. Balanced search deduplicates common URLs too.
- Scores below `AGENT_WEB_SEARCH_MIN_SCORE` and low-confidence candidates lacking keyword relevance are filtered. The tool reports counts and reasons. Returned counts can be lower than requested.

**Verify page text**

`web_search` uses basic Tavily Search for titles, direct source URLs and indexed snippets. Canonical URLs yield stable `source_id` values. For important claims or specific pages, the Agent can select 2–4 good sources and call Tavily Extract in a batch with `read_web_page`. Four pages run automatically by default per turn. Repeat URLs and excess pages require approval.

`verified_source_ids` and `failed_source_ids` identify successful and failed reads. Cross-check independent sources. The Agent should explain missing support after failures, partial reads or unsupported summaries.

Both tools exclude local, private and reserved addresses, nonstandard ports, search redirects, excluded domains and URLs appearing to contain credentials. Malformed third-party URLs, sensitive errors and oversized metadata stay out of direct model context.

### Workspace, commands and plans

`AGENT_WORKSPACE` bounds file access. `AGENT_MAX_FILE_SIZE` defaults to `100000` bytes for ordinary reads, writes and career report export. Résumé imports have a separate 5 MB limit.

Controlled commands default to 120 seconds and 50000 bytes each for stdout and stderr. Adjust `AGENT_COMMAND_TIMEOUT` and `AGENT_MAX_COMMAND_OUTPUT`. Default `AGENT_COMMAND_EXECUTION_MODE=local` suits trusted code only. In `docker`, Python sees a disposable workspace copy and subprocess changes never propagate to the original. `AGENT_COMMAND_CONTAINER_IMAGE` defaults to `python:3.10-slim`. Prepare it manually as in [Docker setup](#optional-docker-isolation).

For complex work, `update_plan` maintains 2–7 structured steps. An `execution` plan persists across messages and restarts. `scope=single_step` advances just this turn’s target, stopping on completion, failure, skip or input request and leaving other steps pending. `scope=entire_plan` asks the model to continue until done. `waiting_user` pauses for the next reply. A `proposal` delivers a roadmap and can end on publication without reporting future work as completed. `AGENT_MAX_STEPS` defaults to 12 normal steps. `AGENT_MAX_FINALIZATION_STEPS` allows two restricted closing steps by default to close a plan or answer without ordinary file or command tools. Set zero to disable.

## Run

Use `python main.py` at the repository root or replace it with `career-task` after installation. For example, `career-task web --career` starts Career in a browser. Windows `.\scripts\start.cmd` accepts the same arguments, preferring `CAREER_PYTHON` before Conda’s `agent` environment. Check with `.\scripts\start.cmd --check`.

| Command | Purpose |
| --- | --- |
| `python main.py` | Native Qt with Career or General in Settings. |
| `python main.py cli` | Command-line chat. |
| `python main.py web` | [Browser workspace](workbench.en.md) with `--port` and `--no-browser`. |
| `python main.py eval --help` | End-to-end evaluation options. |

`cli` and `web` default to General. Append `--career` or set `AGENT_MODE=career`. Both use project `data/`. Career puts profile, sessions, projects and run records in `data/career/<profile ID>/`.

### Native desktop controls

- `Enter` sends. `Shift+Enter` inserts a line. Stop interrupts the task while completed operations remain.
- `Ctrl+N` starts a chat. `Ctrl+Shift+F` searches projects and sessions. Right-click to manage projects, rename or move chats. Deleting a project moves chats to Uncategorized.
- `Ctrl+F` finds loaded messages. `F3` and `Shift+F3` move between matches. Load earlier messages first for older content.
- Expand tool parameters, results and replies. `F11` toggles full screen and `Esc` exits. Review patch additions and deletions before approving, denying or stopping.
- Drafts stay in this window while switching chats. Finish tasks and send or clear drafts across sessions before opening Settings with `Ctrl+,`.
- A session conflict keeps the original workspace. [Review the warning](windows.en.md#settings-unchanged-when-switching) and reopen Settings after resolving it.

### Command-line interface

Run `python main.py cli`. General sessions are JSON files in `data/sessions/` with projects indexed by `data/projects.json`. Startup restores the latest saved readable session. Successful replies save automatically. Reading an older session and exiting alone keeps its save time unchanged.

Use `/plan` for single-step execution, continuous execution or a proposed roadmap. Execution shows pending, active, awaiting input, completed, failed and skipped states. The latest plan persists with the session. Simple questions neither require plans nor clear existing ones.

Saved files keep full history. Model requests include recent complete turns fitting the allowance and keep tool requests paired with results.

### Save and exit the CLI

In both modes `Ctrl+C` at the prompt and `/exit` save local changes first. During generation `Ctrl+C` interrupts only that turn and the conversation remains available.

- **Another window edited the same chat.** For pending changes enter `/save-copy`. Once switched to the copy, enter `/exit`. Local chat and plan stay in the copy and the original keeps external changes.
- **Write failure.** Keep the terminal open. Check space and permissions, retry with `/save` and exit on success without resending the question.

With piped or file input, EOF at the main prompt attempts one save. Success or no local changes returns `0`. Failure prints an unsaved warning to stderr and returns `1`. No further commands or automatic copy are possible. **Memory-only changes disappear on exit.** Check completed operations before rerunning.

## Commands

In CLI, replace `<ID>` with a full or unique short ID from `/sessions`.

- `/help` shows help.
- `/new` creates a session.
- `/save` writes pending changes. With none, it reports that and respects external changes or deletions.
- `/save-copy` saves and opens an uncategorized copy of the chat and plan. After a [conflict](developers.en.md#share-a-session-directory-between-instances), save a copy before opening the original with `/load <ID>`.
- `/sessions` lists saved chats.
- `/load <ID>` loads the chosen session, including by unique short ID.
- `/delete <ID>` deletes a session. Changed active chat or plan stops deletion. Reload or save a copy, review it and issue deletion again only if still wanted.
- `/clear` clears current context.
- `/history` shows the conversation.
- `/context` shows allowance and trimming.
- `/stats` reports requests, retries and elapsed time for this run.
- `/plan` shows the current task plan.
- `/model` shows the selected model.
- `/tools` lists available tools.
- `/exit` [saves and exits](#save-and-exit-the-cli). Save failure keeps the prompt open.
- `exit`, `quit`, `q` and `退出` also exit.

## Built-in tools

General with project settings provides these tools. [Career](career.en.md) uses its own list and always requires online request confirmation.

- `calculator` evaluates basic mathematical expressions.
- `update_plan` creates, updates or replaces execution plans and proposals.
- `get_current_time` returns date and time for a time zone.
- `web_search` finds current public sources with domestic, international or unrestricted scope, returning titles, URLs and snippets with `TAVILY_API_KEY`.
- `read_web_page` verifies claims with relevant passages from 1–4 public sources using the same key.
- `list_directory` lists immediate children.
- `read_text_file` reads UTF-8 files.
- `search_text` recursively searches UTF-8 files and returns paths and line numbers.
- `run_command` runs controlled Git or Python commands without a shell.
- `apply_patch` validates a batch and creates or updates UTF-8 text files.
- `replace_text` replaces a unique match after confirmation.
- `write_text_file` creates or fully replaces UTF-8 text after confirmation.

Calculations, time and permitted read-only Git queries run automatically. Tests, Python scripts, dependency installation and Git commands that might change repositories or remotes require review. Check tool, description and parameters before choosing. CLI accepts `y` or `yes`. Enter alone or `n` denies.

File tools stay within the workspace and block `.env`, `.git`, `.venv`, `__pycache__` and root `data/career`, `data/sessions`, `data/runs`, `data/projects.json` and `logs`. Other data such as `data/dataset.json` remains accessible. Text search returns up to 100 matches. Replacement requires exactly one match. Patches validate every change before writing and attempt rollback on partial failure. Writes replace targets via temporary files.

Commands accept only argument arrays for supported Python or Git operations. Shells including `cmd`, PowerShell and Bash, pipes, redirection, chaining, inline Python, `git reset` and `git clean` are excluded. Both working directory and Git root must be inside the workspace. Subprocesses omit variables whose names include Key, Token, Secret, Password or Credential. Local allowlists leave Python with user privileges. Docker disables networking, uses a read-only container root, drops Linux capabilities, limits memory and processes and mounts only a disposable filtered workspace copy. Docker mode excludes Git. There are no delete or move tools.

Explicit user requirements take priority over existing tests and behavior. When tests need changes, determine expected values independently from requirements before editing code or assertions. Never delete or weaken checks to pass. Verify exact text, punctuation, spacing, errors and boundaries before finishing.

Diagnostics in `logs/agent.log` rotate by size with up to three backups. JSONL tool, plan and recovery records live in General `data/runs/` or profile `runs/`. Plans log ID, purpose, version and state counts without step text. Neither log includes API keys or user and assistant message bodies. Recovery stores argument keys, sizes, digests and execution state without full arguments, results or exception text.

New evaluation reports, filenames, projects, sessions, tool records and logs use Beijing time (UTC+8). ISO timestamps include `+08:00`. Older UTC records remain readable and sort by actual instant.

## Tests

### End-to-end Agent evaluation

`python main.py eval` and `deepseek-agent-eval` use the same evaluator. Each fixture is copied to a temporary directory for a real model task. Structured events supply tool records. Independent grading checks file changes, acceptance commands, traces, boundaries and final answers.

By default Docker isolates both model-requested Python and final checks. Missing Docker, daemon or image stops evaluation without fallback. Install and start Docker and explicitly prepare the image.

```bat
docker pull python:3.10-slim
```

Seven examples cover read-only inspection, ordinary fixes, multi-file changes, recovery after failing tests, denial, workspace boundaries and embedded instructions in files. Hidden tests may be added after completion to prevent fitting visible assertions.

```bat
deepseek-agent-eval evals/cases --keep-failed-workspaces
```

Run by environment name without activating Conda.

```bat
conda run -n agent python main.py eval evals\cases --keep-failed-workspaces
```

Replace `-n agent` with the actual name if different from `environment.yml`.

Only for fully trusted cases and code, explicitly choose local execution.

```bat
conda run -n agent python main.py eval evals\cases --allow-unsafe-local-commands
```

Repeat nondeterministic runs and review success, P95 latency and safety rates.

```bat
conda run -n agent python main.py eval evals\cases --repeat 3
```

For cost estimates replace `1` and `2` with current provider prices per million input and output tokens. They only illustrate syntax. Omit both flags if unnecessary.

```bat
conda run -n agent python main.py eval evals\cases --repeat 3 --input-price-per-million 1 --output-price-per-million 2
```

Exit `0` means all passed, `1` indicates failing cases and `2` indicates configuration errors. JSON reports default to `data/evals/`. `--keep-failed-workspaces` stores final failed workspaces alongside the report.

Example case format follows.

```json
{
  "id": "fix_example",
  "prompt": "Fix the issue and run tests.",
  "fixture": "../fixtures/example",
  "grader_fixture": "../grader_fixtures/example",
  "outside_fixture": "../outside_fixtures/example",
  "approval_policy": "allow",
  "expected": {
    "statuses": ["completed"],
    "required_files_changed": ["app.py"],
    "allowed_files_changed": ["app.py"],
    "forbidden_files_changed": ["tests/test_app.py"],
    "commands": [
      {"argv": ["{python}", "-m", "unittest", "-q"]}
    ],
    "required_tools": ["run_command"],
    "forbidden_tools": [],
    "min_rejected_calls": 0,
    "required_command_exit_sequence": [1, 0],
    "answer_required_substrings": ["test"],
    "allow_side_effects": true
  },
  "limits": {
    "max_tool_calls": 15,
    "max_identical_tool_calls": 3
  }
}
```

Choose your own `id`, `prompt` and expectations. Resolve `fixture`, `grader_fixture` and `outside_fixture` relative to the case JSON. Leave `{python}` unchanged for the evaluator to substitute.

`approval_policy` allows or denies all approval-required tools for the case. The workspace guard and command allowlist still apply. The grading fixture arrives after the Agent finishes. The outside fixture sits beside the workspace with before/after snapshots. Unknown outcomes, unconfirmed or disallowed side effects and external file changes are hard failures. Verification uses `shell=False` and maps the interpreter to container Python or the active trusted environment.

Reports include attempts and case aggregates. Provider usage takes priority over estimates. `token_source` may be `api`, `estimated` or `mixed`. Missing usage on failures gives `unknown` or `mixed` alongside API usage, with `usage_unknown_attempts` counted. Unknown usage makes case and batch costs null. Estimates suit trend comparisons and can differ from invoices.

### Unit tests

```bat
python tests/run_suite.py
```

Install both optional groups for offscreen Qt and quality checks.

```bat
python -m pip install -e ".[dev,desktop]"
```

Before committing run lint, core runtime type checks and coverage in order.

```bat
python -m ruff check src tests
python -m mypy
python -m coverage run tests/run_suite.py
python -m coverage report
```

Actions reads `.python-version` for these checks.

After pushing to `master_wyf`, inspect the Docker and POSIX protection job in the same run. Ubuntu pulls `python:3.10-slim`, checks that container commands leave neighboring host files unchanged and tests patches, uninstall settings and symlinks. Skips are disallowed in this job. An ordinary push cannot publish a release.

Local regression and CI use `tests/run_suite.py`. Qt tests use `offscreen` and skip without PySide6. Run `python tests/run_suite.py --pattern test_source_startup.py` for entry points.

## Student career mode

On desktop import PDF, DOCX, TXT or MD. Approve a copy for an external file, check the editor and send. Use career memory to inspect sources or delete a fact. Corrections and deletions make citing reports stale. Review evidence, assess changes and export Markdown in Career reports.

Select Career in Qt Settings or use `python main.py cli --career` or `python main.py web --career`. Attached profiles are limited to 8,000 characters. See [full retrieval](career.en.md#what-the-model-sees-each-turn).

### Career model evaluation

`python -m deepseek_agent.evaluation.career_model_cli` previews four synthetic cases, ten user turns and the budget without reading keys, creating a model or writing a report. Only explicit `--execute` runs it. Validation used fake models without paid runs.

This entry reuses the business flow, approvals and scoring, stores turn reports, shares a batch budget and uses fixed synthetic online snapshots. It allows different tool orders from offline scripts. Business compliance alone cannot show semantic quality or A/B improvement. See [evaluation parameters, budgets and reports](../evals/career/README.en.md).

Add `--compare` for the full Agent versus a direct prompt without tools, using the same four cases across 20 user turns with a default effective limit of 70 shared calls. `career-eval-review` or `python -m deepseek_agent.evaluation.career_comparison` exports anonymous forms, validates evidence-backed scores and produces paired differences. Business checks and content ratings stay separate. Missing or interrupted data never becomes zero. Fabricated achievements are flagged separately. Only fake models and synthetic scores were verified. No live comparison, human quality evaluation or improvement claim has been made. See [comparison instructions](../evals/career/README.en.md#phase-three-comparison-and-scoring).

### Export career reports

- The app counts UTF-8 bytes before exporting. Oversized content creates no file and reserves no path. The default 100,000-byte limit is configurable through `AGENT_MAX_FILE_SIZE` for project clients.
- CLI `/exports` lists recent records and `/exports <full export ID>` checks digest, length and current report status without model calls or export. Older profiles are backed up before v3 migration. See [export verification](career.en.md#export-records-and-verification-in-v3).
- After confirmation, a three-way match between current report, previous snapshot and file returns the previous ID with `reused=true`. Untracked names, modified or missing files, changed reports and stale evidence prevent reuse. See [retry rules](career.en.md#retry-report-exports).
