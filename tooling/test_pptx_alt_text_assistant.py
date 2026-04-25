#!/usr/bin/env python3
# Purpose: test tooling/remediation/pptx_alt_text_assistant.py against PPTX object types that PowerPoint Accessibility Assistant flags for missing alt text.

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from tooling.ally_accessibility_remediate import A_NS, CORE_PROPS_NS, DC_NS, P_NS, remediate_pptx
from tooling.remediation.pptx_alt_text_assistant import apply_cnvpr_descr_updates, set_ppt_assistant_aligned_alt_text

R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def read_zip_xml(path: Path, member: str) -> ET.Element:
    with zipfile.ZipFile(path, "r") as archive:
        return ET.fromstring(archive.read(member))


def descr_at(root: ET.Element, xpath: str) -> str | None:
    node = root.find(xpath)
    if node is None:
        raise AssertionError(f"Missing node for xpath: {xpath}")
    return node.get("descr")


class PptxAltTextAssistantTests(unittest.TestCase):
    # Responsible for tooling/remediation/pptx_alt_text_assistant.py and aligning scripted alt-text assignment with PowerPoint Accessibility Assistant object classes.

    def test_set_ppt_assistant_aligned_alt_text_targets_visual_objects_but_skips_text_and_placeholders(self) -> None:
        root = ET.fromstring(
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
              <p:cSld>
                <p:spTree>
                  <p:pic>
                    <p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr>
                  </p:pic>
                  <p:graphicFrame>
                    <p:nvGraphicFramePr><p:cNvPr id="2" name="Chart 1" /></p:nvGraphicFramePr>
                    <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart" /></a:graphic>
                  </p:graphicFrame>
                  <p:cxnSp>
                    <p:nvCxnSpPr><p:cNvPr id="3" name="Straight Arrow Connector 1" /></p:nvCxnSpPr>
                  </p:cxnSp>
                  <p:grpSp>
                    <p:nvGrpSpPr><p:cNvPr id="4" name="Group 1" /></p:nvGrpSpPr>
                  </p:grpSp>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="5" name="Rectangle 1" /><p:cNvSpPr /><p:nvPr /></p:nvSpPr>
                    <p:spPr><a:prstGeom prst="rect" /></p:spPr>
                  </p:sp>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="6" name="Textbox 1" /><p:cNvSpPr txBox="1" /><p:nvPr /></p:nvSpPr>
                    <p:txBody><a:p><a:r><a:t>Visible text</a:t></a:r></a:p></p:txBody>
                  </p:sp>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="7" name="Title 1" /><p:cNvSpPr /><p:nvPr><p:ph type="title" /></p:nvPr></p:nvSpPr>
                    <p:txBody><a:p><a:r><a:t>Slide Title</a:t></a:r></a:p></p:txBody>
                  </p:sp>
                </p:spTree>
              </p:cSld>
            </p:sld>"""
        )

        changed = set_ppt_assistant_aligned_alt_text(root, "sample_deck.pptx")

        self.assertEqual(changed, 5)
        self.assertTrue(descr_at(root, f".//{{{P_NS}}}pic/{{{P_NS}}}nvPicPr/{{{P_NS}}}cNvPr"))
        self.assertTrue(descr_at(root, f".//{{{P_NS}}}graphicFrame/{{{P_NS}}}nvGraphicFramePr/{{{P_NS}}}cNvPr"))
        self.assertTrue(descr_at(root, f".//{{{P_NS}}}cxnSp/{{{P_NS}}}nvCxnSpPr/{{{P_NS}}}cNvPr"))
        self.assertTrue(descr_at(root, f".//{{{P_NS}}}grpSp/{{{P_NS}}}nvGrpSpPr/{{{P_NS}}}cNvPr"))
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}sp[1]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"),
            "Decorative rectangle shape from 'sample deck'.",
        )
        self.assertIsNone(descr_at(root, f".//{{{P_NS}}}sp[2]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"))
        self.assertIsNone(descr_at(root, f".//{{{P_NS}}}sp[3]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"))

    def test_remediate_pptx_adds_alt_text_for_assistant_aligned_object_classes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.pptx"
            output_path = Path(temp_dir) / "output.pptx"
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
                      <p:cSld>
                        <p:spTree>
                          <p:pic><p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr></p:pic>
                          <p:graphicFrame>
                            <p:nvGraphicFramePr><p:cNvPr id="2" name="Chart 1" /></p:nvGraphicFramePr>
                            <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart" /></a:graphic>
                          </p:graphicFrame>
                          <p:cxnSp><p:nvCxnSpPr><p:cNvPr id="3" name="Straight Arrow Connector 1" /></p:nvCxnSpPr></p:cxnSp>
                          <p:grpSp><p:nvGrpSpPr><p:cNvPr id="4" name="Group 1" /></p:nvGrpSpPr></p:grpSp>
                          <p:sp>
                            <p:nvSpPr><p:cNvPr id="5" name="Rectangle 1" /><p:cNvSpPr /><p:nvPr /></p:nvSpPr>
                            <p:spPr><a:prstGeom prst="rect" /></p:spPr>
                          </p:sp>
                          <p:sp>
                            <p:nvSpPr><p:cNvPr id="6" name="Textbox 1" /><p:cNvSpPr txBox="1" /><p:nvPr /></p:nvSpPr>
                            <p:txBody><a:p><a:r><a:t>Visible text</a:t></a:r></a:p></p:txBody>
                          </p:sp>
                        </p:spTree>
                      </p:cSld>
                    </p:sld>""",
                )

            result = remediate_pptx(
                input_path,
                output_path,
                "en-US",
                "sample_deck.pptx",
                {"AlternativeText"},
            )

            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            self.assertEqual(result["image_descriptions_added"], 5)
            self.assertTrue(descr_at(slide_root, f".//{{{P_NS}}}pic/{{{P_NS}}}nvPicPr/{{{P_NS}}}cNvPr"))
            self.assertTrue(descr_at(slide_root, f".//{{{P_NS}}}graphicFrame/{{{P_NS}}}nvGraphicFramePr/{{{P_NS}}}cNvPr"))
            self.assertTrue(descr_at(slide_root, f".//{{{P_NS}}}cxnSp/{{{P_NS}}}nvCxnSpPr/{{{P_NS}}}cNvPr"))
            self.assertTrue(descr_at(slide_root, f".//{{{P_NS}}}grpSp/{{{P_NS}}}nvGrpSpPr/{{{P_NS}}}cNvPr"))
            self.assertTrue(descr_at(slide_root, f".//{{{P_NS}}}sp[1]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"))
            self.assertIsNone(descr_at(slide_root, f".//{{{P_NS}}}sp[2]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"))

    def test_set_ppt_assistant_aligned_alt_text_uses_visual_describer_for_pictures_and_charts(self) -> None:
        root = ET.fromstring(
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}">
              <p:cSld>
                <p:spTree>
                  <p:pic>
                    <p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr>
                    <p:blipFill><a:blip r:embed="rId1" /></p:blipFill>
                  </p:pic>
                  <p:graphicFrame>
                    <p:nvGraphicFramePr><p:cNvPr id="2" name="Chart 1" /></p:nvGraphicFramePr>
                    <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart" /></a:graphic>
                  </p:graphicFrame>
                  <p:cxnSp>
                    <p:nvCxnSpPr><p:cNvPr id="3" name="Straight Arrow Connector 1" /></p:nvCxnSpPr>
                  </p:cxnSp>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="4" name="Title 1" /><p:cNvSpPr /><p:nvPr><p:ph type="title" /></p:nvPr></p:nvSpPr>
                    <p:txBody><a:p><a:r><a:t>Distribution Review</a:t></a:r></a:p></p:txBody>
                  </p:sp>
                </p:spTree>
              </p:cSld>
            </p:sld>"""
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            picture_path = Path(temp_dir) / "image.png"
            chart_preview_path = Path(temp_dir) / "slide-preview.png"
            picture_path.write_bytes(b"fake-image")
            chart_preview_path.write_bytes(b"fake-preview")
            captured: list[tuple[Path, str]] = []

            def describe(path: Path, prompt: str) -> str:
                captured.append((path, prompt))
                if path == picture_path:
                    return "Microscope photo used in the lecture slide."
                if path == chart_preview_path:
                    return "Chart comparing spread across score distributions."
                raise AssertionError(f"Unexpected path: {path}")

            changed = set_ppt_assistant_aligned_alt_text(
                root,
                "sample_deck.pptx",
                image_describer=describe,
                picture_assets={"rId1": picture_path},
                slide_preview_path=chart_preview_path,
            )

        self.assertEqual(changed, 3)
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}pic/{{{P_NS}}}nvPicPr/{{{P_NS}}}cNvPr"),
            "Microscope photo used in the lecture slide.",
        )
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}graphicFrame/{{{P_NS}}}nvGraphicFramePr/{{{P_NS}}}cNvPr"),
            "Chart comparing spread across score distributions.",
        )
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}cxnSp/{{{P_NS}}}nvCxnSpPr/{{{P_NS}}}cNvPr"),
            "Connector shape from 'sample deck'.",
        )
        self.assertEqual(len(captured), 2)
        self.assertEqual(captured[0][0], picture_path)
        self.assertIn("Distribution Review", captured[0][1])
        self.assertEqual(captured[1][0], chart_preview_path)
        self.assertIn("Focus on the chart", captured[1][1])

    def test_set_ppt_assistant_aligned_alt_text_falls_back_when_visual_describer_errors(self) -> None:
        root = ET.fromstring(
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}">
              <p:cSld>
                <p:spTree>
                  <p:pic>
                    <p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr>
                    <p:blipFill><a:blip r:embed="rId1" /></p:blipFill>
                  </p:pic>
                </p:spTree>
              </p:cSld>
            </p:sld>"""
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            picture_path = Path(temp_dir) / "image.png"
            picture_path.write_bytes(b"fake-image")

            def failing_describer(path: Path, prompt: str) -> str:
                raise RuntimeError("invalid API key")

            changed = set_ppt_assistant_aligned_alt_text(
                root,
                "sample_deck.pptx",
                image_describer=failing_describer,
                picture_assets={"rId1": picture_path},
            )

        self.assertEqual(changed, 1)
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}pic/{{{P_NS}}}nvPicPr/{{{P_NS}}}cNvPr"),
            "Image 1 from 'sample deck'.",
        )

    def test_plan_ppt_assistant_aligned_alt_text_updates_targets_dense_diagram_text_shapes(self) -> None:
        root = ET.fromstring(
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
              <p:cSld>
                <p:spTree>
                  <p:pic><p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr></p:pic>
                  <p:pic><p:nvPicPr><p:cNvPr id="2" name="Picture 2" /></p:nvPicPr></p:pic>
                  <p:cxnSp><p:nvCxnSpPr><p:cNvPr id="3" name="Connector 1" /></p:nvCxnSpPr></p:cxnSp>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="4" name="Rectangle 4" /><p:cNvSpPr /><p:nvPr /></p:nvSpPr>
                    <p:spPr><a:prstGeom prst="rect" /></p:spPr>
                    <p:txBody><a:p><a:r><a:t>Normal Distribution</a:t></a:r></a:p></p:txBody>
                  </p:sp>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="5" name="TextBox 5" /><p:cNvSpPr /><p:nvPr /></p:nvSpPr>
                    <p:txBody><a:p><a:r><a:t>Class mean</a:t></a:r></a:p></p:txBody>
                  </p:sp>
                </p:spTree>
              </p:cSld>
            </p:sld>"""
        )

        changed = set_ppt_assistant_aligned_alt_text(root, "sample_deck.pptx")

        self.assertEqual(changed, 5)
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}sp[1]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"),
            "Diagram label: Normal Distribution.",
        )
        self.assertEqual(
            descr_at(root, f".//{{{P_NS}}}sp[2]/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"),
            "Diagram label: Class mean.",
        )

    def test_plan_ppt_assistant_aligned_alt_text_updates_skips_ordinary_text_shapes(self) -> None:
        root = ET.fromstring(
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
              <p:cSld>
                <p:spTree>
                  <p:pic><p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr></p:pic>
                  <p:sp>
                    <p:nvSpPr><p:cNvPr id="2" name="TextBox 2" /><p:cNvSpPr /><p:nvPr /></p:nvSpPr>
                    <p:txBody><a:p><a:r><a:t>Ordinary lecture note text.</a:t></a:r></a:p></p:txBody>
                  </p:sp>
                </p:spTree>
              </p:cSld>
            </p:sld>"""
        )

        changed = set_ppt_assistant_aligned_alt_text(root, "sample_deck.pptx")

        self.assertEqual(changed, 1)
        self.assertIsNone(descr_at(root, f".//{{{P_NS}}}sp/{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr"))

    def test_apply_cnvpr_descr_updates_preserves_original_xml_shape(self) -> None:
        original_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" customAttr="keep-me">
          <p:cSld>
            <p:spTree>
              <p:pic>
                <p:nvPicPr>
                  <p:cNvPr id="1" name="Picture 1"/>
                </p:nvPicPr>
              </p:pic>
            </p:spTree>
          </p:cSld>
        </p:sld>"""

        updated_xml, changed = apply_cnvpr_descr_updates(
            original_xml,
            [("1", "Accessible image summary.")],
        )

        self.assertEqual(changed, 1)
        self.assertIn('customAttr="keep-me"', updated_xml)
        self.assertIn('name="Picture 1" descr="Accessible image summary."', updated_xml)
        self.assertNotIn("ns0", updated_xml)

    def test_remediate_pptx_alt_text_preserves_custom_slide_attributes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.pptx"
            output_path = Path(temp_dir) / "output.pptx"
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
                    <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" customAttr="keep-me">
                      <p:cSld>
                        <p:spTree>
                          <p:pic><p:nvPicPr><p:cNvPr id="1" name="Picture 1" /></p:nvPicPr></p:pic>
                        </p:spTree>
                      </p:cSld>
                    </p:sld>""",
                )

            remediate_pptx(
                input_path,
                output_path,
                "en-US",
                "sample_deck.pptx",
                {"AlternativeText"},
            )

            with zipfile.ZipFile(output_path, "r") as archive:
                slide_xml = archive.read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('customAttr="keep-me"', slide_xml)
            self.assertIn('descr="Image 1 from &apos;sample deck&apos;."', slide_xml)
            self.assertNotIn("ns0", slide_xml)


if __name__ == "__main__":
    unittest.main()
