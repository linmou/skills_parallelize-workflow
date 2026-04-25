#!/usr/bin/env python3
# Purpose: build and configure optional LLM-backed helpers for accessibility remediation modules.

from __future__ import annotations

import base64
import importlib
import json
import os
from pathlib import Path
from typing import Any, Callable
from urllib.request import Request, urlopen

AltTextRefiner = Callable[[str, str, int, str, str], str]
DocxSemanticHelper = Callable[[str, list[str], list[list[str]]], dict[str, Any]]
ImageDescriber = Callable[[Path, str], str]


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'").strip('"')
    return values


def load_runtime_config(env_path: Path | None = None) -> dict[str, str]:
    config = parse_env_file(env_path or Path(".env"))
    for key, value in os.environ.items():
        config[key] = value
    return config


def parse_llm_json_object(message: str) -> dict[str, Any]:
    stripped = message.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        parsed = json.loads(stripped[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON payload must be an object.")
    return parsed


def make_deepseek_refiner(base_url: str, model: str, api_key: str) -> AltTextRefiner:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"

    def refine(file_type: str, original_name: str, embedded_index: int, fallback: str, context: str) -> str:
        prompt = {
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
        }
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": "You write accessible alt text for educational course materials."},
                {"role": "user", "content": json.dumps(prompt, ensure_ascii=True)},
            ],
        }
        request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        message = body["choices"][0]["message"]["content"].strip()
        if not message:
            raise RuntimeError("DeepSeek returned empty alt-text content.")
        return " ".join(message.split())

    return refine


def make_deepseek_docx_semantic_helper(base_url: str, model: str, api_key: str) -> DocxSemanticHelper:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"

    def decide(original_name: str, paragraphs: list[str], tables: list[list[str]]) -> dict[str, Any]:
        prompt = {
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
        }
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": "You identify heading and table-header semantics for educational Word documents and reply with JSON only.",
                },
                {"role": "user", "content": json.dumps(prompt, ensure_ascii=True)},
            ],
        }
        request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        message = body["choices"][0]["message"]["content"].strip()
        if not message:
            raise RuntimeError("DeepSeek returned empty DOCX semantic content.")
        return parse_llm_json_object(message)

    return decide


def build_alt_text_refiner(env_path: Path | None = None) -> AltTextRefiner | None:
    config = load_runtime_config(env_path)
    api_key = config.get("DPSK_API", "").strip()
    if not api_key:
        return None
    base_url = config.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    model = config.get("DEEPSEEK_MODEL", "deepseek-chat").strip()
    return make_deepseek_refiner(base_url, model, api_key)


def build_docx_semantic_helper(env_path: Path | None = None) -> DocxSemanticHelper | None:
    config = load_runtime_config(env_path)
    api_key = config.get("DPSK_API", "").strip()
    if not api_key:
        return None
    base_url = config.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    model = config.get("DEEPSEEK_MODEL", "deepseek-chat").strip()
    return make_deepseek_docx_semantic_helper(base_url, model, api_key)


def make_openai_image_describer(api_key: str, base_url: str, model: str) -> ImageDescriber:
    try:
        openai = importlib.import_module("openai")
    except ModuleNotFoundError as exc:
        raise RuntimeError("OpenAI SDK is not installed. Install the official openai package.") from exc

    client = openai.OpenAI(api_key=api_key, base_url=base_url)

    def describe(image_path: Path, prompt: str) -> str:
        mime_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(image_path.suffix.lower(), "application/octet-stream")
        base64_data = base64.b64encode(image_path.read_bytes()).decode("ascii")
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{base64_data}"}},
                    ],
                }
            ],
        )
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise RuntimeError("OpenAI returned no image description choices.")
        message = getattr(choices[0], "message", None)
        text = (getattr(message, "content", "") or "").strip()
        if not text:
            raise RuntimeError("OpenAI returned empty image description content.")
        return " ".join(text.split())

    return describe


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


def make_gemini_image_describer(api_key: str, model: str) -> ImageDescriber:
    try:
        genai = importlib.import_module("google.genai")
        types = importlib.import_module("google.genai.types")
    except ModuleNotFoundError as exc:
        raise RuntimeError("Gemini SDK is not installed. Install the official google-genai package.") from exc

    client = genai.Client(api_key=api_key)

    def describe(image_path: Path, prompt: str) -> str:
        mime_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(image_path.suffix.lower(), "application/octet-stream")
        response = client.models.generate_content(
            model=model,
            contents=[prompt, types.Part.from_bytes(data=image_path.read_bytes(), mime_type=mime_type)],
        )
        text = (getattr(response, "text", "") or "").strip()
        if not text:
            raise RuntimeError("Gemini returned empty image description content.")
        return " ".join(text.split())

    return describe


def build_gemini_image_describer(env_path: Path | None = None) -> ImageDescriber | None:
    config = load_runtime_config(env_path)
    api_key = config.get("GEMINI_API", "").strip()
    if not api_key:
        return None
    try:
        return make_gemini_image_describer(api_key, "gemini-2.5-flash")
    except RuntimeError:
        return None
