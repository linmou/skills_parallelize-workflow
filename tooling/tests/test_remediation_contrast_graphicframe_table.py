#!/usr/bin/env python3
# Purpose: test tooling/remediation/remediation_contrast.py against PPTX graphicFrame table-text misses identified from PowerPoint fallback traces.

from __future__ import annotations

import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


stub_module = types.ModuleType("tooling.remediation.remediation_headings_sequential")


def _unexpected_headings_sequential_call(*args: object, **kwargs: object) -> object:
    raise AssertionError("HeadingsSequential should not be loaded while testing PPTX contrast remediation.")


stub_module.remediate_docx_headings_sequential = _unexpected_headings_sequential_call
sys.modules.setdefault("tooling.remediation.remediation_headings_sequential", stub_module)


from tooling.remediation import remediation_contrast


A_NS = remediation_contrast.A_NS
CORE_PROPS_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NS = "http://purl.org/dc/elements/1.1/"
P_NS = remediation_contrast.P_NS
TARGET_CONTRAST_RATIO = remediation_contrast.TARGET_CONTRAST_RATIO


def read_zip_xml(path: Path, member: str) -> ET.Element:
    with zipfile.ZipFile(path, "r") as archive:
        return ET.fromstring(archive.read(member))


class RemediationContrastGraphicFrameTableTests(unittest.TestCase):
    # Responsible for tooling/remediation/remediation_contrast.py and detecting contrast misses in PPTX table text nested under graphicFrame objects.

    def test_rewrites_graphicframe_table_text_against_local_cell_fill(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "graphicframe_table_fill_case.pptx"
            output_path = Path(temp_dir) / "graphicframe_table_fill_case_fixed.pptx"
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
                          <a:accent1><a:srgbClr val="D9EAD3"/></a:accent1>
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
                    "ppt/slideMasters/_rels/slideMaster1.xml.rels",
                    """<?xml version="1.0" encoding="UTF-8"?>
                    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
                    </Relationships>""",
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
                      <p:cSld>
                        <p:bg><p:bgPr><a:solidFill><a:srgbClr val="000000" /></a:solidFill></p:bgPr></p:bg>
                        <p:spTree>
                          <p:graphicFrame>
                            <p:nvGraphicFramePr>
                              <p:cNvPr id="10" name="Table 1" />
                              <p:cNvGraphicFramePr />
                              <p:nvPr />
                            </p:nvGraphicFramePr>
                            <p:xfrm>
                              <a:off x="0" y="0" />
                              <a:ext cx="5486400" cy="685800" />
                            </p:xfrm>
                            <a:graphic>
                              <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">
                                <a:tbl>
                                  <a:tblPr firstRow="1" bandRow="1" />
                                  <a:tblGrid><a:gridCol w="2743200" /></a:tblGrid>
                                  <a:tr h="342900">
                                    <a:tc>
                                      <a:txBody>
                                        <a:bodyPr />
                                        <a:lstStyle />
                                        <a:p>
                                          <a:r><a:rPr lang="en-US" sz="2800"><a:solidFill><a:schemeClr val="bg1" /></a:solidFill></a:rPr><a:t>Score intervals</a:t></a:r>
                                          <a:endParaRPr lang="en-US" sz="2800" />
                                        </a:p>
                                      </a:txBody>
                                      <a:tcPr><a:solidFill><a:schemeClr val="accent1" /></a:solidFill></a:tcPr>
                                    </a:tc>
                                  </a:tr>
                                </a:tbl>
                              </a:graphicData>
                            </a:graphic>
                          </p:graphicFrame>
                        </p:spTree>
                      </p:cSld>
                    </p:sld>""",
                )
            original_bytes = input_path.read_bytes()

            result = remediation_contrast.remediate_pptx_contrast(input_path, output_path)

            self.assertTrue(output_path.exists())
            self.assertEqual(input_path.read_bytes(), original_bytes)
            self.assertGreaterEqual(result["changes"]["contrast_updates"], 1)
            slide_xml = zipfile.ZipFile(output_path, "r").read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertNotIn('schemeClr val="bg1"', slide_xml)
            color = read_zip_xml(output_path, "ppt/slides/slide1.xml").find(
                f".//{{{A_NS}}}tbl//{{{A_NS}}}rPr/{{{A_NS}}}solidFill/{{{A_NS}}}srgbClr"
            )
            self.assertIsNotNone(color)
            self.assertGreaterEqual(remediation_contrast.contrast_ratio(color.get("val"), "D9EAD3"), TARGET_CONTRAST_RATIO)


if __name__ == "__main__":
    unittest.main()
