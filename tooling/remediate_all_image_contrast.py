#!/usr/bin/env python3
# Purpose: remediate every report-listed ImageContrast image into a separate output folder without modifying original_files in place.

from __future__ import annotations

import argparse
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tooling.remediation import remediation_image_contrast


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="Path to the accessibility report JSON.")
    parser.add_argument("--input-dir", type=Path, required=True, help="Directory containing the original files.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory for remediated images.")
    parser.add_argument("--resume", action="store_true", help="Skip outputs that already exist.")
    parser.add_argument("--num-workers", type=int, required=True, help="Number of worker threads to use.")
    return parser.parse_args()


def load_image_contrast_items(report_path: Path) -> list[dict[str, Any]]:
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    items = payload["files"]
    results = []
    for item in items:
        if item.get("file_type") != "image":
            continue
        rules = {issue.get("rule") for issue in item.get("issues", [])}
        if "ImageContrast" not in rules:
            continue
        results.append(item)
    return results


def remediate_one(item: dict[str, Any], input_dir: Path, output_dir: Path, resume: bool) -> dict[str, Any]:
    input_path = input_dir / item["saved_name"]
    output_path = output_dir / item["saved_name"]
    if resume and output_path.exists():
        return {
            "saved_name": item["saved_name"],
            "original_name": item["original_name"],
            "status": "skipped_existing_output",
            "changes": {},
        }
    if not input_path.exists():
        return {
            "saved_name": item["saved_name"],
            "original_name": item["original_name"],
            "status": "missing_input",
            "changes": {},
        }
    changes = remediation_image_contrast.remediate_image_contrast(input_path, output_path, item["original_name"])
    return {
        "saved_name": item["saved_name"],
        "original_name": item["original_name"],
        "status": "remediated",
        "changes": changes,
    }


def main() -> int:
    args = parse_args()
    if args.num_workers < 1:
        raise SystemExit("--num-workers must be at least 1")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    items = load_image_contrast_items(args.report)
    results: list[dict[str, Any]] = []
    completed = 0

    with ThreadPoolExecutor(max_workers=args.num_workers) as executor:
        futures = {
            executor.submit(remediate_one, item, args.input_dir, args.output_dir, args.resume): item["saved_name"]
            for item in items
        }
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            completed += 1
            print(f"[{completed}/{len(items)}] {result['saved_name']}: {result['status']}", flush=True)

    results.sort(key=lambda item: item["saved_name"])
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "report": str(args.report),
        "input_dir": str(args.input_dir),
        "output_dir": str(args.output_dir),
        "resume": args.resume,
        "num_workers": args.num_workers,
        "processed_count": len(results),
        "results": results,
    }
    manifest_path = args.output_dir / "image_contrast_results.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"processed_count": len(results), "manifest": str(manifest_path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
