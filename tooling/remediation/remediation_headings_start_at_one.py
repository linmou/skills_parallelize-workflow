#!/usr/bin/env python3
# Purpose: remediate DOCX heading sequences so the first heading starts at level one for the Ally HeadingsStartAtOne rule.

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

from tooling.remediation.remediation_headings_presence import ensure_word_heading_styles, set_word_heading
from tooling.remediation.remediation_quality import run_office_remediation_with_gates
from tooling.remediation.remediation_shared import W_NS, rewrite_zip_xml

RULE_NAME = "HeadingsStartAtOne"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() == ".docx"


def _paragraph_text(paragraph: ET.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(f".//{{{W_NS}}}t")).strip()


def set_word_first_heading_to_one(root: ET.Element) -> int:
    paragraphs = root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")
    for paragraph in paragraphs:
        pstyle = paragraph.find(f".//{{{W_NS}}}pStyle")
        if pstyle is None:
            continue
        value = pstyle.get(f"{{{W_NS}}}val") or ""
        if value.startswith("Heading") and not _paragraph_text(paragraph):
            continue
        if value.startswith("Heading") and value != "Heading1":
            pstyle.set(f"{{{W_NS}}}val", "Heading1")
            return 1
        if value == "Heading1":
            return 0
    return set_word_heading(root)


def remediate_docx_headings_start_at_one(input_path: Path, output_path: Path) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        changes = rewrite_zip_xml(
            src,
            dst,
            {
                "word/styles.xml": lambda root: ensure_word_heading_styles(root),
                "word/document.xml": set_word_first_heading_to_one,
            },
        )
        return {"heading_updates": changes.get("word/document.xml", 0)}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del item, services, options
    return remediate_docx_headings_start_at_one(input_path, output_path)
