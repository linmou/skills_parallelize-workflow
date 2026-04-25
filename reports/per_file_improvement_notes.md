# Per-File Accessibility Improvement Notes

Intent: record, for each Ally file item, what was improved automatically, what was left unchanged, and which issues still need human review.

Date: 2026-04-18

## Status Meanings

- `remediated`: the local copied file was modified for at least one feasible issue.
- `copied_without_feasible_changes`: the file had no feasible auto-fix in this pass, or no targeted issue in scope.
- `unsupported_copy_only`: the file still has targeted issues, but this pass did not rewrite that file format.

## File Notes

| Original file | Type | Ally score | Original issues | What I improved | Remaining review | Remediated copy |
|---|---:|---:|---|---|---|---|
| 002_finalexam.pptx | presentation | 100% | None | no file rewrite; copied through unchanged | None | `177571982__002_finalexam.pptx` |
| 0319_exercise solution.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `175735448__0319_exercise solution.docx` |
| 101 HW#1_solutions.docx | document | 49% | HeadingsPresence, Contrast | no file rewrite; copied through unchanged | HeadingsPresence, Contrast | `173961053__101 HW#1_solutions.docx` |
| AI in Sourcing_Sign up flyer.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `175657914__AI in Sourcing_Sign up flyer.png.description.txt` | Needs Ally rescan to confirm | `175657914__AI in Sourcing_Sign up flyer.png` |
| Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf | pdf | 49% | LanguagePresence, HeadingsPresence, Contrast | copied through unchanged; file format not rewritten in this pass | LanguagePresence, HeadingsPresence, Contrast | `172892387__Bruce M. King, Patrick J. Rosopa, Edward W. Minium - Statistical Reasoning In The Behavioral Sciences-John Wiley & Sons (2018).pdf` |
| CI solution.docx | document | 42% | HeadingsPresence, AlternativeText | set missing title metadata; added 2 image description entries | HeadingsPresence | `176295164__CI solution.docx` |
| Correlation_Practice Question solution.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `175125591__Correlation_Practice Question solution.docx` |
| Create grouped frequency table_solution.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `173893590__Create grouped frequency table_solution.docx` |
| EDPSY 101_250115.pptx | presentation | 67% | AlternativeText, Contrast | set language metadata on 30 text/style nodes; added 11 image description entries | Contrast | `173024201__EDPSY 101_250115.pptx` |
| EDPSY 101_250117.pptx | presentation | 63% | AlternativeText, Contrast | set language metadata on 30 text/style nodes; added 11 image description entries | Contrast | `173106345__EDPSY 101_250117.pptx` |
| EDPSY 101_250124.pptx | presentation | 70% | AlternativeText, Contrast, TableHeaders | set language metadata on 22 text/style nodes; added 4 image description entries | Contrast, TableHeaders | `173503103__EDPSY 101_250124.pptx` |
| EDPSY 101_250127.pptx | presentation | 70% | AlternativeText, Contrast, TableHeaders | set language metadata on 22 text/style nodes; added 4 image description entries | Contrast, TableHeaders | `173492883__EDPSY 101_250127.pptx` |
| EDPSY 101_250129.pptx | presentation | 47% | AlternativeText, Contrast, LanguagePresence | set missing title metadata; set language metadata on 29 text/style nodes; added 66 image description entries | Contrast | `173609178__EDPSY 101_250129.pptx` |
| EDPSY 101_250131.pptx | presentation | 67% | AlternativeText, Contrast | set language metadata on 22 text/style nodes; added 24 image description entries | Contrast | `173710800__EDPSY 101_250131.pptx` |
| EDPSY 101_250203.pptx | presentation | 89% | AlternativeText, Contrast | set language metadata on 22 text/style nodes; added 5 image description entries | Contrast | `173821147__EDPSY 101_250203.pptx` |
| EDPSY 101_250210.pptx | presentation | 87% | AlternativeText, Contrast | set language metadata on 22 text/style nodes; added 5 image description entries | Contrast | `174193784__EDPSY 101_250210.pptx` |
| EDPSY 101_250212.pptx | presentation | 85% | AlternativeText, Contrast | set language metadata on 22 text/style nodes; added 5 image description entries | Contrast | `174325630__EDPSY 101_250212.pptx` |
| EDPSY 101_250214.pptx | presentation | 90% | AlternativeText, Contrast | set language metadata on 30 text/style nodes; added 14 image description entries | Contrast | `174452417__EDPSY 101_250214.pptx` |
| EDPSY 101_250217.pptx | presentation | 83% | AlternativeText, Contrast | set language metadata on 61 text/style nodes; added 16 image description entries | Contrast | `174561249__EDPSY 101_250217.pptx` |
| EDPSY 101_250221.pptx | presentation | 92% | AlternativeText, Contrast | set language metadata on 61 text/style nodes; added 5 image description entries | Contrast | `174787243__EDPSY 101_250221.pptx` |
| EDPSY 101_250224.pptx | presentation | 45% | AlternativeText, Contrast, LanguagePresence | set language metadata on 19 text/style nodes; added 188 image description entries | Contrast | `174847117__EDPSY 101_250224.pptx` |
| EDPSY 101_250226.pptx | presentation | 57% | AlternativeText, Contrast, LanguagePresence | set language metadata on 41 text/style nodes; added 41 image description entries | Contrast | `175008315__EDPSY 101_250226.pptx` |
| EDPSY 101_250228.pptx | presentation | 58% | LanguagePresence, AlternativeText, Contrast | set language metadata on 44 text/style nodes; added 35 image description entries | Contrast | `175125404__EDPSY 101_250228.pptx` |
| EDPSY 101_250303.pptx | presentation | 61% | LanguagePresence, AlternativeText, Contrast | set language metadata on 44 text/style nodes; added 21 image description entries | Contrast | `175229935__EDPSY 101_250303.pptx` |
| EDPSY 101_250317.pptx | presentation | 44% | AlternativeText, Contrast, LanguagePresence | set language metadata on 30 text/style nodes; added 55 image description entries | Contrast | `175608183__EDPSY 101_250317.pptx` |
| EDPSY 101_250321_final.pptx | presentation | 56% | Contrast, TableHeaders | no file rewrite; copied through unchanged | Contrast, TableHeaders | `175834576__EDPSY 101_250321_final.pptx` |
| EDPSY 101_250324.pptx | presentation | 54% | AlternativeText, Contrast, TableHeaders | set missing title metadata; set language metadata on 57 text/style nodes; added 4 image description entries | Contrast, TableHeaders | `175941004__EDPSY 101_250324.pptx` |
| EDPSY 101_250328.pptx | presentation | 83% | AlternativeText, Contrast | set missing title metadata; set language metadata on 57 text/style nodes; added 11 image description entries | Contrast | `176181942__EDPSY 101_250328.pptx` |
| EDPSY 101_250331.pptx | presentation | 73% | LanguagePresence, AlternativeText, Contrast | set missing title metadata; set language metadata on 57 text/style nodes; added 11 image description entries | Contrast | `176292479__EDPSY 101_250331.pptx` |
| EDPSY 101_250402.pptx | presentation | 66% | LanguagePresence, AlternativeText, Contrast | set missing title metadata; set language metadata on 57 text/style nodes; added 9 image description entries | Contrast | `176395035__EDPSY 101_250402.pptx` |
| EDPSY 101_250404.pptx | presentation | 72% | AlternativeText, Contrast | set missing title metadata; set language metadata on 57 text/style nodes; added 11 image description entries | Contrast | `176492877__EDPSY 101_250404.pptx` |
| EDPSY 101_250407_short.pptx | presentation | 64% | Contrast, TableHeaders | no file rewrite; copied through unchanged | Contrast, TableHeaders | `176597061__EDPSY 101_250407_short.pptx` |
| EDPSY 101_250414.pptx | presentation | 65% | Contrast, TableHeaders | no file rewrite; copied through unchanged | Contrast, TableHeaders | `176909159__EDPSY 101_250414.pptx` |
| EDPSY 101_250416.pptx | presentation | 54% | AlternativeText, Contrast, TableHeaders | set missing title metadata; set language metadata on 47 text/style nodes; added 11 image description entries | Contrast, TableHeaders | `177032013__EDPSY 101_250416.pptx` |
| EDPSY 101_250418.pptx | presentation | 53% | AlternativeText, Contrast, TableHeaders, LanguagePresence | set missing title metadata; set language metadata on 47 text/style nodes; added 7 image description entries | Contrast, TableHeaders | `177136623__EDPSY 101_250418.pptx` |
| EDPSY 101_250421.pptx | presentation | 96% | Contrast | no file rewrite; copied through unchanged | Contrast | `177234017__EDPSY 101_250421.pptx` |
| Exam 2.docx | document | 51% | HeadingsPresence, Contrast, TableHeaders | no file rewrite; copied through unchanged | HeadingsPresence, Contrast, TableHeaders | `175451596__Exam 2.docx` |
| Flyer for Graph Study_25S.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `176440481__Flyer for Graph Study_25S.docx` |
| Homework #3 solution.docx | document | 53% | Contrast, TableHeaders | no file rewrite; copied through unchanged | Contrast, TableHeaders | `176830845__Homework #3 solution.docx` |
| Homework #3.docx | document | 68% | Contrast, TableHeaders | no file rewrite; copied through unchanged | Contrast, TableHeaders | `176612338__Homework #3.docx` |
| Homework 2 Solution.docx | document | 92% | HeadingsStartAtOne, TableHeaders | no file rewrite; copied through unchanged | HeadingsStartAtOne, TableHeaders | `175304959__Homework 2 Solution.docx` |
| Homework 2.docx | document | 52% | HeadingsPresence, Contrast, TableHeaders | no file rewrite; copied through unchanged | HeadingsPresence, Contrast, TableHeaders | `175151061__Homework 2.docx` |
| Homework 4 Solution_3.pdf | pdf | 5% | LanguagePresence, Title, Contrast, Tagged | copied through unchanged; file format not rewritten in this pass | LanguagePresence, Title, Contrast, Tagged | `177571417__Homework 4 Solution_3.pdf` |
| Homework 4.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `177291772__Homework 4.docx` |
| HW#1.docx | document | 50% | HeadingsPresence, Contrast, TableHeaders | no file rewrite; copied through unchanged | HeadingsPresence, Contrast, TableHeaders | `173748348__HW#1.docx` |
| HW1_answers& notes.docx | document | 48% | HeadingsPresence, TableHeaders | no file rewrite; copied through unchanged | HeadingsPresence, TableHeaders | `173960997__HW1_answers& notes.docx` |
| image-1.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `173984200__image-1.png.description.txt` | Needs Ally rescan to confirm | `173984200__image-1.png` |
| image-2.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `174247237__image-2.png.description.txt` | Needs Ally rescan to confirm | `174247237__image-2.png` |
| image-3.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `176764424__image-3.png.description.txt` | Needs Ally rescan to confirm | `176764424__image-3.png` |
| image-4.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `176764436__image-4.png.description.txt` | Needs Ally rescan to confirm | `176764436__image-4.png` |
| image-5.png | image | 100% | None | no file rewrite; copied through unchanged | None | `176764444__image-5.png` |
| image-6.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `177175101__image-6.png.description.txt` | Needs Ally rescan to confirm | `177175101__image-6.png` |
| image-6aea1072-91be-41bd-9e4d-f35612973e4f.png | image | 100% | None | no file rewrite; copied through unchanged | None | `177834184__image-6aea1072-91be-41bd-9e4d-f35612973e4f.png` |
| image-7.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `177175104__image-7.png.description.txt` | Needs Ally rescan to confirm | `177175104__image-7.png` |
| image-b055302b-e832-40d1-b9ad-f995b1bee874.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `177175741__image-b055302b-e832-40d1-b9ad-f995b1bee874.png.description.txt` | Needs Ally rescan to confirm | `177175741__image-b055302b-e832-40d1-b9ad-f995b1bee874.png` |
| image-c3efc971-b49b-4d64-a833-d40607375f33.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `177834257__image-c3efc971-b49b-4d64-a833-d40607375f33.png.description.txt` | Needs Ally rescan to confirm | `177834257__image-c3efc971-b49b-4d64-a833-d40607375f33.png` |
| image-dc35126d-b10c-4b29-a7b3-eaf4ce825ef8.png | image | 4% | ImageContrast, ImageDescription | added 1 image description entries; created sidecar description file `177834249__image-dc35126d-b10c-4b29-a7b3-eaf4ce825ef8.png.description.txt` | ImageContrast | `177834249__image-dc35126d-b10c-4b29-a7b3-eaf4ce825ef8.png` |
| image-fb9ff777-b326-4b2e-9120-88bc5ee203e2.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `177175743__image-fb9ff777-b326-4b2e-9120-88bc5ee203e2.png.description.txt` | Needs Ally rescan to confirm | `177175743__image-fb9ff777-b326-4b2e-9120-88bc5ee203e2.png` |
| image.png | image | 8% | ImageContrast, ImageDescription | added 1 image description entries; created sidecar description file `173982406__image.png.description.txt` | ImageContrast | `173982406__image.png` |
| Lesly Worksheet3 solutions.docx | document | 51% | HeadingsPresence, Contrast | no file rewrite; copied through unchanged | HeadingsPresence, Contrast | `176139973__Lesly Worksheet3 solutions.docx` |
| Letter to Students (1) (1).docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `174247246__Letter to Students (1) (1).docx` |
| Letter to Students.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `174247268__Letter to Students.docx` |
| Practice question Solution_0317.docx | document | 38% | HeadingsPresence, Contrast | no file rewrite; copied through unchanged | HeadingsPresence, Contrast | `175640697__Practice question Solution_0317.docx` |
| Practice question_0317.docx | document | 42% | HeadingsPresence, Contrast | no file rewrite; copied through unchanged | HeadingsPresence, Contrast | `175608191__Practice question_0317.docx` |
| Recruitment.pptx | presentation | 100% | None | no file rewrite; copied through unchanged | None | `175726168__Recruitment.pptx` |
| Screenshot 2025-02-05 at 15.59.50-1.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `173983331__Screenshot 2025-02-05 at 15.59.50-1.png.description.txt` | Needs Ally rescan to confirm | `173983331__Screenshot 2025-02-05 at 15.59.50-1.png` |
| Screenshot 2025-02-05 at 15.59.50.png | image | 25% | ImageDescription | added 1 image description entries; created sidecar description file `173983256__Screenshot 2025-02-05 at 15.59.50.png.description.txt` | Needs Ally rescan to confirm | `173983256__Screenshot 2025-02-05 at 15.59.50.png` |
| Screenshot 2025-05-09 at 20.28.16-1.png | image | 22% | ImageContrast, ImageDescription | added 1 image description entries; created sidecar description file `178142603__Screenshot 2025-05-09 at 20.28.16-1.png.description.txt` | ImageContrast | `178142603__Screenshot 2025-05-09 at 20.28.16-1.png` |
| Screenshot 2025-05-09 at 20.28.16-2.png | image | 22% | ImageContrast, ImageDescription | added 1 image description entries; created sidecar description file `178142621__Screenshot 2025-05-09 at 20.28.16-2.png.description.txt` | ImageContrast | `178142621__Screenshot 2025-05-09 at 20.28.16-2.png` |
| Screenshot 2025-05-09 at 20.28.16.png | image | 22% | ImageContrast, ImageDescription | added 1 image description entries; created sidecar description file `178142597__Screenshot 2025-05-09 at 20.28.16.png.description.txt` | ImageContrast | `178142597__Screenshot 2025-05-09 at 20.28.16.png` |
| Screenshot 2025-05-09 at 20.28.31.png | image | 20% | ImageContrast, ImageDescription | added 1 image description entries; created sidecar description file `178142610__Screenshot 2025-05-09 at 20.28.31.png.description.txt` | ImageContrast | `178142610__Screenshot 2025-05-09 at 20.28.31.png` |
| Study guide for exam 4.docx | document | 45% | HeadingsPresence, Contrast, TableHeaders | no file rewrite; copied through unchanged | HeadingsPresence, Contrast, TableHeaders | `177571398__Study guide for exam 4.docx` |
| Variance practice_Solution.docx | document | 68% | TableHeaders | no file rewrite; copied through unchanged | TableHeaders | `191322136__Variance practice_Solution.docx` |
| Worksheet #2_revised.docx | document | 48% | HeadingsPresence, TableHeaders | no file rewrite; copied through unchanged | HeadingsPresence, TableHeaders | `174663903__Worksheet #2_revised.docx` |
| Worksheet#1.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `173279471__Worksheet#1.docx` |
| Worksheet#1_solution.docx | document | 53% | HeadingsPresence | no file rewrite; copied through unchanged | HeadingsPresence | `173392102__Worksheet#1_solution.docx` |
| Worksheet3.docx | document | 49% | HeadingsPresence, Contrast | no file rewrite; copied through unchanged | HeadingsPresence, Contrast | `176013560__Worksheet3.docx` |
| Worksheet3.docx | document | 49% | HeadingsPresence, Contrast | no file rewrite; copied through unchanged | HeadingsPresence, Contrast | `176060942__Worksheet3.docx` |
| Z-Table_EDPSY 101.pdf | pdf | 32% | HeadingsPresence, AlternativeText, Title | copied through unchanged; file format not rewritten in this pass | HeadingsPresence, AlternativeText, Title | `174448983__Z-Table_EDPSY 101.pdf` |
