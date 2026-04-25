#!/usr/bin/env python3
# Purpose: remediate feasible accessibility metadata issues in downloaded Ally course files through issue-specific remediation modules.

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from tooling.remediation.office_package_validation import ensure_docx_openability
from tooling.remediation.pptx_alt_text_assistant import ImageDescriber
from tooling.remediation.remediation_alternative_text import remediate_docx_alternative_text, remediate_pptx_alternative_text
from tooling.remediation.remediation_contrast import (
    TARGET_CONTRAST_RATIO,
    contrast_ratio as _contrast_ratio,
    remediate_docx_contrast,
    remediate_pptx_contrast,
)
from tooling.remediation.remediation_headings_presence import remediate_docx_headings_presence
from tooling.remediation.remediation_headings_start_at_one import remediate_docx_headings_start_at_one
from tooling.remediation.remediation_image_contrast import remediate_image_contrast
from tooling.remediation.remediation_image_description import remediate_image_description
from tooling.remediation.remediation_language_presence import remediate_docx_language, remediate_pptx_language
from tooling.remediation.remediation_llm import (
    AltTextRefiner,
    DocxSemanticHelper,
    build_alt_text_refiner,
    build_docx_semantic_helper,
    build_gemini_image_describer,
    make_gemini_image_describer,
    make_openai_image_describer,
    parse_llm_json_object,
    load_runtime_config,
)
from tooling.remediation.remediation_shared import (
    A_NS,
    CORE_PROPS_NS,
    DC_NS,
    FEASIBLE_RULES,
    P_NS,
    RULE_EXECUTION_ORDER,
    SAFE_MODE_BLOCKED_RULES,
    W_NS,
    WP_NS,
    ensure_dir,
    load_report,
    remediation_caption,
)
from tooling.remediation.remediation_table_headers import remediate_docx_table_headers, remediate_pptx_table_headers
from tooling.remediation.remediation_title import remediate_docx_title, remediate_pptx_title


DOCX_RULE_RUNNERS = {
    "Title": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_title(src, dst, name),
    "LanguagePresence": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_language(src, dst, language),
    "HeadingsPresence": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_headings_presence(src, dst, name, docx_helper),
    "HeadingsStartAtOne": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_headings_start_at_one(src, dst),
    "TableHeaders": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_table_headers(src, dst, name, docx_helper),
    "AlternativeText": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_alternative_text(src, dst, name, llm_refiner),
    "Contrast": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_docx_contrast(src, dst),
}

PPTX_RULE_RUNNERS = {
    "Title": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_pptx_title(src, dst, name),
    "LanguagePresence": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_pptx_language(src, dst, language),
    "TableHeaders": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_pptx_table_headers(src, dst),
    "AlternativeText": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_pptx_alternative_text(src, dst, name, llm_refiner, image_describer),
    "Contrast": lambda src, dst, name, language, llm_refiner, docx_helper, image_describer: remediate_pptx_contrast(src, dst),
}

IMAGE_RULE_RUNNERS = {
    "ImageDescription": lambda src, dst, name, image_describer: remediate_image_description(src, dst, name, image_describer),
    "ImageContrast": lambda src, dst, name, image_describer: remediate_image_contrast(src, dst, name),
}


def make_deepseek_refiner(base_url: str, model: str, api_key: str):
    endpoint = f"{base_url.rstrip('/')}/chat/completions"

    def refine(file_type: str, original_name: str, embedded_index: int, fallback: str, context: str) -> str:
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": "You write accessible alt text for educational course materials."},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "file_type": file_type,
                            "original_name": original_name,
                            "embedded_index": embedded_index,
                            "fallback_alt_text": fallback,
                            "context": context[:4000],
                            "instructions": (
                                "Write concise accessible alt text in 1-2 sentences. "
                                "Use only supported information from the context. "
                                "If the context is too weak, improve the fallback without inventing details."
                            ),
                        },
                        ensure_ascii=True,
                    ),
                },
            ],
        }
        request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        message = body["choices"][0]["message"]["content"].strip()
        if not message:
            raise RuntimeError("DeepSeek returned empty alt-text content.")
        return " ".join(message.split())

    return refine


def make_deepseek_docx_semantic_helper(base_url: str, model: str, api_key: str):
    endpoint = f"{base_url.rstrip('/')}/chat/completions"

    def decide(original_name: str, paragraphs: list[str], tables: list[list[str]]) -> dict[str, Any]:
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": "You identify heading and table-header semantics for educational Word documents and reply with JSON only.",
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "file_type": "docx",
                            "original_name": original_name,
                            "paragraphs": paragraphs[:40],
                            "tables": tables[:20],
                            "instructions": (
                                "Return strict JSON with keys heading_paragraph_indexes, heading_paragraph_index, and table_header_first_rows. "
                                "heading_paragraph_indexes must be a list of paragraph indexes ordered from highest-level heading to lower-level headings. "
                                "heading_paragraph_index must repeat the best top-level heading index or null for backward compatibility. "
                                "table_header_first_rows must be a boolean list aligned to the provided tables. "
                                "Choose headings only if they are real document or section headings, not ordinary body text."
                            ),
                        },
                        ensure_ascii=True,
                    ),
                },
            ],
        }
        request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        message = body["choices"][0]["message"]["content"].strip()
        if not message:
            raise RuntimeError("DeepSeek returned empty DOCX semantic content.")
        return parse_llm_json_object(message)

    return decide


def build_openai_image_describer(env_path: Path | None = None) -> ImageDescriber | None:
    config = load_runtime_config(env_path)
    api_key = config.get("OPENAI_API", "").strip()
    if not api_key:
        return None
    base_url = config.get("OPENAI_BASE_URL", "").strip()
    if not base_url:
        return None
    try:
        return make_openai_image_describer(api_key, base_url, "gpt-5-mini")
    except RuntimeError:
        return None


def render_ppt_preview_assets(input_path: Path) -> list[Path]:
    output_dir = Path(tempfile.mkdtemp(prefix="ppt_preview_"))
    try:
        subprocess.run(
            ["qlmanage", "-p", "-o", str(output_dir), str(input_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []
    preview_dir = output_dir / f"{input_path.name}.qlpreview"
    if not preview_dir.exists():
        return []
    return sorted(
        path
        for path in preview_dir.iterdir()
        if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--files-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--change-report", required=True, type=Path)
    parser.add_argument("--language", required=True)
    parser.add_argument("--only-existing", action="store_true")
    parser.add_argument("--resume-existing", action="store_true")
    parser.add_argument("--safe-mode", action="store_true")
    parser.add_argument("--force-office-contrast", action="store_true")
    return parser.parse_args()


def feasible_issues(item: dict[str, Any]) -> list[dict[str, Any]]:
    issues = item.get("issues", [])
    return [issue for issue in issues if issue.get("rule") in FEASIBLE_RULES]


def targeted_rules_for_item(
    item: dict[str, Any],
    safe_mode: bool,
    suffix: str | None = None,
    force_office_contrast: bool = False,
) -> list[str]:
    targeted = [issue["rule"] for issue in feasible_issues(item)]
    if safe_mode:
        targeted = [rule for rule in targeted if rule not in SAFE_MODE_BLOCKED_RULES]
    if force_office_contrast and suffix in {".docx", ".pptx"} and "Contrast" not in targeted:
        targeted.append("Contrast")
    return targeted


def _normalize_issue_result(result: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if "changes" in result and isinstance(result.get("gate_results"), dict):
        return dict(result["changes"]), dict(result["gate_results"])
    return dict(result), None


def _aggregate_changes(target: dict[str, Any], changes: dict[str, Any]) -> None:
    for key, value in changes.items():
        if isinstance(value, bool):
            target[key] = bool(target.get(key, False) or value)
        elif isinstance(value, int):
            target[key] = int(target.get(key, 0)) + value
        elif value is not None:
            target[key] = value


def _remediate_office_pipeline(
    input_path: Path,
    output_path: Path,
    original_name: str,
    language: str,
    targeted_rules: set[str],
    rule_runners: dict[str, Any],
    llm_refiner: AltTextRefiner | None = None,
    llm_docx_semantic_helper: DocxSemanticHelper | None = None,
    image_describer: ImageDescriber | None = None,
) -> dict[str, Any]:
    aggregate: dict[str, Any] = {
        "title_set": False,
        "language_updates": 0,
        "image_descriptions_added": 0,
        "heading_updates": 0,
        "table_header_updates": 0,
        "contrast_updates": 0,
        "rule_results": {},
    }
    ordered_rules = [rule for rule in RULE_EXECUTION_ORDER if rule in targeted_rules and rule in rule_runners]
    if not ordered_rules:
        shutil.copy2(input_path, output_path)
        if input_path.suffix.lower() == ".docx":
            ensure_docx_openability(output_path)
        return aggregate
    with tempfile.TemporaryDirectory(prefix="office_pipeline_") as temp_dir_str:
        temp_dir = Path(temp_dir_str)
        current_input = input_path
        for index, rule in enumerate(ordered_rules, start=1):
            candidate_path = output_path if index == len(ordered_rules) else temp_dir / f"{index:02d}_{rule}{input_path.suffix.lower()}"
            result = rule_runners[rule](
                current_input,
                candidate_path,
                original_name,
                language,
                llm_refiner,
                llm_docx_semantic_helper,
                image_describer,
            )
            issue_changes, gate_results = _normalize_issue_result(result)
            _aggregate_changes(aggregate, issue_changes)
            aggregate["rule_results"][rule] = {
                "changes": issue_changes,
                "gate_results": gate_results,
            }
            current_input = candidate_path
    return aggregate


def remediate_docx(
    input_path: Path,
    output_path: Path,
    language: str,
    original_name: str,
    targeted_rules: set[str] | None = None,
    llm_refiner: AltTextRefiner | None = None,
    llm_docx_semantic_helper: DocxSemanticHelper | None = None,
) -> dict[str, Any]:
    return _remediate_office_pipeline(
        input_path,
        output_path,
        original_name,
        language,
        targeted_rules or {"Title", "LanguagePresence", "AlternativeText"},
        DOCX_RULE_RUNNERS,
        llm_refiner,
        llm_docx_semantic_helper,
        None,
    )


def remediate_pptx(
    input_path: Path,
    output_path: Path,
    language: str,
    original_name: str,
    targeted_rules: set[str] | None = None,
    llm_refiner: AltTextRefiner | None = None,
    image_describer: ImageDescriber | None = None,
) -> dict[str, Any]:
    return _remediate_office_pipeline(
        input_path,
        output_path,
        original_name,
        language,
        targeted_rules or {"Title", "LanguagePresence", "AlternativeText"},
        PPTX_RULE_RUNNERS,
        llm_refiner,
        None,
        image_describer,
    )


def remediate_image(
    input_path: Path,
    output_path: Path,
    original_name: str,
    targeted_rules: set[str] | None = None,
    image_describer: ImageDescriber | None = None,
) -> dict[str, Any]:
    aggregate: dict[str, Any] = {
        "title_set": False,
        "language_updates": 0,
        "image_descriptions_added": 0,
        "contrast_updates": 0,
        "sidecar": None,
        "rule_results": {},
    }
    ordered_rules = [
        rule
        for rule in ("ImageContrast", "ImageDescription")
        if rule in (targeted_rules or {"ImageDescription"}) and rule in IMAGE_RULE_RUNNERS
    ]
    if not ordered_rules:
        shutil.copy2(input_path, output_path)
        return aggregate
    with tempfile.TemporaryDirectory(prefix="image_pipeline_") as temp_dir_str:
        temp_dir = Path(temp_dir_str)
        current_input = input_path
        for index, rule in enumerate(ordered_rules, start=1):
            candidate_path = output_path if index == len(ordered_rules) else temp_dir / f"{index:02d}_{rule}{input_path.suffix.lower()}"
            result = IMAGE_RULE_RUNNERS[rule](current_input, candidate_path, original_name, image_describer)
            _aggregate_changes(aggregate, result)
            aggregate["rule_results"][rule] = {"changes": dict(result), "gate_results": None}
            current_input = candidate_path
    return aggregate


def remediate_item(
    item: dict[str, Any],
    files_dir: Path,
    output_dir: Path,
    language: str,
    only_existing: bool,
    llm_refiner: AltTextRefiner | None = None,
    llm_docx_semantic_helper: DocxSemanticHelper | None = None,
    image_describer: ImageDescriber | None = None,
    resume_existing: bool = False,
    safe_mode: bool = False,
    force_office_contrast: bool = False,
) -> dict[str, Any]:
    input_path = files_dir / item["saved_name"]
    ext = input_path.suffix.lower()
    issues_targeted = targeted_rules_for_item(item, safe_mode, ext, force_office_contrast)
    if only_existing and not input_path.exists():
        return {"saved_name": item["saved_name"], "status": "missing_input", "issues_targeted": issues_targeted}
    ensure_dir(output_dir)
    output_path = output_dir / item["saved_name"]
    if resume_existing and output_path.exists():
        return {"saved_name": item["saved_name"], "status": "skipped_existing_output", "issues_targeted": issues_targeted, "changes": {}}
    if not issues_targeted:
        if input_path.exists():
            shutil.copy2(input_path, output_path)
        return {"saved_name": item["saved_name"], "status": "copied_without_feasible_changes", "issues_targeted": [], "changes": {}}
    try:
        if ext == ".docx":
            changes = remediate_docx(
                input_path,
                output_path,
                language,
                item["original_name"],
                set(issues_targeted),
                llm_refiner,
                llm_docx_semantic_helper,
            )
        elif ext == ".pptx":
            changes = remediate_pptx(
                input_path,
                output_path,
                language,
                item["original_name"],
                set(issues_targeted),
                llm_refiner,
                image_describer,
            )
        elif ext in {".png", ".jpg", ".jpeg"}:
            changes = remediate_image(input_path, output_path, item["original_name"], set(issues_targeted), image_describer)
        else:
            shutil.copy2(input_path, output_path)
            return {"saved_name": item["saved_name"], "status": "unsupported_copy_only", "issues_targeted": issues_targeted, "changes": {}}
    except Exception as exc:
        if output_path.exists():
            output_path.unlink()
        sidecar_path = output_path.with_suffix(output_path.suffix + ".description.txt")
        if sidecar_path.exists():
            sidecar_path.unlink()
        return {
            "saved_name": item["saved_name"],
            "status": "file_error",
            "issues_targeted": issues_targeted,
            "error": str(exc),
            "changes": {},
        }
    return {
        "saved_name": item["saved_name"],
        "status": "remediated",
        "issues_targeted": issues_targeted,
        "changes": changes,
        "rule_results": changes.get("rule_results", {}),
    }


def main() -> int:
    args = parse_args()
    report = load_report(args.report)
    ensure_dir(args.output_dir)
    llm_refiner = build_alt_text_refiner()
    llm_docx_semantic_helper = build_docx_semantic_helper()
    image_describer = build_openai_image_describer()
    remediations = [
        remediate_item(
            item,
            args.files_dir,
            args.output_dir,
            args.language,
            args.only_existing,
            llm_refiner,
            llm_docx_semantic_helper,
            image_describer,
            args.resume_existing,
            args.safe_mode,
            args.force_office_contrast,
        )
        for item in report["files"]
    ]
    args.change_report.write_text(
        json.dumps(
            {
                "language": args.language,
                "safe_mode": args.safe_mode,
                "force_office_contrast": args.force_office_contrast,
                "remediations": remediations,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
