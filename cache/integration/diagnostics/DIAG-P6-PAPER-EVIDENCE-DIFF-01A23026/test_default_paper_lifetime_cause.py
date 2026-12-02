"""Read original PAPER owner flags at the measured failure, without changing its result."""

import inspect
import json
import re
import sys
from contextlib import suppress
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.service import test_default_paper_full_path as cases
from trader.store.repos.paper_risk import _EVIDENCE
from trader.sys.service.paper_runtime import NativePaperRuntime


def test_default_paper_lifetime_cause(  # noqa: C901, PLR0915 -- One local diagnostic keeps its causally related observations together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = NativePaperRuntime.require_current_metadata
    original_revoke = NativePaperRuntime._revoke_exposure

    def revoke(owner: NativePaperRuntime) -> None:  # noqa: C901 -- Capture the first real failure without changing it.
        if not owner._closed:
            frame = inspect.currentframe()
            callpath: list[str] = []
            for _ in range(6):
                frame = None if frame is None else frame.f_back
                if frame is None:
                    break
                callpath.append(frame.f_code.co_name)
            active = sys.exception()
            retained = owner._failure
            if isinstance(retained, ValidationError):
                rows = retained.errors(
                    include_input=False, include_context=False, include_url=False
                )
                details = retained.errors(
                    include_input=False, include_context=True, include_url=False
                )
                codes: list[str] = []
                for item in details:
                    error = item.get("ctx", {}).get("error")
                    code = str(error)
                    if re.fullmatch(r"PAPER_[A-Z0-9_]+", code):
                        codes.append(code)
                traceback = retained.__traceback__
                functions: list[str] = []
                while traceback is not None:
                    functions.append(traceback.tb_frame.f_code.co_name)
                    traceback = traceback.tb_next
                if "PAPER_RISK_ORIGINAL_EVIDENCE_REQUIRED" in codes:
                    raw = retained.errors(include_url=False)[0]["input"]["order_evidence_json"]
                    initial = json.loads(raw)
                    roundtrip = json.loads(
                        _EVIDENCE.dump_json(_EVIDENCE.validate_json(raw, strict=True))
                    )
                    differences: list[tuple[object, ...]] = []

                    def compare(left: object, right: object, path: tuple[object, ...]) -> None:
                        if isinstance(left, dict) and isinstance(right, dict):
                            for key in sorted(left.keys() | right.keys()):
                                compare(left.get(key), right.get(key), (*path, key))
                        elif isinstance(left, list) and isinstance(right, list):
                            for index in range(max(len(left), len(right))):
                                compare(
                                    left[index] if index < len(left) else None,
                                    right[index] if index < len(right) else None,
                                    (*path, index),
                                )
                        elif type(left) is not type(right) or left != right:
                            equivalent = False
                            if type(left) is str and type(right) is str:
                                with suppress(InvalidOperation):
                                    equivalent = Decimal(left) == Decimal(right)
                            differences.append(
                                (*path, type(left).__name__, type(right).__name__, equivalent)
                            )

                    compare(initial, roundtrip, ())
                    print("P6_PAPER_EVIDENCE_FIELDS", tuple(differences))  # noqa: T201 -- Paths/types/equality only.
                print("P6_PAPER_VALIDATOR_CODE", tuple(codes), tuple(functions))  # noqa: T201 -- Fixed code and function names only.
                print(  # noqa: T201 -- Schema locations/types only; omit every input and context.
                    "P6_PAPER_VALIDATION_CAUSE",
                    "model",
                    retained.title,
                    "fields",
                    tuple((item["loc"], item["type"]) for item in rows),
                )
            print(  # noqa: T201 -- Function names and exception types only, no private payload.
                "P6_PAPER_FIRST_REVOCATION",
                "active_error",
                None if active is None else type(active).__name__,
                "retained_error",
                None if owner._failure is None else type(owner._failure).__name__,
                "callpath",
                tuple(callpath),
            )
        original_revoke(owner)

    monkeypatch.setattr(NativePaperRuntime, "_revoke_exposure", revoke)

    def observed(owner: NativePaperRuntime) -> None:
        try:
            original(owner)
        except RuntimeError as failure:
            if str(failure) == "PAPER_RUNTIME_LIFETIME_CHANGED":
                writer = owner._writer
                repository = owner.repository
                print(  # noqa: T201 -- Actual failure flags only, no financial or credential DATA.
                    "P6_PAPER_LIFETIME_CAUSE",
                    "runtime_closed",
                    owner._closed,
                    "writer_missing",
                    writer is None,
                    "writer_closed",
                    writer is not None and writer.closed,
                    "repository_missing",
                    repository is None,
                    "repository_closed",
                    repository is not None and repository._closed,
                    "store_missing",
                    owner._store is None,
                    "paper_missing",
                    owner._paper is None,
                )
            raise

    monkeypatch.setattr(NativePaperRuntime, "require_current_metadata", observed)
    cases.test_default_paper_ioc_production_defaults_restores_same_physical_terminal_state(
        tmp_path, monkeypatch
    )
