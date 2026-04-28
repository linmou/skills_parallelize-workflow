#!/usr/bin/env python3
# Purpose: test tooling/remediation/pptx_alt_text_assistant.py and remediation_alternative_text.py for PPTX title/content text shapes and notes-slide placeholders that should receive alt text.

from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parents[2]
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
CORE_PROPS_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NS = "http://purl.org/dc/elements/1.1/"


def _load_module(name: str, relative_path: str):
    module_path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module spec for {name} from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_remediation_alternative_text_module():
    if "tooling" not in sys.modules:
        tooling_pkg = types.ModuleType("tooling")
        tooling_pkg.__path__ = [str(REPO_ROOT / "tooling")]
        sys.modules["tooling"] = tooling_pkg
    remediation_pkg = types.ModuleType("tooling.remediation")
    remediation_pkg.__path__ = [str(REPO_ROOT / "tooling" / "remediation")]
    sys.modules["tooling.remediation"] = remediation_pkg

    _load_module("tooling.remediation.office_package_validation", "tooling/remediation/office_package_validation.py")
    _load_module("tooling.remediation.office_availability_gate", "tooling/remediation/office_availability_gate.py")
    _load_module("tooling.remediation.office_content_preservation_gate", "tooling/remediation/office_content_preservation_gate.py")
    _load_module("tooling.remediation.remediation_llm", "tooling/remediation/remediation_llm.py")
    _load_module("tooling.remediation.remediation_quality", "tooling/remediation/remediation_quality.py")
    _load_module("tooling.remediation.remediation_shared", "tooling/remediation/remediation_shared.py")
    _load_module("tooling.remediation.pptx_alt_text_assistant", "tooling/remediation/pptx_alt_text_assistant.py")
    return _load_module("tooling.remediation.remediation_alternative_text", "tooling/remediation/remediation_alternative_text.py")


def read_zip_xml(path: Path, member: str) -> ET.Element:
    with zipfile.ZipFile(path, "r") as archive:
        return ET.fromstring(archive.read(member))


class PptxAltTextTextShapesTests(unittest.TestCase):
    # Responsible for tooling/remediation/pptx_alt_text_assistant.py and remediation_alternative_text.py when PPTX text placeholders or notes-slide image placeholders lack descr attributes.

    def test_adds_descriptions_to_text_placeholders_without_touching_existing_descr(self) -> None:
        remediation_alternative_text = load_remediation_alternative_text_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "deck.pptx"
            output_path = Path(temp_dir) / "out.pptx"
            self._write_text_shapes_pptx(input_path)

            changes = remediation_alternative_text.remediate_pptx_alternative_text(
                input_path,
                output_path,
                "deck.pptx",
                llm_refiner=None,
                image_describer=None,
            )

            slide_root = read_zip_xml(output_path, "ppt/slides/slide1.xml")
            title_node = slide_root.find(f".//{{{P_NS}}}cNvPr[@id='2']")
            content_node = slide_root.find(f".//{{{P_NS}}}cNvPr[@id='3']")
            stable_node = slide_root.find(f".//{{{P_NS}}}cNvPr[@id='4']")

            self.assertEqual(changes["changes"]["image_descriptions_added"], 2)
            assert title_node is not None
            assert content_node is not None
            assert stable_node is not None
            self.assertEqual(title_node.get("descr"), "Slide title: Measures of Central Tendency.")
            self.assertEqual(content_node.get("descr"), "Slide content: Mean, median, and mode practice questions.")
            self.assertEqual(stable_node.get("descr"), "Keep existing alt")

    def test_adds_description_to_notes_slide_image_placeholder(self) -> None:
        remediation_alternative_text = load_remediation_alternative_text_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "deck.pptx"
            output_path = Path(temp_dir) / "out.pptx"
            self._write_notes_slide_pptx(input_path)

            changes = remediation_alternative_text.remediate_pptx_alternative_text(
                input_path,
                output_path,
                "deck.pptx",
                llm_refiner=None,
                image_describer=None,
            )

            notes_root = read_zip_xml(output_path, "ppt/notesSlides/notesSlide1.xml")
            c_nv_pr = notes_root.find(f".//{{{P_NS}}}cNvPr[@id='9']")

            self.assertEqual(changes["changes"]["image_descriptions_added"], 1)
            assert c_nv_pr is not None
            self.assertEqual(c_nv_pr.get("descr"), "Speaker notes slide preview from 'deck'.")

    @staticmethod
    def _write_text_shapes_pptx(output_path: Path) -> None:
        with zipfile.ZipFile(output_path, "w") as archive:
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
                      <p:nvSpPr>
                        <p:cNvPr id="2" name="Title 1" />
                        <p:nvPr><p:ph type="title" /></p:nvPr>
                      </p:nvSpPr>
                      <p:txBody><a:bodyPr /><a:lstStyle /><a:p><a:r><a:t>Measures of Central Tendency</a:t></a:r></a:p></p:txBody>
                    </p:sp>
                    <p:sp>
                      <p:nvSpPr>
                        <p:cNvPr id="3" name="Content Placeholder 2" />
                        <p:nvPr><p:ph type="body" /></p:nvPr>
                      </p:nvSpPr>
                      <p:txBody><a:bodyPr /><a:lstStyle /><a:p><a:r><a:t>Mean, median, and mode practice questions.</a:t></a:r></a:p></p:txBody>
                    </p:sp>
                    <p:sp>
                      <p:nvSpPr>
                        <p:cNvPr id="4" name="TextBox 3" descr="Keep existing alt" />
                      </p:nvSpPr>
                      <p:txBody><a:bodyPr /><a:lstStyle /><a:p><a:r><a:t>Existing text box</a:t></a:r></a:p></p:txBody>
                    </p:sp>
                  </p:spTree></p:cSld>
                </p:sld>""",
            )

    @staticmethod
    def _write_notes_slide_pptx(output_path: Path) -> None:
        with zipfile.ZipFile(output_path, "w") as archive:
            archive.writestr(
                "docProps/core.xml",
                f"""<?xml version="1.0" encoding="UTF-8"?>
                <cp:coreProperties xmlns:cp="{CORE_PROPS_NS}" xmlns:dc="{DC_NS}"></cp:coreProperties>""",
            )
            archive.writestr(
                "ppt/slides/slide1.xml",
                f"""<?xml version="1.0" encoding="UTF-8"?>
                <p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                  <p:cSld><p:spTree>
                    <p:sp>
                      <p:nvSpPr><p:cNvPr id="1" name="Title" descr="Keep existing alt" /></p:nvSpPr>
                      <p:txBody><a:bodyPr /><a:lstStyle /><a:p><a:r><a:t>Notes companion slide</a:t></a:r></a:p></p:txBody>
                    </p:sp>
                  </p:spTree></p:cSld>
                </p:sld>""",
            )
            archive.writestr(
                "ppt/notesSlides/notesSlide1.xml",
                f"""<?xml version="1.0" encoding="UTF-8"?>
                <p:notes xmlns:p="{P_NS}" xmlns:a="{A_NS}">
                  <p:cSld><p:spTree>
                    <p:sp>
                      <p:nvSpPr>
                        <p:cNvPr id="9" name="Notes Placeholder 1" />
                        <p:nvPr><p:ph type="sldImg" /></p:nvPr>
                      </p:nvSpPr>
                      <p:txBody><a:bodyPr /><a:lstStyle /><a:p><a:r><a:t>Instructor notes preview</a:t></a:r></a:p></p:txBody>
                    </p:sp>
                  </p:spTree></p:cSld>
                </p:notes>""",
            )


if __name__ == "__main__":
    unittest.main()
