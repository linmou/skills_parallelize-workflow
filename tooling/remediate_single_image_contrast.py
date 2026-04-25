#!/usr/bin/env python3
# Purpose: remediate the ImageContrast issue for one source image into a separate output file without modifying the original in place.

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tooling.remediation import remediation_image_contrast


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    changes = remediation_image_contrast.remediate_image_contrast(args.input, args.output, args.input.name)
    print(json.dumps(changes, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
