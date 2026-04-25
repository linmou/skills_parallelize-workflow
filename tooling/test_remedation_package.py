#!/usr/bin/env python3
# Purpose: test tooling/remediation package exports so remediation and issue-finding code can cooperate through one canonical import boundary.

from __future__ import annotations

import importlib
import unittest


class RemedationPackageTests(unittest.TestCase):
    # Responsible for tooling/remediation and verifying the package exposes a single integration boundary for remediation logic.

    def test_correctly_spelled_package_exports_same_boundary(self) -> None:
        from tooling import remediation

        self.assertTrue(callable(remediation.remediate_item))
        self.assertTrue(callable(remediation.remediate_docx))
        self.assertTrue(callable(remediation.remediate_pptx))
        self.assertTrue(callable(remediation.remediate_image))
        self.assertTrue(callable(remediation.targeted_rules_for_item))
        self.assertIn("Contrast", remediation.RULE_MODULES)
        self.assertIn("AlternativeText", remediation.RULE_MODULES)
        self.assertTrue(callable(remediation.remediation_contrast.apply_issue))
        self.assertTrue(callable(remediation.remediation_alternative_text.apply_issue))
        self.assertTrue(callable(remediation.ensure_office_availability))
        self.assertTrue(callable(remediation.ensure_office_content_preservation))

    def test_legacy_misspelled_package_alias_is_removed(self) -> None:
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("tooling.remedation")


if __name__ == "__main__":
    unittest.main()
