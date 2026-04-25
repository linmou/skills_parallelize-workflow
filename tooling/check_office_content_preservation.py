#!/usr/bin/env python3
# Purpose: compare original and refined Office files and flag destructive changes to risky DOCX/PPTX content structures.

from __future__ import annotations

import argparse
import json
import zipfile
from xml.etree import ElementTree as ET
from pathlib import Path
from typing import Any


NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
NS_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

DOCX_RISKY_TOKENS = {
    "m:oMath": f"{{{NS_M}}}oMath",
    "m:oMathPara": f"{{{NS_M}}}oMathPara",
    "mc:AlternateContent": f"{{{NS_MC}}}AlternateContent",
    "w:drawing": f"{{{NS_W}}}drawing",
    "wp:docPr": f"{{{NS_WP}}}docPr",
    "pic:pic": f"{{{NS_PIC}}}pic",
    "a:blip": f"{{{NS_A}}}blip",
    "w:tbl": f"{{{NS_W}}}tbl",
}
PPTX_RISKY_TOKENS = {
    "p:pic": f"{{{NS_P}}}pic",
    "a:blip": f"{{{NS_A}}}blip",
    "a:tbl": f"{{{NS_A}}}tbl",
    "mc:AlternateContent": f"{{{NS_MC}}}AlternateContent",
}
DOCX_RELATIONSHIP_TYPES = ("image", "chart", "oleObject")
PPTX_RELATIONSHIP_TYPES = ("image", "chart", "oleObject")
SUPPORTED_EXTENSIONS = {".docx", ".pptx"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path)
    parser.add_argument("--refined", type=Path)
    parser.add_argument("--original-dir", type=Path)
    parser.add_argument("--refined-dir", type=Path)
    parser.add_argument("--report-out", type=Path)
    args = parser.parse_args()
    pair_mode = args.original is not None or args.refined is not None
    dir_mode = args.original_dir is not None or args.refined_dir is not None
    if pair_mode == dir_mode:
        parser.error("Use either --original/--refined or --original-dir/--refined-dir.")
    if pair_mode and (args.original is None or args.refined is None):
        parser.error("Both --original and --refined are required in pair mode.")
    if dir_mode and (args.original_dir is None or args.refined_dir is None):
        parser.error("Both --original-dir and --refined-dir are required in directory mode.")
    return args


def _detect_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return "docx"
    if suffix == ".pptx":
        return "pptx"
    raise ValueError(f"Unsupported Office file type: {path.name}")


def _supported_office_files(directory: Path) -> dict[str, Path]:
    return {
        path.name: path
        for path in sorted(directory.iterdir())
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    }


def _zip_member_bytes(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path, "r") as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _parse_xml(member_bytes: dict[str, bytes], member: str) -> ET.Element:
    return ET.fromstring(member_bytes[member])


def _count_xml_elements(
    member_bytes: dict[str, bytes],
    members: list[str],
    token_specs: dict[str, str],
) -> dict[str, int]:
    counts = {token: 0 for token in token_specs}
    for member in members:
        root = _parse_xml(member_bytes, member)
        for element in root.iter():
            for label, expanded_tag in token_specs.items():
                if element.tag == expanded_tag:
                    counts[label] += 1
    return counts


def _count_relationship_targets(
    member_bytes: dict[str, bytes],
    members: list[str],
    relationship_types: tuple[str, ...],
) -> dict[str, int]:
    counts = {kind: 0 for kind in relationship_types}
    for member in members:
        root = _parse_xml(member_bytes, member)
        for relationship in root.findall(f"{{{NS_REL}}}Relationship"):
            type_value = relationship.get("Type", "")
            for kind in relationship_types:
                if type_value.endswith(f"/{kind}"):
                    counts[kind] += 1
    return counts


def _docx_profile(path: Path) -> dict[str, Any]:
    member_bytes = _zip_member_bytes(path)
    members = sorted(member_bytes)
    return {
        "kind": "docx",
        "member_count": len(members),
        "media_count": len([name for name in members if name.startswith("word/media/")]),
        "risky_token_counts": _count_xml_elements(member_bytes, ["word/document.xml"], DOCX_RISKY_TOKENS),
        "relationship_counts": _count_relationship_targets(
            member_bytes,
            [name for name in members if name.startswith("word/_rels/") and name.endswith(".rels")],
            DOCX_RELATIONSHIP_TYPES,
        ),
    }


def _pptx_profile(path: Path) -> dict[str, Any]:
    member_bytes = _zip_member_bytes(path)
    members = sorted(member_bytes)
    slide_members = [name for name in members if name.startswith("ppt/slides/slide") and name.endswith(".xml")]
    rel_members = [name for name in members if name.startswith("ppt/slides/_rels/") and name.endswith(".rels")]
    return {
        "kind": "pptx",
        "member_count": len(members),
        "media_count": len([name for name in members if name.startswith("ppt/media/")]),
        "slide_count": len(slide_members),
        "risky_token_counts": _count_xml_elements(member_bytes, slide_members, PPTX_RISKY_TOKENS),
        "relationship_counts": _count_relationship_targets(member_bytes, rel_members, PPTX_RELATIONSHIP_TYPES),
    }


def _profile_office_file(path: Path) -> dict[str, Any]:
    kind = _detect_kind(path)
    if kind == "docx":
        return _docx_profile(path)
    return _pptx_profile(path)


def compare_office_content_preservation(original_path: Path, refined_path: Path) -> dict[str, Any]:
    original = _profile_office_file(original_path)
    refined = _profile_office_file(refined_path)
    if original["kind"] != refined["kind"]:
        raise ValueError("Original and refined files must have the same Office type.")

    issues: list[dict[str, Any]] = []

    if original["media_count"] != refined["media_count"]:
        issues.append(
            {
                "kind": "media-count-change",
                "original": original["media_count"],
                "refined": refined["media_count"],
            }
        )

    for relationship_kind, original_count in original["relationship_counts"].items():
        refined_count = refined["relationship_counts"][relationship_kind]
        if original_count != refined_count:
            issues.append(
                {
                    "kind": "relationship-count-change",
                    "relationship": relationship_kind,
                    "original": original_count,
                    "refined": refined_count,
                }
            )

    for token, original_count in original["risky_token_counts"].items():
        refined_count = refined["risky_token_counts"][token]
        if refined_count < original_count:
            issues.append(
                {
                    "kind": "xml-token-drop",
                    "token": token,
                    "original": original_count,
                    "refined": refined_count,
                }
            )

    return {
        "safe": not issues,
        "file_type": original["kind"],
        "original_path": str(original_path),
        "refined_path": str(refined_path),
        "original": original,
        "refined": refined,
        "issues": issues,
    }


def compare_office_directory_preservation(original_dir: Path, refined_dir: Path) -> dict[str, Any]:
    original_files = _supported_office_files(original_dir)
    refined_files = _supported_office_files(refined_dir)
    shared_names = sorted(set(original_files) & set(refined_files))
    missing_in_refined = sorted(set(original_files) - set(refined_files))
    extra_in_refined = sorted(set(refined_files) - set(original_files))

    results = [
        compare_office_content_preservation(original_files[name], refined_files[name])
        for name in shared_names
    ]
    unsafe_results = [result for result in results if not result["safe"]]

    return {
        "safe": not unsafe_results and not missing_in_refined,
        "mode": "directory",
        "original_dir": str(original_dir),
        "refined_dir": str(refined_dir),
        "checked_files": len(results),
        "safe_files": len(results) - len(unsafe_results),
        "unsafe_files": len(unsafe_results),
        "missing_in_refined": missing_in_refined,
        "extra_in_refined": extra_in_refined,
        "results": results,
    }


def main() -> int:
    args = parse_args()
    if args.original is not None:
        result = compare_office_content_preservation(args.original, args.refined)
    else:
        result = compare_office_directory_preservation(args.original_dir, args.refined_dir)
    payload = json.dumps(result, indent=2)
    if args.report_out is not None:
        args.report_out.write_text(payload, encoding="utf-8")
    else:
        print(payload)
    return 0 if result["safe"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
