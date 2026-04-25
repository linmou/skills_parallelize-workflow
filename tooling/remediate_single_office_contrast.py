#!/usr/bin/env python3
# Purpose: remediate the Office Contrast issue for a single DOCX or PPTX into a separate output file using the shared hue-preserving contrast module.

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, cast

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tooling.remediation import remediation_contrast  # noqa: E402

TARGET_CONTRAST_RATIO = remediation_contrast.TARGET_CONTRAST_RATIO
_contrast_ratio = remediation_contrast.contrast_ratio

SUPPORTED_SUFFIXES = {".docx", ".pptx"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def default_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}.contrast_fixed{input_path.suffix}")


def remediate_single_docx(input_path: Path, output_path: Path) -> dict[str, object]:
    result = remediation_contrast.remediate_docx_contrast(input_path, output_path)
    return cast(dict[str, Any], result["changes"]) if "changes" in result else result


def remediate_single_pptx(input_path: Path, output_path: Path) -> dict[str, object]:
    result = remediation_contrast.remediate_pptx_contrast(input_path, output_path)
    return cast(dict[str, Any], result["changes"]) if "changes" in result else result


def main() -> int:
    args = parse_args()
    input_path = args.input
    output_path = args.output or default_output_path(input_path)
    suffix = input_path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise SystemExit(f"Unsupported file type: {input_path.suffix}. Expected .docx or .pptx.")
    if not input_path.exists():
        raise SystemExit(f"Input file not found: {input_path}")
    changes = remediate_single_docx(input_path, output_path) if suffix == ".docx" else remediate_single_pptx(input_path, output_path)
    print(json.dumps({"input": str(input_path), "output": str(output_path), "changes": changes}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
