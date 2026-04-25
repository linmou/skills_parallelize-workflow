#!/usr/bin/env python3
# Purpose: provide importable Office content preservation checks for DOCX and PPTX remediation outputs.

from __future__ import annotations

from tooling.check_office_content_preservation import compare_office_content_preservation


def ensure_office_content_preservation(original_path, refined_path):
    result = compare_office_content_preservation(original_path, refined_path)
    if not result["safe"]:
        raise ValueError(f"Office content preservation gate failed: {result['issues']}")
    return result
