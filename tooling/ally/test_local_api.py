#!/usr/bin/env python3
# Purpose: test tooling/ally/local_api.py for async job submission, polling, persistence, and file-type validation.

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, cast
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import tooling.ally.local_api as local_api_module
from tooling.ally.local_api import AllyLocalApiServer, prepare_browser_for_startup


def post_json(url: str, payload: dict[str, object]) -> tuple[int, dict[str, object]]:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def get_json(url: str) -> tuple[int, dict[str, object]]:
    with urlopen(url, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


class AllyLocalApiTests(unittest.TestCase):
    # Responsible for tooling/ally/local_api.py and verifying the local Ally job API preserves structured issue locations for downstream remediation.

    def test_health_reports_runner_command_and_job_dir(self) -> None:
        # Responsible for tooling/ally/local_api.py and ensuring monitor-owned rescoring can reject stale or misconfigured Ally APIs before submitting jobs.
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            job_dir = root / "jobs"

            server = AllyLocalApiServer(
                host="127.0.0.1",
                port=0,
                job_dir=job_dir,
                runner_command=[sys.executable, "-c", "print('{}')"],
                course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                runner_timeout_seconds=30.0,
            )
            server.start()
            try:
                status_code, payload = get_json(f"{server.base_url}/health")
                self.assertEqual(status_code, 200)
                self.assertEqual(payload["ok"], True)
                self.assertEqual(payload["job_dir"], str(job_dir))
                self.assertEqual(payload["runner_command"], [sys.executable, "-c", "print('{}')"])
            finally:
                server.close()

    def test_validate_runner_command_rejects_missing_runner_script(self) -> None:
        # Responsible for tooling/ally/local_api.py and ensuring stale runner paths fail fast before the API accepts live rescoring jobs.
        with self.assertRaises(FileNotFoundError):
            local_api_module.validate_runner_command(
                [sys.executable, "/tmp/definitely-missing-ally-runner.cjs"]
            )

    def test_prepare_browser_for_startup_reuses_ready_cdp_session(self) -> None:
        with (
            mock.patch("tooling.ally.local_api.probe_cdp_version", return_value={"Browser": "Chrome"}) as probe_mock,
            mock.patch(
                "tooling.ally.local_api.list_cdp_targets",
                return_value=[
                    {
                        "id": "target-1",
                        "type": "page",
                        "url": "https://psu.instructure.com/courses/2366592/external_tools/282278",
                        "title": "Accessibility report",
                    }
                ],
            ) as list_mock,
            mock.patch("tooling.ally.local_api.launch_chrome_for_cdp") as launch_mock,
        ):
            prepare_browser_for_startup(
                cdp_url="http://127.0.0.1:9222",
                course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                chrome_binary="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                chrome_profile_dir=Path("/tmp/ally-profile"),
                ready_timeout_seconds=5.0,
            )

        probe_mock.assert_called()
        list_mock.assert_called()
        launch_mock.assert_not_called()

    def test_prepare_browser_for_startup_launches_chrome_and_waits_until_ready(self) -> None:
        monotonic_values = iter([0.0, 0.0, 1.0, 2.0, 2.5])
        with (
            mock.patch("tooling.ally.local_api.probe_cdp_version", side_effect=[None, {"Browser": "Chrome"}, {"Browser": "Chrome"}]),
            mock.patch(
                "tooling.ally.local_api.list_cdp_targets",
                side_effect=[
                    [],
                    [
                        {
                            "id": "target-1",
                            "type": "page",
                            "url": "https://login.microsoftonline.com/example",
                            "title": "Sign in",
                        }
                    ],
                    [
                        {
                            "id": "target-2",
                            "type": "page",
                            "url": "https://psu.instructure.com/courses/2366592/external_tools/282278",
                            "title": "Accessibility report",
                        }
                    ],
                ],
            ),
            mock.patch("tooling.ally.local_api.launch_chrome_for_cdp") as launch_mock,
            mock.patch("tooling.ally.local_api.open_cdp_page") as open_page_mock,
            mock.patch("tooling.ally.local_api.time.sleep"),
            mock.patch("tooling.ally.local_api.time.monotonic", side_effect=lambda: next(monotonic_values)),
        ):
            prepare_browser_for_startup(
                cdp_url="http://127.0.0.1:9222",
                course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                chrome_binary="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                chrome_profile_dir=Path("/tmp/ally-profile"),
                ready_timeout_seconds=10.0,
            )

        launch_mock.assert_called_once()
        open_page_mock.assert_called_once_with(
            "http://127.0.0.1:9222",
            "https://psu.instructure.com/courses/2366592/external_tools/282278",
        )

    def test_prepare_browser_for_startup_fails_when_existing_cdp_is_not_ready(self) -> None:
        with (
            mock.patch("tooling.ally.local_api.probe_cdp_version", return_value={"Browser": "Chrome"}),
            mock.patch(
                "tooling.ally.local_api.list_cdp_targets",
                return_value=[
                    {
                        "id": "target-1",
                        "type": "page",
                        "url": "https://login.microsoftonline.com/example",
                        "title": "Sign in",
                    }
                ],
            ),
            mock.patch("tooling.ally.local_api.launch_chrome_for_cdp") as launch_mock,
        ):
            with self.assertRaisesRegex(RuntimeError, "already in use"):
                prepare_browser_for_startup(
                    cdp_url="http://127.0.0.1:9222",
                    course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                    chrome_binary="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                    chrome_profile_dir=Path("/tmp/ally-profile"),
                    ready_timeout_seconds=5.0,
                )

        launch_mock.assert_not_called()

    def test_prepare_browser_for_startup_fails_on_timeout_after_launch(self) -> None:
        monotonic_values = iter([0.0, 0.0, 1.0, 3.0])
        with (
            mock.patch("tooling.ally.local_api.probe_cdp_version", side_effect=[None, {"Browser": "Chrome"}]),
            mock.patch(
                "tooling.ally.local_api.list_cdp_targets",
                return_value=[
                    {
                        "id": "target-1",
                        "type": "page",
                        "url": "https://login.microsoftonline.com/example",
                        "title": "Sign in",
                    }
                ],
            ),
            mock.patch("tooling.ally.local_api.launch_chrome_for_cdp"),
            mock.patch("tooling.ally.local_api.open_cdp_page"),
            mock.patch("tooling.ally.local_api.time.sleep"),
            mock.patch("tooling.ally.local_api.time.monotonic", side_effect=lambda: next(monotonic_values)),
        ):
            with self.assertRaisesRegex(RuntimeError, "Timed out waiting for Ally browser login"):
                prepare_browser_for_startup(
                    cdp_url="http://127.0.0.1:9222",
                    course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                    chrome_binary="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                    chrome_profile_dir=Path("/tmp/ally-profile"),
                    ready_timeout_seconds=2.0,
                )

    def test_submit_job_runs_runner_and_persists_structured_feedback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            job_dir = root / "jobs"
            input_path = root / "Week 5 deck.pptx"
            input_path.write_bytes(b"fake-pptx")
            runner_record_path = root / "runner-request.json"
            runner_path = root / "runner_stub.py"
            runner_path.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env python3",
                        "# Purpose: emit deterministic Ally-style feedback for tooling/ally/test_local_api.py integration coverage.",
                        "from __future__ import annotations",
                        "import json",
                        "import sys",
                        "from pathlib import Path",
                        "",
                        "payload = json.loads(sys.stdin.read())",
                        "Path(sys.argv[1]).write_text(json.dumps(payload, indent=2), encoding='utf-8')",
                        "print(json.dumps({",
                        "    'score_percent': 67,",
                        "    'matched_item': {",
                        "        'name': payload['target_name'],",
                        "        'match_kind': 'exact_name'",
                        "    },",
                        "    'issues': [",
                        "        {",
                        "            'rule': 'Contrast',",
                        "            'label': 'This presentation contains text with insufficient contrast',",
                        "            'severity': 'Major',",
                        "            'positions': [",
                        "                {",
                        "                    'kind': 'page',",
                        "                    'page_number': 2,",
                        "                    'page_count': 36",
                        "                },",
                        "                {",
                        "                    'kind': 'highlight',",
                        "                    'highlight_index': 1,",
                        "                    'highlight_count': 28",
                        "                }",
                        "            ],",
                        "            'highlights': [",
                        "                {",
                        "                    'page_number': 2,",
                        "                    'highlight_index': 1,",
                        "                    'highlight_count': 28,",
                        "                    'highlight_id': 1,",
                        "                    'coordinate_space': 'pdf_preview_page',",
                        "                    'unit': 'px',",
                        "                    'top': 574,",
                        "                    'left': 1099,",
                        "                    'width': 92,",
                        "                    'height': 92,",
                        "                    'page_width': 1199.7,",
                        "                    'page_height': 675,",
                        "                    'is_active': True",
                        "                }",
                        "            ]",
                        "        }",
                        "    ],",
                        "    'raw_feedback_text': 'Accessibility score: 67 percent\\nThis presentation contains text with insufficient contrast\\nPage CURRENT_PAGE 2 of 36\\n1 / 28'",
                        "}))",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            runner_path.chmod(0o755)

            server = AllyLocalApiServer(
                host="127.0.0.1",
                port=0,
                job_dir=job_dir,
                runner_command=[sys.executable, str(runner_path), str(runner_record_path)],
                course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                runner_timeout_seconds=30.0,
            )
            server.start()
            try:
                status_code, created = post_json(
                    f"{server.base_url}/jobs",
                    {
                        "file_path": str(input_path),
                    },
                )
                self.assertEqual(status_code, 202)
                self.assertEqual(created["status"], "queued")
                job_id = created["job_id"]

                final_payload: dict[str, object] | None = None
                for _ in range(80):
                    _, current = get_json(f"{server.base_url}/jobs/{job_id}")
                    if current["status"] in {"succeeded", "failed"}:
                        final_payload = current
                        break
                    time.sleep(0.05)
                if final_payload is None:
                    self.fail("Job did not finish within the polling window.")

                payload = cast(dict[str, Any], final_payload)
                self.assertEqual(payload["status"], "succeeded")
                request_payload = cast(dict[str, Any], payload["request"])
                self.assertEqual(request_payload["content_name"], input_path.name)
                result = cast(dict[str, Any], payload["result"])
                self.assertEqual(result["score_percent"], 67)
                issues = cast(list[dict[str, Any]], result["issues"])
                issue = issues[0]
                self.assertEqual(issue["rule"], "Contrast")
                positions = cast(list[dict[str, Any]], issue["positions"])
                self.assertEqual(positions[0]["page_number"], 2)
                self.assertEqual(positions[0]["page_count"], 36)
                self.assertEqual(positions[1]["highlight_index"], 1)
                self.assertEqual(positions[1]["highlight_count"], 28)
                highlights = cast(list[dict[str, Any]], issue["highlights"])
                self.assertEqual(highlights[0]["page_number"], 2)
                self.assertEqual(highlights[0]["highlight_index"], 1)
                self.assertEqual(highlights[0]["highlight_count"], 28)
                self.assertEqual(highlights[0]["highlight_id"], 1)
                self.assertEqual(highlights[0]["is_active"], True)

                runner_request = json.loads(runner_record_path.read_text(encoding="utf-8"))
                self.assertEqual(runner_request["file_path"], str(input_path))
                self.assertEqual(runner_request["target_name"], input_path.name)
                self.assertTrue((job_dir / f"{job_id}.json").exists())
            finally:
                server.close()

    def test_submit_job_rejects_non_office_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            job_dir = root / "jobs"
            input_path = root / "notes.txt"
            input_path.write_text("not an office file", encoding="utf-8")

            server = AllyLocalApiServer(
                host="127.0.0.1",
                port=0,
                job_dir=job_dir,
                runner_command=[sys.executable, "-c", "print('{}')"],
                course_tool_url="https://psu.instructure.com/courses/2366592/external_tools/282278",
                runner_timeout_seconds=30.0,
            )
            server.start()
            try:
                request = Request(
                    f"{server.base_url}/jobs",
                    data=json.dumps({"file_path": str(input_path)}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(request, timeout=5)
                payload = json.loads(ctx.exception.read().decode("utf-8"))
                self.assertEqual(ctx.exception.code, 400)
                self.assertEqual(payload["error_code"], "unsupported_file_type")
            finally:
                server.close()


if __name__ == "__main__":
    unittest.main()
