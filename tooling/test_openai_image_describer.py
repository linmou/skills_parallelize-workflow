#!/usr/bin/env python3
# Purpose: test OpenAI-backed image description helpers in tooling/ally_accessibility_remediate.py using the env-example configuration shape and gpt-5-mini.

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast
from unittest import mock

from PIL import Image

from tooling.ally_accessibility_remediate import build_openai_image_describer, make_openai_image_describer


class OpenAIImageDescriberTests(unittest.TestCase):
    # Responsible for tooling/ally_accessibility_remediate.py and verifying OpenAI-based visual description uses OPENAI_API, OPENAI_BASE_URL, and gpt-5-mini.

    def test_make_openai_image_describer_uses_official_sdk_with_base_url_and_model(self) -> None:
        captured: dict[str, object] = {}

        class FakeCompletions:
            def create(self, **kwargs: object) -> object:
                captured["create_kwargs"] = kwargs
                message = type("FakeMessage", (), {"content": "Histogram comparing quiz-score distributions across sections."})()
                choice = type("FakeChoice", (), {"message": message})()
                return type("FakeResponse", (), {"choices": [choice]})()

        class FakeChat:
            def __init__(self) -> None:
                self.completions = FakeCompletions()

        class FakeClient:
            def __init__(self, *, api_key: str, base_url: str) -> None:
                captured["api_key"] = api_key
                captured["base_url"] = base_url
                self.chat = FakeChat()

        fake_openai = type("FakeOpenAI", (), {"OpenAI": FakeClient})

        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "sample.png"
            Image.new("RGB", (2, 2), (120, 120, 120)).save(image_path)
            with mock.patch.dict(sys.modules, {"openai": fake_openai}):
                describer = make_openai_image_describer("secret-openai-key", "https://example.test/v1", "gpt-5-mini")
                result = describer(image_path, "Describe this image for accessible alt text.")

        self.assertEqual(result, "Histogram comparing quiz-score distributions across sections.")
        self.assertEqual(captured["api_key"], "secret-openai-key")
        self.assertEqual(captured["base_url"], "https://example.test/v1")
        create_kwargs = captured["create_kwargs"]
        self.assertTrue(isinstance(create_kwargs, dict))
        typed_create_kwargs = cast(dict[str, object], create_kwargs)
        self.assertEqual(typed_create_kwargs["model"], "gpt-5-mini")
        messages = typed_create_kwargs["messages"]
        self.assertTrue(isinstance(messages, list))
        typed_messages = cast(list[object], messages)
        message0 = typed_messages[0]
        self.assertTrue(isinstance(message0, dict))
        typed_message0 = cast(dict[str, object], message0)
        content = typed_message0["content"]
        self.assertTrue(isinstance(content, list))
        typed_content = cast(list[object], content)
        content0 = typed_content[0]
        content1 = typed_content[1]
        self.assertTrue(isinstance(content0, dict))
        self.assertTrue(isinstance(content1, dict))
        typed_content0 = cast(dict[str, object], content0)
        typed_content1 = cast(dict[str, object], content1)
        self.assertEqual(typed_content0["type"], "text")
        self.assertEqual(typed_content1["type"], "image_url")
        image_url_container = typed_content1["image_url"]
        self.assertTrue(isinstance(image_url_container, dict))
        typed_image_url_container = cast(dict[str, object], image_url_container)
        image_url = typed_image_url_container["url"]
        self.assertTrue(isinstance(image_url, str))
        typed_image_url = cast(str, image_url)
        self.assertTrue(typed_image_url.startswith("data:image/png;base64,"))

    def test_build_openai_image_describer_reads_env_example_style_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "OPENAI_API='secret-openai-key'\nOPENAI_BASE_URL='https://example.test/v1'\n",
                encoding="utf-8",
            )
            with mock.patch("tooling.ally_accessibility_remediate.make_openai_image_describer", return_value=mock.Mock()) as builder:
                describer = build_openai_image_describer(env_path)

        self.assertIsNotNone(describer)
        builder.assert_called_once_with("secret-openai-key", "https://example.test/v1", "gpt-5-mini")


if __name__ == "__main__":
    unittest.main()
