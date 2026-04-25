---
name: materials-improvement-loop
description: Run a repo-local iterative accessibility-improvement workflow for course materials by combining the canonical remediation package under `tooling.remediation`, the generic remediation CLI in `tooling/ally_accessibility_remediate.py`, the live Ally rescoring API under `tooling/ally/`, `$fast-multi-agent-tdd` for shared remediation-code changes, and `$PowerPoint` as the final PPTX fallback. Use when Codex needs to improve `.pptx` or `.docx` files against Ally criteria through repeated remediation plus diagnosis, evolve shared remediation methods from Ally evidence, stop after at most four failed refinement turns for any unresolved issue family, and record skipped cases instead of looping forever.
---

# Materials Improvement Loop

Use this skill from the repository root.

This skill is for the whole improvement loop, not for one-off file edits. Start with broad remediation, rescore the resulting files through the local Ally API, analyze what remains, refine the shared remediation workflow first, use PowerPoint only as the last remediation fallback for PPTX files, and stop after four failed refinement turns per unresolved issue family.

## Canonical Boundaries

- Use `tooling.remediation` as the canonical remediation package in all new code, imports, and explanations.
- Treat `tooling.remedation` as a legacy compatibility alias only. It may still appear in old tests or wrapper code, but do not build new workflow logic around the misspelled path.
- Keep `tooling/ally/` as the diagnosis boundary and `tooling.remediation` as the file-modification boundary.
- Use `$fast-multi-agent-tdd` whenever an unresolved issue family requires changing shared remediation code or tests.
- Use `$PowerPoint` only as the final PPTX remediation fallback after shared remediation turns have failed to resolve the family.

## Git Discipline

- The current skill owns a git-backed evolution loop for shared remediation changes. Do not treat shared remediation edits as disposable scratch work.
- Before the first shared remediation change for a run, record:
  - current `HEAD` commit
  - `git status --short`
  - the list of remediation files expected to change
- For each shared remediation turn, isolate the change to the smallest practical write set.
- If the repository is clean enough to isolate the turn safely, use git for the turn outcome:
  - keep successful shared remediation changes as a dedicated commit after tests, `mypy`, and live Ally evidence all pass
  - discard unchanged or regressed turn-local edits before starting the next turn
- If the worktree is dirty in a way that makes a clean revert unsafe, do not use destructive git restore across mixed ownership. In that case:
  - save the turn patch under the run directory
  - manually remove only the turn-local edits
  - record why a normal git rollback was unsafe
- Never revert unrelated user changes. The rollback boundary is only the remediation files changed by the current failed turn.
- Do not commit PowerPoint fallback artifacts into the shared remediation history. Those are run-local outputs, not reusable remediation logic.

## Workflow

1. Establish a run directory under `reports/materials_improvement_runs/<timestamp>/`.
2. Copy the source inputs into a run-specific working area. Never modify `original_files/` in place.
3. Run the generic remediation pass first. Prefer the existing remediation entrypoints before writing any new patch logic.
4. Validate the remediated Office outputs with the existing gates before trusting them:
   - package/openability
   - content preservation
5. Start the local Ally API if it is not already running.
6. Submit the remediated `.pptx` or `.docx` files to the Ally API and poll until each job reaches `succeeded` or `failed`.
7. Group unresolved Ally findings by issue family, not by raw job count.
8. For each unresolved issue family, analyze why the generic remediation missed it:
   - unsupported rule
   - bad heuristic
   - incomplete document coverage
   - regression caused by a prior fix
   - Ally-only issue that needs finer targeting
9. Refine shared remediation code or configuration first. If shared remediation code must change, use `$fast-multi-agent-tdd` and update the relevant tests before the next live Ally turn.
10. For a shared remediation turn, decide the git outcome after validation:
   - improved turn: commit the shared remediation change
   - unchanged or regressed turn: roll back only the turn-local remediation edits
11. Rerun the affected files and rescore again.
12. If the family is still unresolved after three failed shared-remediation turns and the file type is `.pptx`, use `$PowerPoint` for one final targeted remediation turn based on the Ally evidence.
13. Stop after four failed refinement turns for the same unresolved issue family. Mark it skipped and record the evidence.

## Boundaries

- Keep Ally responsible only for diagnosis and feedback capture.
- Keep `tooling.remediation` responsible for file changes and remediation heuristics.
- Do not push PPTX element mapping into the Ally package.
- Do not jump straight to per-file hacks when the family could improve the shared remediation package.
- Do not loop forever. Four failed turns is the hard ceiling for one unresolved issue family.
- Do not hide misses by changing success criteria. If the Ally score or issue set does not materially improve, record that honestly.

## Run Discipline

- Treat one run as a reproducible experiment with its own input set, outputs, logs, and decisions.
- Record every turn. Do not keep only the latest state.
- Prefer fixing one issue family across the relevant files in a batch rather than improvising per-file hacks.
- Prefer evolving `tooling.remediation` from Ally evidence before using PowerPoint for a PPTX-specific last turn.
- If a refinement changes shared remediation logic, rerun the relevant regression tests and type checks before the next Ally turn.
- Successful shared-remediation refinements should leave behind a commit. Failed shared-remediation refinements should not remain in the working tree.
- If a live Ally job fails because the Chrome CDP session or the site is unavailable, record it as an environment blocker, not as a resolved or skipped issue.

## Entry Points

- Generic remediation CLI:

```bash
python3 -m tooling.ally_accessibility_remediate \
  --report reports/file_accessibility_report.json \
  --files-dir original_files \
  --output-dir reports/materials_improvement_runs/<timestamp>/turn_0_remediated \
  --change-report reports/materials_improvement_runs/<timestamp>/turn_0_change_report.json \
  --language en-US
```

- Local Ally API:

```bash
ALLY_CHROME_CDP_URL=http://127.0.0.1:9222 \
python3 tooling/ally/local_api.py \
  --host 127.0.0.1 \
  --port 8787 \
  --job-dir reports/materials_improvement_runs/<timestamp>/ally_jobs
```

- Office gates and preservation checks:
  - use the existing modules exported from `tooling.remediation`
  - use the existing CLI helpers in `tooling/` when a direct command is more practical

## Issue-Family Loop

Use this loop for each unresolved issue family:

1. Build the family key from normalized Ally feedback:
   - `rule`
   - normalized `label`
2. Collect the evidence:
   - affected files
   - score deltas
   - Ally `positions`
   - relevant artifacts and raw feedback text
3. Form one concrete hypothesis for why the current remediation missed the family.
4. Choose the remediation path:
   - shared remediation change in `tooling.remediation`
   - configuration-only remediation change
   - final PPTX-only `$PowerPoint` fallback after three failed shared-remediation turns
5. If shared remediation code changes, use `$fast-multi-agent-tdd`.
6. Apply one focused refinement to the remediation workflow.
7. Rerun only the affected files first.
8. Rescore those files with Ally.
9. Decide:
   - `resolved`
   - `partially_improved`
   - `unchanged`
   - `regressed`
   - `skipped_after_max_turns`
10. If the turn changed shared remediation code:
   - commit it when the Ally evidence materially improves
   - otherwise roll back the turn-local remediation edits before the next turn

Count a failed refinement turn only when all of these are true:

- a real remediation change was applied
- the follow-up Ally job reached a terminal `succeeded` state
- the result for that family is `unchanged` or `regressed`

Do not count environment blockers, runner flakes, or website failures as failed refinement turns.

Use this sequencing rule:

1. Try up to three failed turns on shared remediation or configuration.
2. If the family is still unresolved and the file is a `.pptx`, use one final `$PowerPoint` remediation turn.
3. If that final turn is still `unchanged` or `regressed`, mark the family `skipped_after_max_turns`.

## Logging Contract

Read `references/loop-ledger.md` before starting a run.

At minimum, keep:

- one run summary JSON
- one per-file ledger JSONL
- one per-issue-family summary JSON
- raw Ally job JSON artifacts
- references to any changed remediation modules or tests
- the baseline commit hash and per-turn git outcome for shared remediation changes
- references to any PowerPoint fallback artifacts when that final path is used

## Validation

Before ending a refinement turn:

- rerun the relevant remediation tests
- rerun `mypy` for modified Python remediation code
- prefer package-level imports through `tooling.remediation` when writing new orchestration code
- confirm the new Ally result from the live job record, not from memory
- if shared remediation code changed, ensure the test evidence comes from the `$fast-multi-agent-tdd` flow
- if shared remediation code changed, ensure the git outcome matches the live Ally result:
  - improved turn => committed
  - unchanged/regressed turn => rolled back
- if the final PPTX fallback was used, ensure the saved Ally evidence clearly shows whether that final turn improved the family or not

Do not mark a file resolved unless the Ally result for the remediated file actually shows the improvement.
