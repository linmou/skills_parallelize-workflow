#!/usr/bin/env python3
# Purpose: test tooling/remediation/remediation_contrast.py for PPTX table-cell text runs that inherit low-contrast fills implicitly and need injected dark text.

from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def load_remediation_contrast_module():
    if "tooling" not in sys.modules:
        tooling_pkg = types.ModuleType("tooling")
        tooling_pkg.__path__ = [str(REPO_ROOT / "tooling")]
        sys.modules["tooling"] = tooling_pkg
    remediation_pkg = types.ModuleType("tooling.remediation")
    remediation_pkg.__path__ = [str(REPO_ROOT / "tooling" / "remediation")]
    sys.modules["tooling.remediation"] = remediation_pkg

    def load(name: str, relative_path: str):
        module_path = REPO_ROOT / relative_path
        spec = importlib.util.spec_from_file_location(name, module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load module spec for {name} from {module_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    load("tooling.remediation.office_package_validation", "tooling/remediation/office_package_validation.py")
    load("tooling.remediation.office_availability_gate", "tooling/remediation/office_availability_gate.py")
    load("tooling.remediation.office_content_preservation_gate", "tooling/remediation/office_content_preservation_gate.py")
    load("tooling.remediation.remediation_quality", "tooling/remediation/remediation_quality.py")
    return load("tooling.remediation.remediation_contrast", "tooling/remediation/remediation_contrast.py")


class RemediationContrastTableMissingFillTests(unittest.TestCase):
    # Responsible for tooling/remediation/remediation_contrast.py and the missing-fill table-cell contrast seam in PPTX critical-value tables.

    def test_injects_dark_text_for_table_cells_with_light_fill_and_no_explicit_run_color(self) -> None:
        remediation_contrast = load_remediation_contrast_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "table_missing_fill_input.pptx"
            output_path = Path(temp_dir) / "table_missing_fill_output.pptx"
            self._write_minimal_pptx(input_path)

            result = remediation_contrast.remediate_pptx_contrast(input_path, output_path)

            self.assertGreater(result["changes"]["contrast_updates"], 0)
            with zipfile.ZipFile(output_path) as archive:
                slide_xml = archive.read("ppt/slides/slide1.xml").decode("utf-8")
            self.assertIn('<a:t>99%</a:t>', slide_xml)
            self.assertIn('<a:t>0.01</a:t>', slide_xml)
            self.assertIn('<a:rPr lang="en-US" sz="900"><a:solidFill><a:srgbClr val="000000" /></a:solidFill></a:rPr><a:t>99%</a:t>', slide_xml)
            self.assertIn('<a:rPr lang="en-US" sz="900"><a:solidFill><a:srgbClr val="000000" /></a:solidFill></a:rPr><a:t>0.01</a:t>', slide_xml)
            explicit_match = (
                '<a:rPr lang="en-US" sz="900" b="1">'
                '<a:solidFill><a:srgbClr val="454062" /></a:solidFill>'
                '<a:highlight><a:srgbClr val="F28698"/></a:highlight>'
                '</a:rPr><a:t>±2.576</a:t>'
            )
            self.assertNotIn(explicit_match, slide_xml)
            explicit_darkened = next(
                snippet
                for snippet in slide_xml.split("<a:r>")
                if "±2.576" in snippet
            )
            darkened_fill = explicit_darkened.split('<a:srgbClr val="', 1)[1].split('"', 1)[0]
            self.assertGreaterEqual(remediation_contrast.contrast_ratio(darkened_fill, "F28698"), remediation_contrast.TARGET_CONTRAST_RATIO)

    @staticmethod
    def _write_minimal_pptx(output_path: Path) -> None:
        content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
  <Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
</Types>
"""
        package_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>
"""
        presentation_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
</p:presentation>
"""
        presentation_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>
</Relationships>
"""
        theme_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Theme">
  <a:themeElements>
    <a:clrScheme name="Custom">
      <a:dk1><a:srgbClr val="000000"/></a:dk1>
      <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
      <a:accent1><a:srgbClr val="7A1630"/></a:accent1>
    </a:clrScheme>
  </a:themeElements>
</a:theme>
"""
        slide_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      <p:graphicFrame>
        <p:nvGraphicFramePr>
          <p:cNvPr id="2" name="Table 1"/>
          <p:cNvGraphicFramePr/>
          <p:nvPr/>
        </p:nvGraphicFramePr>
        <p:xfrm><a:off x="0" y="0"/><a:ext cx="100" cy="100"/></p:xfrm>
        <a:graphic>
          <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">
            <a:tbl>
              <a:tblPr firstRow="1"/>
              <a:tblGrid><a:gridCol w="1000"/><a:gridCol w="1000"/><a:gridCol w="1000"/></a:tblGrid>
              <a:tr h="370840">
                <a:tc>
                  <a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="900"/><a:t>99%</a:t></a:r></a:p></a:txBody>
                  <a:tcPr><a:solidFill><a:schemeClr val="accent1"><a:lumMod val="20000"/><a:lumOff val="80000"/></a:schemeClr></a:solidFill></a:tcPr>
                </a:tc>
                <a:tc>
                  <a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="900"/><a:t>0.01</a:t></a:r></a:p></a:txBody>
                  <a:tcPr><a:solidFill><a:schemeClr val="accent1"><a:lumMod val="20000"/><a:lumOff val="80000"/></a:schemeClr></a:solidFill></a:tcPr>
                </a:tc>
                <a:tc>
                  <a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="900" b="1"><a:solidFill><a:srgbClr val="454062" /></a:solidFill><a:highlight><a:srgbClr val="F28698"/></a:highlight></a:rPr><a:t>±2.576</a:t></a:r></a:p></a:txBody>
                  <a:tcPr><a:solidFill><a:schemeClr val="accent1"><a:lumMod val="20000"/><a:lumOff val="80000"/></a:schemeClr></a:solidFill></a:tcPr>
                </a:tc>
              </a:tr>
            </a:tbl>
          </a:graphicData>
        </a:graphic>
      </p:graphicFrame>
    </p:spTree>
  </p:cSld>
</p:sld>
"""
        with zipfile.ZipFile(output_path, "w") as archive:
            archive.writestr("[Content_Types].xml", content_types)
            archive.writestr("_rels/.rels", package_rels)
            archive.writestr("ppt/presentation.xml", presentation_xml)
            archive.writestr("ppt/_rels/presentation.xml.rels", presentation_rels)
            archive.writestr("ppt/theme/theme1.xml", theme_xml)
            archive.writestr("ppt/slides/slide1.xml", slide_xml)


if __name__ == "__main__":
    unittest.main()
