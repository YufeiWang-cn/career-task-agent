# Career mode for students in agent development and backend engineering

[简体中文](career.md) · **English** · [Home](../README.en.md)

Start with a résumé or one project. This workflow is designed for computing students applying to internships and graduate roles.

## Start

The [Windows](windows.en.md), [Mac and Linux](desktop-platforms.md#macos-and-linux-packages) installers and Qt from source share the v0.4.2 interface. [Switch languages](desktop-en.md#switch-languages) at the top right of setup or beside About at the bottom right of the workspace. Résumés, quotes and chat history keep their original wording. Career is selected on first launch. Enter your own DeepSeek API key, confirm the workspace and start. Change modes later in settings.

### Run from source

Run from the repository root. On all Macs and on ARM64 devices with Ubuntu 22.04 or Debian 12, use the [platform-specific Qt dependencies](desktop-en.md#run-from-source) instead of the first command. After installation, `career-task` also starts the app.

```powershell
python -m pip install -e ".[desktop]"
python main.py
```

To reuse the project’s `.env` and existing career profile, select another entry point.

| Client | Career command |
| --- | --- |
| Browser | `python main.py web --career` |
| CLI | `python main.py cli --career` |

Both also accept `AGENT_MODE=career`. Run `python main.py --check` to verify the interpreter, source location and dependencies without opening a window or calling a model. On Windows, `.\scripts\start.cmd --check` checks the launcher’s interpreter. See [installation and configuration](usage.en.md) and [Python API and offline examples](developers.en.md).

## Start with a résumé

1. In the desktop app select Import résumé and choose a local PDF, DOCX, TXT or MD file. After confirmation, files outside the workspace are copied into it under a new name. The original stays untouched. Review the relative path and prompt before pressing Send to involve the model. Pasting text also works.
2. Run a résumé diagnosis, review the highest priorities and answer questions about responsibilities, methods, verification and outcomes.
3. Provide a job description (JD) and request job analysis. The assistant considers agent, backend or mixed requirements and identifies evidence, gaps and preparation steps.
4. Before saving experience, check the statement, key, source and quote. Declining prevents the write.
5. Review each original passage, suggestion, reason and supporting fact. Request a saved review report. New reports start as drafts.
6. In Career reports, verify the quotes and confirm acceptance, rejection or export. Alternatively ask “Export this report to review.md” and confirm. First export creates a new Markdown file. Reusing the same path requires a match.
7. Practise a project interview for your target job one question at a time. Facts from feedback enter the long-term profile only after confirmation.

Without a résumé, start from scratch on the Qt welcome page or describe coursework, projects, competitions, research or practical experience in chat. After interviewing you and confirming facts, `build_resume_draft` assembles the first draft for the same review process. It keeps its evidence and cannot become a new source of personal facts.

The desktop and browser report lists and detail views show stale status without model calls. In Qt memory and reports, use `F11` for full screen and `Esc` to leave. Stale reports remain readable and rejectable. Accepting and exporting are blocked.

### Check notices for the current report

In v0.4.2 Qt, notices at the bottom of Career reports belong to the selected report. Export one review to `backend.md` and switch to another with the same title. The previous path disappears and stays cleared if you return. The exported file and record remain.

Refresh keeps the notice when the same report is unchanged. Review changes in another window, updated evidence or read failure clear it. Refresh does not inspect the file on disk. Check it with `/exports` below.

The v0.3.0 installers may retain notices from a previous report. Check the selection and status above the body.

### CLI commands

| Command | Purpose |
| --- | --- |
| `/resume resume.pdf` | Import a workspace-relative file. Quote paths containing spaces. |
| `/resume` | Paste multiple lines. Use `/end` on its own to submit or `/cancel` to cancel. |
| `/jd` or `/jd job.md` | Paste or import a JD. |
| `/diagnose` | Diagnose the résumé. |
| `/match` | Compare with the target job. |
| `/interview` | Start a project interview. |
| `/memory` | List confirmed facts, sources and reports. |
| `/exports` | List the latest 50 exports for this profile without a model call. |
| `/exports <full export ID>` | Check today’s file without a model call or new export. |
| `/forget <full fact ID>` | Delete a fact and its correction history after confirmation. |

Try `/resume examples/career/student_resume.md`, then `/jd examples/career/agent_backend_internship.md` and `/match`. Both students and openings in these samples are fictional.

## Long-term memory and versions

- Qt separates sessions and profiles by workspace. Select the original folder and Career in settings to recover earlier records. Windows installer and source Qt share `%LOCALAPPDATA%\CareerTask\workspaces\<workspace ID>\data\career\default\`.
- Web and CLI share `data/career/<profile ID>/` under the project. Changing `AGENT_WORKSPACE` alone keeps the profile. Select another with `AGENT_CAREER_PROFILE_ID=student_01`. Each includes `profile.sqlite3`, sessions, project groups and run records.
- Imports are sources. Confirm each personal fact through the actual tool. Quotes must appear verbatim in an imported résumé or current user input. A JD cannot substantiate experience.
- Use the same key for the same item. Identical category, statement, source ID and quote return the existing fact with its ID, revision, update time and history intact. Drafts and reports remain current. A real field change increments the revision. Model calls receive current facts so previous chats should not override corrections.
- Even repeated saves require approval and source validation. A `current_user` quote must appear in this turn’s user text. Comparison uses validated fields without semantic merging or deduplication across keys or profiles. Dedicated tools retrieve full sources and other facts.
- Suggested changes are separate drafts. Accepting a report never edits experience automatically. Changes require current confirmed evidence and exact passages from the selected résumé.
- Correcting or deleting a fact invalidates drafts and reports that cite the old revision. Rebuild the draft before generating and reviewing a fresh report. Stale drafts cannot produce reports and stale reports cannot be accepted or exported.
- In desktop career memory, select a fact to see its source and quote. Confirm removal of the selected fact to delete its revisions too. Neither action calls a model.
- Starting or clearing chats retains the profile. Deleting a fact keeps imports, chat history and exports. Even an unsent résumé copy stays in the workspace. Keep résumés and reports out of Git. For full cleanup close the app and manage profile directories, workspace copies and exports separately.
- Career excludes command execution and arbitrary file changes, even in developer mode.

### What the model sees each turn

The attached profile JSON is limited to 8,000 characters including escapes, keys and separators. System rules, chat and tool results are counted separately.

- Priority goes to confirmed facts most relevant to this question, followed by document and report summaries, other relevant facts and remaining index entries. At most 8 fact bodies, 6 document summaries and 6 report summaries are supplied.
- Several stale dependencies are counted by cause, for example three updated and one deleted. A single issue retains the reason and revision details.
- Omitted information stays local. Use CLI `/memory` for the index or `career_memory` with `recall` for sources and stale details.

## Files and accounts

Select visible regular local files. Avoid hidden or sensitive paths, links and network drives. Limits are 5 MB (5,000,000 bytes), 20 PDF pages and 50,000 extracted characters. Larger imports fail. Use UTF-8 for TXT and MD. DOCX extracts paragraphs and tables. Convert older DOC first. PDF extraction uses pypdf without OCR for scans or images. Check reading order for complex layouts. See [pypdf extraction](https://pypdf.readthedocs.io/en/stable/user/extract-text.html).

Export produces Markdown with diagnosis, changes, sources and review status. This version offers neither typeset PDF or Word résumés nor automatic applications.

Local profile IDs separate data. Multi-user hosting would require independent authentication and authorization. The configured model service receives confirmed memory, résumés and chat. Online tools are intended only for explicitly requested live job searches. System instructions prohibit private résumé details in search parameters.

Code verifies sources, approval and revisions. Professional judgment and semantic accuracy still require human checks on real résumés and JDs. A valid fact ID alone cannot establish that the recommendation follows from it.

## Structured reports and evidence dependencies since v2

The `save` action of `career_review` uses this structure. Always supply `findings`, using an empty list when there is no analysis of personal experience.

```json
{
  "action": "save",
  "resume_id": "imported resume or valid draft ID",
  "title": "Resume review",
  "findings": [
    {"text": "Helped test backend APIs", "evidence_fact_ids": ["confirmed fact ID"]}
  ],
  "general_advice": ["Describe the test scope and verification method"],
  "changes": []
}
```

- Each `findings` assessment about experience or ability cites 1–20 existing facts. `changes` retains original text, proposed text, reason and citation constraints.
- Reserve `general_advice` for methods and follow-up questions. Exports label it as separate from confirmed experience. Review it manually because code cannot reliably identify misplaced personal claims in free text.
- The system renders Markdown from structured content. Older Python callers may archive `markdown` as `needs_review`, with acceptance and export disabled. Mixing both forms is rejected.
- Only `build_resume_draft` creates derived drafts. It reads facts, records structured revisions and saves within one transaction. Imports cannot create derived drafts.
- Dependencies combine those of the source draft, assessments and individual changes. All source checks share the report save transaction.
- Document and report queries and the memory index expose `dependency_status`, `stale` and `stale_reasons`. Causes include `fact_updated` with expected and current versions, `fact_deleted` and `unverified_dependencies`.
- `tracked` means dependencies were recorded. It says nothing about semantic validity or human acceptance. Review still uses `status`.

## Upgrade and recover a v1 database

The current database is v3. A v1 profile receives the evidence migration here and then the export migration below without manual deletion. SQLite’s backup API first creates `profile.sqlite3.v1-<unique ID>.bak` alongside the file with committed WAL data. A failed backup prevents migration. Schema and version changes share one transaction and roll back together. Protect the backup like the original.

Résumés, JDs, facts, revisions, report content and review status survive. Old drafts and reports with incomplete dependencies become `needs_review`. Even an `accepted` report cannot be accepted again or exported. Original résumés and JDs remain usable. Rebuild drafts from current confirmed facts and reports through the structured interface. Dependencies are never guessed from older text or cleared automatically.

To recover, close every process using the profile. Keep the current database and any WAL/SHM files. Copy the `.bak` to a separate recovery profile as `profile.sqlite3`. Never overwrite an active database. An older version can read the v1 copy. Current versions migrate it again. A backup excludes later writes. Retain both sets through validation.

Migration testing used temporary databases only. Real profiles were left untouched.

## Control outgoing career searches

Qt has no Tavily search. With `TAVILY_API_KEY` configured in Web or CLI, every Career `web_search` and `read_web_page` needs approval, regardless of General’s automatic allowance. Use public criteria such as role, city, stack and experience.

The prompt names Tavily and displays the actual `query` and `international_query` for search, or `urls`, `question` and other fields for reading. Extraction also sends the question as Tavily’s query and may visit the target site. One balanced approval covers Chinese and English requests. Local résumés are never attached automatically. Shorten or split arguments that cannot be displayed in full.

The app blocks email addresses, mainland Chinese mobile numbers, 18-digit identity patterns and common credentials even after approval. Checks cover URL encoding, full-width and zero-width formatting characters and repeat before sending. Errors omit matched values. The app avoids silent edits or redaction that would change the approved request. Cancellation or denial sends nothing.

These rules may miss names, private projects, some foreign numbers and encoded or obscured text. Review every request. Tool traces and chat may contain original arguments. No historical cleanup or universal log redaction is provided.

ToolExecutor handles approval. Adapter execute methods are trusted internals and must stay separate from remote authorization. Search arguments and model conversation context reach different services. Search controls leave model requests intact. The app still needs network access.

## Offline career evaluation

Run `python -m deepseek_agent.evaluation.career_cli --compare-controls --repeat 2`. Set `PYTHONPATH=src` first for an uninstalled checkout. A scripted model drives the actual Agent, tools, SQLite and exports across 14 synthetic cases and 30 turns. Network transport is fake.

Checks compare business state, tool traces, approval, artifacts and outbound requests each turn. The default report is `data/evals/career-offline.json`. This measures constraints and scoring behavior. For controls, case format, human rubrics and the unexecuted live pilot budget, see the [evaluation guide](../evals/career/README.en.md).

## Limits of repeated fact saves

Model retries, repeated approvals and resubmission after restart use one SQLite transaction to read and compare the fact. No change means no write, no increment to the in-process version and no loss of earlier revisions. Previously inflated versions and stale artifacts stay as they are.

Submitting A after correcting A to B counts as a new change and needs approval. Reports lack this deduplication. Exports follow [separate retry rules](#retry-report-exports).

## Export records and verification in v3

Before first export, SQLite checks evidence in a transaction. The app renders Markdown and counts UTF-8 bytes. The default inclusive limit is 100,000. Oversized reports show the actual and maximum sizes without creating a preparation record or file. Shorten and approve again for the same path, or in project-configured clients adjust `AGENT_MAX_FILE_SIZE` and restart.

After validation, the app commits a preparation record before writing. It checks size and path again on write. Records include export and report IDs, normalized relative path, workspace identity digest, SHA-256 and length of raw UTF-8 bytes, review status, fact revisions and start/end times. They omit full text and vendor error bodies. Existing files are never scanned to reconstruct history.

Execution `result` is independent of current `file_status`.

| Result | Meaning |
| --- | --- |
| `pending` | Intent committed. The file may be unwritten or the process may have exited after writing. |
| `succeeded` | File adapter succeeded and completion committed. Later changes are possible. |
| `unconfirmed` | An exception during writing left the outcome uncertain. The file may exist. |

`/exports` shows the latest 50 records. `/exports <full export ID>` includes check time, history, current report state and stale reasons. The `career_review` actions `exports` and `check_export` provide equivalent reads. Chat uses a model. Direct CLI queries do not.

| File status | Meaning |
| --- | --- |
| `match` | Raw digest and length equal the preparation snapshot. |
| `missing` | No target at check time. |
| `modified` | Bytes differ, including line endings or BOM. |
| `unreadable` | Safe verification failed due to size, file type, permissions or path rules. |
| `workspace_mismatch` | Workspace changed. The relative path was left unread. |

Verification never edits execution history, reports or files or starts another export. `pending + match` means the bytes agree despite an absent completion record. The original result remains pending. `succeeded + missing/modified` means the write once succeeded but the current file is gone or changed. Checks apply only at that instant.

A file can still `match` after a correction or deletion with `review_stale=true` and reasons. The file remains and the report stays stale. Accepting or rejecting a draft preserves the historical review state. Explicitly marked drafts remain exportable under the same evidence, confirmation and freshness checks.

Preparation failure prevents writing. If the file exists but completion fails to save, the message includes an export ID to check first. The tool records `result_unknown` because the operation may have taken effect. A forced exit can leave a pending record available on restart.

File and database changes cannot commit or roll back together. Concurrent work may leave several attempts. Interrupted requests never replay in the background.

### Upgrade to v3 and back up

New profiles start at v3. Opening v2 first creates `profile.sqlite3.v2-<unique ID>.bak` alongside it via SQLite backup with committed WAL data. One transaction adds the exports table and indexes and updates the version, rolling back on failure. For v1, a `.v1-*.bak` backup precedes both migrations in one transaction. Existing documents, facts, revisions, reports and review status survive. Incomplete evidence stays marked for verification. Opening v3 skips repeated backups. Unknown future versions are refused.

For rollback close the app and preserve the database and WAL/SHM. Verify a separate recovery copy without overwriting active data. Earlier backups omit later exports. Protect both backups and export records as personal profile data.

## Retry report exports

If no reply arrived, ask to verify the record or use CLI `/exports` before deciding. After fresh confirmation of the same report and path, `ExportReview(review_id, path)` and `export_career_review` follow this process.

1. Normalize the target under workspace rules. Look up the latest entry for this workspace and path in the current profile, beyond the 50 displayed rows.
2. Recheck evidence and compare report ID, review status, fact revisions, rendered digest and byte count. Previous success cannot waive these checks.
3. Safely read the file. Only a three-way match between current report, preparation snapshot and existing file returns the original ID, path, byte count and status with `reused=true`, `file_status=match` and `checked_at`. No file write, new record or completion timestamp change occurs.
4. With neither history nor file, first export proceeds with `reused=false`.

| Situation | Outcome |
| --- | --- |
| Previous success and matching report and file | Reuse the result without exporting again. |
| Pending or unconfirmed but all three match | Reuse the verified file while keeping the historical result. |
| Existing file without a matching profile record, even if identical | Report a name conflict. Leave the user’s file alone. |
| Another report at the path, or status, content or revision changed | Decline reuse. Confirm a fresh name. |
| Modified file, even at the same length | Digest mismatch prevents reuse and overwriting. |
| History exists but file is missing | No automatic rewrite. Confirm another path. |
| Unsafe read, sensitive or out-of-bounds path, stale evidence | Explain and stop without writing. |
| User declines | No check, reuse or write. |

Read-only `/exports` and `/exports <ID>` never retry. In Qt select the path again in Career reports and confirm. Recheck external changes after checked_at.

A first write creates and flushes a complete temporary file in the same directory, then publishes exclusively through a hard link. A competing file created even after the last check causes publication to fail without replacement. The temporary name is removed. Missing hard-link support or permission leads to an explicit failure and a record to check. There is no overwrite fallback. Ordinary failures clean up temporary files, but a forced exit may leave one behind. No automatic cleanup or background resume is included. This single-user mechanism cannot provide a transaction across the file and database.

Size preflight leaves old `pending` or `unconfirmed` entries intact. Ask for a check by export ID or run `/exports <full export ID>`. If the file is missing, choose a new path.
