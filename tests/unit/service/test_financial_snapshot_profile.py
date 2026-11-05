"""UNQUALIFIED timing only; delegates the exact original 500ms positive case."""

import cProfile
import json
from pathlib import Path
from types import CodeType

import pytest

from tests.unit.service.test_financial_read_wait import (
    test_bounded_reads_match_legacy_and_zero_argument_native_fences_still_publish as original_case,
)
from trader.risk.durable_state import FinancialHead


def test_profile_exact_native_snapshot_without_changing_original_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = FinancialHead.snapshot
    profiles: list[list[dict[str, object]]] = []

    def measured(owner: FinancialHead) -> bytes:
        profile = cProfile.Profile()
        try:
            return profile.runcall(original, owner)
        finally:
            rows = []
            for entry in sorted(profile.getstats(), key=lambda row: row.totaltime, reverse=True)[
                :40
            ]:
                code = entry.code
                name = (
                    (
                        Path(code.co_filename).name
                        + ":"
                        + str(code.co_firstlineno)
                        + ":"
                        + code.co_name
                    )
                    if isinstance(code, CodeType)
                    else str(code)
                )
                rows.append(
                    {
                        "function": name,
                        "calls": entry.callcount,
                        "total_s": entry.totaltime,
                        "self_s": entry.inlinetime,
                    }
                )
            profiles.append(rows)

    monkeypatch.setattr(FinancialHead, "snapshot", measured)
    try:
        original_case(tmp_path)
    finally:
        print(
            "UNQUALIFIED-SNAPSHOT-PROFILE "
            + json.dumps(
                {
                    "status": "DIAGNOSTIC_ONLY_NOT_ACCEPTANCE",
                    "original500ms_unchanged": True,
                    "original_fixture_drained_before_output": True,
                    "profiles": profiles,
                }
            )
        )
