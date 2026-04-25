#!/usr/bin/env python3
# Purpose: remediate missing Office language metadata for the Ally LanguagePresence rule.

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from tooling.remediation.office_package_validation import rewrite_zip_member_bytes
from tooling.remediation.remediation_quality import run_office_remediation_with_gates
from tooling.remediation.remediation_shared import W_NS, A_NS, register_xml_namespaces, rewrite_zip_xml

RULE_NAME = "LanguagePresence"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() in {".docx", ".pptx"}


def set_word_language(root: ET.Element, language: str) -> bool:
    changed = False
    lang_attr = f"{{{W_NS}}}val"
    target_paths = [
        f".//{{{W_NS}}}docDefaults/{{{W_NS}}}rPrDefault/{{{W_NS}}}rPr/{{{W_NS}}}lang",
        f".//{{{W_NS}}}styles/{{{W_NS}}}docDefaults/{{{W_NS}}}rPrDefault/{{{W_NS}}}rPr/{{{W_NS}}}lang",
    ]
    lang_nodes = []
    for path in target_paths:
        lang_nodes.extend(root.findall(path))
    if not lang_nodes:
        doc_defaults = root.find(f".//{{{W_NS}}}docDefaults")
        if doc_defaults is None:
            doc_defaults = ET.SubElement(root, f"{{{W_NS}}}docDefaults")
        rpr_default = doc_defaults.find(f"{{{W_NS}}}rPrDefault")
        if rpr_default is None:
            rpr_default = ET.SubElement(doc_defaults, f"{{{W_NS}}}rPrDefault")
        rpr = rpr_default.find(f"{{{W_NS}}}rPr")
        if rpr is None:
            rpr = ET.SubElement(rpr_default, f"{{{W_NS}}}rPr")
        lang_node = ET.SubElement(rpr, f"{{{W_NS}}}lang")
        lang_node.set(lang_attr, language)
        return True
    for node in lang_nodes:
        if not node.get(lang_attr):
            node.set(lang_attr, language)
            changed = True
    return changed


def set_ppt_language(root: ET.Element, language: str) -> int:
    changed = 0
    for node in root.findall(f".//{{{A_NS}}}rPr") + root.findall(f".//{{{A_NS}}}endParaRPr") + root.findall(f".//{{{A_NS}}}defRPr"):
        if not node.get("lang"):
            node.set("lang", language)
            changed += 1
    return changed


def remediate_docx_language(input_path: Path, output_path: Path, language: str) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        changes = rewrite_zip_xml(
            src,
            dst,
            {"word/styles.xml": lambda root: set_word_language(root, language)},
        )
        return {"language_updates": changes.get("word/styles.xml", 0)}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def remediate_pptx_language(input_path: Path, output_path: Path, language: str) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        member_updates: dict[str, bytes] = {}
        language_updates = 0
        target_members = {"ppt/presentation.xml"}
        with zipfile.ZipFile(src, "r") as archive:
            for name in archive.namelist():
                if not name.endswith(".xml"):
                    continue
                if name in target_members or (
                    name.startswith("ppt/slideMasters/slideMaster")
                    or name.startswith("ppt/slideLayouts/slideLayout")
                    or name.startswith("ppt/slides/slide")
                ):
                    root = ET.fromstring(archive.read(name))
                    changed = set_ppt_language(root, language)
                    language_updates += changed
                    if changed:
                        register_xml_namespaces()
                        member_updates[name] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        rewrite_zip_member_bytes(src, dst, member_updates)
        return {"language_updates": language_updates}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del item, services
    language = str(options["language"])
    if input_path.suffix.lower() == ".docx":
        return remediate_docx_language(input_path, output_path, language)
    return remediate_pptx_language(input_path, output_path, language)
