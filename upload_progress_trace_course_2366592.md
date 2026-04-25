# Upload Progress Trace For Course 2366592

Intent: record the second-course Canvas/Ally rollout against course `2366592` using the refined materials already prepared locally.

## Scope

- Course tool URL: `https://psu.instructure.com/courses/2366592/external_tools/282278`
- Source refined folders, in preference order:
  - `/Users/admin/Downloads/AccessibilityImprove/remediated_files_safe_clean_names`
  - `/Users/admin/Downloads/AccessibilityImprove/remediated_files_v2_clean_names`
  - `/Users/admin/Downloads/AccessibilityImprove/remediated_files_aggressive_complementary_clean_names`
- Solved rule: `score > 67`

## Status

- Sync status: live Ally queue read and updated from authenticated Chrome DevTools MCP session on `2026-04-20 01:55 EDT`
- Course accessibility score: `80%`
- Easiest fixes count: `53`
- Low scoring content count: `0`
- Solved count: all content items with `score <= 67` cleared from the live low-score queue
- Unsolved count: `0` in the live low-score queue

## Upload Attempts

- Uploaded a rebuilt tagged PDF for `Homework 4 Solution_3.pdf`.
  - First replacement cleared `This PDF is untagged` and raised the item to `49%`.
  - Second replacement added explicit language and heading tags and cleared the item from the low-score queue.
- Uploaded a rebuilt tagged PDF for `Z-Table_EDPSY 101.pdf`.
  - First replacement added image descriptions and raised the item to `49%`.
  - Second replacement added explicit language and heading tags and cleared the item from the low-score queue.

## Direct Ally Edits

- Added an image description for `image-dc35126d-b10c-4b29-a7b3-eaf4ce825ef8.png`; item score moved from `4%` to `79%`.
- Added an image description for `image.png`; item score moved from `8%` to `83%`.
- Added an image description for `image-7.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-4.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-1.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-c3efc971-b49b-4d64-a833-d40607375f33.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-6.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-3.png`; item score moved from `25%` to `100%`.
- Added an image description for `Screenshot 2025-02-05 at 15.59.50-1.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-2.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-6aea1072-91be-41bd-9e4d-f35612973e4f.png`; item score moved from `25%` to `100%`.
- Added an image description for `image-5.png`; item score moved from `25%` to `100%`.
- Added an image description for `Measuring Emotions Study_FLYER (1) (1).jpg`; item score moved from `25%` to `100%`.
- Added an image description for `AI in Sourcing_Sign up flyer.png`; item score moved from `25%` to `100%`.
- Remaining issue on some of the edited images is `ImageContrast`, not missing description.
- Rule status check: `The image does not have a description` is now `0 out of 122`.

## PDF Rebuild Notes

- `Homework 4 Solution_3.pdf`
  - Original local replacement files were still Quartz-generated and untagged.
  - Final passing replacement was rebuilt from the original PDF via `pdftohtml` plus headless Chrome PDF export.
  - The rebuilt file now contains PDF structure tags, document language, and heading tags.
- `Z-Table_EDPSY 101.pdf`
  - Original local replacement files were still missing PDF image descriptions.
  - Final passing replacement was rebuilt from the original PDF via `pdftohtml` plus headless Chrome PDF export.
  - The rebuilt file now contains PDF structure tags, document language, heading tags, and `/Alt` text for each page image.

## Live Queue Notes

- Current easiest-fixes page observed at:
  - `https://prod.ally.ac/ir/clients/12767/courses/2366592/content?easiest=true&launcher=easiest`
- Current low-score page observed at:
  - `https://prod.ally.ac/ir/clients/12767/courses/2366592/content?launcher=score-low&score=low`
- Live low-score queue state after uploads:
  - `0 out of 122`
  - `No course content has been identified yet.`

## Notes

- This file is separate from `upload_progress_trace.md`, which records the earlier rollout for course `2362618`.
- Browser state facts:
  - the real Google Chrome app is authenticated for this course
  - the Chrome DevTools MCP bridge is working in this session
  - all final uploads in this pass were completed through Chrome DevTools MCP

## Continued Upload Pass

- Timestamp: `2026-04-20 America/New_York`
- Course accessibility score observed during this pass rose from `81%` to `84%`.

### Successful uploads in this pass

- `Practice question_0317.docx`
  - Uploaded safe replacement.
  - Score moved from `42%` to `80%`.
  - Remaining visible issue: text contrast.
- `CI solution.docx`
  - Uploaded safe replacement.
  - Score moved from `42%` to `95%`.
  - Remaining visible issues: heading structure only.
- `Study guide for exam 4.docx`
  - Uploaded safe replacement.
  - Score moved from `45%` to `94%`.
  - Remaining visible issue: text contrast.
- `Variance practice_Solution.docx`
  - Uploaded safe replacement.
  - Score moved from `48%` to `68%`.
  - This item crossed above the `67` threshold.
  - Remaining visible issue: missing table headers.
- `Worksheet #2_revised.docx`
  - Uploaded safe replacement.
  - Score moved from `48%` to `100%`.
- `Homework 4 Solution_3.pdf`
  - Uploaded rebuilt safe PDF replacement.
  - Score moved from `49%` to `99%`.
  - Remaining visible issue: text contrast.
- `Z-Table_EDPSY 101.pdf`
  - Uploaded rebuilt safe PDF replacement.
  - Score moved from `49%` to `83%`.
  - Remaining visible issue: text contrast.
- `Exam 2.docx`
  - Uploaded safe replacement.
  - Score moved from `51%` to `99%`.
  - Remaining visible issue: heading structure only.
- `101 HW#1_solutions.docx`
  - Uploaded safe replacement.
  - Score moved from `52%` to `93%`.
  - Remaining visible issues: text contrast and heading structure.

### Mixed or blocked uploads in this pass

- `EDPSY 101_250317.pptx`
  - Upload request was accepted by Ally, but the feedback UI stalled on preview generation.
  - After closing and checking the content list, the visible item score was `43%` instead of `44%`.
  - This replacement path should be treated as not yet validated.
- `HW#1.docx`
  - Safe replacement upload did not produce a usable remediation result.
  - Ally showed: `This file type is not yet supported. Feedback and formats can not be generated from it.`
  - This specific generated artifact should be treated as bad and not reused until rebuilt.

### Still visibly low on page 1 after this pass

- `EDPSY 101_250317.pptx` at `43%`
- `EDPSY 101_250113.pptx` at `44%`
- `EDPSY 101_250224.pptx` at `45%`
- `EDPSY 101_250129.pptx` at `47%`
- `Worksheet3.docx` at `49%`
- `Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf` at `49%`
- `Lesly Worksheet3 solution.docx` at `51%`
- `Homework 2.docx` at `52%`
- `EDPSY 101_250418.pptx` at `53%`

## Continued Upload Pass 2

- Timestamp: `2026-04-20 03:41:58 EDT`
- Course accessibility score observed during this pass rose from `84%` to `88%`.

### Successful uploads in this pass

- `Homework 2.docx`
  - Uploaded safe replacement.
  - Score moved from `52%` to `99%`.
  - Remaining visible issue: text contrast.
- `0319_exercise solution.docx`
  - Uploaded safe replacement.
  - Score moved from `53%` to `95%`.
  - Remaining visible issues: heading structure only.
- `Correlation_Practice Question solution.docx`
  - Uploaded safe replacement.
  - Score moved from `53%` to `100%`.
- `Letter to Students.docx`
  - Uploaded safe replacement.
  - Score moved from `53%` to `100%`.
- `Flyer for Graph Study_25S.docx`
  - Uploaded safe replacement.
  - Score moved from `53%` to `100%`.
- `Create grouped frequency table_solution.docx`
  - Uploaded safe replacement.
  - Score moved from `53%` to `95%`.
  - Remaining visible issues: heading structure only.

### Mixed or blocked uploads in this pass

- `Worksheet#1_solution.docx`
  - Safe replacement upload did not produce a usable remediation result.
  - Ally showed: `This file type is not yet supported. Feedback and formats can not be generated from it.`
  - This specific generated artifact should be treated as bad and not reused until rebuilt.
- `Worksheet#1.docx`
  - Safe replacement upload did not produce a usable remediation result.
  - Ally showed: `This file type is not yet supported. Feedback and formats can not be generated from it.`
  - This specific generated artifact should be treated as bad and not reused until rebuilt.
- `Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf`
  - Safe replacement uploaded, but Ally still reported `This PDF still does not have headings`.
  - No score improvement was confirmed in the content list.
- `EDPSY 101_250224.pptx`
  - Safe replacement upload entered a long transfer state (`Uploading new file`) with no confirmed result.
  - Returning to the content list still showed `45%`.
  - This replacement path should be treated as not yet validated.
- `EDPSY 101_250129.pptx`
  - Aggressive complementary replacement upload did not produce a confirmed score change.
  - Returning to the content list still showed `47%`.
  - This replacement path should be treated as not yet validated.

### Still visibly low on page 1 after this pass

- `EDPSY 101_250317.pptx` at `43%`
- `EDPSY 101_250113.pptx` at `44%`
- `EDPSY 101_250224.pptx` at `45%`
- `Worksheet3.docx` at `49%`
- `Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf` at `49%`
- `Lesly Worksheet3 solution.docx` at `51%`
- `EDPSY 101_250418.pptx` at `53%`
- `Homework 4.docx` at `53%`
- `Homework #3 solution.docx` at `53%`
- `EDPSY 101_250416.pptx` at `54%`

## Continued Upload Pass 3

- Timestamp: `2026-04-20 03:55:52 EDT`
- Course accessibility score remained `88%` during this pass.

### Successful uploads in this pass

- `Homework #3 solution.docx`
  - Uploaded safe replacement.
  - Score moved from `53%` to `77%`.
  - Remaining visible issue: text contrast.

### Mixed or blocked uploads in this pass

- `EDPSY 101_250418.pptx`
  - Safe replacement was selected and accepted by Ally.
  - Feedback UI entered the long-running `Uploading new file` state and did not complete.
  - Returning to the content list showed `52%`.
  - This replacement path remains unvalidated.
- `EDPSY 101_250402.pptx`
  - Safe replacement was selected and accepted by Ally.
  - Feedback UI entered the long-running `Uploading new file` state and did not complete.
  - Returning to the content list still showed `66%`.
  - This replacement path remains unvalidated.
- `EDPSY 101_250321_final.pptx`
  - Safe replacement was selected and accepted by Ally.
  - Feedback UI entered the long-running `Uploading new file` state and did not complete.
  - No completed remediation result was produced in the popup.
  - This replacement path remains unvalidated.
- `Worksheet3.docx`
  - Ally popup external ID is `176013723`.
  - Local remediated `Worksheet3` files available are tied to different attachments: `176013560` and `176060942`.
  - Upload was intentionally skipped to avoid replacing the wrong document.
- `Lesly Worksheet3 solution.docx`
  - Ally popup external ID is `176140132`.
  - Local remediated `Lesly Worksheet3 solutions.docx` is tied to attachment `176139973`.
  - Upload was intentionally skipped to avoid replacing the wrong document.

### Notes from this pass

- Repeated exact-match PPT uploads are currently blocked by Ally-side transfer behavior rather than local file absence.
- The smaller deck `EDPSY 101_250321_final.pptx` showed the same stalled `Uploading new file` state as the larger PPTs.
- Exact attachment ID matching was used as the guardrail for `Worksheet3` and `Lesly Worksheet3 solution` so that similarly named but different files were not cross-uploaded.

## Continued Upload Pass 4

- Timestamp: `2026-04-20 04:19:04 EDT`
- User instruction override for this pass: use name matching and ignore Ally external IDs.
- Course accessibility score observed during this pass rose from `88%` to `89%`.

### Successful uploads in this pass

- `Worksheet3.docx`
  - Uploaded by name match using `Worksheet3 [176013560].docx`.
  - Score moved from `49%` to `92%`.
  - Remaining visible issue: text contrast.
- `Lesly Worksheet3 solution.docx`
  - Uploaded by name match using `Lesly Worksheet3 solutions.docx`.
  - Score moved from `51%` to `97%`.
  - Remaining visible issue: text contrast.

### Notes from this pass

- The two local `Worksheet3` originals were text-identical when inspected locally, so either remediated `Worksheet3` variant was a content match for the unresolved generic `Worksheet3.docx`.
- The local `Lesly Worksheet3 solutions.docx` content matched the Ally preview for `Lesly Worksheet3 solution.docx` aside from the singular/plural filename difference.

## Continued Upload Pass 5

- Timestamp: `2026-04-20 05:05:00 EDT`
- Course accessibility score remained `89%` during this pass.
- Medium queue remained `16 out of 117` during this pass.

### Upload results in this pass

- `EDPSY 101_250224.pptx`
  - Uploaded using `EDPSY 101_250224.pptx`.
  - Ally accepted file transfer, but the popup stayed at `45%`.
  - Result message: `This presentation still contains images without description`.
- `Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf`
  - Uploaded using `Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf`.
  - Ally progressed to `Verifying new file`.
  - Result message: `Oops! Something seems to have gone wrong. Please try again later.`
  - Popup score remained `49%`.
- `EDPSY 101_250418.pptx`
  - Uploaded using `EDPSY 101_250418.pptx`.
  - Ally accepted file transfer, but the popup stayed at `52%`.
  - Result message: `This presentation still contains images without description`.

### Notes from this pass

- The remaining local PPT replacements tried in this pass are not failing at file selection time. They upload and then fail Ally's own image-description validation.
- The Bruce PDF replacement is not rejected immediately; instead, Ally reaches server-side verification and then errors out.

## Continued Upload Pass 6

- Timestamp: `2026-04-20 05:35:00 EDT`
- Course accessibility score remained `89%` during this pass.
- Medium queue remained `16 out of 117` during this pass.

### Upload results in this pass

- `EDPSY 101_250416.pptx`
  - Uploaded using `EDPSY 101_250416.pptx`.
  - Ally accepted file selection but never advanced beyond `Uploading new file`.
  - Popup was closed after repeated waits with no completion state.
- `EDPSY 101_250324.pptx`
  - Uploaded using `EDPSY 101_250324.pptx`.
  - Ally accepted file selection but never advanced beyond `Uploading new file`.
  - Popup was closed after repeated waits with no completion state.
- `EDPSY 101_250321_final.pptx`
  - Uploaded using `EDPSY 101_250321_final.pptx`.
  - Popup result: `This presentation still contains tables that are missing headers`.
  - Popup score remained `56%`.
- `EDPSY 101_250226.pptx`
  - Uploaded using `EDPSY 101_250226.pptx`.
  - Popup result: `This presentation still contains images without description`.
  - Popup score remained `57%`.
- `EDPSY 101_250402.pptx`
  - Uploaded using `EDPSY 101_250402.pptx`.
  - Popup result: `This presentation still contains images without description`.
  - Popup score remained `66%`.

### Notes from this pass

- Page 1 and page 2 now show the same two dominant failure modes for PPT remediation:
  - hard validation failure after upload
  - indefinite `Uploading new file` stall
- `EDPSY 101_250321_final.pptx` is not blocked on image descriptions; Ally is specifically rejecting the uploaded file for missing table headers.
- Remaining page 2 visible items after this pass:
  - `EDPSY 101_250303.pptx` at `61%`
  - `EDPSY 101_250414_long.pptx` at `62%`
  - `EDPSY 101_250117.pptx` at `63%`
  - `EDPSY 101_250407_short.pptx` at `64%`
  - `EDPSY 101_250414.pptx` at `65%`
  - `EDPSY 101_250402.pptx` at `66%`

## Manual PPT Repair Batch

- Timestamp: `2026-04-20 08:06:00 EDT`
- Method: direct PPTX XML repair on the original files, not via `ally_accessibility_remediate.py`
- Status: local repaired files prepared and XML-verified; upload retry blocked by dead `chrome-devtools` transport in this thread

### Repaired files prepared

- Agent A output folder: `remediated_files_manual_agentA`
  - `174847117__EDPSY 101_250224.pptx`
  - `175008315__EDPSY 101_250226.pptx`
  - `175229935__EDPSY 101_250303.pptx`
  - `176395035__EDPSY 101_250402.pptx`
- Agent B output folder: `remediated_files_manual_agentB`
  - `173106345__EDPSY 101_250117.pptx`
  - `175834576__EDPSY 101_250321_final.pptx`
  - `175941004__EDPSY 101_250324.pptx`
  - `176597061__EDPSY 101_250407_short.pptx`
  - `176909159__EDPSY 101_250414.pptx`
  - `177032013__EDPSY 101_250416.pptx`

### Local verification evidence

- All 10 repaired PPTX files opened as valid zip packages after rewrite.
- XML verification found:
  - no empty picture descriptions
  - no junk filename descriptions such as `preencoded.png`
  - no remaining tables with missing `firstRow`

### Upload blocker after repair

- `chrome-devtools/list_pages` failed with `Transport closed` after the local repair batch.
- That stopped the Ally re-upload pass before the repaired files could be tested in Canvas.
