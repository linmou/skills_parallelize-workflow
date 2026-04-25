#!/usr/bin/env python3
# Purpose: expose the canonical remediation package boundary for wrapper code, issue-finding APIs, and direct remediation scripts without circular imports.

from __future__ import annotations

from typing import Any

from tooling.remediation import remediation_alternative_text
from tooling.remediation import remediation_contrast
from tooling.remediation import remediation_headings_presence
from tooling.remediation import remediation_headings_start_at_one
from tooling.remediation import remediation_image_contrast
from tooling.remediation import remediation_image_description
from tooling.remediation import remediation_language_presence
from tooling.remediation import remediation_table_headers
from tooling.remediation import remediation_title
from tooling.remediation.office_availability_gate import ensure_office_availability
from tooling.remediation.office_content_preservation_gate import ensure_office_content_preservation

RULE_MODULES = {
    "Title": remediation_title,
    "LanguagePresence": remediation_language_presence,
    "HeadingsPresence": remediation_headings_presence,
    "HeadingsStartAtOne": remediation_headings_start_at_one,
    "TableHeaders": remediation_table_headers,
    "AlternativeText": remediation_alternative_text,
    "ImageDescription": remediation_image_description,
    "Contrast": remediation_contrast,
    "ImageContrast": remediation_image_contrast,
}


def _wrapper_module() -> Any:
    from tooling import ally_accessibility_remediate

    return ally_accessibility_remediate


def feasible_issues(item: dict[str, Any]) -> list[dict[str, Any]]:
    return _wrapper_module().feasible_issues(item)


def targeted_rules_for_item(
    item: dict[str, Any],
    safe_mode: bool,
    suffix: str | None = None,
    force_office_contrast: bool = False,
) -> list[str]:
    return _wrapper_module().targeted_rules_for_item(item, safe_mode, suffix, force_office_contrast)


def remediate_docx(
    input_path: Any,
    output_path: Any,
    language: str,
    original_name: str,
    targeted_rules: set[str],
    llm_refiner: Any = None,
    docx_helper: Any = None,
    image_describer: Any = None,
) -> dict[str, Any]:
    return _wrapper_module().remediate_docx(
        input_path,
        output_path,
        language,
        original_name,
        targeted_rules,
        llm_refiner,
        docx_helper,
        image_describer,
    )


def remediate_pptx(
    input_path: Any,
    output_path: Any,
    language: str,
    original_name: str,
    targeted_rules: set[str],
    llm_refiner: Any = None,
    image_describer: Any = None,
) -> dict[str, Any]:
    return _wrapper_module().remediate_pptx(
        input_path,
        output_path,
        language,
        original_name,
        targeted_rules,
        llm_refiner,
        image_describer,
    )


def remediate_image(
    input_path: Any,
    output_path: Any,
    original_name: str,
    targeted_rules: set[str],
    image_describer: Any = None,
) -> dict[str, Any]:
    return _wrapper_module().remediate_image(
        input_path,
        output_path,
        original_name,
        targeted_rules,
        image_describer,
    )


def remediate_item(
    item: dict[str, Any],
    files_dir: Any,
    output_dir: Any,
    language: str,
    only_existing: bool = False,
    resume_existing: bool = False,
    safe_mode: bool = False,
    llm_refiner: Any = None,
    docx_helper: Any = None,
    image_describer: Any = None,
    force_office_contrast: bool = False,
) -> dict[str, Any]:
    return _wrapper_module().remediate_item(
        item,
        files_dir,
        output_dir,
        language,
        only_existing,
        resume_existing,
        safe_mode,
        llm_refiner,
        docx_helper,
        image_describer,
        force_office_contrast,
    )

__all__ = [
    "RULE_MODULES",
    "ensure_office_availability",
    "ensure_office_content_preservation",
    "feasible_issues",
    "remediate_docx",
    "remediate_image",
    "remediate_item",
    "remediate_pptx",
    "targeted_rules_for_item",
    "remediation_alternative_text",
    "remediation_contrast",
    "remediation_headings_presence",
    "remediation_headings_start_at_one",
    "remediation_image_contrast",
    "remediation_image_description",
    "remediation_language_presence",
    "remediation_table_headers",
    "remediation_title",
]
