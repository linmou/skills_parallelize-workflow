Intent: record the specific DOCX packaging mistakes that caused Ally/Canvas uploads to fail with "This document cannot be opened", and define the minimum rules future remediation work must follow.

Date: 2026-04-19

# DOCX Openability Instructions

## Problem

Some remediated `.docx` files uploaded to Ally/Canvas showed:

- `Accessibility score: 0 percent`
- `This document cannot be opened`

This failure was not caused by missing headings, missing table headers, or low contrast. The file package itself was still invalid enough for Ally to reject it.

## Root Cause

The key failure was in `docProps/core.xml`.

During XML rewrite, the DOCX package lost the expected `dcterms` namespace prefix usage in core properties. In practice, this breaks files that contain metadata such as:

- `dcterms:created`
- `dcterms:modified`
- `xsi:type="dcterms:W3CDTF"`

If the rewrite step drops or corrupts that namespace relationship, Word may still tolerate the file, but Ally can reject it as not openable.

## What Fixed It

The remediation pipeline was updated so the rewritten DOCX preserves the required namespace declarations for core properties, especially:

- `xmlns:dcterms="http://purl.org/dc/terms/"`
- `xmlns:dcmitype="http://purl.org/dc/dcmitype/"`
- `xsi:type="dcterms:W3CDTF"`

Concrete evidence exists in:

- `tooling/ally_accessibility_remediate.py`
- `tooling/test_ally_accessibility_remediate.py`

The regression tests that lock this in are:

- `test_docx_preserves_dcterms_prefix_in_core_properties`
- `test_docx_re_registers_core_property_namespaces_before_serialization`

The remediation script now enforces this during `.docx` output generation:

- re-register canonical Open XML namespace prefixes immediately before XML serialization
- validate the rewritten package still contains `docProps/core.xml` and `word/document.xml`
- reject rewritten output if `xsi:type="dcterms:W3CDTF"` exists without `xmlns:dcterms=...`
- reject rewritten output if `docProps/core.xml` falls back to a generated alias such as `ns2` for the `dcterms` namespace

## Non-Negotiable Rules

When modifying `.docx` files programmatically:

1. Treat openability and accessibility as separate concerns.
   A file can have better headings and still be rejected if the ZIP/XML package is malformed.

2. Preserve Office Open XML metadata namespaces exactly.
   Do not assume a generic XML rewrite is harmless for `docProps/core.xml`.

3. Do not rewrite more parts than necessary.
   Touch only the package members that are required for the remediation.

4. Keep the document as a `.docx` package.
   Do not round-trip through ad hoc format conversions just to apply small fixes.

5. Add a regression test before trusting the rewrite path.
   If the package contains `dcterms` metadata on input, the output must still contain valid `dcterms` metadata.

6. Validate with a real consumer, not only local parsing.
   A file that unzips and parses locally can still fail in Ally.

## Practical Checklist

Before uploading remediated `.docx` files:

- Confirm the file still opens as a ZIP package.
- Inspect `docProps/core.xml` if the file was rewritten.
- Verify the output still contains the `dcterms` namespace declaration.
- Verify `xsi:type="dcterms:W3CDTF"` still exists when present in the source.
- Run the remediation unit tests.
- Prefer uploading one representative file first before bulk upload.

## What We Learned

- “Cannot open” errors are usually package-integrity bugs, not semantic-accessibility bugs.
- LLM-assisted heading or alt-text improvements do not help if the DOCX metadata rewrite breaks the package.
- Safe structural edits are still possible, but only after the rewrite path is proven package-safe.
- Ally is stricter than a local XML parser, so real upload verification is required.

## Follow-On Guidance

After openability is stable, improve score separately:

- headings
- heading start level
- table headers
- alt text
- contrast

That order matters. First make the file valid. Then make it accessible.
