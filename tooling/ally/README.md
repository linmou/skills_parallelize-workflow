Intent: document the Ally local API package so the browser runner, parser, and tests can be understood and operated without digging through unrelated `tooling/` files.

Updated: 2026-04-25
Commit: pending next commit

# tooling/ally

This package wraps the live Ally rescoring path behind a local pollable API.

It exists for one job: take a local `.pptx` or `.docx`, upload it through the real Ally instructor-feedback flow in an authenticated Chrome session, and return structured feedback another script can consume.

## Files

- `local_api.py`
  - Python HTTP server for `POST /jobs` and `GET /jobs/<job_id>`.
  - Owns job persistence, background execution, and runner subprocess handling.
- `playwright_runner.cjs`
  - Browser worker for the live Ally flow.
  - Connects to Chrome over CDP, opens the course tool page, launches the feedback UI, uploads the local replacement file, and extracts the resulting feedback.
- `feedback_extract.cjs`
  - Parser and completion logic for Ally feedback text.
  - Normalizes score, remaining-issue summaries, page metadata, and highlight metadata.
- `feedback_launch.cjs`
  - Helper for deriving or capturing the instructor-feedback launch URL from the Ally content list.
- `content_list_match.cjs`
  - Shared filename normalization and content-row matching helpers for the runner and its tests.
- `test_local_api.py`
  - Integration test for the Python API and runner contract.
- `test_content_list_match.cjs`
  - Unit tests for content-row normalization and matching.
- `test_feedback_extract.cjs`
  - Unit tests for feedback parsing and completion rules.
- `test_feedback_launch.cjs`
  - Unit tests for feedback launch URL handling.

## Data Flow

1. `POST /jobs` accepts a local Office file path.
2. `local_api.py` validates the request, writes a job record, and starts a background runner process.
3. `local_api.py` reuses an existing Chrome CDP session or opens a dedicated Chrome login window and waits until the PSU Ally page is reachable.
4. `playwright_runner.cjs` attaches to the authenticated Chrome session exposed by `ALLY_CHROME_CDP_URL`.
5. The runner opens the PSU Ally course tool, finds the matching content item, launches the feedback page, uploads the local replacement file, and waits for the post-upload state.
   It now prefers `external_id`, accepts both the original Ally target name and the saved local filename, and keeps broader file-row candidates instead of only rows labeled `opens in new window`.
6. `feedback_extract.cjs` converts the live Ally pane into structured JSON.
7. `GET /jobs/<job_id>` returns the persisted result and artifact paths.

## Runtime Contract

By default, startup now handles the login-browser preparation step for you.

It requires:

- Google Chrome on macOS
- a local CDP endpoint, defaulting to `http://127.0.0.1:9222`
- a live course tool URL, currently `https://psu.instructure.com/courses/2366592/external_tools/282278`

Default startup behavior:

1. reuse a ready Chrome CDP session if one already exists
2. otherwise open a dedicated Chrome window on the PSU Ally page with a persistent profile at `.chrome-ally-cdp`
3. wait for you to log in
4. start serving only after the course page is reachable

If you do not want that bootstrap behavior, start the API with `--no-browser-bootstrap` and provide your own ready `ALLY_CHROME_CDP_URL`.

## API Contract

Successful jobs return a `result` object with these stable top-level fields:

- `score_percent`
- `issues`
- `matched_item`
- `raw_feedback_text`
- `artifacts`
- `course_url`
- `content_url`
- `external_id`

`GET /health` now also reports:

- `ok`
- `job_dir`
- `runner_command`

Each issue currently looks like this:

```json
{
  "rule": "AlternativeText",
  "label": "human-readable Ally issue summary",
  "severity": "Unknown",
  "positions": [
    {
      "kind": "page",
      "page_number": 1,
      "page_count": 36
    },
    {
      "kind": "highlight",
      "highlight_index": 1,
      "highlight_count": 22
    },
    {
      "kind": "highlight_region",
      "page_number": 1,
      "highlight_id": 1,
      "coordinate_space": "pdf_preview_page",
      "unit": "px",
      "top": 574,
      "left": 1099,
      "width": 92,
      "height": 92,
      "page_width": 1199.7,
      "page_height": 675
    }
  ],
  "highlights": [
    {
      "page_number": 1,
      "highlight_index": 1,
      "highlight_count": 22,
      "highlight_id": 1,
      "coordinate_space": "pdf_preview_page",
      "unit": "px",
      "top": 574,
      "left": 1099,
      "width": 92,
      "height": 92,
      "page_width": 1199.7,
      "page_height": 675,
      "is_active": true
    }
  ],
  "raw_text": "original extracted issue text"
}
```

`positions` is best-effort. The live package returns one issue object per Ally remaining-issue entry when that list is present. It only attaches page-level, highlight-order, or highlight-region metadata when Ally exposes issue-specific detail after drill-down. Summary-only issue records are valid.

`highlights` is the full list of rendered highlight boxes for the drilled issue when Ally exposes them in the preview DOM. Each entry carries page number, highlight index/count, and the preview-box geometry. The package does not guarantee native PowerPoint or Word object identifiers.

## Extraction Rules

The runner uses this order:

1. extract the live Ally feedback pane from accessibility data
2. read the DOM issue list so remaining issues are tracked as separate records
3. parse score, issue text, page counters, and highlight counters from the pane text
4. drill into each remaining issue explicitly and collect issue-specific detail when Ally exposes it
5. read active highlight overlay geometry from the feedback iframe DOM when present
6. fall back to DOM text only if the accessibility read is unavailable

Completion is not based on “the text changed.” Same-state reuploads are valid. A job is only treated as complete after observable post-upload activity and a stable feedback state with a score plus per-issue summaries or issue-specific location metadata.

If the feedback page still shows the upload pane and no post-upload traffic appears, the runner now retries the file-input handoff a small number of times before failing the job.

## Running

Start the local API like this:

```bash
python3 tooling/ally/local_api.py \
  --host 127.0.0.1 \
  --port 8787 \
  --job-dir reports/ally_api_jobs \
  --course-tool-url https://psu.instructure.com/courses/2366592/external_tools/282278
```

Brief workflow:

1. run the command above
2. if no ready Chrome CDP session exists, a dedicated Chrome login window pops up
3. log in once and leave that window open
4. the API prints its base URL after the browser is ready
5. submit jobs

Useful startup flags:

- `--cdp-url`: override the local CDP endpoint
- `--chrome-binary`: override the Chrome binary path
- `--chrome-profile-dir`: override the persistent Ally Chrome profile directory
- `--browser-ready-timeout-seconds`: change how long startup waits for login
- `--no-browser-bootstrap`: disable the auto-open login window and require a ready CDP session

Submit a job:

```bash
curl -sS \
  -X POST http://127.0.0.1:8787/jobs \
  -H 'Content-Type: application/json' \
  -d '{
    "file_path": "/absolute/path/to/file.pptx"
  }'
```

Poll a job:

```bash
curl -sS http://127.0.0.1:8787/jobs/<job_id>
```

## Tests

Run the focused package tests:

```bash
node --test \
  tooling/ally/test_content_list_match.cjs \
  tooling/ally/test_feedback_extract.cjs \
  tooling/ally/test_feedback_launch.cjs

/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m unittest -q \
  tooling.ally.test_local_api
```

Type-check the Python side after refactors:

```bash
mypy --explicit-package-bases \
  tooling/ally/local_api.py \
  tooling/ally/test_local_api.py
```

## Artifacts

Each job writes:

- a job record JSON
- `runner_request.json`
- `network_log.json`
- before/after screenshots and HTML captures when the live run reaches those steps

Artifacts live under the configured job directory and are part of the contract. They are there so parsing bugs can be fixed from evidence instead of guesswork.

## Limits

- Matching still depends on exact or normalized filename matching, even though the runner now accepts both the original Ally target name and the saved local filename as candidates.
- The runner still depends on the live Ally UI shape.
- Location extraction is not native object identification. It is feedback-pane metadata and preview-overlay geometry, not original Office XML object IDs.
- Generic preview toolbar state such as `Page 1 of 27` is not treated as issue-level targeting by itself.
