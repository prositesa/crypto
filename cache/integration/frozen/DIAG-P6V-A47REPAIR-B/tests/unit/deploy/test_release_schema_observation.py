# ruff: noqa: INP001 -- Standalone deploy namespace tests.
"""Root schema/LIVE metadata DATA contracts; no native peer or installed-image proof."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release

if TYPE_CHECKING:
    from pathlib import Path

REQUEST = "release-schema-control"
STAMP = 1700000000000000000


def _reply() -> dict[str, object]:
    return {
        "v": 1,
        "request_id": REQUEST,
        "verb": "release.schemas",
        "as_of_utc_ns": STAMP,
        "rows": [
            [
                ["database_name", "core.db"],
                ["version", 4],
                ["migration_name", "0004_core.sql"],
                ["checksum", "a" * 64],
                ["schema_sha256", "b" * 64],
                ["observed_utc_ns", STAMP - 2],
            ],
            [
                ["database_name", "market.db"],
                ["version", 5],
                ["migration_name", "0005_market.sql"],
                ["checksum", "c" * 64],
                ["schema_sha256", "d" * 64],
                ["observed_utc_ns", STAMP - 1],
            ],
        ],
    }


def _wire(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode("ascii")


def test_core_schema_reply_preserves_original_full_fact_rows() -> None:
    facts, stamp = image._release_schemas_reply(_wire(_reply()), REQUEST)
    assert facts is not None
    assert stamp == STAMP
    assert [(row.database_name, row.version, row.migration_name) for row in facts] == [
        ("core.db", 4, "0004_core.sql"),
        ("market.db", 5, "0005_market.sql"),
    ]
    assert [(row.checksum, row.schema_sha256, row.observed_utc_ns) for row in facts] == [
        ("a" * 64, "b" * 64, STAMP - 2),
        ("c" * 64, "d" * 64, STAMP - 1),
    ]


@pytest.mark.parametrize(
    "fault",
    [
        "version-bool",
        "version-zero",
        "version-float",
        "version-large",
        "field-order",
        "database-order",
        "missing",
        "extra-row",
        "unknown",
        "hash",
        "migration",
        "future",
        "stamp-bool",
        "correlation",
        "refusal-code-array",
    ],
)
def test_core_schema_reply_refuses_ambiguous_or_incomplete_external_rows(fault: str) -> None:
    value = copy.deepcopy(_reply())
    rows = cast("list[list[list[object]]]", value["rows"])
    if fault.startswith("version-"):
        rows[0][1][1] = {
            "version-bool": True,
            "version-zero": 0,
            "version-float": 4.0,
            "version-large": 2147483648,
        }[fault]
    elif fault == "field-order":
        rows[0][0], rows[0][1] = rows[0][1], rows[0][0]
    elif fault == "database-order":
        rows.reverse()
    elif fault == "missing":
        rows.pop()
    elif fault == "extra-row":
        rows.append(copy.deepcopy(rows[0]))
    elif fault == "unknown":
        value["caller_ready"] = True
    elif fault == "hash":
        rows[0][3][1] = "A" * 64
    elif fault == "migration":
        rows[0][2][1] = "0005_other.sql"
    elif fault == "future":
        rows[0][5][1] = STAMP + 1
    elif fault == "stamp-bool":
        value["as_of_utc_ns"] = True
    elif fault == "correlation":
        value["request_id"] = "other-call"
    else:
        value = {"v": 1, "request_id": REQUEST, "verb": "refused", "code": []}
    with pytest.raises(image.ImageError):
        image._release_schemas_reply(_wire(value), REQUEST)


def test_core_schema_unavailable_is_unknown_and_not_zero() -> None:
    value = {"v": 1, "request_id": REQUEST, "verb": "refused", "code": "UNAVAILABLE"}
    assert image._release_schemas_reply(_wire(value), REQUEST) == (None, None)


def _observed() -> dict[str, object]:
    return {
        "bundle_sha256": "a" * 64,
        "image": "0.2.1",
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "python_sha256": "b" * 64,
        "live_authorized": False,
        "schemas": {"core.db": 4, "market.db": 5},
        "reason": "NATIVE_FACTS_OBSERVED",
    }


def test_complete_root_observation_uses_original_transport_and_typed_platform_facts() -> None:
    key = ("c" * 32, "observe", "1.0.0", "a" * 64)
    answer = kernel._release_observed_answer(key, _observed())
    assert answer["state"] == "PASS"
    assert answer["reason"] == "NATIVE_FACTS_OBSERVED"
    decoded = release._native_reply(_wire(answer), key)
    facts = release._native_observed_facts(decoded, key[3])
    assert type(facts) is release.PlatformFacts
    assert facts.observer_uid == 0
    assert facts.schemas == (("core.db", 4), ("market.db", 5))
    assert facts.live_authorized is False
    assert facts.bundle_sha256 == key[3]


@pytest.mark.parametrize(
    "fault", ["zero", "bool", "float", "missing", "extra", "live", "reason", "hold"]
)
def test_native_platform_projection_never_promotes_partial_or_caller_schema_data(
    fault: str,
) -> None:
    observed = _observed()
    schemas = cast("dict[str, object]", observed["schemas"])
    state, reason = "PASS", "NATIVE_FACTS_OBSERVED"
    if fault in {"zero", "bool", "float"}:
        schemas["core.db"] = {"zero": 0, "bool": True, "float": 4.0}[fault]
    elif fault == "missing":
        del schemas["market.db"]
    elif fault == "extra":
        schemas["paper.db"] = 2
    elif fault == "live":
        observed["live_authorized"] = None
    elif fault == "reason":
        observed["reason"] = "CALLER_READY"
    else:
        state = "HOLD"
    with pytest.raises(release.ReleaseError):
        release._native_observed_facts(
            {"state": state, "reason": reason, "observation": observed}, "a" * 64
        )


def test_root_schema_unavailability_remains_truthful_hold() -> None:
    observed = _observed()
    observed["schemas"] = None
    observed["reason"] = "SCHEMA_EXPORTS_UNAVAILABLE"
    key = ("c" * 32, "observe", "1.0.0", "a" * 64)
    answer = kernel._release_observed_answer(key, observed)
    assert answer["state"] == "HOLD"
    facts = release._native_observed_facts(answer, key[3])
    assert type(facts) is release.NativeFactsUnavailable
    assert facts.reason == "SCHEMA_EXPORTS_UNAVAILABLE"


def _core_data(tmp_path: Path, live: bool | None, identity: int) -> image._ReleaseCoreRead:
    schemas, _stamp = image._release_schemas_reply(_wire(_reply()), REQUEST)
    return image._ReleaseCoreRead(
        live,
        schemas if live is None else None,
        (identity, (identity, identity, identity, identity), tmp_path.stat()),
    )


def test_metadata_pair_requires_same_current_core_lifetime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticks = iter(range(100))
    k = cast(
        "image.Kernel", SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: next(ticks)))
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    calls: list[str] = []

    def read(
        _kernel: image.Kernel, verb: str, budget: image._ReleaseCoreBudget
    ) -> image._ReleaseCoreRead:
        budget.remaining(k)
        calls.append(verb)
        return _core_data(tmp_path, None if verb == "release.schemas" else False, len(calls))

    monkeypatch.setattr(image, "_release_core_read", read)
    with pytest.raises(image.ImageError, match="metadata lifetime changed"):
        image._release_metadata(k)
    assert calls == ["release.schemas", "live.status"]


def test_metadata_pair_cannot_renew_its_original_job_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticks = iter([1, 2, 120000000001, 120000000002, 120000000003])
    k = cast(
        "image.Kernel", SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: next(ticks)))
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    budgets: list[image._ReleaseCoreBudget] = []

    def read(
        _kernel: image.Kernel, verb: str, budget: image._ReleaseCoreBudget
    ) -> image._ReleaseCoreRead:
        budgets.append(budget)
        budget.remaining(k)
        return _core_data(tmp_path, None if verb == "release.schemas" else False, 1)

    monkeypatch.setattr(image, "_release_core_read", read)
    with pytest.raises(image.ImageError, match="deadline refused"):
        image._release_metadata(k)
    assert len(budgets) == 2
    assert budgets[0] is budgets[1]


def test_metadata_pair_projects_only_the_observed_version_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticks = iter(range(100))
    k = cast(
        "image.Kernel", SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: next(ticks)))
    )
    monkeypatch.setattr(image, "require_root", lambda: None)

    def read(
        _kernel: image.Kernel, verb: str, budget: image._ReleaseCoreBudget
    ) -> image._ReleaseCoreRead:
        budget.remaining(k)
        return _core_data(tmp_path, None if verb == "release.schemas" else False, 1)

    monkeypatch.setattr(image, "_release_core_read", read)
    assert image._release_metadata(k) == (False, (("core.db", 4), ("market.db", 5)))
