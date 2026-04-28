#!/usr/bin/env python3
# Purpose: remediate missing embedded object alternative text for DOCX and PPTX files for the Ally AlternativeText rule.

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from tooling.remediation.office_package_validation import rewrite_zip_member_bytes, validate_xml_member_text
from tooling.remediation.pptx_alt_text_assistant import (
    apply_cnvpr_descr_updates,
    plan_ppt_assistant_aligned_alt_text_updates,
    plan_ppt_notes_alt_text_updates,
)
from tooling.remediation.remediation_llm import AltTextRefiner, ImageDescriber
from tooling.remediation.remediation_quality import run_office_remediation_with_gates
from tooling.remediation.remediation_shared import WP_NS, W_NS, render_ppt_preview_assets, remediation_caption

RULE_NAME = "AlternativeText"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() in {".docx", ".pptx"}


def collect_word_context(root: ET.Element) -> str:
    return "\n".join(
        text.strip()
        for text in ("".join(node.itertext()) for node in root.findall(f".//{{{W_NS}}}p"))
        if text.strip()
    )


def refine_alt_text(
    llm_refiner: AltTextRefiner | None,
    file_type: str,
    original_name: str,
    embedded_index: int,
    fallback: str,
    context: str,
) -> str:
    if llm_refiner is None:
        return fallback
    refined = llm_refiner(file_type, original_name, embedded_index, fallback, context).strip()
    return refined or fallback


def set_word_alt_text(root: ET.Element, original_name: str, llm_refiner: AltTextRefiner | None = None) -> int:
    changed = 0
    context = collect_word_context(root)
    for index, doc_pr in enumerate(root.findall(f".//{{{WP_NS}}}docPr"), start=1):
        if (doc_pr.get("descr") or "").strip():
            continue
        fallback = remediation_caption("docx", original_name, index)
        doc_pr.set("descr", refine_alt_text(llm_refiner, "docx", original_name, index, fallback, context))
        changed += 1
    return changed


def remediate_docx_alternative_text(
    input_path: Path,
    output_path: Path,
    original_name: str,
    llm_refiner: AltTextRefiner | None,
) -> dict[str, object]:
    from tooling.remediation.remediation_shared import rewrite_zip_xml

    def mutator(src: Path, dst: Path) -> dict[str, object]:
        changes = rewrite_zip_xml(
            src,
            dst,
            {"word/document.xml": lambda root: set_word_alt_text(root, original_name, llm_refiner)},
        )
        return {"image_descriptions_added": changes.get("word/document.xml", 0)}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def remediate_pptx_alternative_text(
    input_path: Path,
    output_path: Path,
    original_name: str,
    llm_refiner: AltTextRefiner | None,
    image_describer: ImageDescriber | None,
) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        preview_assets, preview_dir = render_ppt_preview_assets(src)
        extracted_asset_dir = Path(tempfile.mkdtemp(prefix="pptx_alt_assets_"))
        member_updates: dict[str, bytes] = {}
        image_descriptions_added = 0
        with zipfile.ZipFile(src, "r") as archive:
            try:
                slide_names = [name for name in archive.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml")]
                for slide_index, name in enumerate(slide_names, start=1):
                    original_xml_bytes = archive.read(name)
                    current_xml_text = original_xml_bytes.decode("utf-8")
                    slide_picture_assets: dict[str, Path] = {}
                    rels_name = name.replace("ppt/slides/", "ppt/slides/_rels/") + ".rels"
                    if rels_name in archive.namelist():
                        rels_root = ET.fromstring(archive.read(rels_name))
                        for rel in rels_root.findall("{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"):
                            rel_id = rel.get("Id")
                            target = rel.get("Target")
                            rel_type = rel.get("Type") or ""
                            if not rel_id or not target or not rel_type.endswith("/image"):
                                continue
                            media_name = Path(target).name
                            media_member = f"ppt/media/{media_name}"
                            if media_member not in archive.namelist():
                                continue
                            asset_path = extracted_asset_dir / f"{Path(name).stem}_{rel_id}_{media_name}"
                            asset_path.write_bytes(archive.read(media_member))
                            slide_picture_assets[rel_id] = asset_path
                    slide_preview_path = preview_assets[slide_index - 1] if slide_index - 1 < len(preview_assets) else None
                    slide_root = ET.fromstring(current_xml_text)
                    updates = plan_ppt_assistant_aligned_alt_text_updates(
                        slide_root,
                        original_name,
                        llm_refiner,
                        image_describer,
                        slide_picture_assets,
                        slide_preview_path,
                    )
                    if updates:
                        current_xml_text, changed = apply_cnvpr_descr_updates(current_xml_text, updates)
                        validate_xml_member_text(name, current_xml_text)
                        image_descriptions_added += changed
                        member_updates[name] = current_xml_text.encode("utf-8")
                note_slide_names = [
                    name for name in archive.namelist() if name.startswith("ppt/notesSlides/notesSlide") and name.endswith(".xml")
                ]
                for name in note_slide_names:
                    original_xml_bytes = archive.read(name)
                    current_xml_text = original_xml_bytes.decode("utf-8")
                    notes_root = ET.fromstring(current_xml_text)
                    updates = plan_ppt_notes_alt_text_updates(notes_root, original_name, llm_refiner)
                    if not updates:
                        continue
                    current_xml_text, changed = apply_cnvpr_descr_updates(current_xml_text, updates)
                    validate_xml_member_text(name, current_xml_text)
                    image_descriptions_added += changed
                    member_updates[name] = current_xml_text.encode("utf-8")
            finally:
                shutil.rmtree(extracted_asset_dir, ignore_errors=True)
                shutil.rmtree(preview_dir, ignore_errors=True)
        rewrite_zip_member_bytes(src, dst, member_updates)
        return {"image_descriptions_added": image_descriptions_added}

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del options
    llm_refiner = services.get("alt_text_refiner")
    if llm_refiner is not None and not callable(llm_refiner):
        llm_refiner = None
    image_describer = services.get("image_describer")
    if image_describer is not None and not callable(image_describer):
        image_describer = None
    if input_path.suffix.lower() == ".docx":
        return remediate_docx_alternative_text(input_path, output_path, str(item["original_name"]), llm_refiner)
    return remediate_pptx_alternative_text(
        input_path,
        output_path,
        str(item["original_name"]),
        llm_refiner,
        image_describer,
    )
