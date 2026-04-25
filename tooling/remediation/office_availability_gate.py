#!/usr/bin/env python3
# Purpose: provide importable DOCX and PPTX structural availability checks for remediated Office files.

from __future__ import annotations

import zipfile
from pathlib import Path

from tooling.remediation.office_package_validation import ensure_docx_openability


def ensure_pptx_openability(output_path: Path) -> None:
    with zipfile.ZipFile(output_path, "r") as archive:
        members = set(archive.namelist())
        slide_members = sorted(name for name in members if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        if not slide_members:
            raise ValueError("PPTX package is missing slide XML members after remediation.")
        for member_name in slide_members:
            archive.read(member_name).decode("utf-8")


def ensure_office_availability(output_path: Path) -> dict[str, str]:
    suffix = output_path.suffix.lower()
    if suffix == ".docx":
        ensure_docx_openability(output_path)
        return {"file_type": "docx", "status": "openable"}
    if suffix == ".pptx":
        ensure_pptx_openability(output_path)
        return {"file_type": "pptx", "status": "openable"}
    raise ValueError(f"Unsupported Office file type for availability gate: {output_path.suffix}")
