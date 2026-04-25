#!/usr/bin/env python3
# Purpose: verify DOCX candidate files remain openable and rebuild only the broken ones from the original files.

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tooling.ally_accessibility_remediate import remediate_docx
from tooling.remediation.office_availability_gate import ensure_office_availability


DEFAULT_REMEDIATION_RULES = {
    "Title",
    "LanguagePresence",
    "AlternativeText",
    "HeadingsPresence",
    "TableHeaders",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-dir", required=True, type=Path)
    parser.add_argument("--report-out", required=True, type=Path)
    parser.add_argument("--original-dir", type=Path)
    parser.add_argument("--report-json", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--language", type=str)
    parser.add_argument("--fix-bad", action="store_true")
    return parser.parse_args()


def clean_name_from_saved_name(saved_name: str) -> str:
    parts = saved_name.split("__", 1)
    return parts[1] if len(parts) == 2 else saved_name


def external_id_from_clean_name(clean_name: str) -> str | None:
    match = re.search(r"\[(\d+)\](?=\.[^.]+$)", clean_name)
    if match is None:
        return None
    return match.group(1)


def load_report_index(report_path: Path | None) -> dict[str, dict[str, Any]]:
    if report_path is None or not report_path.exists():
        return {}
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    remediations = payload.get("remediations", [])
    index: dict[str, dict[str, Any]] = {}
    for item in remediations:
        saved_name = item.get("saved_name")
        if not isinstance(saved_name, str):
            continue
        index[clean_name_from_saved_name(saved_name)] = item
    return index


def find_original_docx(original_dir: Path, clean_name: str, report_item: dict[str, Any] | None) -> Path:
    if report_item is not None:
        saved_name = report_item.get("saved_name")
        if isinstance(saved_name, str):
            candidate = original_dir / saved_name
            if candidate.exists():
                return candidate
    external_id = external_id_from_clean_name(clean_name)
    if external_id is not None:
        matches = sorted(original_dir.glob(f"{external_id}__*.docx"))
        if len(matches) == 1:
            return matches[0]
    matches = sorted(original_dir.glob(f"*__{clean_name}"))
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise FileNotFoundError(f"No original DOCX found for '{clean_name}'.")
    raise FileNotFoundError(f"Multiple original DOCX files matched '{clean_name}'.")


def validate_docx(path: Path) -> str | None:
    try:
        ensure_office_availability(path)
    except Exception as exc:
        return str(exc)
    return None


def targeted_rules_from_report(report_item: dict[str, Any] | None) -> set[str]:
    if report_item is None:
        return set(DEFAULT_REMEDIATION_RULES)
    issues = report_item.get("issues_targeted")
    if not isinstance(issues, list):
        return set(DEFAULT_REMEDIATION_RULES)
    rules = {issue for issue in issues if isinstance(issue, str)}
    return rules or set(DEFAULT_REMEDIATION_RULES)


def audit_docx_openability(
    candidate_dir: Path,
    report_index: dict[str, dict[str, Any]],
    fix_bad: bool,
    original_dir: Path | None,
    output_dir: Path | None,
    language: str | None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    destination_dir = output_dir or candidate_dir
    resolved_original_dir = original_dir
    resolved_language = language
    if fix_bad:
        if resolved_original_dir is None:
            raise ValueError("--original-dir is required when --fix-bad is set.")
        if resolved_language is None:
            raise ValueError("--language is required when --fix-bad is set.")
        destination_dir.mkdir(parents=True, exist_ok=True)

    for candidate_path in sorted(candidate_dir.glob("*.docx")):
        clean_name = candidate_path.name
        report_item = report_index.get(clean_name)
        validation_error = validate_docx(candidate_path)
        result: dict[str, Any] = {
            "candidate": str(candidate_path),
            "clean_name": clean_name,
        }
        if validation_error is None:
            result["status"] = "openable"
            results.append(result)
            continue

        result["status"] = "invalid"
        result["error"] = validation_error

        if not fix_bad:
            results.append(result)
            continue

        try:
            if resolved_original_dir is None or resolved_language is None:
                raise AssertionError("Repair mode requires original_dir and language.")
            original_path = find_original_docx(resolved_original_dir, clean_name, report_item)
            output_path = destination_dir / clean_name
            targeted_rules = targeted_rules_from_report(report_item)
            changes = remediate_docx(
                original_path,
                output_path,
                resolved_language,
                clean_name,
                targeted_rules,
            )
            result["status"] = "fixed"
            result["original"] = str(original_path)
            result["output"] = str(output_path)
            result["issues_targeted"] = sorted(targeted_rules)
            result["changes"] = changes
        except Exception as exc:
            result["status"] = "fix_failed"
            result["fix_error"] = str(exc)
        results.append(result)
    return results


def main() -> int:
    args = parse_args()
    report_index = load_report_index(args.report_json)
    results = audit_docx_openability(
        args.candidate_dir,
        report_index,
        args.fix_bad,
        args.original_dir,
        args.output_dir,
        args.language,
    )
    args.report_out.write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
