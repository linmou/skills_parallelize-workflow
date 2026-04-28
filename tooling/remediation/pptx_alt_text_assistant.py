#!/usr/bin/env python3
# Purpose: assign PPTX alt text to the object classes most likely counted by PowerPoint Accessibility Assistant as missing alt text.

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET


P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CHART_URI = "http://schemas.openxmlformats.org/drawingml/2006/chart"
TABLE_URI = "http://schemas.openxmlformats.org/drawingml/2006/table"
DIAGRAM_URI = "http://schemas.openxmlformats.org/drawingml/2006/diagram"

AltTextRefiner = Callable[[str, str, int, str, str], str]
ImageDescriber = Callable[[Path, str], str]
AltTextUpdate = tuple[str, str]


def collect_ppt_context(root: ET.Element) -> str:
    return "\n".join(
        text.strip()
        for text in (node.text or "" for node in root.findall(f".//{{{A_NS}}}t"))
        if text.strip()
    )


def refine_alt_text(
    llm_refiner: AltTextRefiner | None,
    original_name: str,
    embedded_index: int,
    fallback: str,
    context: str,
) -> str:
    if llm_refiner is None:
        return fallback
    refined = llm_refiner("pptx", original_name, embedded_index, fallback, context).strip()
    return refined or fallback


def _stem_text(original_name: str) -> str:
    return Path(original_name).stem.replace("_", " ").strip()


def _placeholder_type(shape: ET.Element) -> str | None:
    placeholder = shape.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}nvPr/{{{P_NS}}}ph")
    if placeholder is None:
        return None
    placeholder_type = (placeholder.get("type") or "").strip()
    return placeholder_type or None


def _shape_geometry_name(shape: ET.Element) -> str | None:
    geometry = shape.find(f"{{{P_NS}}}spPr/{{{A_NS}}}prstGeom")
    if geometry is None:
        return None
    return geometry.get("prst")


def _graphic_frame_kind(frame: ET.Element) -> str:
    graphic_data = frame.find(f".//{{{A_NS}}}graphicData")
    if graphic_data is None:
        return "graphic"
    uri = (graphic_data.get("uri") or "").strip()
    if uri == CHART_URI:
        return "chart"
    if uri == TABLE_URI:
        return "table"
    if uri == DIAGRAM_URI:
        return "diagram"
    return "graphic"


def _shape_fallback(shape: ET.Element, original_name: str) -> str:
    stem = _stem_text(original_name)
    shape_name = ((shape.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr") or ET.Element("x")).get("name") or "").strip()
    geometry = _shape_geometry_name(shape)
    if geometry == "rect":
        return f"Decorative rectangle shape from '{stem}'."
    if geometry:
        return f"Decorative {geometry} shape from '{stem}'."
    if shape_name:
        return f"{shape_name} from '{stem}'."
    return f"Decorative shape from '{stem}'."


def _shape_text(shape: ET.Element) -> str:
    lines = [
        "".join(text.text or "" for text in paragraph.findall(f".//{{{A_NS}}}t")).strip()
        for paragraph in shape.findall(f".//{{{A_NS}}}p")
    ]
    return " ".join(line for line in lines if line)


def _sentence(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return stripped
    if stripped[-1] in ".!?":
        return stripped
    return f"{stripped}."


def _shape_text_fallback(shape: ET.Element) -> str | None:
    text = " ".join(_shape_text(shape).split())
    if not text:
        return None
    placeholder_type = _placeholder_type(shape)
    if placeholder_type in {"title", "ctrTitle"}:
        return f"Slide title: {_sentence(text)}"
    if placeholder_type == "subTitle":
        return f"Slide subtitle: {_sentence(text)}"
    if placeholder_type is not None:
        return f"Slide content: {_sentence(text)}"
    return f"Slide text: {_sentence(text)}"


def _connector_fallback(original_name: str) -> str:
    return f"Connector shape from '{_stem_text(original_name)}'."


def _group_fallback(original_name: str) -> str:
    return f"Grouped visual from '{_stem_text(original_name)}'."


def _notes_slide_image_fallback(original_name: str) -> str:
    return f"Speaker notes slide preview from '{_stem_text(original_name)}'."


def _graphic_frame_fallback(frame: ET.Element, original_name: str) -> str:
    stem = _stem_text(original_name)
    kind = _graphic_frame_kind(frame)
    if kind == "chart":
        return f"Chart from '{stem}'."
    if kind == "table":
        return f"Table from '{stem}'."
    if kind == "diagram":
        return f"Diagram from '{stem}'."
    return f"Embedded graphic from '{stem}'."


def _picture_fallback(original_name: str, embedded_index: int) -> str:
    return f"Image {embedded_index} from '{_stem_text(original_name)}'."


def _describe_picture_with_gemini(
    picture: ET.Element,
    original_name: str,
    embedded_index: int,
    context: str,
    image_describer: ImageDescriber | None,
    picture_assets: dict[str, Path] | None,
) -> str | None:
    if image_describer is None or not picture_assets:
        return None
    blip = picture.find(f".//{{{A_NS}}}blip")
    if blip is None:
        return None
    embed_id = blip.get(f"{{{R_NS}}}embed")
    if not embed_id:
        return None
    image_path = picture_assets.get(embed_id)
    if image_path is None or not image_path.exists():
        return None
    prompt = (
        "Describe this slide image for accessible alt text in 1-2 concise sentences. "
        "Use the surrounding slide context when helpful, but do not invent details.\n\n"
        f"Slide context:\n{context}"
    )
    try:
        return " ".join(image_describer(image_path, prompt).split())
    except Exception:
        return None


def _describe_chart_with_gemini(
    context: str,
    image_describer: ImageDescriber | None,
    slide_preview_path: Path | None,
) -> str | None:
    if image_describer is None or slide_preview_path is None or not slide_preview_path.exists():
        return None
    prompt = (
        "Describe the chart in this slide preview for accessible alt text in 1-2 concise sentences. "
        "Focus on the chart or embedded graphic rather than general slide chrome. "
        "Use the surrounding slide context when helpful, but do not invent details.\n\n"
        f"Slide context:\n{context}"
    )
    try:
        return " ".join(image_describer(slide_preview_path, prompt).split())
    except Exception:
        return None


def apply_cnvpr_descr_updates(xml_text: str, updates: list[AltTextUpdate]) -> tuple[str, int]:
    changed = 0
    updated_xml = xml_text
    for object_id, descr_text in updates:
        escaped_descr = escape(descr_text, {'"': "&quot;", "'": "&apos;"})
        pattern = re.compile(r"<(?P<tag>[\w.-]+:cNvPr)\b(?P<attrs>[^<>]*)>", re.DOTALL)

        def replace(match: re.Match[str]) -> str:
            nonlocal changed
            attrs = match.group("attrs")
            if not re.search(rf'\bid="{re.escape(object_id)}"', attrs):
                return match.group(0)
            if re.search(r"\bdescr\s*=", attrs):
                return match.group(0)
            attrs = attrs.rstrip()
            self_closing = attrs.endswith("/")
            if self_closing:
                attrs = attrs[:-1].rstrip()
            changed += 1
            suffix = " />" if self_closing else ">"
            return f'<{match.group("tag")}{attrs} descr="{escaped_descr}"{suffix}'

        updated_xml = pattern.sub(replace, updated_xml)
    return updated_xml, changed


def plan_ppt_assistant_aligned_alt_text_updates(
    root: ET.Element,
    original_name: str,
    llm_refiner: AltTextRefiner | None = None,
    image_describer: ImageDescriber | None = None,
    picture_assets: dict[str, Path] | None = None,
    slide_preview_path: Path | None = None,
) -> list[AltTextUpdate]:
    updates: list[AltTextUpdate] = []
    embedded_index = 0
    descr_attr = "descr"
    context = collect_ppt_context(root)

    for picture in root.findall(f".//{{{P_NS}}}pic"):
        node = picture.find(f"{{{P_NS}}}nvPicPr/{{{P_NS}}}cNvPr")
        if node is None or (node.get(descr_attr) or "").strip():
            continue
        object_id = (node.get("id") or "").strip()
        if not object_id:
            continue
        embedded_index += 1
        fallback = _picture_fallback(original_name, embedded_index)
        generated = _describe_picture_with_gemini(
            picture,
            original_name,
            embedded_index,
            context,
            image_describer,
            picture_assets,
        )
        updates.append(
            (
                object_id,
                generated or refine_alt_text(llm_refiner, original_name, embedded_index, fallback, context),
            )
        )

    for frame in root.findall(f".//{{{P_NS}}}graphicFrame"):
        node = frame.find(f"{{{P_NS}}}nvGraphicFramePr/{{{P_NS}}}cNvPr")
        if node is None or (node.get(descr_attr) or "").strip():
            continue
        object_id = (node.get("id") or "").strip()
        if not object_id:
            continue
        embedded_index += 1
        fallback = _graphic_frame_fallback(frame, original_name)
        generated = None
        if _graphic_frame_kind(frame) == "chart":
            generated = _describe_chart_with_gemini(context, image_describer, slide_preview_path)
        updates.append(
            (
                object_id,
                generated or refine_alt_text(llm_refiner, original_name, embedded_index, fallback, context),
            )
        )

    for connector in root.findall(f".//{{{P_NS}}}cxnSp"):
        node = connector.find(f"{{{P_NS}}}nvCxnSpPr/{{{P_NS}}}cNvPr")
        if node is None or (node.get(descr_attr) or "").strip():
            continue
        object_id = (node.get("id") or "").strip()
        if not object_id:
            continue
        embedded_index += 1
        fallback = _connector_fallback(original_name)
        updates.append((object_id, refine_alt_text(llm_refiner, original_name, embedded_index, fallback, context)))

    for group in root.findall(f".//{{{P_NS}}}grpSp"):
        node = group.find(f"{{{P_NS}}}nvGrpSpPr/{{{P_NS}}}cNvPr")
        if node is None or (node.get(descr_attr) or "").strip():
            continue
        object_id = (node.get("id") or "").strip()
        if not object_id:
            continue
        embedded_index += 1
        fallback = _group_fallback(original_name)
        updates.append((object_id, refine_alt_text(llm_refiner, original_name, embedded_index, fallback, context)))

    for shape in root.findall(f".//{{{P_NS}}}sp"):
        node = shape.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr")
        if node is None or (node.get(descr_attr) or "").strip():
            continue
        object_id = (node.get("id") or "").strip()
        if not object_id:
            continue
        embedded_index += 1
        fallback_text = _shape_text_fallback(shape)
        fallback = fallback_text or _shape_fallback(shape, original_name)
        updates.append((object_id, refine_alt_text(llm_refiner, original_name, embedded_index, fallback, context)))

    return updates


def plan_ppt_notes_alt_text_updates(
    root: ET.Element,
    original_name: str,
    llm_refiner: AltTextRefiner | None = None,
) -> list[AltTextUpdate]:
    updates: list[AltTextUpdate] = []
    embedded_index = 0
    context = collect_ppt_context(root)

    for shape in root.findall(f".//{{{P_NS}}}sp"):
        if _placeholder_type(shape) != "sldImg":
            continue
        node = shape.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr")
        if node is None or (node.get("descr") or "").strip():
            continue
        object_id = (node.get("id") or "").strip()
        if not object_id:
            continue
        embedded_index += 1
        fallback = _notes_slide_image_fallback(original_name)
        updates.append((object_id, refine_alt_text(llm_refiner, original_name, embedded_index, fallback, context)))

    return updates


def set_ppt_assistant_aligned_alt_text(
    root: ET.Element,
    original_name: str,
    llm_refiner: AltTextRefiner | None = None,
    image_describer: ImageDescriber | None = None,
    picture_assets: dict[str, Path] | None = None,
    slide_preview_path: Path | None = None,
) -> int:
    updates = plan_ppt_assistant_aligned_alt_text_updates(
        root,
        original_name,
        llm_refiner,
        image_describer,
        picture_assets,
        slide_preview_path,
    )
    updates_by_id = {object_id: descr for object_id, descr in updates}
    changed = 0
    for node in root.findall(f".//{{{P_NS}}}cNvPr"):
        object_id = (node.get("id") or "").strip()
        descr_text = updates_by_id.get(object_id)
        if descr_text is None:
            continue
        node.set("descr", descr_text)
        changed += 1

    return changed
