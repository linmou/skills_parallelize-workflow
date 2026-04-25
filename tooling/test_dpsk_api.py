#!/usr/bin/env python3
# Purpose: verify direct DeepSeek API connectivity and credentials with a minimal chat-completions request.

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--base-url", default="https://api.deepseek.com")
    parser.add_argument("--model", default="deepseek-chat")
    parser.add_argument("--prompt", default="Reply with exactly: ok")
    parser.add_argument("--timeout", type=float, default=30.0)
    return parser.parse_args()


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


def load_runtime_config(env_file: Path) -> dict[str, str]:
    config = parse_env_file(env_file)
    for key, value in os.environ.items():
        config[key] = value
    return config


def mask_key(api_key: str) -> str:
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return f"{api_key[:4]}...{api_key[-4:]}"


def build_payload(model: str, prompt: str) -> dict[str, Any]:
    return {
        "model": model,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": "You are a connectivity probe. Keep replies minimal.",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
    }


def main() -> int:
    args = parse_args()
    config = load_runtime_config(args.env_file)
    api_key = config.get("DPSK_API", "").strip()
    base_url = config.get("DEEPSEEK_BASE_URL", args.base_url).strip()
    model = config.get("DEEPSEEK_MODEL", args.model).strip()

    if not api_key:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_type": "missing_api_key",
                    "message": "DPSK_API is not set in the environment or env file.",
                },
                indent=2,
            )
        )
        return 2

    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    payload = build_payload(model, args.prompt)
    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=args.timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_type": "http_error",
                    "status": exc.code,
                    "reason": exc.reason,
                    "endpoint": endpoint,
                    "model": model,
                    "api_key": mask_key(api_key),
                    "response_body": error_body,
                },
                indent=2,
            )
        )
        return 1
    except URLError as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_type": "network_error",
                    "reason": str(exc.reason),
                    "endpoint": endpoint,
                    "model": model,
                    "api_key": mask_key(api_key),
                },
                indent=2,
            )
        )
        return 1

    content = ""
    choices = body.get("choices", [])
    if choices:
        content = (choices[0].get("message") or {}).get("content", "").strip()

    print(
        json.dumps(
            {
                "ok": True,
                "endpoint": endpoint,
                "model": model,
                "api_key": mask_key(api_key),
                "reply": content,
                "usage": body.get("usage"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
