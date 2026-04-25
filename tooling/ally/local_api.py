#!/usr/bin/env python3
# Purpose: expose a local async API that uploads Office files through Ally and returns structured scoring feedback for downstream remediation.

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import threading
import time
import uuid
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COURSE_TOOL_URL = "https://psu.instructure.com/courses/2366592/external_tools/282278"
SUPPORTED_EXTENSIONS = {".pptx", ".docx"}
DEFAULT_NODE_PATH = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
DEFAULT_NODE_MODULES = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
DEFAULT_RUNNER_SCRIPT = REPO_ROOT / "tooling/ally/playwright_runner.cjs"
DEFAULT_CDP_URL = "http://127.0.0.1:9222"
DEFAULT_CHROME_BINARY = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
DEFAULT_CHROME_PROFILE_DIR = REPO_ROOT / ".chrome-ally-cdp"
DEFAULT_BROWSER_READY_TIMEOUT_SECONDS = 300.0


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def validate_runner_command(runner_command: list[str]) -> list[str]:
    if not runner_command:
        raise ValueError("runner_command must not be empty.")
    validated = [str(part) for part in runner_command]
    if len(validated) >= 2:
        candidate = Path(validated[1]).expanduser()
        if candidate.suffix in {".js", ".cjs", ".mjs", ".py"} and not candidate.exists():
            raise FileNotFoundError(candidate)
    return validated


def clean_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): clean_json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_json_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def normalize_issue(raw_issue: dict[str, Any]) -> dict[str, Any]:
    positions = raw_issue.get("positions")
    normalized_positions: list[dict[str, Any]] = []
    if isinstance(positions, list):
        for raw_position in positions:
            if isinstance(raw_position, dict):
                normalized_positions.append(clean_json_value(raw_position))
    highlights = raw_issue.get("highlights")
    normalized_highlights: list[dict[str, Any]] = []
    if isinstance(highlights, list):
        for raw_highlight in highlights:
            if isinstance(raw_highlight, dict):
                normalized_highlights.append(clean_json_value(raw_highlight))
    normalized_issue: dict[str, Any] = {
        "rule": str(raw_issue.get("rule", "Unknown")),
        "label": str(raw_issue.get("label", "")),
        "severity": str(raw_issue.get("severity", "Unknown")),
        "positions": normalized_positions,
    }
    if normalized_highlights:
        normalized_issue["highlights"] = normalized_highlights
    if "raw_text" in raw_issue:
        normalized_issue["raw_text"] = str(raw_issue["raw_text"])
    return normalized_issue


def normalize_runner_result(raw_result: dict[str, Any]) -> dict[str, Any]:
    issues = raw_result.get("issues")
    normalized_issues: list[dict[str, Any]] = []
    if isinstance(issues, list):
        for raw_issue in issues:
            if isinstance(raw_issue, dict):
                normalized_issues.append(normalize_issue(raw_issue))

    normalized: dict[str, Any] = {
        "score_percent": raw_result.get("score_percent"),
        "issues": normalized_issues,
        "matched_item": clean_json_value(raw_result.get("matched_item")),
        "raw_feedback_text": str(raw_result.get("raw_feedback_text", "")),
        "artifacts": clean_json_value(raw_result.get("artifacts")),
    }
    for key in ("course_url", "content_url", "external_id"):
        if key in raw_result:
            normalized[key] = clean_json_value(raw_result.get(key))
    return normalized


def cdp_http_base(cdp_url: str) -> str:
    parsed = urlsplit(cdp_url)
    if parsed.scheme in {"http", "https"}:
        return f"{parsed.scheme}://{parsed.netloc}"
    if parsed.scheme in {"ws", "wss"}:
        scheme = "https" if parsed.scheme == "wss" else "http"
        return f"{scheme}://{parsed.netloc}"
    raise RuntimeError(f"Unsupported ALLY_CHROME_CDP_URL protocol: {parsed.scheme}")


def _json_request(url: str, method: str = "GET", timeout_seconds: float = 2.0) -> Any:
    request = Request(url, method=method)
    with urlopen(request, timeout=timeout_seconds) as response:
        return json.loads(response.read().decode("utf-8"))


def probe_cdp_version(cdp_url: str) -> dict[str, Any] | None:
    try:
        payload = _json_request(f"{cdp_http_base(cdp_url)}/json/version")
    except (HTTPError, URLError, OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def list_cdp_targets(cdp_url: str) -> list[dict[str, Any]]:
    payload = _json_request(f"{cdp_http_base(cdp_url)}/json/list")
    if not isinstance(payload, list):
        raise RuntimeError("CDP /json/list returned an unexpected payload.")
    return [item for item in payload if isinstance(item, dict)]


def open_cdp_page(cdp_url: str, page_url: str) -> dict[str, Any]:
    payload = _json_request(f"{cdp_http_base(cdp_url)}/json/new?{quote(page_url, safe='')}", method="PUT")
    if not isinstance(payload, dict):
        raise RuntimeError("CDP /json/new returned an unexpected payload.")
    return payload


def looks_like_login_url(url: str) -> bool:
    lowered = str(url).lower()
    return any(
        marker in lowered
        for marker in (
            "login.microsoftonline.com",
            "/login",
            "/oauth",
            "/signin",
            "/saml",
        )
    ) and "external_tools" not in lowered


def _matches_course_tool_url(target_url: str, course_tool_url: str) -> bool:
    if target_url.startswith(course_tool_url):
        return True
    course_parts = urlsplit(course_tool_url)
    target_parts = urlsplit(target_url)
    return bool(
        target_parts.hostname == course_parts.hostname
        and course_parts.path
        and target_parts.path.startswith(course_parts.path)
    )


def is_ready_ally_target(target: dict[str, Any], course_tool_url: str) -> bool:
    if str(target.get("type", "")) != "page":
        return False
    target_url = str(target.get("url", ""))
    if not target_url or looks_like_login_url(target_url):
        return False
    if _matches_course_tool_url(target_url, course_tool_url):
        return True
    return "prod.ally.ac/ir/clients/" in target_url or "prod.ally.ac/launchinstructorfeedback" in target_url


def _matches_bootstrap_context(target: dict[str, Any], course_tool_url: str) -> bool:
    if str(target.get("type", "")) != "page":
        return False
    target_url = str(target.get("url", ""))
    if not target_url:
        return False
    if is_ready_ally_target(target, course_tool_url):
        return True
    if looks_like_login_url(target_url):
        return True
    course_parts = urlsplit(course_tool_url)
    target_parts = urlsplit(target_url)
    return bool(target_parts.hostname == course_parts.hostname and "/courses/" in target_parts.path)


def _launch_host_port(cdp_url: str) -> tuple[str, int]:
    parsed = urlsplit(cdp_url)
    host = parsed.hostname or ""
    if host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError(f"Automatic browser bootstrap only supports a local CDP endpoint, got: {cdp_url}")
    if parsed.port is not None:
        return host, parsed.port
    if parsed.scheme in {"http", "ws"}:
        return host, 80
    if parsed.scheme in {"https", "wss"}:
        return host, 443
    raise RuntimeError(f"Unsupported ALLY_CHROME_CDP_URL protocol: {parsed.scheme}")


def launch_chrome_for_cdp(
    cdp_url: str,
    chrome_binary: str,
    chrome_profile_dir: Path,
    course_tool_url: str,
) -> None:
    binary_path = Path(chrome_binary).expanduser()
    if not binary_path.exists():
        raise RuntimeError(f"Chrome binary does not exist: {binary_path}")
    host, port = _launch_host_port(cdp_url)
    chrome_profile_dir.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [
            str(binary_path),
            "--new-window",
            "--no-first-run",
            "--no-default-browser-check",
            f"--remote-debugging-address={host}",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={chrome_profile_dir}",
            course_tool_url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def prepare_browser_for_startup(
    cdp_url: str,
    course_tool_url: str,
    chrome_binary: str,
    chrome_profile_dir: Path,
    ready_timeout_seconds: float,
) -> None:
    current_version = probe_cdp_version(cdp_url)
    if current_version is not None:
        ready_targets = [target for target in list_cdp_targets(cdp_url) if is_ready_ally_target(target, course_tool_url)]
        if ready_targets:
            return
        raise RuntimeError(
            f"CDP endpoint {cdp_url} is already in use but no ready Ally session was found. "
            "Finish login in that browser or start the API with --no-browser-bootstrap."
        )

    launch_chrome_for_cdp(cdp_url, chrome_binary, chrome_profile_dir, course_tool_url)
    print(
        "Opened Chrome for Ally login. Finish logging in in the popped-up window; the API will start when the course page is ready.",
        flush=True,
    )
    deadline = time.monotonic() + ready_timeout_seconds
    opened_course_page = False
    version = None
    while time.monotonic() < deadline:
        if version is None:
            version = probe_cdp_version(cdp_url)
        if version is None:
            time.sleep(1.0)
            continue
        targets = list_cdp_targets(cdp_url)
        if any(is_ready_ally_target(target, course_tool_url) for target in targets):
            return
        if not opened_course_page and not any(_matches_bootstrap_context(target, course_tool_url) for target in targets):
            open_cdp_page(cdp_url, course_tool_url)
            opened_course_page = True
        time.sleep(1.0)
    raise RuntimeError(
        f"Timed out waiting for Ally browser login at {course_tool_url}. "
        "Leave the opened Chrome window running, complete login, and retry."
    )


class JobStore:
    def __init__(
        self,
        job_dir: Path,
        runner_command: list[str],
        course_tool_url: str,
        runner_timeout_seconds: float,
    ) -> None:
        self._job_dir = job_dir
        self._runner_command = runner_command
        self._course_tool_url = course_tool_url
        self._runner_timeout_seconds = runner_timeout_seconds
        self._jobs: dict[str, dict[str, Any]] = {}
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._stop_requested = False
        self._job_dir.mkdir(parents=True, exist_ok=True)

    def start(self) -> None:
        if self._worker is not None:
            return
        self._worker = threading.Thread(target=self._worker_loop, name="ally-local-api-worker", daemon=True)
        self._worker.start()

    def close(self) -> None:
        self._stop_requested = True
        self._queue.put(None)
        if self._worker is not None:
            self._worker.join(timeout=5)

    def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        file_path = Path(str(payload.get("file_path", ""))).expanduser()
        ext = file_path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError("unsupported_file_type")
        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError(str(file_path))

        content_name = str(payload.get("content_name") or file_path.name)
        target_name = str(payload.get("target_name") or content_name)
        job_id = uuid.uuid4().hex
        artifact_dir = self._job_dir / job_id
        artifact_dir.mkdir(parents=True, exist_ok=True)
        request_payload = {
            "file_path": str(file_path),
            "file_type": ext.lstrip("."),
            "content_name": content_name,
            "target_name": target_name,
            "course_tool_url": str(payload.get("course_tool_url") or self._course_tool_url),
            "external_id": payload.get("external_id"),
        }
        job = {
            "job_id": job_id,
            "status": "queued",
            "created_at": utc_now(),
            "updated_at": utc_now(),
            "request": request_payload,
            "runner_command": list(self._runner_command),
            "runner_timeout_seconds": self._runner_timeout_seconds,
            "artifact_dir": str(artifact_dir),
            "events": [
                {
                    "at": utc_now(),
                    "status": "queued",
                    "message": f"Queued {content_name} for Ally scoring.",
                }
            ],
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._write_job(job)
        self._queue.put(job_id)
        return self.snapshot(job_id)

    def snapshot(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return json.loads(json.dumps(job))

    def _write_job(self, job: dict[str, Any]) -> None:
        output_path = self._job_dir / f"{job['job_id']}.json"
        output_path.write_text(json.dumps(clean_json_value(job), indent=2), encoding="utf-8")

    def _set_status(self, job_id: str, status: str, message: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = status
            job["updated_at"] = utc_now()
            job["events"].append({"at": utc_now(), "status": status, "message": message})
            self._write_job(job)
            return json.loads(json.dumps(job))

    def _complete(self, job_id: str, result: dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "succeeded"
            job["updated_at"] = utc_now()
            job["result"] = result
            job["events"].append(
                {
                    "at": utc_now(),
                    "status": "succeeded",
                    "message": "Received structured Ally feedback.",
                }
            )
            self._write_job(job)

    def _fail(self, job_id: str, error_code: str, message: str, details: dict[str, Any] | None = None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "failed"
            job["updated_at"] = utc_now()
            job["error"] = {
                "error_code": error_code,
                "message": message,
                "details": clean_json_value(details or {}),
            }
            job["events"].append({"at": utc_now(), "status": "failed", "message": message})
            self._write_job(job)

    def _worker_loop(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            if self._stop_requested:
                return
            self._set_status(job_id, "running", "Launching Ally browser runner.")
            try:
                result = self._run_runner(job_id)
            except Exception as exc:
                self._fail(job_id, "runner_error", str(exc))
                continue
            self._complete(job_id, result)

    def _run_runner(self, job_id: str) -> dict[str, Any]:
        job = self.snapshot(job_id)
        request_payload = dict(job["request"])
        request_payload["job_id"] = job_id
        request_payload["artifact_dir"] = job["artifact_dir"]
        env = os.environ.copy()
        node_path_value = str(DEFAULT_NODE_MODULES)
        if env.get("NODE_PATH"):
            node_path_value = f"{node_path_value}{os.pathsep}{env['NODE_PATH']}"
        env["NODE_PATH"] = node_path_value
        completed = subprocess.run(
            self._runner_command,
            input=json.dumps(request_payload),
            capture_output=True,
            text=True,
            timeout=self._runner_timeout_seconds,
            check=False,
            env=env,
            cwd=str(REPO_ROOT),
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"Runner exited with code {completed.returncode}. stderr={completed.stderr.strip()} stdout={completed.stdout.strip()}"
            )
        try:
            raw_result = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Runner returned invalid JSON: {exc}. stdout={completed.stdout!r}") from exc
        if not isinstance(raw_result, dict):
            raise RuntimeError("Runner JSON payload must be an object.")
        return normalize_runner_result(raw_result)


def build_handler(store: JobStore) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "AllyLocalApi/0.1"

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "job_dir": str(store._job_dir),
                        "runner_command": list(store._runner_command),
                    },
                )
                return
            prefix = "/jobs/"
            if not self.path.startswith(prefix):
                self._send_json(HTTPStatus.NOT_FOUND, {"error_code": "not_found", "message": "Unknown endpoint."})
                return
            job_id = self.path[len(prefix) :]
            try:
                payload = store.snapshot(job_id)
            except KeyError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error_code": "unknown_job", "message": "Unknown job id."})
                return
            self._send_json(HTTPStatus.OK, payload)

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/jobs":
                self._send_json(HTTPStatus.NOT_FOUND, {"error_code": "not_found", "message": "Unknown endpoint."})
                return
            try:
                payload = self._read_json()
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error_code": "invalid_json", "message": str(exc)})
                return
            try:
                job = store.submit(payload)
            except ValueError:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "error_code": "unsupported_file_type",
                        "message": "Only .pptx and .docx files are supported.",
                    },
                )
                return
            except FileNotFoundError as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "error_code": "missing_file",
                        "message": f"Input file does not exist: {exc}",
                    },
                )
                return
            self._send_json(HTTPStatus.ACCEPTED, job)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

        def _read_json(self) -> dict[str, Any]:
            header_value = self.headers.get("Content-Length")
            if header_value is None:
                raise ValueError("Missing Content-Length.")
            try:
                length = int(header_value)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length.") from exc
            body = self.rfile.read(length).decode("utf-8")
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON payload: {exc.msg}") from exc
            if not isinstance(parsed, dict):
                raise ValueError("JSON payload must be an object.")
            return parsed

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(clean_json_value(payload)).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


class AllyLocalApiServer:
    def __init__(
        self,
        host: str,
        port: int,
        job_dir: Path,
        runner_command: list[str],
        course_tool_url: str,
        runner_timeout_seconds: float,
    ) -> None:
        self._host = host
        self._port = port
        self._store = JobStore(job_dir, runner_command, course_tool_url, runner_timeout_seconds)
        self._http_server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.base_url = ""

    def start(self) -> None:
        self._store.start()
        handler = build_handler(self._store)
        self._http_server = ThreadingHTTPServer((self._host, self._port), handler)
        self.base_url = f"http://{self._host}:{self._http_server.server_address[1]}"
        self._thread = threading.Thread(target=self._http_server.serve_forever, name="ally-local-api-http", daemon=True)
        self._thread.start()

    def close(self) -> None:
        if self._http_server is not None:
            self._http_server.shutdown()
            self._http_server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._store.close()


def default_runner_command() -> list[str]:
    return [str(DEFAULT_NODE_PATH), str(DEFAULT_RUNNER_SCRIPT)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--job-dir", type=Path, default=REPO_ROOT / "reports" / "ally_api_jobs")
    parser.add_argument("--course-tool-url", default=DEFAULT_COURSE_TOOL_URL)
    parser.add_argument("--runner-timeout-seconds", type=float, default=900.0)
    parser.add_argument("--runner-command", nargs="+")
    parser.add_argument("--cdp-url")
    parser.add_argument("--chrome-binary", type=Path, default=DEFAULT_CHROME_BINARY)
    parser.add_argument("--chrome-profile-dir", type=Path, default=DEFAULT_CHROME_PROFILE_DIR)
    parser.add_argument("--browser-ready-timeout-seconds", type=float, default=DEFAULT_BROWSER_READY_TIMEOUT_SECONDS)
    parser.add_argument("--no-browser-bootstrap", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cdp_url = args.cdp_url or os.environ.get("ALLY_CHROME_CDP_URL") or DEFAULT_CDP_URL
    os.environ["ALLY_CHROME_CDP_URL"] = cdp_url
    if not args.no_browser_bootstrap:
        prepare_browser_for_startup(
            cdp_url=cdp_url,
            course_tool_url=args.course_tool_url,
            chrome_binary=str(args.chrome_binary),
            chrome_profile_dir=args.chrome_profile_dir,
            ready_timeout_seconds=args.browser_ready_timeout_seconds,
        )
    runner_command = validate_runner_command(args.runner_command or default_runner_command())
    server = AllyLocalApiServer(
        host=args.host,
        port=args.port,
        job_dir=args.job_dir,
        runner_command=runner_command,
        course_tool_url=args.course_tool_url,
        runner_timeout_seconds=args.runner_timeout_seconds,
    )
    server.start()
    print(json.dumps({"base_url": server.base_url, "job_dir": str(args.job_dir)}, indent=2))
    try:
        while True:
            threading.Event().wait(3600)
    except KeyboardInterrupt:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
