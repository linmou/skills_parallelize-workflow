# AGENTS.md

## File Safety Rules

- In no case should you modify files under `original_files` in place.
- Treat `original_files` as read-only source material.
- Write all remediated, revised, or experimental outputs to a separate directory.


## Accessibility Issue Solutions: 
1. Review the file issues based on: reports/file_accessibility_report.json
2. Solve issues in different ways. Use one tool to solve all issues need that tool. For example, use the computer use tool to solve all issues that require it, and then run different scripts. This way, you don't need to use the computer use tool to open the same file twice.
    - Image description issue in docx and pptx: By Computer USE. use the embedding accessibility assitant in pptx and docx for alt text. In most cases, it has a naturally embedded function for AI-generated descriptions, like a button called 'generate description'

    - For the text with insufficient constructs in docx and pptx: By script. tooling/remediate_single_office_contrast.py

## Tooling
- ./tooling folder stores the scripts for remedation. For 