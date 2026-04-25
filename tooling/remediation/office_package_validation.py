#!/usr/bin/env python3
# Purpose: provide shared Office package rewrite and validation helpers that preserve package structure while catching malformed XML before remediation output is saved.

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def validate_xml_member_text(member_name: str, xml_text: str) -> None:
    try:
        ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed XML for Office member {member_name}.") from exc


def rewrite_zip_member_bytes(input_path: Path, output_path: Path, member_updates: dict[str, bytes]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(input_path, "r") as src, zipfile.ZipFile(
        output_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as dst:
        for info in src.infolist():
            data = member_updates.get(info.filename, src.read(info.filename))
            dst.writestr(info, data)


def ensure_docx_openability(output_path: Path) -> None:
    with zipfile.ZipFile(output_path, "r") as archive:
        members = set(archive.namelist())
        if "docProps/core.xml" not in members:
            raise ValueError("DOCX package is missing docProps/core.xml after remediation.")
        if "word/document.xml" not in members:
            raise ValueError("DOCX package is missing word/document.xml after remediation.")
        core_text = archive.read("docProps/core.xml").decode("utf-8")
    if 'xsi:type="dcterms:W3CDTF"' in core_text and 'xmlns:dcterms="http://purl.org/dc/terms/"' not in core_text:
        raise ValueError("DOCX core properties lost the dcterms namespace required by W3CDTF metadata.")
    if "xmlns:ns2=" in core_text and "http://purl.org/dc/terms/" in core_text:
        raise ValueError("DOCX core properties were serialized with a non-canonical dcterms namespace alias.")
