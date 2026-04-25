#!/usr/bin/env python3
# Purpose: test tooling/remediation/office_package_validation.py for safe Office zip rewrites and structural validation helpers used by remediation modules.

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from tooling.remediation.office_package_validation import rewrite_zip_member_bytes, validate_xml_member_text


class OfficePackageValidationTests(unittest.TestCase):
    # Responsible for tooling/remediation/office_package_validation.py and verifying shared zip/xml validation behavior for Office remediation paths.

    def test_rewrite_zip_member_bytes_preserves_unmodified_members(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.pptx"
            output_path = Path(temp_dir) / "output.pptx"
            with zipfile.ZipFile(input_path, "w") as archive:
                archive.writestr("ppt/slides/slide1.xml", "<root>before</root>")
                archive.writestr("ppt/media/image1.png", b"\x89PNG\r\n")

            rewrite_zip_member_bytes(
                input_path,
                output_path,
                {"ppt/slides/slide1.xml": b"<root>after</root>"},
            )

            with zipfile.ZipFile(output_path, "r") as archive:
                self.assertEqual(archive.read("ppt/slides/slide1.xml"), b"<root>after</root>")
                self.assertEqual(archive.read("ppt/media/image1.png"), b"\x89PNG\r\n")

    def test_validate_xml_member_text_rejects_invalid_xml(self) -> None:
        with self.assertRaisesRegex(ValueError, "slide1.xml"):
            validate_xml_member_text("ppt/slides/slide1.xml", "<root>")


if __name__ == "__main__":
    unittest.main()
