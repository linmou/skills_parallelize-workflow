# Loop Ledger

Use this reference when running the iterative improvement workflow.

## Run Directory

Create one directory per run:

```text
reports/materials_improvement_runs/<timestamp>/
```

Recommended contents:

```text
reports/materials_improvement_runs/<timestamp>/
  run_summary.json
  file_ledger.jsonl
  git_journal.json
  issue_families.json
  turn_0_remediated/
  turn_1_remediated/
  ...
  ally_jobs/
```

## Per-File Ledger

Append one JSON object per meaningful event:

```json
{
  "at": "2026-04-24T10:00:00Z",
  "run_id": "20260424T100000Z",
  "turn": 2,
  "file_path": "reports/materials_improvement_runs/20260424T100000Z/turn_2_remediated/example.pptx",
  "source_file_path": "original_files/example.pptx",
  "stage": "ally_rescore",
  "status": "succeeded",
  "score_percent": 67,
  "issues": [
    {
      "rule": "Contrast",
      "label": "This presentation contains text with insufficient contrast"
    }
  ],
  "ally_job_path": "reports/materials_improvement_runs/20260424T100000Z/ally_jobs/<job_id>.json",
  "git_outcome": "none"
}
```

Useful `stage` values:

- `initial_remediation`
- `gate_validation`
- `ally_rescore`
- `family_analysis`
- `refinement_applied`
- `powerpoint_fallback`
- `family_skipped`
- `resolved`

Useful `status` values:

- `succeeded`
- `failed`
- `blocked`
- `skipped_after_max_turns`

Useful `git_outcome` values:

- `none`
- `committed`
- `rolled_back`
- `manual_cleanup`

## Issue Family Summary

Track unresolved families separately from files:

```json
{
  "Contrast::this presentation contains text with insufficient contrast": {
    "turns_attempted": 3,
    "status": "partially_improved",
    "affected_files": [
      "example-a.pptx",
      "example-b.pptx"
    ],
    "last_hypothesis": "Inherited placeholder colors are still escaping the current contrast fixer.",
    "last_changed_files": [
      "tooling/remediation/remediation_contrast.py"
    ],
    "git_history": [
      {
        "turn": 2,
        "outcome": "committed",
        "commit": "abc1234"
      },
      {
        "turn": 3,
        "outcome": "rolled_back",
        "commit": null
      }
    ],
    "last_evidence": [
      "reports/materials_improvement_runs/20260424T100000Z/ally_jobs/<job_id>.json"
    ]
  }
}
```

## Git Journal

Track shared remediation evolution separately from the per-file ledger:

```json
{
  "baseline_head": "abc1234",
  "baseline_status": [
    " M README.md"
  ],
  "turns": [
    {
      "turn": 2,
      "family_key": "Contrast::this presentation contains text with insufficient contrast",
      "changed_files": [
        "tooling/remediation/remediation_contrast.py",
        "tooling/remediation/test_remediation_contrast.py"
      ],
      "outcome": "committed",
      "commit": "def5678",
      "reason": "Live Ally contrast highlights decreased from 102 to 96"
    },
    {
      "turn": 3,
      "family_key": "Contrast::this presentation contains text with insufficient contrast",
      "changed_files": [
        "tooling/remediation/remediation_contrast.py"
      ],
      "outcome": "rolled_back",
      "commit": null,
      "reason": "Live Ally result regressed from score 98 to 94"
    }
  ]
}
```

Rules:

- Record the baseline `HEAD` and `git status --short` before the first shared remediation turn.
- Create a commit only for shared remediation turns that materially improve the live Ally result and pass validation.
- Roll back only the current turn's remediation-file edits when the live result is `unchanged` or `regressed`.
- If mixed ownership or a dirty worktree makes a normal rollback unsafe, record `manual_cleanup` and save the rejected patch under the run directory.

## Skip Rule

Skip an issue family when:

- the same normalized family remains unresolved after four failed refinement turns, and
- the last turn is `unchanged` or `regressed`, or
- the family is clearly outside the current remediation boundary

Count a failed refinement turn only when:

- a real remediation change was applied
- the follow-up Ally job reached terminal `succeeded`
- the family outcome was `unchanged` or `regressed`

Do not count blocked live runs, Chrome/CDP failures, site failures, or runner flakes as failed refinement turns.

Preferred sequence:

1. shared remediation or configuration turns first
2. for `.pptx`, one final `powerpoint_fallback` turn after three failed shared-remediation turns
3. skip on the fourth failed turn if the family still does not improve

When skipping, write:

- why it was skipped
- what was attempted
- the last Ally evidence
- what future work would be needed
- whether the PowerPoint fallback was used
- the final git state for the shared remediation turns that were tried

## Normalization Rule

Use the Ally job `result.issues[*]` structure as the source of truth.

Build the family key from:

- normalized `rule`
- normalized `label`

Do not split families by file name. The point is to learn what the remediation workflow is systematically missing.
