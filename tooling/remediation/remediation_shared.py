#!/usr/bin/env python3
# Purpose: provide shared constants and helper functions for issue-based accessibility remediation modules.

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any, Callable
from xml.etree import ElementTree as ET

CORE_PROPS_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NS = "http://purl.org/dc/elements/1.1/"
DCTERMS_NS = "http://purl.org/dc/terms/"
DCMITYPE_NS = "http://purl.org/dc/dcmitype/"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"

FEASIBLE_RULES = {
    "LanguagePresence",
    "Title",
    "AlternativeText",
    "ImageDescription",
    "Contrast",
    "HeadingsPresence",
    "TableHeaders",
    "HeadingsStartAtOne",
    "ImageContrast",
}
SAFE_MODE_BLOCKED_RULES = {"Contrast", "ImageContrast"}
RULE_EXECUTION_ORDER = [
    "Title",
    "LanguagePresence",
    "HeadingsPresence",
    "HeadingsStartAtOne",
    "TableHeaders",
    "AlternativeText",
    "ImageDescription",
    "Contrast",
    "ImageContrast",
]


def register_xml_namespaces() -> None:
    ET.register_namespace("cp", CORE_PROPS_NS)
    ET.register_namespace("dc", DC_NS)
    ET.register_namespace("dcterms", DCTERMS_NS)
    ET.register_namespace("dcmitype", DCMITYPE_NS)
    ET.register_namespace("a", A_NS)
    ET.register_namespace("p", P_NS)
    ET.register_namespace("w", W_NS)
    ET.register_namespace("xml", XML_NS)


register_xml_namespaces()


def load_report(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def remediation_caption(file_name: str, original_name: str, embedded_index: int | None = None) -> str:
    stem = Path(original_name).stem.replace("_", " ").strip()
    if embedded_index is None:
        return f"Course image derived from '{stem}'."
    return f"Image {embedded_index} from '{stem}'."


def render_ppt_preview_assets(input_path: Path) -> tuple[list[Path], Path]:
    output_dir = Path(tempfile.mkdtemp(prefix="ppt_preview_"))
    try:
        subprocess.run(
            ["qlmanage", "-p", "-o", str(output_dir), str(input_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return [], output_dir
    preview_dir = output_dir / f"{input_path.name}.qlpreview"
    if not preview_dir.exists():
        return [], output_dir
    previews = sorted(
        path
        for path in preview_dir.iterdir()
        if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
    )
    return previews, output_dir


def cleanup_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        path.unlink()


def update_core_title(root: ET.Element, title_text: str) -> bool:
    title_el = root.find(f"{{{DC_NS}}}title")
    if title_el is None:
        title_el = ET.SubElement(root, f"{{{DC_NS}}}title")
        title_el.text = title_text
        return True
    if (title_el.text or "").strip():
        return False
    title_el.text = title_text
    return True


def rewrite_zip_xml(
    input_path: Path,
    output_path: Path,
    xml_handlers: dict[str, Callable[[ET.Element], int | bool]],
) -> dict[str, int]:
    changes: dict[str, int] = {}
    buffer = BytesIO()
    with zipfile.ZipFile(input_path, "r") as src, zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            handler = xml_handlers.get(info.filename)
            if handler is None:
                dst.writestr(info, data)
                continue
            root = ET.fromstring(data)
            changes[info.filename] = int(handler(root))
            register_xml_namespaces()
            serialized = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            dst.writestr(info, serialized)
    output_path.write_bytes(buffer.getvalue())
    return changes
