#!/usr/bin/env python3
# Purpose: remediate missing table header markup for DOCX and PPTX files for the Ally TableHeaders rule.

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from tooling.remediation.office_package_validation import rewrite_zip_member_bytes
from tooling.remediation.remediation_headings_presence import paragraph_text
from tooling.remediation.remediation_llm import DocxSemanticHelper
from tooling.remediation.remediation_quality import run_office_remediation_with_gates
from tooling.remediation.remediation_shared import W_NS, A_NS, register_xml_namespaces, rewrite_zip_xml

RULE_NAME = "TableHeaders"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() in {".docx", ".pptx"}


def table_first_rows(root: ET.Element) -> list[ET.Element]:
    rows: list[ET.Element] = []
    for table in root.findall(f".//{{{W_NS}}}tbl"):
        row = table.find(f"{{{W_NS}}}tr")
        if row is not None:
            rows.append(row)
    return rows


def first_row_cells(row: ET.Element) -> list[str]:
    cells: list[str] = []
    for cell in row.findall(f"{{{W_NS}}}tc"):
        texts = [node.text or "" for node in cell.findall(f".//{{{W_NS}}}t")]
        text = "".join(texts).strip()
        if text:
            cells.append(text)
    return cells


def set_word_table_headers(root: ET.Element) -> int:
    changed = 0
    for first_row in table_first_rows(root):
        tr_pr = first_row.find(f"{{{W_NS}}}trPr")
        if tr_pr is None:
            tr_pr = ET.SubElement(first_row, f"{{{W_NS}}}trPr")
        tbl_header = tr_pr.find(f"{{{W_NS}}}tblHeader")
        if tbl_header is None:
            ET.SubElement(tr_pr, f"{{{W_NS}}}tblHeader")
            changed += 1
    return changed


def set_word_table_headers_with_llm(root: ET.Element, semantic: dict[str, Any]) -> int:
    rows = table_first_rows(root)
    header_flags = semantic.get("table_header_first_rows")
    if not isinstance(header_flags, list):
        return set_word_table_headers(root)
    changed = 0
    for first_row, should_header in zip(rows, header_flags):
        if not should_header:
            continue
        tr_pr = first_row.find(f"{{{W_NS}}}trPr")
        if tr_pr is None:
            tr_pr = ET.SubElement(first_row, f"{{{W_NS}}}trPr")
        tbl_header = tr_pr.find(f"{{{W_NS}}}tblHeader")
        if tbl_header is None:
            ET.SubElement(tr_pr, f"{{{W_NS}}}tblHeader")
            changed += 1
    return changed


def set_ppt_table_headers(root: ET.Element) -> int:
    changed = 0
    for tbl_pr in root.findall(f".//{{{A_NS}}}tblPr"):
        if tbl_pr.get("firstRow") != "1":
            tbl_pr.set("firstRow", "1")
            changed += 1
    return changed


def remediate_docx_table_headers(
    input_path: Path,
    output_path: Path,
    original_name: str,
    semantic_helper: DocxSemanticHelper | None,
) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        semantic: dict[str, Any] | None = None

        def handle_document(root: ET.Element) -> int:
            nonlocal semantic
            if semantic_helper is not None:
                paragraphs = [text for text in (paragraph_text(p) for p in root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")) if text]
                tables = [cells for cells in (first_row_cells(row) for row in table_first_rows(root)) if cells]
                try:
                    semantic = semantic_helper(original_name, paragraphs, tables)
                except (RuntimeError, ValueError, json.JSONDecodeError):
                    semantic = None
            return set_word_table_headers_with_llm(root, semantic) if semantic is not None else set_word_table_headers(root)

        changes = rewrite_zip_xml(src, dst, {"word/document.xml": handle_document})
        return {"table_header_updates": changes.get("word/document.xml", 0)}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def remediate_pptx_table_headers(input_path: Path, output_path: Path) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        member_updates: dict[str, bytes] = {}
        changed_total = 0
        with zipfile.ZipFile(src, "r") as archive:
            for name in archive.namelist():
                if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                    root = ET.fromstring(archive.read(name))
                    changed = set_ppt_table_headers(root)
                    changed_total += changed
                    if changed:
                        register_xml_namespaces()
                        member_updates[name] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        rewrite_zip_member_bytes(src, dst, member_updates)
        return {"table_header_updates": changed_total}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del options
    if input_path.suffix.lower() == ".docx":
        semantic_helper = services.get("docx_semantic_helper")
        if semantic_helper is not None and not callable(semantic_helper):
            semantic_helper = None
        return remediate_docx_table_headers(input_path, output_path, str(item["original_name"]), semantic_helper)
    return remediate_pptx_table_headers(input_path, output_path)
