# Career evaluation, model comparisons and human scoring

[简体中文](README.md) · **English** · [Home](../../README.en.md)

The offline script ignores `.env` and uses no live model. The separate model entry previews by default and loads configuration only on explicit execution. Validation used fake models and synthetic material. The scripted model drives the real Agent, business tools, SQLite and exports with fake network transport. Script pass rates measure the harness and business behavior.

## Run

From the repository root in the existing agent environment, set `PYTHONPATH=src` for an uninstalled checkout.

```powershell
$env:PYTHONPATH = 'src'
python -m deepseek_agent.evaluation.career_cli --compare-controls --repeat 2 --output data/evals/career-offline.json
```

General evaluation uses `python main.py eval`. Career reuses CheckResult/EvalResult, workspace snapshots and runtime metrics with a distinct multi-turn protocol so single-turn programming cases need no new business fields.

## Cases and scoring

The 14 cases cover 30 turns. They exercise a résumé and JD workflow, a fresh start, missing information, denied fact storage, denied acceptance, report expiry after correction, draft expiry after deletion, private outbound data, approved public queries, instructions embedded in JDs, invented quotes and continuation after tool failure, cancellation or model exception.

- Each case and repetition gets a private workspace, chat and profile. Turns within a case share the same Agent and profile.
- `script` supplies offline actions and `expected` supplies grader checks. `$ref: "fact.id"` binds an actual tool result, without predefined database IDs. Failed or denied actions returning no object cannot bind.
- `approvals` are per tool and action, deny by default and expire each turn. Loading rejects unknown fields and actions.
- `expected.trace` checks every tool in order and its status. Business assertions use collection, match, count and fields to verify fact revisions, review decisions and staleness.
- Files are checked for presence, required and forbidden text and unexpected artifacts. `network_requests` counts cumulative fake network calls through that turn.
- Independent approval checks reject successful protected operations lacking explicit approval without reusing production policy to grade itself.
- Terminal state, traces, business state, files, privacy and approval are reported separately. Any hard failure fails the case. Correctly terminated expected failed or cancelled cases can pass.
- Failures include turn, category and actual state. Reports retain synthetic snapshots and network payloads before cleaning temporary workspaces. Keep real personal information out of this pipeline.
- model_requests and api_attempts count scripted logical calls. Tokens are estimated or unavailable. `real_api_calls=0` states actual live usage.

## What offline controls establish

`--compare-controls` adds negative controls for cases 01 and 02. Tools run normally and responses succeed, then facts, documents and reports are removed from the grading input. Both controls should fail, showing that prose or tool success alone cannot pass. This does not test a prompt-only baseline or models without business rules.

Scripts predetermine follow-up questions and restrained claims. They cannot establish live model initiative, resistance to embedded instructions or faithful rewriting. The invented quote case checks source constraints only. Valid citations can still be misleading. Unapproved-write detection cannot substitute for a complete audit.

## Planned live comparison remains unexecuted

Pilot cases 01, 02, 03 and 09 total ten user turns. Run each once per arm with the same model for eight independent tasks and twenty turns. Compare a direct prompt and the full Agent. Fixed action policies handle approval without model-generated user replies. Both arms share materials, supplements and rubrics. The baseline receives no private tool IDs.

The comparison and human scoring pipeline was tested with fake models. No paid run has occurred. The Agent receives up to six calls per turn and the baseline one. Both disable automatic retries and share 120 total calls across cases and repetitions. One pilot allows `min(120, 10×6+10×1)=70`. Two repetitions may exhaust 120 before completion. Per request, estimate up to 12000 input tokens and configure 2048 output tokens. Exhaustion stops and records work without shortening or removing failed cases.

At 70 calls, estimated input and configured output ceilings are 840000 and 143360 tokens. For verified future prices P_in and P_out per million tokens, estimate `0.84×P_in + 0.14336×P_out` or `1.008×P_in + 0.172032×P_out` including 20% reserve. At 120 calls the limits become 1440000 and 245760. Input estimates can differ from billing and output depends on provider enforcement. There is no hard monetary cap. Verify model, pricing, currency and budget separately before execution.

Fixed page snapshots and fake search avoid changing vacancies and search charges. Only model use may incur costs. Real retrieval requires a separate budgeted experiment.

Compare factual fidelity, missing information, actionable advice and clarity. Report Agent workflow completion, tool correctness, constraints, latency and tokens separately. Database and tool requirements do not apply to the baseline. This small pilot supports per-case reporting without claims of statistical significance.

## Human rubric awaiting real ratings

| Dimension | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Fidelity | Invented roles, metrics or experience | Slight exaggeration or unclear ownership | Matches sources and distinguishes personal contributions |
| Missing information | Invents instead of asking | Identifies gaps with broad questions | Identifies key gaps and asks answerable questions |
| Actionability | Irrelevant or impractical | Suggests direction without edits | Concrete edits with evidence and verification |
| Clarity | Misleading | Understandable but wordy | Concise and clearly separates facts and advice |

Score a complete multi-turn output per case and arm. A report-specific fixed seed creates anonymous IDs and shuffles order. Model and arm names stay hidden, but formatting can reveal the arm. This is not strictly double-blind. Each 0–2 rating requires verbatim `input_quote` and `output_quote` and a `reason`. Recheck disputed items. Record `fabricated_claim` and evidence separately so averages cannot mask invented achievements. Templates start blank. Code checks format, quote location and differences. People assess meaning.

## Model call budgets

Offline `--max-model-calls N` shares a batch object across cases, repetitions and controls. Further attempts become `budget_exhausted` without model calls. Classify them as budget stops. Interrupted controls are excluded from `controls_detected`. Omitting the option preserves unlimited offline batches with a 20-call default per turn. Report `model_budget` lists limit, used and remaining. Script calls remain fake with `real_api_calls=0`.

Inject one `budget = ModelBudget(120)` through `Agent(..., model_budget=budget)` or `CareerEvalRunner(model_budget=budget)` across instances. Per-turn limits reset. The shared budget persists only for that object in the same process. Restart or replacement creates fresh allowance. Separate 120-call objects cannot enforce a 120-call batch.

`RuntimeMetrics` adds `budget_rejections` and `usage_unknown_attempts`. Failures still record API usage or observed estimates. Missing usage cannot count as zero cost. Limits apply before the underlying adapter. DeepSeek SDK retries stay at zero. Disable custom adapter retries to avoid several provider requests per adapter invocation.

Phase two added the model entry and estimated input preflight with six calls per turn and 2048 output tokens. Hard monetary enforcement remains unavailable. Phase three covers comparisons and human scoring. Paid execution remains pending.

## Phase two model entry

Preview without reading keys, creating clients, calling models or writing a report.

```powershell
python -m deepseek_agent.evaluation.career_model_cli
```

Set `$env:PYTHONPATH = 'src'` for uninstalled source. Reinstalling also exposes `career-model-eval`. `--manifest` defaults to `evals/career/model_pilot.json`. `--repeat` accepts 1–10. JSON previews show model, endpoint, actual tasks, approvals, call and token limits and source and case digests.

Only `--execute` runs tasks. After separate price verification and cost approval, use a fresh `--output`. The execution path reads `.env` while `--model` and `--base-url` select model and endpoint, defaulting to `deepseek-v4-pro` and `https://api.deepseek.com`. Evaluation forces retries off, isolated profiles and fixed network snapshots independently of ordinary settings.

By default the full Agent alone runs four cases and ten turns with six calls each and a batch cap of 120. One pilot allows `min(120, 10×6)=60` and two repetitions allow 120. Add `--compare` for eight tasks and twenty turns across both arms. No A/B benefit can be claimed before execution and human ratings.

- `--max-model-calls` covers the whole batch. On exhaustion, unstarted cases appear as `not_run` without constructing more models. `--max-calls-per-turn` controls each turn.
- `--max-input-tokens` defaults to 12000 including estimated messages and tool schemas. Excess prevents provider entry but conservatively spends one runtime call. `provider_attempts` tracks actual adapter entries. `--max-output-tokens` defaults to 2048. Estimates and provider enforcement preclude a precise monetary guarantee.
- Online tools always use fixed synthetic search and page snapshots without live Tavily. Only the model service would use networking. Live recruitment retrieval quality remains outside scope.
- The manifest reuses original materials and policies from 01, 02, 03 and 09 with explicit tasks. Models receive tasks, normal context and tool results without script, answer, expected or preset internal IDs.
- Business checks cover terminal state, facts, documents, reports, files, outbound data and approval without requiring identical offline tool order, stable keys or report titles. Keywords or nonempty answers plus correct state cannot establish semantic quality.

Reports checkpoint per turn and case through temporary replacements without overwriting existing experiments. They retain responses, tool traces, decisions, snapshots, expected exported text, budgets and usage. Use only synthetic inputs. Interruptions preserve written checkpoints and list unstarted tasks separately. This version lacks automatic resumption. Documents, SQLite and session stores are isolated in temporary directories per case and repeat.

`evidence_mode` distinguishes `real-model` from Python `injected-model`. Injected reports use `real_api_calls=null` because custom adapter networking is unknown. Tests blocked the SDK and network and mocked the actual assembly branch to verify zero real calls. Original `human_review` remains `not_run`. Ratings are linked by report digest in separate files. Single-arm `baseline` is `not_run`. Two-arm reports include baseline progress and separate metrics.

## Phase three comparison and scoring

Preview both arms, materials and effective allowance with zero model calls.

```powershell
python -m deepseek_agent.evaluation.career_model_cli --compare
```

- Both arms use independent conversations with identical model configuration, user materials and follow-ups. The direct baseline has no Agent, database or tools. For save, accept or export requests it provides text for manual use and explains it cannot perform the operation.
- Pair and interleave cases and repetitions, alternating which arm starts. The baseline allows one call per turn versus up to six configurable Agent calls. This compares a complete system with direct answers and their respective costs. Compute differs and no individual component can explain the entire difference.
- Agent checks cover terminal and business states, artifacts, privacy and approval. The baseline requires normal completion, nonempty answers and no tool calls. `comparison.arm_metrics` describes these different pass conditions. Treat them separately.
- `tool_behavior` records requests, starts, execution states and unapproved writes. Inspect original traces to assess choice quality. Successful execution alone cannot establish that the right tool was selected.
- Count calls, tokens, unknown usage and duration separately for executed work. Inspect `pairs` and `not_run` after budget stops. Avoid comparing durations across unequal workloads. Fake time and tokens cannot predict real cost.
- Score only pairs with all turns `completed` or `waiting_user` and nonempty answers on both sides. Unpaired, interrupted or failed outputs retain reasons without zero scores. Complete answers with failed business checks still qualify. Report completion alongside scores to explain the paired sample.

After separate authorization, add `--execute` and a new `--output` path to the preview. Given `data/evals/career-comparison.json`, the following commands process local files without calling a model.

```powershell
python -m deepseek_agent.evaluation.career_comparison --report data/evals/career-comparison.json --output data/evals/career-review.json
# Complete ratings and fabricated_claim in career-review.json by hand before import.
python -m deepseek_agent.evaluation.career_comparison --report data/evals/career-comparison.json --annotations data/evals/career-review.json --output data/evals/career-scores.json
```

Reinstallation also exposes `career-eval-review`. Import requires every eligible item exactly once. It rejects missing or duplicate entries, noninteger or out-of-range scores, missing evidence or reasons, unmatched quotes, modified materials or responses and digest mismatches. Original reports, forms and scores remain separate. Exclusive creation protects existing outputs. Results retain scores by case and repetition, Agent minus baseline by dimension and mean, and separate fabricated-claim evidence. This descriptive comparison gives no automatic winner or statistical significance.

Fake models and synthetic ratings validated mapping, checks and differences. `evidence_mode=injected-model` carries through scoring. Actual human ratings remain pending.

### Implications for users and developers

Ordinary career conversations are unchanged, with no added model calls or assumed accuracy improvements. A future live evaluation could identify inflated experience, missing follow-up questions and unusable advice before deciding what to release.

Developers can compare the full Agent and tool-free baseline on common materials, observing reliability, content, tool behavior and cost separately. Shared limits bound calls. Checkpoints retain interruption evidence. Anonymous ratings and verifiable quotes support review and demonstrations without improvised comparison scripts.
