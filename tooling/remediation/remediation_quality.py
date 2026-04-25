#!/usr/bin/env python3
# Purpose: run Office remediation mutations through shared availability and preservation gates with rollback on failure.

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Callable

from tooling.remediation.office_availability_gate import ensure_office_availability
from tooling.remediation.office_content_preservation_gate import ensure_office_content_preservation
from tooling.remediation.remediation_shared import cleanup_path

OfficeMutator = Callable[[Path, Path], dict[str, Any]]


def run_office_remediation_with_gates(
    input_path: Path,
    output_path: Path,
    mutator: OfficeMutator,
) -> dict[str, Any]:
    temp_dir = Path(tempfile.mkdtemp(prefix="office_remediation_gate_"))
    candidate_path = temp_dir / output_path.name
    try:
        changes = mutator(input_path, candidate_path)
        availability = ensure_office_availability(candidate_path)
        preservation = ensure_office_content_preservation(input_path, candidate_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        candidate_path.replace(output_path)
        return {
            "changes": changes,
            "gate_results": {
                "availability": availability,
                "preservation": preservation,
            },
        }
    except Exception:
        cleanup_path(candidate_path)
        raise
    finally:
        cleanup_path(temp_dir)
