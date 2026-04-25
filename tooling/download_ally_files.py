#!/usr/bin/env python3
# Purpose: download Ally course files from the generated report using an authenticated session cookie.

from __future__ import annotations

import argparse
import json
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--cookie", required=True)
    parser.add_argument("--retries", required=True, type=int)
    parser.add_argument("--timeout", required=True, type=int)
    return parser.parse_args()


def load_report(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def download_file(url: str, output_path: Path, cookie: str, retries: int, timeout: int) -> str:
    request = urllib.request.Request(url, headers={"Cookie": cookie, "User-Agent": "codex-ally-downloader"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response, output_path.open("wb") as handle:
                shutil.copyfileobj(response, handle)
            return "downloaded"
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt >= retries:
                return "failed"
            time.sleep(min(2 ** attempt, 10))
    return "failed"


def main() -> int:
    args = parse_args()
    report = load_report(args.report)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for item in report["files"]:
        output_path = args.output_dir / item["saved_name"]
        if output_path.exists() and output_path.stat().st_size > 0:
            results.append({"saved_name": item["saved_name"], "status": "skipped_existing"})
            continue
        status = download_file(item["download_url"], output_path, args.cookie, args.retries, args.timeout)
        results.append({"saved_name": item["saved_name"], "status": status})
    print(json.dumps({"results": results}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
