#!/usr/bin/env python3
# Purpose: remediate missing DOCX heading structure for the Ally HeadingsPresence rule.

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from tooling.remediation.remediation_llm import DocxSemanticHelper
from tooling.remediation.remediation_quality import run_office_remediation_with_gates
from tooling.remediation.remediation_shared import W_NS, rewrite_zip_xml

RULE_NAME = "HeadingsPresence"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() == ".docx"


def collect_word_paragraphs(root: ET.Element) -> list[ET.Element]:
    return root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")


def paragraph_text(paragraph: ET.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(f".//{{{W_NS}}}t")).strip()


def _word_paragraph_properties(paragraph: ET.Element) -> ET.Element:
    ppr = paragraph.find(f"{{{W_NS}}}pPr")
    if ppr is None:
        ppr = ET.Element(f"{{{W_NS}}}pPr")
        paragraph.insert(0, ppr)
    return ppr


def _word_heading_style(level: int) -> str:
    return f"Heading{max(1, min(level, 6))}"


def _word_heading_level(paragraph: ET.Element) -> int | None:
    ppr = paragraph.find(f"{{{W_NS}}}pPr")
    if ppr is None:
        return None
    pstyle = ppr.find(f"{{{W_NS}}}pStyle")
    if pstyle is None:
        return None
    value = (pstyle.get(f"{{{W_NS}}}val") or "").strip()
    if not value.startswith("Heading"):
        return None
    suffix = value.removeprefix("Heading")
    if not suffix.isdigit():
        return None
    return int(suffix)


def _word_style_value(paragraph: ET.Element) -> str | None:
    ppr = paragraph.find(f"{{{W_NS}}}pPr")
    if ppr is None:
        return None
    pstyle = ppr.find(f"{{{W_NS}}}pStyle")
    if pstyle is None:
        return None
    return (pstyle.get(f"{{{W_NS}}}val") or "").strip() or None


def _set_word_paragraph_heading(paragraph: ET.Element, level: int) -> int:
    ppr = _word_paragraph_properties(paragraph)
    pstyle = ppr.find(f"{{{W_NS}}}pStyle")
    if pstyle is None:
        pstyle = ET.SubElement(ppr, f"{{{W_NS}}}pStyle")
    target = _word_heading_style(level)
    if pstyle.get(f"{{{W_NS}}}val") == target:
        return 0
    pstyle.set(f"{{{W_NS}}}val", target)
    return 1


def _outline_heading_level(paragraph: ET.Element) -> int | None:
    ppr = paragraph.find(f"{{{W_NS}}}pPr")
    if ppr is None:
        return None
    outline = ppr.find(f"{{{W_NS}}}outlineLvl")
    if outline is None:
        return None
    value = (outline.get(f"{{{W_NS}}}val") or "").strip()
    if not value.isdigit():
        return None
    return int(value) + 1


def _normalized_word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+", text))


def _looks_like_title_case(text: str) -> bool:
    tokens = [token for token in re.split(r"\s+", text.strip()) if token]
    if not tokens:
        return False
    significant = 0
    capitalized = 0
    for token in tokens:
        bare = token.strip(".,:;!?()[]{}\"'")
        if not bare or bare.isdigit():
            continue
        significant += 1
        if bare[0].isupper():
            capitalized += 1
    return significant > 0 and capitalized / significant >= 0.6


def _is_heading_candidate(text: str, previous_heading_level: int | None, previous_heading_text: str | None) -> int | None:
    stripped = " ".join(text.split())
    if not stripped:
        return None
    words = _normalized_word_count(stripped)
    if words == 0 or words > 12 or len(stripped) > 100:
        return None
    lower = stripped.lower()
    if lower.startswith("step "):
        return 3
    if re.match(r"^\d+\.\s", stripped):
        return 3
    if stripped.endswith(":"):
        if previous_heading_level == 2 and previous_heading_text in {"Scaffolds:", "Solutions:"}:
            return 3
        return 2
    if _looks_like_title_case(stripped):
        return 2
    return None


def ensure_word_heading_styles(root: ET.Element, max_level: int = 6) -> int:
    changed = 0
    styles = root if root.tag == f"{{{W_NS}}}styles" else root.find(f".//{{{W_NS}}}styles")
    if styles is None:
        styles = ET.SubElement(root, f"{{{W_NS}}}styles")
    for level in range(1, max(1, max_level) + 1):
        style_id = _word_heading_style(level)
        if root.find(f".//{{{W_NS}}}style[@{{{W_NS}}}styleId='{style_id}']") is not None:
            continue
        style = ET.SubElement(
            styles,
            f"{{{W_NS}}}style",
            {f"{{{W_NS}}}type": "paragraph", f"{{{W_NS}}}styleId": style_id},
        )
        ET.SubElement(style, f"{{{W_NS}}}name", {f"{{{W_NS}}}val": f"heading {level}"})
        ET.SubElement(style, f"{{{W_NS}}}basedOn", {f"{{{W_NS}}}val": "Normal"})
        ET.SubElement(style, f"{{{W_NS}}}next", {f"{{{W_NS}}}val": "Normal"})
        ET.SubElement(style, f"{{{W_NS}}}uiPriority", {f"{{{W_NS}}}val": str(9 + level)})
        ET.SubElement(style, f"{{{W_NS}}}qFormat")
        ppr = ET.SubElement(style, f"{{{W_NS}}}pPr")
        ET.SubElement(ppr, f"{{{W_NS}}}outlineLvl", {f"{{{W_NS}}}val": str(level - 1)})
        changed += 1
    return changed


def set_word_heading(root: ET.Element) -> int:
    paragraphs = collect_word_paragraphs(root)
    changed = 0
    previous_heading_level: int | None = None
    previous_heading_text: str | None = None
    saw_heading_one = False
    for paragraph in paragraphs:
        text = paragraph_text(paragraph)
        if not text:
            continue
        existing_level = _word_heading_level(paragraph)
        if existing_level is not None:
            previous_heading_level = existing_level
            previous_heading_text = " ".join(text.split())
            if existing_level == 1:
                saw_heading_one = True
            continue
        outline_level = _outline_heading_level(paragraph)
        if outline_level is not None:
            changed += _set_word_paragraph_heading(paragraph, outline_level)
            previous_heading_level = outline_level
            previous_heading_text = " ".join(text.split())
            if outline_level == 1:
                saw_heading_one = True
            continue
        if _word_style_value(paragraph) == "ListParagraph":
            continue
        if not saw_heading_one:
            changed += _set_word_paragraph_heading(paragraph, 1)
            previous_heading_level = 1
            previous_heading_text = " ".join(text.split())
            saw_heading_one = True
            continue
        candidate_level = _is_heading_candidate(text, previous_heading_level, previous_heading_text)
        if candidate_level is None:
            continue
        changed += _set_word_paragraph_heading(paragraph, candidate_level)
        previous_heading_level = candidate_level
        previous_heading_text = " ".join(text.split())
    return changed


def set_word_heading_with_llm(root: ET.Element, semantic: dict[str, Any]) -> int:
    paragraphs = collect_word_paragraphs(root)
    indexes = semantic.get("heading_paragraph_indexes")
    if not isinstance(indexes, list):
        index = semantic.get("heading_paragraph_index")
        indexes = [index] if isinstance(index, int) else []
    valid_indexes = sorted(
        {
            index
            for index in indexes
            if isinstance(index, int) and 0 <= index < len(paragraphs) and paragraph_text(paragraphs[index])
        }
    )
    if not valid_indexes:
        return set_word_heading(root)
    changed = 0
    for position, index in enumerate(valid_indexes):
        paragraph = paragraphs[index]
        text = paragraph_text(paragraph)
        level = 1 if position == 0 else 2
        if text.lower().startswith("step "):
            level = 3
        changed += _set_word_paragraph_heading(paragraph, level)
    return changed + set_word_heading(root)


def remediate_docx_headings_presence(
    input_path: Path,
    output_path: Path,
    original_name: str,
    semantic_helper: DocxSemanticHelper | None,
) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        semantic: dict[str, Any] | None = None

        def handle_styles(root: ET.Element) -> int:
            return ensure_word_heading_styles(root)

        def handle_document(root: ET.Element) -> int:
            nonlocal semantic
            if semantic_helper is not None:
                paragraphs = [text for text in (paragraph_text(p) for p in collect_word_paragraphs(root)) if text]
                try:
                    semantic = semantic_helper(original_name, paragraphs, [])
                except (RuntimeError, ValueError, json.JSONDecodeError):
                    semantic = None
            return set_word_heading_with_llm(root, semantic) if semantic is not None else set_word_heading(root)

        changes = rewrite_zip_xml(
            src,
            dst,
            {"word/styles.xml": handle_styles, "word/document.xml": handle_document},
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
    del options
    semantic_helper = services.get("docx_semantic_helper")
    if semantic_helper is not None and not callable(semantic_helper):
        semantic_helper = None
    return remediate_docx_headings_presence(
        input_path,
        output_path,
        str(item["original_name"]),
        semantic_helper,
    )
