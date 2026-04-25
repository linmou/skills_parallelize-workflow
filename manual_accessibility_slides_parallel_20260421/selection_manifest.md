Intent: record the exact active rebuild mapping for this folder using only the allowed source sets and the report metadata.

# Selection Manifest

Date: 2026-04-21
Active output folder: `/Users/admin/Downloads/AccessibilityImprove/manual_accessibility_slides_parallel_20260421`
Report: `/Users/admin/Downloads/AccessibilityImprove/reports/file_accessibility_report.json`

## Active Mapping Rule

For each presentation entry in the report:

- output filename = `saved_name`
- source folder = `safe_clean_names_source_folder`
- source file path = `<source folder>/<saved_name>`

In this report, every covered presentation resolved to `remediated_files_safe`.

## Active Output To Source Mapping

- `173024201__EDPSY 101_250115.pptx` <= `remediated_files_safe/173024201__EDPSY 101_250115.pptx`
- `173106345__EDPSY 101_250117.pptx` <= `remediated_files_safe/173106345__EDPSY 101_250117.pptx`
- `173492883__EDPSY 101_250127.pptx` <= `remediated_files_safe/173492883__EDPSY 101_250127.pptx`
- `173503103__EDPSY 101_250124.pptx` <= `remediated_files_safe/173503103__EDPSY 101_250124.pptx`
- `173609178__EDPSY 101_250129.pptx` <= `remediated_files_safe/173609178__EDPSY 101_250129.pptx`
- `173710800__EDPSY 101_250131.pptx` <= `remediated_files_safe/173710800__EDPSY 101_250131.pptx`
- `173821147__EDPSY 101_250203.pptx` <= `remediated_files_safe/173821147__EDPSY 101_250203.pptx`
- `174193784__EDPSY 101_250210.pptx` <= `remediated_files_safe/174193784__EDPSY 101_250210.pptx`
- `174325630__EDPSY 101_250212.pptx` <= `remediated_files_safe/174325630__EDPSY 101_250212.pptx`
- `174452417__EDPSY 101_250214.pptx` <= `remediated_files_safe/174452417__EDPSY 101_250214.pptx`
- `174561249__EDPSY 101_250217.pptx` <= `remediated_files_safe/174561249__EDPSY 101_250217.pptx`
- `174787243__EDPSY 101_250221.pptx` <= `remediated_files_safe/174787243__EDPSY 101_250221.pptx`
- `174847117__EDPSY 101_250224.pptx` <= `remediated_files_safe/174847117__EDPSY 101_250224.pptx`
- `175008315__EDPSY 101_250226.pptx` <= `remediated_files_safe/175008315__EDPSY 101_250226.pptx`
- `175125404__EDPSY 101_250228.pptx` <= `remediated_files_safe/175125404__EDPSY 101_250228.pptx`
- `175229935__EDPSY 101_250303.pptx` <= `remediated_files_safe/175229935__EDPSY 101_250303.pptx`
- `175608183__EDPSY 101_250317.pptx` <= `remediated_files_safe/175608183__EDPSY 101_250317.pptx`
- `175726168__Recruitment.pptx` <= `remediated_files_safe/175726168__Recruitment.pptx`
- `175834576__EDPSY 101_250321_final.pptx` <= `remediated_files_safe/175834576__EDPSY 101_250321_final.pptx`
- `175941004__EDPSY 101_250324.pptx` <= `remediated_files_safe/175941004__EDPSY 101_250324.pptx`
- `176181942__EDPSY 101_250328.pptx` <= `remediated_files_safe/176181942__EDPSY 101_250328.pptx`
- `176292479__EDPSY 101_250331.pptx` <= `remediated_files_safe/176292479__EDPSY 101_250331.pptx`
- `176395035__EDPSY 101_250402.pptx` <= `remediated_files_safe/176395035__EDPSY 101_250402.pptx`
- `176492877__EDPSY 101_250404.pptx` <= `remediated_files_safe/176492877__EDPSY 101_250404.pptx`
- `176597061__EDPSY 101_250407_short.pptx` <= `remediated_files_safe/176597061__EDPSY 101_250407_short.pptx`
- `176909159__EDPSY 101_250414.pptx` <= `remediated_files_safe/176909159__EDPSY 101_250414.pptx`
- `177032013__EDPSY 101_250416.pptx` <= `remediated_files_safe/177032013__EDPSY 101_250416.pptx`
- `177136623__EDPSY 101_250418.pptx` <= `remediated_files_safe/177136623__EDPSY 101_250418.pptx`
- `177234017__EDPSY 101_250421.pptx` <= `remediated_files_safe/177234017__EDPSY 101_250421.pptx`
- `177571982__002_finalexam.pptx` <= `remediated_files_safe/177571982__002_finalexam.pptx`

## Files Excluded From Active Root

These original presentation filenames were not rebuilt into the active root because they are missing from both the report and the allowed source folders:

- `172899164__EDPSY 101_250113.pptx`
- `176909042__EDPSY 101_250414_long.pptx`

They were moved under:

- `/Users/admin/Downloads/AccessibilityImprove/manual_accessibility_slides_parallel_20260421/legacy_excluded_20260421/unresolved_missing_from_report_or_allowed_sources`

## Validation Evidence

- active rebuilt `.pptx` count: `30`
- all active rebuilt `.pptx` files passed `unzip -tq`
- no `_agent` folder outputs are referenced by this manifest
