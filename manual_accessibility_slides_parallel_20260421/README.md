Intent: explain the current rebuild basis for this folder, which files are active outputs, and which files are blocked by missing report coverage or missing allowed-source files.

# Manual Accessibility Slides Parallel 2026-04-21

Date: 2026-04-21
Workspace: `/Users/admin/Downloads/AccessibilityImprove`
Original source folder: `/Users/admin/Downloads/AccessibilityImprove/original_files`
Active output folder: `/Users/admin/Downloads/AccessibilityImprove/manual_accessibility_slides_parallel_20260421`
Report used: `/Users/admin/Downloads/AccessibilityImprove/reports/file_accessibility_report.json`

## Purpose

This folder was rebuilt to remove dependence on deleted `_agent` folders.

The active output set now uses only these allowed source folders:

- `remediated_files_safe`
- `remediated_files_aggressive_complementary`

## Rebuild Rule

The rebuild is report-driven, not guess-driven.

For each presentation entry in `file_accessibility_report.json`, the active output file is rebuilt from the source folder recorded in the report metadata.

In the current report, every covered presentation points to:

- `safe_clean_names_source_folder = remediated_files_safe`

So the active rebuild copied the covered presentation files from `remediated_files_safe`.

`remediated_files_aggressive_complementary` remains an allowed fallback source set, but the report did not select it for any covered presentation in this rebuild.

## Active Output Set

- Active `.pptx` files in the root of this folder: `30`
- Root-level active files are the current deliverables
- Each active file keeps the original `saved_name` from the report

## Report Handling

`file_accessibility_report.json` contains `30` presentation entries.

Those `30` entries were handled as follows:

- matched by `saved_name`
- rebuilt from the report-specified allowed source folder
- recopied into this folder as the active outputs
- revalidated with `unzip -tq`

## Blocked Files

Two original presentation files are not covered by `file_accessibility_report.json` and also do not exist in either allowed source folder:

- `172899164__EDPSY 101_250113.pptx`
- `176909042__EDPSY 101_250414_long.pptx`

They were moved out of the active root because keeping them there would silently mix unsupported leftovers into the rebuilt deliverable set.

## Legacy Artifacts

Old backups, contrast variants, Office lock files, and unresolved leftovers were moved out of the active root into:

- `/Users/admin/Downloads/AccessibilityImprove/manual_accessibility_slides_parallel_20260421/legacy_excluded_20260421`

This keeps the root folder focused on the active rebuilt outputs.

## Validation

Current active-root validation result:

- active `.pptx` count: `30`
- `unzip -tq` result: all `30` active files passed

## Limits

This rebuild is constrained by the report and the allowed source folders you named.

Without either:

- report coverage for the missing two files, or
- those files appearing in `remediated_files_safe` or `remediated_files_aggressive_complementary`

they cannot be honestly rebuilt into the active deliverable set.
