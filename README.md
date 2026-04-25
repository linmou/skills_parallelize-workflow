Intent: package the current accessibility-improvement working set clearly, with the rebuilt clean-name output, the remediation package boundary, and the report/source constraints that govern what can be reproduced.

Date: 2026-04-24

# AccessibilityImprove

This folder contains the local handoff package for the Ally accessibility work, including rebuilt clean-name presentation outputs.

## Contents

- `original_files/`
  - 79 downloaded source files from the Ally report.
- `remediated_files/`
  - 97 files produced by the remediation pass.
  - This count is higher than 79 because standalone images also have `.description.txt` sidecar files.
- `reports/`
  - 7 generated reports, including per-file notes and machine-readable summaries.
- `remediated_files_safe_clean_names/`
  - rebuilt on 2026-04-21 from `remediated_files_safe/` and `remediated_files_aggressive_complementary/` only
  - currently contains 30 clean-name `.pptx` files because the allowed-source union does not contain 2 of the original presentation files
- `tooling/`
  - contains the remediation wrapper, standalone remediation scripts, verification tools, tests, and the `tooling/remediation/` package that exposes the canonical import boundary for issue-driven remediation logic.
  - keeps compatibility shim modules at the old top-level import paths so existing scripts and tests do not break while the implementation lives under `tooling/remediation/`.
  - now also includes a local Ally job API and a Chrome DevTools Protocol runner for rescoring `.pptx` and `.docx` replacements.

## Key Reports

- `reports/per_file_improvement_notes.md`
  - human-readable explanation of what was improved for each file
- `reports/file_accessibility_report.csv`
  - flat file inventory with Ally score and issue list
- `reports/remediation_results.json`
  - machine-readable per-file remediation outcomes
- `reports/remediation_summary.json`
  - aggregate summary of the remediation pass
- `reports/file_accessibility_report.json`
  - machine-readable Ally file inventory used to track which presentation records actually exist in the source report
- `DOCX_OPENABILITY_INSTRUCTIONS.md`
  - concrete rules for avoiding the Ally/Canvas `This document cannot be opened` failure on rewritten `.docx` files

## Notes

- PDF files were intentionally left out of deep rewriting in the remediation pass.
- The remediated files are local copies. They were not uploaded back to Canvas in this workflow.
- `remediated_files_safe_clean_names/` was rebuilt from allowed folders only: `remediated_files_safe/` first, then `remediated_files_aggressive_complementary/` as fallback.
- `_agent` folders were intentionally excluded from that rebuild.
- `original_files/` currently contains 32 `.pptx` files, but `reports/file_accessibility_report.json` contains only 30 presentation records, and the allowed-source union also contains only 30 `.pptx` files.
- The two presentation files missing from both the allowed-source union and the Ally JSON presentation records are `172899164__EDPSY 101_250113.pptx` and `176909042__EDPSY 101_250414_long.pptx`.
- `tooling/ally_accessibility_remediate.py` now supports optional DeepSeek-backed refinement for generated DOCX and PPTX alt text when `DPSK_API` is set.
- `tooling/remediation/` is the canonical package boundary for remediation orchestration, issue-module access, and Office quality gates.
  It re-exports the wrapper entrypoints, the per-rule remediation modules, and the Office availability/preservation gates so later `tooling/ally` code can cooperate through one import surface.
- `tooling/ally_accessibility_remediate.py --force-office-contrast` can conservatively darken Office text in `.docx` and `.pptx` outputs even when the Ally report did not explicitly flag `Contrast` for those files.
- The issue-specific remediation implementation now lives under `tooling/remediation/` in modules such as `remediation_alternative_text.py`, `remediation_contrast.py`, and `remediation_table_headers.py`.
  The old top-level remediation shim modules were removed, so callers should import from `tooling.remediation` or `tooling.remediation.<module>`.
- `tooling/check_docx_openability.py` can scan remediated `.docx` outputs for package-integrity problems and rebuild only the broken ones from the original files.
- `tooling/check_office_content_preservation.py` compares an original `.docx` or `.pptx` against a refined copy and flags destructive drops in risky structures such as formulas, tables, images, media references, and compatibility markup.
- DOCX remediation now promotes multiple likely section headings and converts Word outline levels into concrete `Heading*` styles so Ally can detect document structure more reliably.
- The LLM path refines generated descriptions from document or slide text context. It does not replace manual verification for PPT reading order or complex contrast/layout issues.
- `tooling/ally_accessibility_remediate.py --safe-mode` disables risky visual transformations and keeps only lower-risk remediation such as title, language, alt text, heading promotion, and table-header semantics.
- Safe mode intentionally skips `Contrast` and `ImageContrast` so text colors and image pixels are left unchanged.
- `tooling/ally/local_api.py` exposes a local async API that accepts a local `.pptx` or `.docx`, maps it to an existing Ally content item by name, uploads it through a browser runner, and stores the structured score and issue feedback for polling.
- `tooling/ally/playwright_runner.cjs` is the default browser runner. It expects an already authenticated Chrome instance exposed over a DevTools CDP endpoint through `ALLY_CHROME_CDP_URL`.
  It now drives page-level CDP targets directly instead of attaching Playwright to the whole browser, which avoids the live timeout caused by large authenticated Chrome sessions with many open targets.
  It captures the site-generated instructor-feedback launch URL from the Ally content row, reopens that URL from the page context to preserve the expected opener flow, and does not treat the pre-upload prompt as a completed result.
- If a rewritten `.docx` uploads as `0%` with `This document cannot be opened`, check `DOCX_OPENABILITY_INSTRUCTIONS.md` before changing semantic remediation logic.
- The preservation checker is a guardrail, not a proof of visual identity. It is designed to catch the class of mistakes where refined Office files silently lose formulas, tables, images, or relationship targets during XML rewriting.

## Preservation Check

Use the checker before trusting a refined Office file that came from XML patching or an automated remediation pass.

```bash
python3 tooling/check_office_content_preservation.py \
  --original original_files/some_file.docx \
  --refined remediated_files_safe_clean_names/some_file.docx \
  --report-out reports/some_file_preservation_check.json
```

The script exits `0` when no destructive drops are detected and exits `1` when risky structures were lost.

It also supports whole-folder audits when the remediated Office files keep the same saved names as the originals.

```bash
python3 tooling/check_office_content_preservation.py \
  --original-dir original_files \
  --refined-dir remediated_files_safe \

To force conservative text darkening for Office files regardless of Ally issue metadata, run:

```bash
python3 tooling/ally_accessibility_remediate.py \
  --report reports/remediation_results_safe.json \
  --files-dir original_files \
  --output-dir remediated_files_conservative_contrast \
  --change-report reports/remediation_results_conservative_contrast.json \
  --language en-US \
  --force-office-contrast
```

To remediate one `.docx` or `.pptx` directly without an Ally report, run:

```bash
python3 tooling/remediate_single_office_contrast.py \
  --input path/to/file.pptx \
  --output path/to/file.contrast_fixed.pptx
```

If `--output` is omitted, the script writes a sibling file named like `original.contrast_fixed.pptx` or `original.contrast_fixed.docx`.

For `.pptx`, the direct script now also handles title/body placeholder text that inherits a light color from slide layouts or masters by injecting an explicit darker run color into the output slide only when the effective inherited color is too weak.
It also evaluates explicit text colors against each shape's own solid fill when present instead of assuming a white page, which covers common Ally/Canvas cases like colored text inside pale callout boxes.
The direct Office contrast script intentionally targets a stricter `7.0:1` contrast ratio instead of the WCAG AA floor so it is more conservative when Canvas or browser rendering is harsher than the Office XML suggests.

Directory mode exits `1` when destructive drops are detected or when an expected Office file is missing from the refined folder.

## Remediation Package

Use `tooling/remediation` as the single Python import boundary for remediation work that needs to cooperate with issue-finding or upload/rescoring APIs.

```python
from tooling import remediation

result = remediation.remediate_item(...)
rules = remediation.RULE_MODULES
remediation.ensure_office_availability(path)
remediation.ensure_office_content_preservation(original_path, refined_path)
```

The package currently exposes:

- wrapper-level entrypoints such as `remediate_item`, `remediate_docx`, `remediate_pptx`, and `remediate_image`
- rule resolution via `RULE_MODULES`
- gate helpers for Office availability and content preservation
- direct access to rule modules such as `remediation.remediation_contrast` and `remediation.remediation_alternative_text`

## Local Ally API

Use this when a local remediation script needs fresh Ally feedback for an existing course file instead of relying only on the static `reports/file_accessibility_report.json` snapshot.

### What it does

- Accepts a local `.pptx` or `.docx` path.
- Queues a background job.
- Uploads that local file as the Ally replacement for the matching course item.
- Returns structured pollable JSON with:
  - the refreshed score
  - issue labels and rule guesses
  - any position details the runner can extract, such as slide numbers, page numbers, highlight counts, table numbers, or object names
  - raw feedback text and debug artifacts for follow-up parsing

The runner now reads the Ally feedback pane from accessibility data first and only falls back to DOM text if that accessibility read is unavailable.
On the live PSU course the feedback pane is currently localized, so the parser also understands the localized score, issue, and page-progress text exposed by the feedback iframe.
That makes same-score reuploads safe: a job can still complete successfully even when the uploaded file returns the same score and issue summary as the version already in Ally.
It also requires observable post-file-selection activity before a job can succeed, so incidental network traffic on the pre-upload screen does not produce a false green result.
When Ally finishes on a summary banner instead of an issue-detail pane, the runner now re-opens the matching issue from Ally's own all-issues list and re-reads the pane so `positions` can include page and highlight metadata when the UI exposes them.

### Operational requirement

The local API now treats browser login as a startup step.

Default behavior:

1. reuse a ready local Chrome CDP session if one already exists
2. otherwise open a dedicated Chrome window on the PSU Ally page
3. wait for login to complete
4. start serving only after the course page is reachable

By default it uses a persistent profile at `.chrome-ally-cdp` and the local CDP endpoint `http://127.0.0.1:9222`.
Use `--no-browser-bootstrap` only if you want to manage the authenticated Chrome session yourself.

### Start the API

```bash
python3 tooling/ally/local_api.py \
  --host 127.0.0.1 \
  --port 8787 \
  --job-dir reports/ally_api_jobs \
  --course-tool-url https://psu.instructure.com/courses/2366592/external_tools/282278
```

The process prints its base URL on startup and keeps running until interrupted.

### Submit a job

```bash
curl -sS \
  -X POST http://127.0.0.1:8787/jobs \
  -H 'Content-Type: application/json' \
  -d '{
    "file_path": "/absolute/path/to/EDPSY 101_250224.pptx"
  }'
```

Optional request fields:

- `target_name`: override the Ally content item name to match against
- `content_name`: override the logical content name stored in the job record
- `external_id`: carry an Ally attachment ID for downstream logging or future matcher upgrades
- `course_tool_url`: override the default course tool URL per request

### Poll a job

```bash
curl -sS http://127.0.0.1:8787/jobs/<job_id>
```

Job states:

- `queued`
- `running`
- `succeeded`
- `failed`

Each job persists a JSON record under `reports/ally_api_jobs/<job_id>.json` plus an artifact directory at `reports/ally_api_jobs/<job_id>/`.

### Current limitations

- Matching currently defaults to exact or normalized filename matching. It does not yet reverse-engineer Ally attachment IDs from the live UI.
- Position extraction is still best-effort. The runner carries page and highlight metadata from the feedback pane when available, but it does not yet map every issue type to slide-object coordinates.
- Raw feedback text and browser artifacts are still saved so downstream scripts can refine the parser instead of losing information.
