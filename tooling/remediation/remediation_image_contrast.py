#!/usr/bin/env python3
# Purpose: remediate standalone image contrast for the Ally ImageContrast rule.

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageOps

RULE_NAME = "ImageContrast"


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() in {".png", ".jpg", ".jpeg"}


def remediate_image_contrast(input_path: Path, output_path: Path, original_name: str) -> dict[str, Any]:
    del original_name
    image: Any = Image.open(input_path)
    if image.mode == "RGBA":
        rgb = image.convert("RGB")
        alpha = image.getchannel("A")
        rgb = ImageOps.autocontrast(rgb)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.8)
        image = rgb.convert("RGBA")
        image.putalpha(alpha)
    else:
        image = ImageOps.autocontrast(image.convert("RGB"))
        image = ImageEnhance.Contrast(image).enhance(1.8)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path)
    return {
        "title_set": False,
        "language_updates": 0,
        "image_descriptions_added": 0,
        "contrast_updates": 1,
        "sidecar": None,
    }


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del services, options
    return remediate_image_contrast(input_path, output_path, str(item["original_name"]))
