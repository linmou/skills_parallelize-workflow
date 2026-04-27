#!/usr/bin/env python3
# Purpose: test tools/ally_accessibility_remediate.py against synthetic DOCX/PPTX/image fixtures and edge cases.

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

from PIL import Image, ImageStat

from tooling.ally_accessibility_remediate import (
    A_NS,
    CORE_PROPS_NS,
    DC_NS,
    P_NS,
    W_NS,
    WP_NS,
    remediate_image,
    remediate_docx,
    remediate_item,
    remediate_pptx,
    remediation_caption,
    make_deepseek_refiner,
    make_deepseek_docx_semantic_helper,
    make_gemini_image_describer,
    parse_llm_json_object,
    render_ppt_preview_assets,
)
from tooling.check_docx_openability import (
    audit_docx_openability,
    clean_name_from_saved_name,
    external_id_from_clean_name,
    load_report_index,
)
from tooling.remediate_single_office_contrast import (
    TARGET_CONTRAST_RATIO,
    _contrast_ratio,
)


def read_zip_xml(path: Path, member: str) -> ET.Element:
    with zipfile.ZipFile(path, "r") as archive:
        return ET.fromstring(archive.read(member))


class AllyAccessibilityRemediationTests(unittest.TestCase):
    # Responsible for tooling/check_docx_openability.py and DOCX openability detection/repair behavior.

    def test_parse_llm_json_object_handles_fenced_wrapper(self) -> None:
        parsed = parse_llm_json_object(
            """```json
            {"heading_paragraph_index": 0, "table_header_first_rows": [true, false]}
            ```"""
        )

        self.assertEqual(parsed["heading_paragraph_index"], 0)
        self.assertEqual(parsed["table_header_first_rows"], [True, False])

    def test_compare_office_content_preservation_flags_lost_docx_risky_markup(self) -> None:
        # Responsible for tooling/check_office_content_preservation.py and detecting destructive DOCX rewrites that lose risky rendering markup.
        with tempfile.TemporaryDirectory() as temp_dir:
            original_path = Path(temp_dir) / "original.docx"
            refined_path = Path(temp_dir) / "refined.docx"
            with zipfile.ZipFile(original_path, "w") as archive:
                archive.writestr(
                    "[Content_Types].xml",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:wp="{WP_NS}" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" xmlns:a="{A_NS}">
                      <w:body>
                        <w:p><w:r><m:oMathPara><m:oMath /></m:oMathPara></w:r></w:p>
                        <w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:docPr id="1" name="Picture 1" /><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic /></a:graphicData></a:graphic></w:drawing></mc:Choice></mc:AlternateContent></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )
                archive.writestr(
                    "word/_rels/document.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("word/media/image1.png", b"png")
            with zipfile.ZipFile(refined_path, "w") as archive:
                archive.writestr(
                    "[Content_Types].xml",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
                      <w:body>
                        <w:p><w:r><m:oMathPara><m:oMath /></m:oMathPara></w:r></w:p>
                        <w:p><w:r><w:drawing><wp:docPr id="1" name="Picture 1" /></w:drawing></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )
                archive.writestr(
                    "word/_rels/document.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("word/media/image1.png", b"png")

            from tooling.check_office_content_preservation import compare_office_content_preservation

            result = compare_office_content_preservation(original_path, refined_path)

            self.assertFalse(result["safe"])
            self.assertTrue(any(issue["kind"] == "xml-token-drop" and issue["token"] == "mc:AlternateContent" for issue in result["issues"]))
            self.assertTrue(any(issue["kind"] == "xml-token-drop" and issue["token"] == "pic:pic" for issue in result["issues"]))

    def test_compare_office_content_preservation_allows_semantic_only_docx_changes(self) -> None:
        # Responsible for tooling/check_office_content_preservation.py and allowing narrow semantic DOCX fixes that preserve risky rendering markup.
        with tempfile.TemporaryDirectory() as temp_dir:
            original_path = Path(temp_dir) / "original.docx"
            refined_path = Path(temp_dir) / "refined.docx"
            for path, paragraph_style, header_markup in [
                (original_path, "", ""),
                (
                    refined_path,
                    '<w:pPr><w:pStyle w:val="Heading1" /></w:pPr>',
                    '<w:trPr><w:tblHeader /></w:trPr>',
                ),
            ]:
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr(
                        "[Content_Types].xml",
                        """<?xml version="1.0" encoding="UTF-8"?>
                        <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>""",
                    )
                    archive.writestr(
                        "word/document.xml",
                        f"""<?xml version="1.0" encoding="UTF-8"?>
                        <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:a="{A_NS}">
                          <w:body>
                            <w:p>{paragraph_style}<w:r><w:t>Worksheet #2</w:t></w:r></w:p>
                            <w:tbl>
                              <w:tr>{header_markup}<w:tc><w:p><w:r><w:t>Header</w:t></w:r></w:p></w:tc></w:tr>
                            </w:tbl>
                            <w:p><w:r><w:drawing><wp:docPr id="1" name="Picture 1" descr="Original alt" /><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic /></a:graphicData></a:graphic></w:drawing></w:r></w:p>
                          </w:body>
                        </w:document>""",
                    )
                    archive.writestr(
                        "word/_rels/document.xml.rels",
                        """<?xml version="1.0" encoding="UTF-8"?>
                        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
                        </Relationships>""",
                    )
                    archive.writestr("word/media/image1.png", b"png")

            from tooling.check_office_content_preservation import compare_office_content_preservation

            result = compare_office_content_preservation(original_path, refined_path)

            self.assertTrue(result["safe"])
            self.assertEqual(result["issues"], [])

    def test_compare_office_content_preservation_allows_semantic_only_pptx_changes(self) -> None:
        # Responsible for tooling/check_office_content_preservation.py and allowing narrow semantic PPTX fixes that preserve pictures and tables.
        with tempfile.TemporaryDirectory() as temp_dir:
            original_path = Path(temp_dir) / "original.pptx"
            refined_path = Path(temp_dir) / "refined.pptx"
            for path, descr_attr, color_val in [
                (original_path, "", "F2F2F2"),
                (refined_path, ' descr="Accessible description"', "222222"),
            ]:
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr(
                        "[Content_Types].xml",
                        """<?xml version="1.0" encoding="UTF-8"?>
                        <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>""",
                    )
                    archive.writestr(
                        "ppt/slides/slide1.xml",
                        f"""<?xml version="1.0" encoding="UTF-8"?>
                        <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                          <p:cSld><p:spTree>
                            <p:pic><p:nvPicPr><p:cNvPr id="1" name="Picture 1"{descr_attr} /></p:nvPicPr><p:blipFill><a:blip r:embed="rId1" /></p:blipFill></p:pic>
                            <a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:rPr lang="en-US"><a:solidFill><a:srgbClr val="{color_val}" /></a:solidFill></a:rPr><a:t>Cell</a:t></a:r></a:p></a:txBody></a:tc></a:tr></a:tbl>
                          </p:spTree></p:cSld>
                        </p:sld>""",
                    )
                    archive.writestr(
                        "ppt/slides/_rels/slide1.xml.rels",
                        """<?xml version="1.0" encoding="UTF-8"?>
                        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
                        </Relationships>""",
                    )
                    archive.writestr("ppt/media/image1.png", b"png")

            from tooling.check_office_content_preservation import compare_office_content_preservation

            result = compare_office_content_preservation(original_path, refined_path)

            self.assertTrue(result["safe"])
            self.assertEqual(result["issues"], [])

    def test_compare_office_content_preservation_ignores_pptx_namespace_alias_changes(self) -> None:
        # Responsible for tooling/check_office_content_preservation.py and ensuring alias-only XML prefix changes do not create false destructive-change alarms.
        with tempfile.TemporaryDirectory() as temp_dir:
            original_path = Path(temp_dir) / "original.pptx"
            refined_path = Path(temp_dir) / "refined.pptx"
            with zipfile.ZipFile(original_path, "w") as archive:
                archive.writestr(
                    "[Content_Types].xml",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                      <p:cSld><p:spTree>
                        <p:pic><p:blipFill><a:blip r:embed="rId1" /></p:blipFill></p:pic>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("ppt/media/image1.png", b"png")
            with zipfile.ZipFile(refined_path, "w") as archive:
                archive.writestr(
                    "[Content_Types].xml",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <ns0:sld xmlns:ns0="{P_NS}" xmlns:ns1="{A_NS}" xmlns:ns2="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                      <ns0:cSld><ns0:spTree>
                        <ns0:pic><ns0:blipFill><ns1:blip ns2:embed="rId1" /></ns0:blipFill></ns0:pic>
                      </ns0:spTree></ns0:cSld>
                    </ns0:sld>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("ppt/media/image1.png", b"png")

            from tooling.check_office_content_preservation import compare_office_content_preservation

            result = compare_office_content_preservation(original_path, refined_path)

            self.assertTrue(result["safe"])
            self.assertEqual(result["issues"], [])

    def test_compare_office_directory_preservation_reports_unsafe_and_missing_files(self) -> None:
        # Responsible for tooling/check_office_content_preservation.py directory mode and ensuring whole-folder audits surface unsafe files and missing refined outputs.
        with tempfile.TemporaryDirectory() as temp_dir:
            original_dir = Path(temp_dir) / "original"
            refined_dir = Path(temp_dir) / "refined"
            original_dir.mkdir()
            refined_dir.mkdir()

            with zipfile.ZipFile(original_dir / "safe.docx", "w") as archive:
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:a="{A_NS}">
                      <w:body><w:p><w:r><w:drawing><wp:docPr id="1" name="Picture 1" /><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic /></a:graphicData></a:graphic></w:drawing></w:r></w:p></w:body>
                    </w:document>""",
                )
                archive.writestr(
                    "word/_rels/document.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("word/media/image1.png", b"png")
            with zipfile.ZipFile(refined_dir / "safe.docx", "w") as archive:
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:a="{A_NS}">
                      <w:body><w:p><w:pPr><w:pStyle w:val="Heading1" /></w:pPr><w:r><w:drawing><wp:docPr id="1" name="Picture 1" /><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic /></a:graphicData></a:graphic></w:drawing></w:r></w:p></w:body>
                    </w:document>""",
                )
                archive.writestr(
                    "word/_rels/document.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("word/media/image1.png", b"png")

            with zipfile.ZipFile(original_dir / "unsafe.pptx", "w") as archive:
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                      <p:cSld><p:spTree><p:pic><p:blipFill><a:blip r:embed="rId1" /></p:blipFill></p:pic></p:spTree></p:cSld>
                    </p:sld>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
                    </Relationships>""",
                )
                archive.writestr("ppt/media/image1.png", b"png")
            with zipfile.ZipFile(refined_dir / "unsafe.pptx", "w") as archive:
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree></p:spTree></p:cSld>
                    </p:sld>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>""",
                )

            with zipfile.ZipFile(original_dir / "missing.docx", "w") as archive:
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}"><w:body><w:p><w:r><w:t>Missing refined output</w:t></w:r></w:p></w:body></w:document>""",
                )

            from tooling.check_office_content_preservation import compare_office_directory_preservation

            result = compare_office_directory_preservation(original_dir, refined_dir)

            self.assertFalse(result["safe"])
            self.assertEqual(result["checked_files"], 2)
            self.assertEqual(result["unsafe_files"], 1)
            self.assertEqual(result["missing_in_refined"], ["missing.docx"])
            self.assertTrue(any(item["refined_path"].endswith("unsafe.pptx") and not item["safe"] for item in result["results"]))

    def test_render_ppt_preview_assets_uses_qlmanage_without_touching_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            deck_path = Path(temp_dir) / "deck.pptx"
            deck_path.write_bytes(b"pptx-bytes")
            output_dir = Path(temp_dir) / "ql"
            output_dir.mkdir()
            preview_dir = output_dir / "deck.pptx.qlpreview"
            preview_dir.mkdir()
            expected = preview_dir / "Attachment1.png"
            expected.write_bytes(b"png-bytes")

            def fake_run(cmd: list[str], check: bool, stdout: object, stderr: object) -> object:
                self.assertEqual(
                    cmd,
                    ["qlmanage", "-p", "-o", str(output_dir), str(deck_path)],
                )
                return object()

            with mock.patch("tooling.ally_accessibility_remediate.tempfile.mkdtemp", return_value=str(output_dir)):
                with mock.patch("tooling.ally_accessibility_remediate.subprocess.run", side_effect=fake_run):
                    assets = render_ppt_preview_assets(deck_path)

            self.assertEqual(assets, [expected])
            self.assertEqual(deck_path.read_bytes(), b"pptx-bytes")

    def test_render_ppt_preview_assets_returns_empty_on_renderer_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            deck_path = Path(temp_dir) / "deck.pptx"
            deck_path.write_bytes(b"pptx-bytes")

            with mock.patch(
                "tooling.ally_accessibility_remediate.subprocess.run",
                side_effect=subprocess.CalledProcessError(1, ["qlmanage"]),
            ):
                assets = render_ppt_preview_assets(deck_path)

            self.assertEqual(assets, [])

    def test_make_gemini_image_describer_uses_official_sdk(self) -> None:
        captured: dict[str, object] = {}

        class FakePart:
            @staticmethod
            def from_bytes(data: bytes, mime_type: str) -> dict[str, object]:
                captured["image_bytes"] = data
                captured["mime_type"] = mime_type
                return {"data": data, "mime_type": mime_type}

        class FakeModels:
            def generate_content(self, *, model: str, contents: list[object]) -> object:
                captured["model"] = model
                captured["contents"] = contents
                return type("FakeResponse", (), {"text": "Accessible chart showing quiz scores increasing with study time."})()

        class FakeClient:
            def __init__(self, *, api_key: str) -> None:
                captured["api_key"] = api_key
                self.models = FakeModels()

        fake_genai = type("FakeGenAI", (), {"Client": FakeClient})
        fake_types = type("FakeTypes", (), {"Part": FakePart})
        fake_google = type("FakeGoogle", (), {"genai": fake_genai})

        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "sample.png"
            Image.new("RGB", (2, 2), (120, 120, 120)).save(image_path)
            with mock.patch.dict(sys.modules, {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_types}):
                describer = make_gemini_image_describer("secret-gemini-key", "gemini-2.5-flash")
                result = describer(image_path, "Describe this image for accessible alt text.")

        self.assertEqual(result, "Accessible chart showing quiz scores increasing with study time.")
        self.assertEqual(captured["api_key"], "secret-gemini-key")
        self.assertEqual(captured["model"], "gemini-2.5-flash")
        self.assertEqual(captured["mime_type"], "image/png")
        self.assertEqual(len(captured["contents"]), 2)


    def test_make_deepseek_docx_semantic_helper_posts_expected_payload(self) -> None:
        payloads: list[tuple[str, dict[str, str], dict[str, object]]] = []

        class FakeResponse:
            # Purpose: stub DeepSeek semantic-judgment HTTP response for remediation tests.
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def read(self) -> bytes:
                return b'{"choices":[{"message":{"content":"{\\"heading_paragraph_index\\": 0, \\"table_header_first_rows\\": [true]}"} }]}'

        def fake_urlopen(request, timeout: float = 0) -> FakeResponse:
            body = json.loads(request.data.decode("utf-8"))
            payloads.append((request.full_url, dict(request.header_items()), body))
            return FakeResponse()

        with mock.patch("tooling.ally_accessibility_remediate.urlopen", side_effect=fake_urlopen):
            helper = make_deepseek_docx_semantic_helper("https://api.deepseek.com", "deepseek-chat", "secret-key")
            result = helper(
                "sample.docx",
                ["Weekly reflection prompts", "Students compare median and mean."],
                [["Category", "Score"], ["A", "10"]],
            )

        self.assertEqual(result["heading_paragraph_index"], 0)
        self.assertEqual(result["table_header_first_rows"], [True])
        self.assertEqual(payloads[0][0], "https://api.deepseek.com/chat/completions")
        self.assertEqual(payloads[0][1]["Authorization"], "Bearer secret-key")
        self.assertEqual(payloads[0][2]["model"], "deepseek-chat")
        self.assertIn("Weekly reflection prompts", json.dumps(payloads[0][2]))

    def test_make_deepseek_refiner_posts_expected_payload(self) -> None:
        payloads: list[tuple[str, dict[str, str], dict[str, object]]] = []

        class FakeResponse:
            # Purpose: stub DeepSeek chat-completions HTTP response for remediation tests.
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def read(self) -> bytes:
                return b'{"choices":[{"message":{"content":"Refined alt text from DeepSeek."}}]}'

        def fake_urlopen(request, timeout: float = 0) -> FakeResponse:
            body = json.loads(request.data.decode("utf-8"))
            payloads.append((request.full_url, dict(request.header_items()), body))
            return FakeResponse()

        with mock.patch("tooling.ally_accessibility_remediate.urlopen", side_effect=fake_urlopen):
            refiner = make_deepseek_refiner("https://api.deepseek.com", "deepseek-chat", "secret-key")
            result = refiner(
                "docx",
                "sample.docx",
                1,
                "Image 1 from sample.",
                "Scatterplot showing candy collected after trick-or-treating.",
            )

        self.assertEqual(result, "Refined alt text from DeepSeek.")
        self.assertEqual(payloads[0][0], "https://api.deepseek.com/chat/completions")
        self.assertEqual(payloads[0][1]["Authorization"], "Bearer secret-key")
        self.assertEqual(payloads[0][2]["model"], "deepseek-chat")
        self.assertIn("sample.docx", json.dumps(payloads[0][2]))
        self.assertIn("Scatterplot showing candy collected", json.dumps(payloads[0][2]))

    def test_docx_can_refine_generated_alt_text_with_llm_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Scatterplot showing candy collected after trick-or-treating.</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Use the regression line to predict pounds of candy after 3 hours.</w:t></w:r></w:p>
                        <w:p><w:r><w:drawing><wp:docPr id="1" name="Picture 1" /></w:drawing></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            captured: dict[str, str] = {}

            def refiner(file_type: str, original_name: str, embedded_index: int, fallback: str, context: str) -> str:
                captured["file_type"] = file_type
                captured["original_name"] = original_name
                captured["embedded_index"] = str(embedded_index)
                captured["fallback"] = fallback
                captured["context"] = context
                return "Scatterplot showing candy pounds by trick-or-treating hours with a regression line used for a 3-hour prediction."

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "sample.docx",
                {"AlternativeText"},
                llm_refiner=refiner,
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            doc_pr = document_root.find(f".//{{{WP_NS}}}docPr")

            self.assertEqual(changes["image_descriptions_added"], 1)
            self.assertEqual(
                doc_pr.get("descr"),
                "Scatterplot showing candy pounds by trick-or-treating hours with a regression line used for a 3-hour prediction.",
            )
            self.assertEqual(captured["file_type"], "docx")
            self.assertEqual(captured["original_name"], "sample.docx")
            self.assertEqual(captured["embedded_index"], "1")
            self.assertIn("Scatterplot showing candy collected", captured["context"])
            self.assertIn("predict pounds of candy after 3 hours", captured["context"])
            self.assertEqual(captured["fallback"], remediation_caption("docx", "sample.docx", 1))

    def test_docx_falls_back_when_llm_semantic_payload_is_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Worksheet 3 Review</w:t></w:r></w:p>
                        <w:tbl>
                          <w:tr>
                            <w:tc><w:p><w:r><w:t>Column A</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>Column B</w:t></w:r></w:p></w:tc>
                          </w:tr>
                        </w:tbl>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "sample.docx",
                {"HeadingsPresence", "TableHeaders"},
                llm_docx_semantic_helper=lambda original_name, paragraphs, tables: parse_llm_json_object("not json at all"),
            )

            document_root = read_zip_xml(output_path, "word/document.xml")
            heading_style = document_root.find(f".//{{{W_NS}}}body/{{{W_NS}}}p/{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            header_flag = document_root.find(f".//{{{W_NS}}}tbl/{{{W_NS}}}tr/{{{W_NS}}}trPr/{{{W_NS}}}tblHeader")

            self.assertEqual(changes["heading_updates"], 1)
            self.assertEqual(changes["table_header_updates"], 1)
            self.assertIsNotNone(heading_style)
            self.assertEqual(heading_style.get(f"{{{W_NS}}}val"), "Heading1")
            self.assertIsNotNone(header_flag)

    def test_pptx_can_refine_generated_alt_text_with_llm_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "deck.pptx"
            output_path = Path(temp_dir) / "out.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:txBody>
                            <a:p><a:r><a:t>Exam score distribution by study hours</a:t></a:r></a:p>
                          </p:txBody>
                        </p:sp>
                        <p:pic><p:nvPicPr><p:cNvPr id="2" name="Picture 2" /></p:nvPicPr></p:pic>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            captured: dict[str, str] = {}

            def refiner(file_type: str, original_name: str, embedded_index: int, fallback: str, context: str) -> str:
                captured["file_type"] = file_type
                captured["context"] = context
                captured["fallback"] = fallback
                return "Slide graphic illustrating exam score distribution by study hours."

            changes = remediate_pptx(
                input_path,
                output_path,
                "en-US",
                "deck.pptx",
                {"AlternativeText"},
                llm_refiner=refiner,
            )
            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            c_nv_pr = slide_root.find(f".//{{{P_NS}}}cNvPr")

            self.assertEqual(changes["image_descriptions_added"], 1)
            self.assertEqual(c_nv_pr.get("descr"), "Slide graphic illustrating exam score distribution by study hours.")
            self.assertEqual(captured["file_type"], "pptx")
            self.assertIn("Exam score distribution by study hours", captured["context"])
            self.assertEqual(captured["fallback"], remediation_caption("pptx", "deck.pptx", 1))

    def test_docx_sets_missing_title_language_and_alt_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body><wp:docPr id="1" name="Picture 1" /></w:body>
                    </w:document>""",
                )

            changes = remediate_docx(input_path, output_path, "en-US", "sample.docx")
            core_root = read_zip_xml(output_path, "docProps/core.xml")
            styles_root = read_zip_xml(output_path, "word/styles.xml")
            document_root = read_zip_xml(output_path, "word/document.xml")

            self.assertTrue(changes["title_set"])
            self.assertEqual(changes["language_updates"], 1)
            self.assertEqual(changes["image_descriptions_added"], 1)
            self.assertEqual(core_root.find(f"{{{DC_NS}}}title").text, "sample")
            lang_node = styles_root.find(f".//{{{W_NS}}}lang")
            self.assertIsNotNone(lang_node)
            self.assertEqual(lang_node.get(f"{{{W_NS}}}val"), "en-US")
            doc_pr = document_root.find(f".//{{{WP_NS}}}docPr")
            self.assertEqual(doc_pr.get("descr"), remediation_caption("docx", "sample.docx", 1))

    def test_docx_preserves_dcterms_prefix_in_core_properties(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/"
                    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <dcterms:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</dcterms:created>
                    <dcterms:modified xsi:type="dcterms:W3CDTF">2025-03-24T05:43:00Z</dcterms:modified>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body><wp:docPr id="1" name="Picture 1" /></w:body>
                    </w:document>""",
                )

            remediate_docx(input_path, output_path, "en-US", "sample.docx")
            core_text = zipfile.ZipFile(output_path, "r").read("docProps/core.xml").decode("utf-8")

            self.assertIn('xmlns:dcterms="http://purl.org/dc/terms/"', core_text)
            self.assertIn('xsi:type="dcterms:W3CDTF"', core_text)
            self.assertNotIn("xmlns:ns2=", core_text)

    def test_docx_re_registers_core_property_namespaces_before_serialization(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/"
                    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <dcterms:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</dcterms:created>
                    <dcterms:modified xsi:type="dcterms:W3CDTF">2025-03-24T05:43:00Z</dcterms:modified>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body><wp:docPr id="1" name="Picture 1" /></w:body>
                    </w:document>""",
                )

            original_prefix = ET._namespace_map.get("http://purl.org/dc/terms/")
            try:
                ET._namespace_map.pop("http://purl.org/dc/terms/", None)
                remediate_docx(input_path, output_path, "en-US", "sample.docx")
            finally:
                if original_prefix is not None:
                    ET._namespace_map["http://purl.org/dc/terms/"] = original_prefix

            core_text = zipfile.ZipFile(output_path, "r").read("docProps/core.xml").decode("utf-8")

            self.assertIn('xmlns:dcterms="http://purl.org/dc/terms/"', core_text)
            self.assertIn("<dcterms:created", core_text)
            self.assertIn('xsi:type="dcterms:W3CDTF"', core_text)
            self.assertNotIn("xmlns:ns2=", core_text)

    def test_clean_name_from_saved_name_strips_canvas_prefix(self) -> None:
        self.assertEqual(clean_name_from_saved_name("173960997__HW1_answers& notes.docx"), "HW1_answers& notes.docx")
        self.assertEqual(clean_name_from_saved_name("plain.docx"), "plain.docx")

    def test_external_id_from_clean_name_extracts_bracketed_canvas_id(self) -> None:
        self.assertEqual(external_id_from_clean_name("Worksheet3 [176013560].docx"), "176013560")
        self.assertIsNone(external_id_from_clean_name("Worksheet3.docx"))

    def test_audit_docx_openability_reports_invalid_ns2_alias(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            candidate_dir = Path(temp_dir) / "candidates"
            candidate_dir.mkdir()
            candidate_path = candidate_dir / "bad.docx"
            with zipfile.ZipFile(candidate_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:ns2="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <ns2:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</ns2:created>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}"><w:body /></w:document>""",
                )

            results = audit_docx_openability(candidate_dir, {}, False, None, None, None)

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["status"], "invalid")
            self.assertIn("dcterms namespace", results[0]["error"])

    def test_audit_docx_openability_can_fix_invalid_candidate_from_original(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            original_dir = Path(temp_dir) / "originals"
            candidate_dir = Path(temp_dir) / "candidates"
            output_dir = Path(temp_dir) / "fixed"
            original_dir.mkdir()
            candidate_dir.mkdir()
            report_path = Path(temp_dir) / "report.json"

            original_path = original_dir / "123__sample.docx"
            with zipfile.ZipFile(original_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/"
                    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <dcterms:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</dcterms:created>
                    <dcterms:modified xsi:type="dcterms:W3CDTF">2025-03-24T05:43:00Z</dcterms:modified>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Section 1</w:t></w:r></w:p>
                        <w:tbl>
                          <w:tr><w:tc><w:p><w:r><w:t>Header</w:t></w:r></w:p></w:tc></w:tr>
                          <w:tr><w:tc><w:p><w:r><w:t>Body</w:t></w:r></w:p></w:tc></w:tr>
                        </w:tbl>
                      </w:body>
                    </w:document>""",
                )

            candidate_path = candidate_dir / "sample.docx"
            with zipfile.ZipFile(candidate_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:ns2="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <ns2:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</ns2:created>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}"><w:body /></w:document>""",
                )

            report_path.write_text(
                json.dumps(
                    {
                        "remediations": [
                            {
                                "saved_name": "123__sample.docx",
                                "issues_targeted": ["HeadingsPresence", "TableHeaders"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            results = audit_docx_openability(
                candidate_dir,
                load_report_index(report_path),
                True,
                original_dir,
                output_dir,
                "en-US",
            )

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["status"], "fixed")
            fixed_path = output_dir / "sample.docx"
            core_text = zipfile.ZipFile(fixed_path, "r").read("docProps/core.xml").decode("utf-8")
            document_root = read_zip_xml(fixed_path, "word/document.xml")

            self.assertIn('xmlns:dcterms="http://purl.org/dc/terms/"', core_text)
            self.assertNotIn("xmlns:ns2=", core_text)
            paragraph_style = document_root.find(f".//{{{W_NS}}}pStyle")
            self.assertIsNotNone(paragraph_style)
            self.assertEqual(paragraph_style.get(f"{{{W_NS}}}val"), "Heading1")

    def test_audit_docx_openability_can_fix_invalid_candidate_using_bracketed_external_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            original_dir = Path(temp_dir) / "originals"
            candidate_dir = Path(temp_dir) / "candidates"
            output_dir = Path(temp_dir) / "fixed"
            original_dir.mkdir()
            candidate_dir.mkdir()

            original_path = original_dir / "176013560__Worksheet3.docx"
            with zipfile.ZipFile(original_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/"
                    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <dcterms:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</dcterms:created>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body><w:p><w:r><w:t>Worksheet 3</w:t></w:r></w:p></w:body>
                    </w:document>""",
                )

            candidate_path = candidate_dir / "Worksheet3 [176013560].docx"
            with zipfile.ZipFile(candidate_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"
                    xmlns:ns2="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
                    <dc:title></dc:title>
                    <ns2:created xsi:type="dcterms:W3CDTF">2025-03-24T05:24:00Z</ns2:created>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}"><w:body /></w:document>""",
                )

            results = audit_docx_openability(
                candidate_dir,
                {},
                True,
                original_dir,
                output_dir,
                "en-US",
            )

            self.assertEqual(results[0]["status"], "fixed")
            self.assertEqual(results[0]["original"], str(original_path))

    def test_pptx_sets_missing_title_slide_alt_text_and_language(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "deck.pptx"
            output_path = Path(temp_dir) / "out.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree><p:pic><p:nvPicPr><p:cNvPr id="2" name="Picture 2" /></p:nvPicPr></p:pic></p:spTree></p:cSld>
                    </p:sld>""",
                )

            changes = remediate_pptx(input_path, output_path, "en-US", "deck.pptx")
            core_root = read_zip_xml(output_path, "docProps/core.xml")
            master_root = read_zip_xml(output_path, "ppt/slideMasters/slideMaster1.xml")
            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")

            self.assertTrue(changes["title_set"])
            self.assertEqual(changes["language_updates"], 1)
            self.assertEqual(changes["image_descriptions_added"], 1)
            self.assertEqual(core_root.find(f"{{{DC_NS}}}title").text, "deck")
            def_rpr = master_root.find(f".//{{{A_NS}}}defRPr")
            self.assertEqual(def_rpr.get("lang"), "en-US")
            c_nv_pr = slide_root.find(f".//{{{P_NS}}}cNvPr")
            self.assertEqual(c_nv_pr.get("descr"), remediation_caption("pptx", "deck.pptx", 1))

    def test_pptx_language_fix_updates_presentation_layout_slide_and_master_parts(self) -> None:
        # Responsible for tooling/remediation/remediation_language_presence.py and multi-part PPTX language rewrites.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "deck.pptx"
            output_path = Path(temp_dir) / "out.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/presentation.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:presentation xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:defaultTextStyle>
                        <a:defPPr>
                          <a:defRPr />
                        </a:defPPr>
                      </p:defaultTextStyle>
                    </p:presentation>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld>
                        <p:spTree>
                          <p:sp>
                            <p:txBody>
                              <a:bodyPr />
                              <a:lstStyle />
                              <a:p><a:r><a:rPr /><a:t>Layout text</a:t></a:r></a:p>
                            </p:txBody>
                          </p:sp>
                        </p:spTree>
                      </p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld>
                        <p:spTree>
                          <p:sp>
                            <p:txBody>
                              <a:bodyPr />
                              <a:lstStyle />
                              <a:p><a:r><a:rPr /><a:t>Slide text</a:t></a:r><a:endParaRPr /></a:p>
                            </p:txBody>
                          </p:sp>
                        </p:spTree>
                      </p:cSld>
                    </p:sld>""",
                )

            changes = remediate_pptx(input_path, output_path, "en-US", "deck.pptx")

            presentation_root = read_zip_xml(output_path, "ppt/presentation.xml")
            layout_root = read_zip_xml(output_path, "ppt/slideLayouts/slideLayout1.xml")
            master_root = read_zip_xml(output_path, "ppt/slideMasters/slideMaster1.xml")
            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")

            self.assertEqual(changes["language_updates"], 5)
            self.assertEqual(presentation_root.find(f".//{{{A_NS}}}defRPr").get("lang"), "en-US")
            self.assertEqual(layout_root.find(f".//{{{A_NS}}}rPr").get("lang"), "en-US")
            self.assertEqual(master_root.find(f".//{{{A_NS}}}defRPr").get("lang"), "en-US")
            self.assertEqual(slide_root.find(f".//{{{A_NS}}}rPr").get("lang"), "en-US")
            self.assertEqual(slide_root.find(f".//{{{A_NS}}}endParaRPr").get("lang"), "en-US")

    def test_existing_title_language_and_alt_text_are_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "stable.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}">
                      <dc:title>Keep me</dc:title>
                    </cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr><w:lang w:val="fr-FR" /></w:rPr></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body><wp:docPr id="1" name="Picture 1" descr="Existing alt" /></w:body>
                    </w:document>""",
                )

            changes = remediate_docx(input_path, output_path, "en-US", "stable.docx")
            core_root = read_zip_xml(output_path, "docProps/core.xml")
            styles_root = read_zip_xml(output_path, "word/styles.xml")
            document_root = read_zip_xml(output_path, "word/document.xml")

            self.assertFalse(changes["title_set"])
            self.assertEqual(changes["language_updates"], 0)
            self.assertEqual(changes["image_descriptions_added"], 0)
            self.assertEqual(core_root.find(f"{{{DC_NS}}}title").text, "Keep me")
            self.assertEqual(styles_root.find(f".//{{{W_NS}}}lang").get(f"{{{W_NS}}}val"), "fr-FR")
            self.assertEqual(document_root.find(f".//{{{WP_NS}}}docPr").get("descr"), "Existing alt")

    def test_docx_can_force_heading_table_header_and_black_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "heuristic.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p>
                          <w:r><w:rPr><w:color w:val="777777" /></w:rPr><w:t>Worksheet 3</w:t></w:r>
                        </w:p>
                        <w:tbl>
                          <w:tr><w:tc><w:p><w:r><w:t>A</w:t></w:r></w:p></w:tc></w:tr>
                          <w:tr><w:tc><w:p><w:r><w:t>B</w:t></w:r></w:p></w:tc></w:tr>
                        </w:tbl>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "heuristic.docx",
                {"HeadingsPresence", "TableHeaders", "Contrast"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            paragraph_style = document_root.find(f".//{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            color_node = document_root.find(f".//{{{W_NS}}}rPr/{{{W_NS}}}color")
            header_row = document_root.find(f".//{{{W_NS}}}tr/{{{W_NS}}}trPr/{{{W_NS}}}tblHeader")

            self.assertEqual(changes["heading_updates"], 1)
            self.assertEqual(changes["table_header_updates"], 1)
            self.assertGreaterEqual(changes["contrast_updates"], 1)
            self.assertEqual(paragraph_style.get(f"{{{W_NS}}}val"), "Heading1")
            self.assertGreaterEqual(_contrast_ratio(color_node.get(f"{{{W_NS}}}val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertIsNotNone(header_row)

    def test_docx_safe_mode_keeps_heading_and_table_updates_but_skips_contrast(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "safe.docx"
            output_path = output_dir / "safe.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p>
                          <w:r><w:rPr><w:color w:val="777777" /></w:rPr><w:t>Safe worksheet</w:t></w:r>
                        </w:p>
                        <w:tbl>
                          <w:tr><w:tc><w:p><w:r><w:t>Header</w:t></w:r></w:p></w:tc></w:tr>
                          <w:tr><w:tc><w:p><w:r><w:t>Value</w:t></w:r></w:p></w:tc></w:tr>
                        </w:tbl>
                      </w:body>
                    </w:document>""",
                )

            result = remediate_item(
                {
                    "saved_name": "safe.docx",
                    "original_name": "safe.docx",
                    "issues": [
                        {"rule": "HeadingsPresence"},
                        {"rule": "TableHeaders"},
                        {"rule": "Contrast"},
                    ],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                safe_mode=True,
            )

            document_root = read_zip_xml(output_path, "word/document.xml")
            paragraph_style = document_root.find(f".//{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            color_node = document_root.find(f".//{{{W_NS}}}rPr/{{{W_NS}}}color")
            header_row = document_root.find(f".//{{{W_NS}}}tr/{{{W_NS}}}trPr/{{{W_NS}}}tblHeader")

            self.assertEqual(result["status"], "remediated")
            self.assertEqual(result["issues_targeted"], ["HeadingsPresence", "TableHeaders"])
            self.assertEqual(result["changes"]["heading_updates"], 1)
            self.assertEqual(result["changes"]["table_header_updates"], 1)
            self.assertEqual(result["changes"]["contrast_updates"], 0)
            self.assertEqual(paragraph_style.get(f"{{{W_NS}}}val"), "Heading1")
            self.assertEqual(color_node.get(f"{{{W_NS}}}val"), "777777")
            self.assertIsNotNone(header_row)

    def test_docx_can_use_llm_for_heading_and_table_header_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "semantic.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Week 5 Discussion Questions</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Students compare the median and mean for the sample.</w:t></w:r></w:p>
                        <w:tbl>
                          <w:tr>
                            <w:tc><w:p><w:r><w:t>Category</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>Score</w:t></w:r></w:p></w:tc>
                          </w:tr>
                          <w:tr>
                            <w:tc><w:p><w:r><w:t>A</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>10</w:t></w:r></w:p></w:tc>
                          </w:tr>
                        </w:tbl>
                      </w:body>
                    </w:document>""",
                )

            captured: dict[str, object] = {}

            def semantic_helper(original_name: str, paragraphs: list[str], tables: list[list[str]]) -> dict[str, object]:
                captured["original_name"] = original_name
                captured["paragraphs"] = paragraphs
                captured["tables"] = tables
                return {
                    "heading_paragraph_index": 0,
                    "table_header_first_rows": [True],
                }

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "semantic.docx",
                {"HeadingsPresence", "TableHeaders"},
                llm_docx_semantic_helper=semantic_helper,
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            paragraph_style = document_root.find(f".//{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            header_row = document_root.find(f".//{{{W_NS}}}tr/{{{W_NS}}}trPr/{{{W_NS}}}tblHeader")

            self.assertEqual(changes["heading_updates"], 1)
            self.assertEqual(changes["table_header_updates"], 1)
            self.assertEqual(paragraph_style.get(f"{{{W_NS}}}val"), "Heading1")
            self.assertIsNotNone(header_row)
            self.assertEqual(captured["original_name"], "semantic.docx")
            self.assertIn("Week 5 Discussion Questions", captured["paragraphs"])
            self.assertEqual(captured["tables"], [["Category", "Score"]])

    def test_docx_promotes_multiple_section_headings_with_heuristics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sections.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Practice question solution</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Questions:</w:t></w:r></w:p>
                        <w:p><w:r><w:t>What is the correlation?</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Scaffolds:</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Step 1: Calculate means</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Solutions:</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Correlation coefficient:</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "sections.docx",
                {"HeadingsPresence"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            heading_styles = []
            for paragraph in document_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p"):
                style = paragraph.find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
                heading_styles.append(None if style is None else style.get(f"{{{W_NS}}}val"))

            self.assertGreaterEqual(changes["heading_updates"], 4)
            self.assertEqual(heading_styles[0], "Heading1")
            self.assertEqual(heading_styles[1], "Heading2")
            self.assertEqual(heading_styles[2], None)
            self.assertEqual(heading_styles[3], "Heading2")
            self.assertEqual(heading_styles[4], "Heading3")
            self.assertEqual(heading_styles[5], "Heading2")
            self.assertEqual(heading_styles[6], "Heading3")

    def test_docx_turns_outline_levels_into_heading_styles(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "outline.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p>
                          <w:pPr><w:outlineLvl w:val="2" /></w:pPr>
                          <w:r><w:t>Calculate 90% confidence interval</w:t></w:r>
                        </w:p>
                        <w:p><w:r><w:t>The formula is x̄ ± z(s/√n)</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "outline.docx",
                {"HeadingsPresence"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            paragraph_style = document_root.find(f".//{{{W_NS}}}pPr/{{{W_NS}}}pStyle")

            self.assertGreaterEqual(changes["heading_updates"], 1)
            self.assertEqual(paragraph_style.get(f"{{{W_NS}}}val"), "Heading3")

    def test_docx_adds_missing_heading_style_definitions_when_promoting_headings(self) -> None:
        # Responsible for tooling/ally_accessibility_remediate.py and ensuring promoted DOCX headings are backed by style definitions Ally can detect.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "heading-style-gap.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:style w:type="paragraph" w:styleId="Normal">
                        <w:name w:val="Normal" />
                      </w:style>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Worksheet 3</w:t></w:r></w:p>
                        <w:p><w:r><w:t>Compute the mean.</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "heading-style-gap.docx",
                {"HeadingsPresence"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            styles_root = read_zip_xml(output_path, "word/styles.xml")
            paragraph_style = document_root.find(f".//{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            heading_style = styles_root.find(f".//{{{W_NS}}}style[@{{{W_NS}}}styleId='Heading1']")

            self.assertGreaterEqual(changes["heading_updates"], 1)
            self.assertIsNotNone(paragraph_style)
            self.assertEqual(paragraph_style.get(f"{{{W_NS}}}val"), "Heading1")
            self.assertIsNotNone(heading_style)

    def test_docx_headings_start_at_one_ignores_empty_heading_one_paragraphs(self) -> None:
        # Responsible for tooling/remediation/remediation_headings_start_at_one.py and proving an empty Heading1 paragraph does not block promotion of the first non-empty heading to Heading1.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "headings-start-at-one-empty-first-heading.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:pPr><w:pStyle w:val="Heading1" /></w:pPr></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading2" /></w:pPr><w:r><w:t>Population</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading3" /></w:pPr><w:r><w:t>Sample</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "headings-start-at-one-empty-first-heading.docx",
                {"HeadingsStartAtOne"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            paragraphs = document_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")
            first_non_empty_style = paragraphs[1].find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            second_non_empty_style = paragraphs[2].find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")

            self.assertGreaterEqual(changes["heading_updates"], 1)
            self.assertIsNotNone(first_non_empty_style)
            self.assertEqual(first_non_empty_style.get(f"{{{W_NS}}}val"), "Heading1")
            self.assertIsNotNone(second_non_empty_style)
            self.assertEqual(second_non_empty_style.get(f"{{{W_NS}}}val"), "Heading3")

    def test_docx_normalizes_illogical_heading_jumps(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "headings-sequential.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:pPr><w:pStyle w:val="Heading1" /></w:pPr><w:r><w:t>Homework solutions</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading3" /></w:pPr><w:r><w:t>Question 2</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading1" /></w:pPr><w:r><w:t>Population</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading3" /></w:pPr><w:r><w:t>Given information</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "headings-sequential.docx",
                {"HeadingsSequential"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            heading_styles = []
            for paragraph in document_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p"):
                style = paragraph.find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
                heading_styles.append(None if style is None else style.get(f"{{{W_NS}}}val"))

            self.assertGreaterEqual(changes["heading_updates"], 2)
            self.assertEqual(heading_styles, ["Heading1", "Heading2", "Heading1", "Heading2"])

    def test_docx_preserves_repeated_top_level_headings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "headings-top-level.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:pPr><w:pStyle w:val="Heading1" /></w:pPr><w:r><w:t>Exam 1</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading1" /></w:pPr><w:r><w:t>Exam 2</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="Heading2" /></w:pPr><w:r><w:t>Instructions</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "headings-top-level.docx",
                {"HeadingsSequential"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            heading_styles = []
            for paragraph in document_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p"):
                style = paragraph.find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
                heading_styles.append(None if style is None else style.get(f"{{{W_NS}}}val"))

            self.assertEqual(changes["heading_updates"], 0)
            self.assertEqual(heading_styles, ["Heading1", "Heading1", "Heading2"])

    def test_docx_sequential_preserves_custom_heading_styles(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "custom-heading-sequential.docx"
            output_path = Path(temp_dir) / "out.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:style w:type="paragraph" w:styleId="CustomH2">
                        <w:name w:val="Custom H2" />
                        <w:pPr><w:outlineLvl w:val="1" /></w:pPr>
                      </w:style>
                      <w:style w:type="paragraph" w:styleId="CustomH4">
                        <w:name w:val="Custom H4" />
                        <w:pPr><w:outlineLvl w:val="3" /></w:pPr>
                      </w:style>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:pPr><w:pStyle w:val="CustomH2" /></w:pPr><w:r><w:t>Unit Two</w:t></w:r></w:p>
                        <w:p><w:pPr><w:pStyle w:val="CustomH4" /></w:pPr><w:r><w:t>Practice Problems</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            changes = remediate_docx(
                input_path,
                output_path,
                "en-US",
                "custom-heading-sequential.docx",
                {"HeadingsSequential"},
            )
            document_root = read_zip_xml(output_path, "word/document.xml")
            paragraphs = document_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")

            first_style = paragraphs[0].find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            second_style = paragraphs[1].find(f"./{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
            first_outline = paragraphs[0].find(f"./{{{W_NS}}}pPr/{{{W_NS}}}outlineLvl")
            second_outline = paragraphs[1].find(f"./{{{W_NS}}}pPr/{{{W_NS}}}outlineLvl")

            self.assertEqual(changes["heading_updates"], 1)
            self.assertIsNotNone(first_style)
            self.assertIsNotNone(second_style)
            self.assertEqual(first_style.get(f"{{{W_NS}}}val"), "CustomH2")
            self.assertEqual(second_style.get(f"{{{W_NS}}}val"), "CustomH4")
            self.assertIsNone(first_outline)
            self.assertIsNotNone(second_outline)
            self.assertEqual(second_outline.get(f"{{{W_NS}}}val"), "2")

    def test_pptx_can_force_black_text_and_table_first_row(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "slides.pptx"
            output_path = Path(temp_dir) / "out.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:txBody>
                            <a:p><a:r><a:rPr lang="" dirty="0"><a:solidFill><a:srgbClr val="777777" /></a:solidFill></a:rPr><a:t>Low contrast</a:t></a:r></a:p>
                          </p:txBody>
                        </p:sp>
                        <a:tbl>
                          <a:tblPr firstRow="0" />
                        </a:tbl>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            changes = remediate_pptx(
                input_path,
                output_path,
                "en-US",
                "slides.pptx",
                {"Contrast", "TableHeaders"},
            )
            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            rpr = slide_root.find(f".//{{{A_NS}}}rPr")
            color = slide_root.find(f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr")
            table_pr = slide_root.find(f".//{{{A_NS}}}tblPr")

            self.assertGreaterEqual(changes["contrast_updates"], 1)
            self.assertEqual(changes["table_header_updates"], 1)
            self.assertEqual(rpr.get("lang"), "")
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertEqual(table_pr.get("firstRow"), "1")

    def test_pptx_safe_mode_keeps_table_headers_but_skips_contrast(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "safe-slides.pptx"
            output_path = output_dir / "safe-slides.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:txBody>
                            <a:p><a:r><a:rPr><a:solidFill><a:srgbClr val="777777" /></a:solidFill></a:rPr><a:t>Keep my color</a:t></a:r></a:p>
                          </p:txBody>
                        </p:sp>
                        <a:tbl>
                          <a:tblPr firstRow="0" />
                        </a:tbl>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = remediate_item(
                {
                    "saved_name": "safe-slides.pptx",
                    "original_name": "safe-slides.pptx",
                    "issues": [
                        {"rule": "Contrast"},
                        {"rule": "TableHeaders"},
                    ],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                safe_mode=True,
            )

            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            color = slide_root.find(f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr")
            table_pr = slide_root.find(f".//{{{A_NS}}}tblPr")

            self.assertEqual(result["status"], "remediated")
            self.assertEqual(result["issues_targeted"], ["TableHeaders"])
            self.assertEqual(result["changes"]["contrast_updates"], 0)
            self.assertEqual(result["changes"]["table_header_updates"], 1)
            self.assertEqual(color.get("val"), "777777")
            self.assertEqual(table_pr.get("firstRow"), "1")

    def test_docx_can_force_conservative_contrast_without_issue_metadata(self) -> None:
        # Responsible for tooling/ally_accessibility_remediate.py and forcing conservative DOCX text darkening even when Ally issue metadata does not mention contrast.
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "force.docx"
            output_path = output_dir / "force.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:rPr><w:color w:val="777777" /></w:rPr><w:t>Make me darker</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            result = remediate_item(
                {
                    "saved_name": "force.docx",
                    "original_name": "force.docx",
                    "issues": [],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                force_office_contrast=True,
            )

            document_root = read_zip_xml(output_path, "word/document.xml")
            color_node = document_root.find(f".//{{{W_NS}}}rPr/{{{W_NS}}}color")

            self.assertEqual(result["status"], "remediated")
            self.assertEqual(result["issues_targeted"], ["Contrast"])
            self.assertEqual(result["changes"]["contrast_updates"], 1)
            self.assertGreaterEqual(_contrast_ratio(color_node.get(f"{{{W_NS}}}val"), "FFFFFF"), TARGET_CONTRAST_RATIO)

    def test_pptx_can_force_conservative_contrast_without_issue_metadata(self) -> None:
        # Responsible for tooling/ally_accessibility_remediate.py and forcing conservative PPTX text darkening even when Ally issue metadata does not mention contrast.
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "force.pptx"
            output_path = output_dir / "force.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:txBody>
                            <a:p><a:r><a:rPr><a:solidFill><a:srgbClr val="777777" /></a:solidFill></a:rPr><a:t>Make me darker</a:t></a:r></a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = remediate_item(
                {
                    "saved_name": "force.pptx",
                    "original_name": "force.pptx",
                    "issues": [],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                force_office_contrast=True,
            )

            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            color = slide_root.find(f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr")

            self.assertEqual(result["status"], "remediated")
            self.assertEqual(result["issues_targeted"], ["Contrast"])
            self.assertEqual(result["changes"]["contrast_updates"], 1)
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "FFFFFF"), TARGET_CONTRAST_RATIO)

    def test_image_contrast_and_description_can_be_remediated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "image.png"
            output_path = Path(temp_dir) / "out.png"
            image = Image.new("RGB", (2, 2), (120, 120, 120))
            image.putpixel((0, 0), (130, 130, 130))
            image.save(input_path)

            changes = remediate_image(
                input_path,
                output_path,
                "image.png",
                {"ImageContrast", "ImageDescription"},
            )
            sidecar = output_path.with_suffix(".png.description.txt")
            updated = Image.open(output_path)

            self.assertTrue(output_path.exists())
            self.assertTrue(sidecar.exists())
            self.assertEqual(changes["contrast_updates"], 1)
            self.assertEqual(changes["image_descriptions_added"], 1)
            self.assertNotEqual(updated.tobytes(), image.tobytes())

    def test_image_safe_mode_keeps_pixels_but_still_writes_description(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "safe-image.png"
            output_path = output_dir / "safe-image.png"
            image = Image.new("RGB", (2, 2), (120, 120, 120))
            image.putpixel((0, 0), (130, 130, 130))
            image.save(input_path)

            result = remediate_item(
                {
                    "saved_name": "safe-image.png",
                    "original_name": "safe-image.png",
                    "issues": [
                        {"rule": "ImageContrast"},
                        {"rule": "ImageDescription"},
                    ],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                safe_mode=True,
            )

            updated = Image.open(output_path)
            sidecar = output_path.with_suffix(".png.description.txt")

            self.assertEqual(result["status"], "remediated")
            self.assertEqual(result["issues_targeted"], ["ImageDescription"])
            self.assertEqual(result["changes"]["contrast_updates"], 0)
            self.assertEqual(result["changes"]["image_descriptions_added"], 1)
            self.assertTrue(sidecar.exists())
            self.assertEqual(updated.tobytes(), image.tobytes())

    def test_image_description_can_use_gemini_for_sidecar_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "chart.png"
            output_path = Path(temp_dir) / "out.png"
            Image.new("RGB", (2, 2), (120, 120, 120)).save(input_path)

            captured: dict[str, object] = {}

            def visual_describer(path: Path, prompt: str) -> str:
                captured["path"] = path
                captured["prompt"] = prompt
                return "Bar chart comparing quiz scores across four study groups."

            changes = remediate_image(
                input_path,
                output_path,
                "chart.png",
                {"ImageDescription"},
                image_describer=visual_describer,
            )
            sidecar = output_path.with_suffix(".png.description.txt")

            self.assertTrue(sidecar.exists())
            self.assertEqual(sidecar.read_text(encoding="utf-8"), "Bar chart comparing quiz scores across four study groups.")
            self.assertEqual(changes["image_descriptions_added"], 1)
            self.assertEqual(captured["path"], input_path)
            self.assertIn("accessible alt text", captured["prompt"])

    def test_single_image_contrast_script_improves_target_png_without_touching_original(self) -> None:
        # Responsible for tooling/remediate_single_image_contrast.py and proving the real Ally PNG can be contrast-remediated into a separate output file.
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = Path("original_files/177834249__image-dc35126d-b10c-4b29-a7b3-eaf4ce825ef8.png")
            output_path = Path(temp_dir) / "image_contrast_fixed.png"
            original_bytes = source_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_image_contrast.py",
                    "--input",
                    str(source_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(source_path.read_bytes(), original_bytes)

            before = Image.open(source_path).convert("L")
            after = Image.open(output_path).convert("L")
            before_stat = ImageStat.Stat(before)
            after_stat = ImageStat.Stat(after)

            self.assertEqual(after.size, before.size)
            self.assertGreater(after_stat.stddev[0], before_stat.stddev[0])
            self.assertIn('"contrast_updates": 1', result.stdout)

    def test_batch_image_contrast_script_writes_all_reported_outputs_without_touching_originals(self) -> None:
        # Responsible for tooling/remediate_all_image_contrast.py and proving all report-listed ImageContrast images are rewritten into a separate output folder with original saved names preserved.
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "ImageContrastSolution"
            report_path = Path("reports/file_accessibility_report.json")
            expected_names = {
                "177834249__image-dc35126d-b10c-4b29-a7b3-eaf4ce825ef8.png",
                "178142597__Screenshot 2025-05-09 at 20.28.16.png",
                "173982406__image.png",
                "178142603__Screenshot 2025-05-09 at 20.28.16-1.png",
                "178142621__Screenshot 2025-05-09 at 20.28.16-2.png",
                "178142610__Screenshot 2025-05-09 at 20.28.31.png",
            }
            original_bytes = {
                name: (Path("original_files") / name).read_bytes()
                for name in expected_names
            }

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_all_image_contrast.py",
                    "--report",
                    str(report_path),
                    "--input-dir",
                    "original_files",
                    "--output-dir",
                    str(output_dir),
                    "--num-workers",
                    "2",
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_dir.exists())
            self.assertEqual({path.name for path in output_dir.glob("*.png")}, expected_names)

            manifest_path = output_dir / "image_contrast_results.json"
            self.assertTrue(manifest_path.exists())
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["processed_count"], 6)
            self.assertEqual({item["saved_name"] for item in manifest["results"]}, expected_names)

            improved_count = 0
            for name in expected_names:
                source_path = Path("original_files") / name
                output_path = output_dir / name
                self.assertEqual(source_path.read_bytes(), original_bytes[name])
                before = ImageStat.Stat(Image.open(source_path).convert("L"))
                after = ImageStat.Stat(Image.open(output_path).convert("L"))
                if after.stddev[0] > before.stddev[0]:
                    improved_count += 1
            self.assertGreaterEqual(improved_count, 1)
            self.assertIn('"processed_count": 6', result.stdout)

    def test_single_office_contrast_script_rewrites_docx_into_separate_output(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving a DOCX can be contrast-remediated directly from an input file path while preserving the original hue family.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.docx"
            output_path = Path(temp_dir) / "sample_fixed.docx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}">
                      <w:body>
                        <w:p><w:r><w:rPr><w:color w:val="FF5C8A" /></w:rPr><w:t>Keep my hue</w:t></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            document_root = read_zip_xml(output_path, "word/document.xml")
            color_node = document_root.find(f".//{{{W_NS}}}rPr/{{{W_NS}}}color")
            self.assertNotEqual(color_node.get(f"{{{W_NS}}}val"), "FF5C8A")
            self.assertNotEqual(color_node.get(f"{{{W_NS}}}val"), "000000")
            self.assertGreaterEqual(_contrast_ratio(color_node.get(f"{{{W_NS}}}val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertIn('"contrast_updates": 1', result.stdout)

    def test_single_office_contrast_script_rewrites_pptx_into_default_output(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving a PPTX can be contrast-remediated directly from an input file path with a generated sibling output while preserving the original hue family.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "sample.pptx"
            output_path = Path(temp_dir) / "sample.contrast_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr /></a:lvl1pPr></p:titleStyle></p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:txBody>
                            <a:p><a:r><a:rPr><a:solidFill><a:srgbClr val="00BFF0" /></a:solidFill></a:rPr><a:t>Keep my hue</a:t></a:r></a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            color = slide_root.find(f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr")
            self.assertNotEqual(color.get("val"), "00BFF0")
            self.assertNotEqual(color.get("val"), "000000")
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertIn(str(output_path), result.stdout)

    def test_single_office_contrast_script_injects_color_for_inherited_light_title_text(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving PPTX title placeholders that inherit white text from the slide layout get an explicit darker fill in the output slide.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "inherited_title.pptx"
            output_path = Path(temp_dir) / "inherited_title_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                          <a:accent1><a:srgbClr val="00CEF6"/></a:accent1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                      <p:cSld><p:spTree /></p:cSld>
                      <p:txStyles>
                        <p:titleStyle><a:lvl1pPr><a:defRPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></a:defRPr></a:lvl1pPr></p:titleStyle>
                      </p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}" type="title">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="1" name="Title Placeholder"/><p:cNvSpPr/><p:nvPr><p:ph type="ctrTitle"/></p:nvPr></p:nvSpPr>
                          <p:spPr><a:solidFill><a:srgbClr val="B8FFF5" /></a:solidFill></p:spPr>
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:pPr><a:defRPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></a:defRPr></a:pPr>
                              <a:endParaRPr lang="en-US" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="ctrTitle"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="3200" /><a:t>Inherited white title</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="3200" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn("<a:solidFill><a:srgbClr val=", slide_xml)
            self.assertNotIn('val="FFFFFF"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')
            self.assertIn('val="28324A"', slide_xml)

    def test_single_office_contrast_script_uses_shape_fill_as_contrast_background(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving explicit PPTX text colors are re-evaluated against the local text-box fill rather than a hard-coded white background.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "shape_fill_case.pptx"
            output_path = Path(temp_dir) / "shape_fill_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Filled Box"/><p:cNvSpPr/><p:nvPr /></p:nvSpPr>
                          <p:spPr><a:solidFill><a:srgbClr val="D9EAD3" /></a:solidFill></p:spPr>
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:srgbClr val="2E75B6" /></a:solidFill></a:rPr><a:t>Normal Distribution</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            color = slide_root.find(f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr")
            self.assertIsNotNone(color)
            self.assertNotEqual(color.get("val"), "2E75B6")
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "D9EAD3"), TARGET_CONTRAST_RATIO)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_rewrites_scheme_color_text_fill(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving explicit PPTX scheme-based text fills are converted to darker concrete colors when the resolved theme color fails contrast.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "scheme_fill_case.pptx"
            output_path = Path(temp_dir) / "scheme_fill_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                          <a:accent1><a:srgbClr val="00CEF6"/></a:accent1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Scheme Box"/><p:cNvSpPr/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:schemeClr val="accent1" /></a:solidFill></a:rPr><a:t>Normal Distribution</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('schemeClr val="accent1"', slide_xml)
            self.assertIn('<a:srgbClr val="', slide_xml)
            color = read_zip_xml(output_path, "ppt/slides/slide1.xml").find(
                f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr"
            )
            self.assertIsNotNone(color)
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_rewrites_clrmap_alias_scheme_text_fill(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving PPTX text fills using slide-master clrMap aliases like bg1 are resolved and rewritten when the aliased theme color fails contrast.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "clrmap_alias_fill_case.pptx"
            output_path = Path(temp_dir) / "clrmap_alias_fill_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree /></p:cSld>
                      <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink" />
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}" type="obj">
                      <p:cSld><p:spTree /></p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></p:bgPr></p:bg><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Alias Box"/><p:cNvSpPr/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:schemeClr val="bg1" /></a:solidFill></a:rPr><a:t>Alias-based low contrast text</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('schemeClr val="bg1"', slide_xml)
            color = read_zip_xml(output_path, "ppt/slides/slide1.xml").find(
                f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr"
            )
            self.assertIsNotNone(color)
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_rewrites_preset_white_text_fill(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving explicit PPTX preset white text fills are converted to darker concrete colors when they fail contrast on a light background.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "preset_white_case.pptx"
            output_path = Path(temp_dir) / "preset_white_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></p:bgPr></p:bg><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Preset Box"/><p:cNvSpPr/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:prstClr val="white" /></a:solidFill></a:rPr><a:t>Low contrast preset white text</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('prstClr val="white"', slide_xml)
            color = read_zip_xml(output_path, "ppt/slides/slide1.xml").find(
                f".//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr"
            )
            self.assertIsNotNone(color)
            self.assertGreaterEqual(_contrast_ratio(color.get("val"), "FFFFFF"), TARGET_CONTRAST_RATIO)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_injects_theme_dark_fill_for_title_without_explicit_color(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving title placeholders with no explicit slide fill still get a safe dark explicit color on light backgrounds.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "title_fallback_case.pptx"
            output_path = Path(temp_dir) / "title_fallback_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></p:bgPr></p:bg><p:spTree /></p:cSld>
                      <p:txStyles>
                        <p:titleStyle><a:lvl1pPr><a:defRPr><a:solidFill><a:srgbClr val="000000" /></a:solidFill></a:defRPr></a:lvl1pPr></p:titleStyle>
                      </p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}" type="obj">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="1" name="Title Placeholder"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody><a:bodyPr /><a:lstStyle><a:lvl1pPr><a:defRPr sz="2800" /></a:lvl1pPr></a:lstStyle><a:p><a:endParaRPr lang="en-US" /></a:p></p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"/><a:t>Normal Distribution</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('val="28324A"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_ignores_unrelated_text_fill_when_inferring_slide_background(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving a bright text fill elsewhere on the slide does not get mistaken for the slide background when title contrast is evaluated.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "background_poison_case.pptx"
            output_path = Path(temp_dir) / "background_poison_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></p:bgPr></p:bg><p:spTree /></p:cSld>
                      <p:txStyles>
                        <p:titleStyle><a:lvl1pPr><a:defRPr><a:solidFill><a:srgbClr val="000000" /></a:solidFill></a:defRPr></a:lvl1pPr></p:titleStyle>
                      </p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}" type="obj">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="1" name="Title Placeholder"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody><a:bodyPr /><a:lstStyle><a:lvl1pPr><a:defRPr sz="2800" /></a:lvl1pPr></a:lstStyle><a:p><a:endParaRPr lang="en-US" /></a:p></p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"/><a:t>Normal Distribution</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="11" name="Red Content"/><p:cNvSpPr/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="1800"><a:solidFill><a:srgbClr val="FF0000" /></a:solidFill></a:rPr><a:t>x = 5.5</a:t></a:r>
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('Normal Distribution', slide_xml)
            self.assertIn('val="28324A"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_fixes_unfilled_title_runs_even_when_one_word_is_explicitly_colored(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving mixed title shapes still inject darker fills into inherited/unfilled runs instead of skipping the whole title because one word already has a fill.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "mixed_title_case.pptx"
            output_path = Path(temp_dir) / "mixed_title_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></p:bgPr></p:bg><p:spTree /></p:cSld>
                      <p:txStyles>
                        <p:titleStyle><a:lvl1pPr><a:defRPr><a:solidFill><a:srgbClr val="000000" /></a:solidFill></a:defRPr></a:lvl1pPr></p:titleStyle>
                      </p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}" type="obj">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="1" name="Title Placeholder"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody><a:bodyPr /><a:lstStyle><a:lvl1pPr><a:defRPr sz="2800" /></a:lvl1pPr></a:lstStyle><a:p><a:endParaRPr lang="en-US" /></a:p></p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"/><a:t>What determines the </a:t></a:r>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"><a:solidFill><a:srgbClr val="FF0000" /></a:solidFill></a:rPr><a:t>position</a:t></a:r>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"/><a:t> of the distribution?</a:t></a:r>
                              <a:endParaRPr lang="en-US" sz="2800" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('val="28324A"', slide_xml)
            self.assertIn('val="B20000"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_fixes_unfilled_runs_in_mixed_non_placeholder_textbox(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving mixed non-placeholder text boxes also inject darker fills into unfilled runs while preserving explicit colored runs.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "mixed_textbox_case.pptx"
            output_path = Path(temp_dir) / "mixed_textbox_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Textbox"/><p:cNvSpPr txBox="1"/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"/><a:t>What determines the </a:t></a:r>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"><a:solidFill><a:srgbClr val="FF0000" /></a:solidFill></a:rPr><a:t>position</a:t></a:r>
                              <a:r><a:rPr lang="en-US" sz="2800" dirty="0"/><a:t> of the distribution?</a:t></a:r>
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('val="28324A"', slide_xml)
            self.assertIn('val="B20000"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_fixes_slide_number_placeholder_without_fill(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving slide-number placeholders with unfilled text get an explicit darker fill on light backgrounds.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "slide_number_case.pptx"
            output_path = Path(temp_dir) / "slide_number_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slideMasters/slideMaster1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldMaster xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF" /></a:solidFill></p:bgPr></p:bg><p:spTree /></p:cSld>
                      <p:txStyles>
                        <p:bodyStyle><a:lvl1pPr><a:defRPr><a:solidFill><a:srgbClr val="000000" /></a:solidFill></a:defRPr></a:lvl1pPr></p:bodyStyle>
                      </p:txStyles>
                    </p:sldMaster>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/slideLayout1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sldLayout xmlns:p="{P_NS}" xmlns:a="{A_NS}" type="obj">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="1" name="Slide Number Placeholder"/><p:cNvSpPr/><p:nvPr><p:ph type="sldNum" sz="quarter" idx="12"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody><a:bodyPr /><a:lstStyle /><a:p><a:fld id="{{TEST-FLD}}" type="slidenum"><a:rPr lang="en-US" smtClean="0"/><a:t>‹#›</a:t></a:fld><a:endParaRPr lang="en-US"/></a:p></p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sldLayout>""",
                )
                archive.writestr(
                    "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/_rels/slide1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
                    </Relationships>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Slide Number"/><p:cNvSpPr/><p:nvPr><p:ph type="sldNum" sz="quarter" idx="12"/></p:nvPr></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:fld id="{{FIELD-ID}}" type="slidenum"><a:rPr lang="en-US" smtClean="0"/><a:t>3</a:t></a:fld>
                              <a:endParaRPr lang="en-US" />
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('val="28324A"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_rewrites_explicit_bullet_color(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving explicit bullet colors are darkened when they fail contrast against a light background.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "bullet_color_case.pptx"
            output_path = Path(temp_dir) / "bullet_color_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Bullet Textbox"/><p:cNvSpPr txBox="1"/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:pPr marL="457200" indent="-355600"><a:buClr><a:srgbClr val="8EC400" /></a:buClr><a:buChar char="◉" /></a:pPr>
                              <a:r><a:rPr lang="en-US" sz="2000"><a:solidFill><a:srgbClr val="28324A" /></a:solidFill></a:rPr><a:t>What it is:</a:t></a:r>
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('val="8EC400"', slide_xml)
            self.assertIn('<a:buClr><a:srgbClr val="', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_handles_shape_fragments_with_extra_namespace_prefixes(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving PPTX contrast remediation still rewrites low-contrast text when a shape fragment contains extra namespace-prefixed Office metadata.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "namespace_fragment_case.pptx"
            output_path = Path(temp_dir) / "namespace_fragment_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:ns2="http://schemas.microsoft.com/office/drawing/2014/main">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr>
                            <p:cNvPr id="10" name="Textbox">
                              <a:extLst>
                                <a:ext uri="{{FF2B5EF4-FFF2-40B4-BE49-F238E27FC236}}">
                                  <ns2:creationId id="{{TEST-ID}}" />
                                </a:ext>
                              </a:extLst>
                            </p:cNvPr>
                            <p:cNvSpPr txBox="1"/>
                            <p:nvPr />
                          </p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:srgbClr val="00B0F0" /></a:solidFill></a:rPr><a:t>Actual Y = 400</a:t></a:r>
                              <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:srgbClr val="FF0000" /></a:solidFill></a:rPr><a:t> error</a:t></a:r>
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('val="00B0F0"', slide_xml)
            self.assertNotIn('val="FF0000"', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_single_office_contrast_script_rewrites_scheme_bullet_color(self) -> None:
        # Responsible for tooling/remediate_single_office_contrast.py and proving theme-based bullet colors are converted to darker concrete colors when the resolved theme color fails contrast.
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "bullet_scheme_case.pptx"
            output_path = Path(temp_dir) / "bullet_scheme_case_fixed.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "ppt/theme/theme1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <a:theme xmlns:a="{A_NS}" name="Test Theme">
                      <a:themeElements>
                        <a:clrScheme name="Test Scheme">
                          <a:dk1><a:srgbClr val="28324A"/></a:dk1>
                          <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
                          <a:accent4><a:srgbClr val="8EC400"/></a:accent4>
                        </a:clrScheme>
                      </a:themeElements>
                    </a:theme>""",
                )
                archive.writestr(
                    "ppt/slides/slide1.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                      <p:cSld><p:spTree>
                        <p:sp>
                          <p:nvSpPr><p:cNvPr id="10" name="Bullet Textbox"/><p:cNvSpPr txBox="1"/><p:nvPr /></p:nvSpPr>
                          <p:spPr />
                          <p:txBody>
                            <a:bodyPr />
                            <a:lstStyle />
                            <a:p>
                              <a:pPr marL="457200" indent="-355600"><a:buClr><a:schemeClr val="accent4" /></a:buClr><a:buChar char="◉" /></a:pPr>
                              <a:r><a:rPr lang="en-US" sz="2000"><a:solidFill><a:srgbClr val="28324A" /></a:solidFill></a:rPr><a:t>What it is:</a:t></a:r>
                            </a:p>
                          </p:txBody>
                        </p:sp>
                      </p:spTree></p:cSld>
                    </p:sld>""",
                )

            result = subprocess.run(
                [
                    sys.executable,
                    "tooling/remediate_single_office_contrast.py",
                    "--input",
                    str(input_path),
                    "--output",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('schemeClr val="accent4"', slide_xml)
            self.assertIn('<a:buClr><a:srgbClr val="', slide_xml)
            self.assertRegex(result.stdout, r'"contrast_updates":\s*[1-9]\d*')

    def test_remediate_item_can_resume_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "sample.docx"
            output_path = output_dir / "sample.docx"

            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body><wp:docPr id="1" name="Picture 1" /></w:body>
                    </w:document>""",
                )
            output_path.write_bytes(b"already-done")

            result = remediate_item(
                {
                    "saved_name": "sample.docx",
                    "original_name": "sample.docx",
                    "issues": [{"rule": "AlternativeText"}],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                None,
                resume_existing=True,
            )

            self.assertEqual(result["status"], "skipped_existing_output")
            self.assertEqual(output_path.read_bytes(), b"already-done")

    def test_remediate_item_records_file_error_instead_of_aborting(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            files_dir = Path(temp_dir) / "files"
            output_dir = Path(temp_dir) / "output"
            files_dir.mkdir()
            output_dir.mkdir()
            input_path = files_dir / "sample.docx"

            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
                )
                archive.writestr(
                    "word/styles.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:styles xmlns:w="{W_NS}">
                      <w:docDefaults><w:rPrDefault><w:rPr /></w:rPrDefault></w:docDefaults>
                    </w:styles>""",
                )
                archive.writestr(
                    "word/document.xml",
                    f"""<?xml version="1.0" encoding="UTF-8"?>
                    <w:document xmlns:w="{W_NS}" xmlns:wp="{WP_NS}">
                      <w:body>
                        <w:p><w:r><w:t>Chart of quiz scores over study time.</w:t></w:r></w:p>
                        <w:p><w:r><w:drawing><wp:docPr id="1" name="Picture 1" /></w:drawing></w:r></w:p>
                      </w:body>
                    </w:document>""",
                )

            def failing_refiner(file_type: str, original_name: str, embedded_index: int, fallback: str, context: str) -> str:
                raise RuntimeError("deepseek timeout")

            result = remediate_item(
                {
                    "saved_name": "sample.docx",
                    "original_name": "sample.docx",
                    "issues": [{"rule": "AlternativeText"}],
                },
                files_dir,
                output_dir,
                "en-US",
                False,
                failing_refiner,
            )

            self.assertEqual(result["status"], "file_error")
            self.assertIn("deepseek timeout", result["error"])
            self.assertFalse((output_dir / "sample.docx").exists())


if __name__ == "__main__":
    unittest.main()
