#!/usr/bin/env python3
# Purpose: remediate missing standalone image descriptions for the Ally ImageDescription rule.

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from tooling.remediation.remediation_llm import ImageDescriber
from tooling.remediation.remediation_shared import remediation_caption

RULE_NAME = "ImageDescription"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() in {".png", ".jpg", ".jpeg"}


def remediate_image_description(
    input_path: Path,
    output_path: Path,
    original_name: str,
    image_describer: ImageDescriber | None = None,
) -> dict[str, Any]:
    image = Image.open(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path)
    sidecar_path = output_path.with_suffix(output_path.suffix + ".description.txt")
    description = remediation_caption(input_path.suffix, original_name)
    if image_describer is not None:
        description = image_describer(
            input_path,
            "Describe this image for accessible alt text in 1-2 sentences without inventing details.",
        )
    sidecar_path.write_text(description, encoding="utf-8")
    return {
        "title_set": False,
        "language_updates": 0,
        "image_descriptions_added": 1,
        "contrast_updates": 0,
        "sidecar": sidecar_path.name,
    }


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del options
    image_describer = services.get("image_describer")
    if image_describer is not None and not callable(image_describer):
        image_describer = None
    return remediate_image_description(input_path, output_path, str(item["original_name"]), image_describer)
