# Early iterations and validation records

[简体中文](history.md) · **English** · [Home](../README.en.md)

These are historical results and limitations as recorded at each stage. See [architecture](architecture.en.md) for current behavior.

Before Qt became the default, the original Web workspace had Chinese welcome screens for [General](images/workbench.png) and [Career](images/career.png). See the [current Web workspace](workbench.en.md) for today’s controls.

### Core refactor on 2026-11-21 before evidence improvements

The local `agent` Conda environment passed 139, 150 and 157 relevant tests respectively. Each step passed before the next began.

Final commands at the repository root were as follows.

```powershell
python -B -m coverage run -m unittest discover -s tests -v
python -B -m coverage report
python -B -m ruff check src tests --no-cache
python -B -m mypy --no-incremental
git diff --check
```

- Discovery found 378 tests. 377 passed. Docker Desktop was unavailable, skipping one container write-boundary test.
- With branch measurement enabled, 79% total coverage exceeded the existing 75% threshold.
- Ruff, Mypy on 83 configured source files and whitespace checks passed.
- Ten new tests covered architectural boundaries, transaction rollback, client consistency and event rendering.
- On Windows the test process set `GIT_CONFIG_COUNT=0`. Restoring mocked environment variables had dropped injected empty configuration values, causing `git init` failures. Global Git settings stayed unchanged.

Offline automated verification excluded paid models, live network services, real model quality evaluation and comprehensive manual GUI acceptance.

### Evidence dependencies on 2026-11-21

Two regression tests first failed because the old implementation accepted free-text reports without citations and generated reports from drafts after facts were corrected. The changes introduced structured content, draft dependencies and migration from v1 to v2.

- Fourteen tests in `test_career_evidence.py` covered combined body, edit and draft dependencies, updated and deleted facts, separate general advice, tool and application paths, draft deduplication and rebuilding, migration retention, backup failures, rollback, committed WAL data and future-version refusal.
- All 56 relevant tests passed. Of 392 discovered, 391 passed and one skipped without Docker.
- Branch-enabled total coverage reached 79.61% against 75%. Ruff and Mypy on 83 configured files passed.
- Existing career and entry tests switched to structured reports without losing business assertions. A separate regression blocks acceptance and export through legacy Markdown input.
- Only temporary databases and synthetic data were used. No real profile migration, external model calls or complete manual GUI checks took place.

### Outgoing career searches on 2026-11-21

Fake transport reproduced outbound phone numbers in search, email addresses in extraction questions and rejection ignored within automatic allowances. All three tests initially failed. Twelve tests in `test_career_privacy.py` cover sensitive content, encoding, full preview, zero requests after denial or cancellation, bilingual approval, ordinary job queries and General compatibility.

- All 90 relevant tests, Ruff, Mypy on 85 files and diff checks passed.
- The initial full run exited abnormally during an existing balanced search cancellation test when a background thread collected UI objects left by earlier tests.
- A temporary runner disabled automatic cyclic collection and collected on the main thread after every test. Of 404 discovered and run, 403 passed and one skipped without Docker. Branch-enabled total coverage reached 79.71%. No GUI tests were removed and no assertions changed. Only test-time collection timing differed.
- No live search, paid model or real personal material was used. Historical log redaction and broader model request privacy remained outside scope.

The repository’s `tests/run_suite.py` later replaced that temporary entry. Current local and CI instructions are in the [README](../README.en.md). The following results retain their original scope.

### Offline career evaluation on 2026-11-22

An independent multi-turn entry left the General single-turn EvalRunner unchanged. `evaluation/career_cases.py` strictly loads cases. `career_script.py` manages scripted actions and approval by operation. `career_runner.py` isolates Agent, SQLite and mock networking and collects turn results. `career_graders.py` checks business state, traces, artifacts and outbound data. `career_cli.py` produces reports using shared CheckResult/EvalResult, workspace snapshots and runtime metrics.

Running 14 synthetic cases across 30 turns twice gave 28/28 passes. Removing business snapshots from two successful workflows failed both controls on business state despite unchanged tool traces and answers. This tested grader sensitivity only.

All 82 relevant tests passed. Of 410 total, 409 passed and one skipped without Docker. Coverage reached 80.06%. Ruff, Mypy on 90 files and diff checks passed. The temporary main-thread runner kept GUI tests enabled. The offline 0/1 log came from a negative test of failing reports and nonzero exit codes.

The ignored generated report was `data/evals/career-offline.json`. Real API calls were zero. Human scoring, a live prompt baseline and cost and quality comparison were pending. See [pilot limits, formulas and rubric](../evals/career/README.en.md).

### Windows CI runner and main-thread collection on 2026-11-22

In Actions runs for `aeb1bd0` and `ba1acf3`, Ruff and Mypy passed but cross-thread collection terminated the test process. The first run had even printed unittest success. Local validation used a temporary main-thread runner while CI still invoked discovery directly.

- The permanent `tests/run_suite.py` entered CI and documentation. During tests it disables automatic cyclic collection, explicitly collects on the main thread after each case and at completion, then restores the previous state. Background-thread invocation is refused. Empty or failed suites return nonzero.
- The search cancellation fixture’s `HalfBlockingTransport.release()` waits for tracked worker exit after release. Production cancellation still responds immediately.
- Separate processes verified failure and empty-suite exits. Additional tests verified collection state restoration. GUI coverage and thresholds stayed intact.

Product-wide collection stayed unchanged. Verification excluded live search and model APIs.

Four new runner checks and 31 search tests passed. CI-equivalent `python -m coverage run tests/run_suite.py` recorded 413 passes of 414, one Docker skip, exit 0 and 80.06% coverage. The first full run also exited 0. An intervening successful log lost its exit code after disconnection, prompting a final recorded rerun. None of the three reproduced the issue. Ruff, Mypy on 90 files and `git diff --check` passed. Both initially enabled and disabled GC states were restored. At this checkpoint the changes awaited commit, push and remote verification.

### Repeated fact saves on 2026-11-22

After validating sources, `CareerUseCases.save_fact` reads by key in the existing transaction and compares category, statement, source_id and source_quote. An exact match returns the original without writing facts or fact_history or advancing generation. Application and tool approvals still precede the use case. Source or content changes increment revision and invalidate older dependencies.

The existing transaction, schema and return type required no migration. Comparison uses one stable key within the current profile. No global request table, cross-profile deduplication or semantic merging was introduced. Request-level idempotency and persistent task recovery remained future work.

Eight new regressions first produced six failing assertions including restart cases, exposing revision inflation, accidental expiry and eviction of real history. They also covered each field changing independently, fresh approval, current-turn sources, key and profile separation and retry with a new tool_call_id.

All eight then passed and 72 career tests passed. The permanent runner recorded 421 passes of 422 with one Docker skip, exit 0 and 80.07% coverage. Ruff, Mypy on 90 files and diff checks passed. Temporary profiles and mocks left real profiles, models and search APIs untouched.

### Phase one model call budgets

`reliability/budget.py` locks shared allowances and checks and debits turn and batch together. Refusal at either level spends neither. `RetryingChatModel` spends a call before each underlying adapter invocation without refunds. `AgentRuntime` resets only the turn allowance on new user input. Closing steps share it. `Agent` and assembly accept a shared batch budget covering offline cases, repetitions and controls.

Exhaustion saves completed tools and sessions, returns `budget_exhausted` and gives a deterministic CLI notice without another summary call. `DeepSeekModel` passes configurable `max_tokens` following the [provider protocol](https://api-docs.deepseek.com/api/create-chat-completion/). Truncation still causes a protocol error. Incomplete arguments cannot execute. This added neither a monetary guarantee nor persistent allowance across restarts.

Failed and interrupted attempts retain API usage or input and observed output estimates with an unknown-usage count. Budget refusals do not count as actual attempts. Interrupted negative controls do not count as detections.

Two reproductions each made 31 calls under the old code against a 20-call limit. Added cases exercised retries, closing, sharing across Agents and turns, concurrency, output settings, cancellation, partial failures, fact persistence and batch evaluation.

Reports set case and batch `estimated_cost` to null when `usage_unknown_attempts` occurs. Known-usage cost regressions remained intact.

Both initial tests failed before implementation. Another reproduced an incorrect 0.0 cost before correction. Seventeen budget tests and the initial 86 related cases passed. Of 439 total, 438 passed and one skipped without Docker. Exit 0, coverage 80.20%, Ruff, Mypy on 91 files and diff checks passed. No live model or changes to real profiles or `.env`. The 0/28 output came from expected negative cases.

### Phase two career model entry on 2026-11-23

`evaluation/career_model_cases.py` reused synthetic inputs and business assertions from a pilot manifest with explicit tasks. Model cases omit scripts and reference answers. `career_model_cli.py` previews by default and loads configuration and models only on execution. The new `career-model-eval` command remains separate from offline evaluation.

`CareerEvalRunner.run_case` and `run_model_case` share isolated Agent and SQLite setup, OperationConfirmer, observations and CheckResult/EvalResult. Offline evaluation matches exact traces. Model mode preserves traces for analysis while checking business outcomes without fixed action order, keys or titles. Behavior and human quality scoring were scheduled separately.

Phase one ModelBudget defaults to six calls per turn and 120 per batch with 2048 output tokens and retries disabled. Preflight estimates the full request including schemas and blocks excessive input before provider invocation. Reports separate rejected preflight from provider_attempts. Fixed snapshots replace Tavily. Cases and repeats use separate temporary state with one instance across turns.

Reports start with exclusive creation and checkpoint by turn and case through temporary replacements, preserving observations and artifacts before exhaustion, failure or interruption. Initialization errors record only the exception type. Settings keys stay out. Existing reports cannot be overwritten and no automatic continuation runs. Source and case SHA-256 identify actual inputs and implementation. Live provider acceptance remained pending.

Two initial zero-call tests failed before the entry existed. All 16 new and 88 career tests passed. Fake models ran four cases twice with varied trace ordering, case isolation, denied approvals, exports, both limits, preflight, initialization failure, interruption and checkpoints. Mock providers tested real assembly with SDK and network blocked. Live calls were zero. A separate preview showed four cases, ten turns and a 60-call effective cap without reading keys or writing reports. Of 455 total, 454 passed and one skipped without Docker. Exit 0 and coverage 80.40%. Ruff, Mypy on 93 files and diff checks passed. No live, human or A/B evaluation occurred.

### Phase three model behavior and scoring on 2026-11-23

`career_model_cli --compare` added paired scheduling, reusing `load_model_cases` materials, approvals, Agent runner, checkpoints and one `ModelBudget`. Cases and repeats pair and alternate order. Four default cases total 20 turns with up to 60 Agent calls and ten baseline calls. The effective cap is 70 under a configured 120. Single-arm defaults remained unchanged.

`career_baseline.py` uses `RetryingChatModel` and existing budgets for direct multi-turn text without Agent, business storage or tools. Baseline checks only response protocol. Agent checks business outcomes. `career_runner.py` adds execution states and unapproved-write counts for model evaluation without altering production.

`career_comparison.py` separates execution and semantic quality. It groups pair completeness and costs and exports an anonymous empty four-dimensional rubric. People supply exact input and output quotes and reasons. Import verifies completeness, report digest, unchanged text and rating range. Separate outputs store paired differences and fabricated achievement evidence. No keywords, tool success rate or model replaces human scoring. Complete answers with failed business checks remain eligible. Interrupted and missing pairs are listed separately without zeros. Original reports retain pending review status. Score files link by digest and keep evidence type.

This system comparison varies tools, business context and calls per turn. Compute differs, small samples permit descriptive analysis only and output format may reveal arms. No live model, real network or actual human rating was used. No migration, Web page or dependency was added.

Two initial tests failed without `--compare` and the shared scoring module. A later empty-answer regression exposed an incorrectly retained pair. The fix excludes it while preserving complete pairs. All 13 new and 101 career tests passed. Fake models covered shared materials, scheduling and repeats, shared budgets, tool-free isolation, rating export and import, evidence and immutable samples, unstarted, interrupted and empty responses, retained business failures and separate fabrication flags. Of 468 total, 467 passed and one skipped without Docker. Exit 0 and coverage 80.69%. Ruff on src/tests, Mypy on 95 files and diff checks passed. Separate preview confirmed four cases, eight tasks, twenty turns, 70 effective calls and zero actual calls. Real quality scoring remained pending.

### Export records and verification on 2026-11-23

`CareerApplication` coordinates preparation, writing and completion. `CareerUseCases.prepare_export` validates dependencies, renders a snapshot and saves pending intent in one SQLite transaction. `ReportExporter.write_new` writes after commit. `finish_export` finalizes pending records only. Tool adapters convert `ExportUnconfirmedError` into a possible-effect error using runtime result_unknown. Exception bodies stay out of records.

Storage protocols added export reads and writes. SQLite v3 added exports with report and time indexes. Existing backup and transaction mechanisms preserve v1 and v2 copies. v1 migration tests retained evidence assertions with the final version updated to 3. Untracked dependencies remain unverified and old files receive no invented records.

`ReportExporter.prepare_target/inspect` enforces workspace boundaries and bounded reads, returning path identity or observations. `CheckExport` compares current digest and length with preparation, returning match, missing, modified, unreadable or workspace_mismatch separately from review and evidence status. Reads leave files and database unchanged. A match cannot establish current evidence. `ListExports` returns the latest 50 profile records, optionally filtered by report.

CLI `/exports [full export ID]` needs no model. `career_review` added read-only exports and check_export for chat. Automatic recovery, idempotent retry and cross-system transactions were outside this step. Only synthetic materials and temporary profiles were used.

Initial regressions failed on missing export_id and missing interrupted-record queries. All 18 new and 119 career tests then passed. A fake model drove a real Agent with KeyboardInterrupt after writing. A restart verified match read-only without replay. A separate subprocess used os._exit immediately after writing to confirm pending persistence. Other tests covered pre-write interruption, preparation and completion commit failures, file changes and deletion, workspace and profile isolation, status and revision changes, CLI zero calls, v2 backup, rollback and WAL retention. v1 evidence checks remained green.

Of 486 total, 485 passed and one skipped without Docker. Exit 0 and branch-enabled coverage 80.82%. Ruff, Mypy on 95 files and git diff --check passed. No live models, search or real migrations. Logs and coverage stayed outside the repository without real personal material.

### Safe export retries on 2026-11-23

Existing ExportReview, records and v3 storage required no additional component, tool name, migration or dependency. `CareerUseCases.find_export_for_retry` revalidates evidence, renders a snapshot and compares it with the latest intent for the path in one transaction. A targeted storage query reaches beyond the 50 displayed records. The application rechecks the file. A match returns the original ID and `reused=true` without creating intent, writing or changing status. Matching pending and unconfirmed files can be reused with the original result and explicit check time.

Untracked files, paths used by another report, changed snapshots, and modified, missing or unreadable files prevent reuse. Approval and freshness rules remain. Existing call fields stay compatible. New writes return `reused=false`. No background replay, automatic recreation or global request idempotency was added.

Previously `LocalReportExporter.write_new` checked absence before an overwrite-capable WorkspaceGuard.write_text. Another writer could create the target meanwhile. The export adapter now writes and flushes a temporary file in the same directory, validates the path, publishes exclusively through os.link and removes the temporary name. General file tools remain unchanged. A competing target or unsupported hard links cause failure without overwriting. This protects new file publication without guaranteeing a unique database record across processes or cross-resource exactly-once semantics.

The two initial regressions reproduced failed repeat exports and overwriting a file created after checking. All 16 new and 135 career tests passed. Coverage included reuse, identical untracked conflicts, equal-length modifications, missing and unreadable files, denied approval, changed report or evidence, restart reuse of pending and unconfirmed entries without rewriting history, older records beyond the displayed limit, aliases, isolation, publication races and unsupported hard links. A fake model drove success, conflict, modification and denial through the real Agent. New tool_call_id values after restart still used business records. File bytes, modification time and export records remained identical across reuse.

Of 502 total, 501 passed and one skipped without Docker. Exit 0 and branch-enabled coverage 80.90%. Ruff, Mypy on 95 files and git diff --check passed. No live model, search or real profile migrations. Temporary profiles and synthetic data were used with verification logs outside the repository.
