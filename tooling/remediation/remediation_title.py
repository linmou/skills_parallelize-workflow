#!/usr/bin/env python3
# Purpose: remediate missing Office document titles for the Ally Title rule.

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from tooling.remediation.office_package_validation import rewrite_zip_member_bytes
from tooling.remediation.remediation_quality import run_office_remediation_with_gates
from tooling.remediation.remediation_shared import update_core_title, register_xml_namespaces, rewrite_zip_xml

RULE_NAME = "Title"


def supports(path: Path, item: dict[str, object]) -> bool:
    return path.suffix.lower() in {".docx", ".pptx"}


def remediate_docx_title(input_path: Path, output_path: Path, original_name: str) -> dict[str, object]:
    title_text = Path(original_name).stem

    def mutator(src: Path, dst: Path) -> dict[str, object]:
        changes = rewrite_zip_xml(
            src,
            dst,
            {"docProps/core.xml": lambda root: update_core_title(root, title_text)},
        )
        return {"title_set": bool(changes.get("docProps/core.xml", 0))}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def remediate_pptx_title(input_path: Path, output_path: Path, original_name: str) -> dict[str, object]:
    title_text = Path(original_name).stem

    def mutator(src: Path, dst: Path) -> dict[str, object]:
        member_updates: dict[str, bytes] = {}
        with zipfile.ZipFile(src, "r") as archive:
            if "docProps/core.xml" not in archive.namelist():
                rewrite_zip_member_bytes(src, dst, member_updates)
                return {"title_set": False}
            root = ET.fromstring(archive.read("docProps/core.xml"))
            if update_core_title(root, title_text):
                register_xml_namespaces()
                member_updates["docProps/core.xml"] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        rewrite_zip_member_bytes(src, dst, member_updates)
        return {"title_set": "docProps/core.xml" in member_updates}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del services, options
    if input_path.suffix.lower() == ".docx":
        return remediate_docx_title(input_path, output_path, str(item["original_name"]))
    return remediate_pptx_title(input_path, output_path, str(item["original_name"]))
