"""SQLite release grading (ARCHITECTURE.md AR-D-07, GLOSSARY.md 1.10, DP-HC01).

The expected grades below are written out from the AR-D-07 table and from the fixed set named
there (3.51.3 or later, 3.50.7 in the 3.50 line, 3.44.6 in the 3.44 line). They are not derived
from the implementation: the property tests use an independent oracle that spells the rule out
component by component.
"""

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.store.support import STEP_1B_NS
from trader.store import (
    InvariantResult,
    InvariantStatus,
    SqliteGrade,
    SqliteGradeRecord,
    grade_release,
    is_fixed_release,
    parse_sqlite_version,
)
from trader.store.constants import INVARIANT_IDS, WAL_RESET_EXPOSURE_LABEL


def invariants(
    status: InvariantStatus = InvariantStatus.VERIFIED,
    *,
    override: dict[str, InvariantStatus] | None = None,
) -> tuple[InvariantResult, ...]:
    """A complete invariant report with one status, optionally overriding single rows."""
    overrides = override or {}
    return tuple(
        InvariantResult(
            invariant_id=invariant_id,
            status=overrides.get(invariant_id, status),
            evidence=f"test evidence for {invariant_id}",
        )
        for invariant_id in INVARIANT_IDS
    )


def grade(
    version: str | None,
    report: tuple[InvariantResult, ...] | None = None,
    *,
    planned_writers: int = 1,
) -> SqliteGradeRecord:
    """Grade with a complete verified report unless told otherwise."""
    return grade_release(
        version_text=version,
        invariants=invariants() if report is None else report,
        planned_writers_per_file=planned_writers,
        ts_utc_ns=STEP_1B_NS,
    )


def oracle_is_fixed(major: int, minor: int, patch: int) -> bool:
    """AR-D-07, spelled out: fixed in 3.51.3+, 3.50.7+ (3.50 line), 3.44.6+ (3.44 line)."""
    if major != 3:
        return major > 3
    if minor > 51:
        return True
    first_fixed_patch = {51: 3, 50: 7, 44: 6}.get(minor)
    return first_fixed_patch is not None and patch >= first_fixed_patch


# (version, fixed?) as stated in the documents; "3.50.4" is this PC's measured release.
DOCUMENTED_RELEASES = [
    ("3.50.4", False),
    ("3.50.6", False),
    ("3.50.7", True),
    ("3.50.8", True),
    ("3.51.0", False),
    ("3.51.2", False),
    ("3.51.3", True),
    ("3.51.4", True),
    ("3.52.0", True),
    ("3.53.4", True),
    ("3.44.5", False),
    ("3.44.6", True),
    ("3.44.7", True),
    ("3.45.0", False),
    ("3.46.1", False),
    ("3.49.9", False),
    ("3.43.9", False),
    ("3.37.0", False),
    ("3.7.0", False),
    ("4.0.0", True),
]


@pytest.mark.parametrize(("version", "fixed"), DOCUMENTED_RELEASES)
def test_fixed_release_set_matches_the_documents(version: str, fixed: bool) -> None:
    parsed = parse_sqlite_version(version)
    assert parsed is not None
    assert is_fixed_release(parsed) is fixed


@pytest.mark.parametrize(("version", "fixed"), DOCUMENTED_RELEASES)
def test_grade_with_all_invariants_verified(version: str, fixed: bool) -> None:
    record = grade(version)
    if fixed:
        assert record.grade is SqliteGrade.PASS
        assert record.label is None
        assert record.fixed_release is True
    else:
        assert record.grade is SqliteGrade.WARN
        assert record.label == WAL_RESET_EXPOSURE_LABEL == "WAL_RESET_EXPOSURE"
        assert record.fixed_release is False
    assert record.version == version


def test_this_pcs_release_3_50_4_is_warn_when_the_invariants_hold() -> None:
    """AR-T-04, RD-Q-47: 3.50.4 is affected and runs as WARN with the invariants enforced."""
    record = grade("3.50.4")
    assert record.grade is SqliteGrade.WARN
    assert record.label == "WAL_RESET_EXPOSURE"


@pytest.mark.parametrize("bad_status", [InvariantStatus.UNVERIFIED, InvariantStatus.VIOLATED])
@pytest.mark.parametrize("invariant_id", INVARIANT_IDS)
def test_affected_release_with_one_bad_invariant_is_a_blocker(
    invariant_id: str, bad_status: InvariantStatus
) -> None:
    record = grade("3.50.4", invariants(override={invariant_id: bad_status}))
    assert record.grade is SqliteGrade.BLOCKER
    assert record.label is None
    assert any(invariant_id in reason for reason in record.reasons)


@pytest.mark.parametrize("version", ["3.51.3", "3.50.7", "3.44.6", "3.52.1"])
@pytest.mark.parametrize(
    "status", [InvariantStatus.UNVERIFIED, InvariantStatus.VIOLATED, InvariantStatus.VERIFIED]
)
def test_fixed_release_passes_whatever_the_invariants_say(
    version: str, status: InvariantStatus
) -> None:
    """AR-D-07: on a fixed release the invariants are 'not needed'."""
    assert grade(version, invariants(status)).grade is SqliteGrade.PASS


def test_build_verified_counts_as_verified() -> None:
    report = invariants(
        override={"SW-3": InvariantStatus.BUILD_VERIFIED, "SW-4": InvariantStatus.BUILD_VERIFIED}
    )
    assert grade("3.50.4", report).grade is SqliteGrade.WARN


@pytest.mark.parametrize("version", [None, "", "   ", "garbage", "3.50", "3", "3.50.x", "v3.50.4"])
@pytest.mark.parametrize("fixed_lookalike", [True, False])
def test_unreadable_version_is_a_blocker(version: str | None, fixed_lookalike: bool) -> None:
    status = InvariantStatus.VERIFIED if fixed_lookalike else InvariantStatus.UNVERIFIED
    record = grade(version, invariants(status))
    assert record.grade is SqliteGrade.BLOCKER
    assert any("unreadable" in reason for reason in record.reasons)


def test_arabic_indic_digits_are_not_a_readable_version() -> None:
    """int() would accept them; a version from SQLite is ASCII, anything else is suspect."""
    arabic_indic = "\u0663.\u0665\u0660.\u0664"
    assert parse_sqlite_version(arabic_indic) is None
    assert grade(arabic_indic).grade is SqliteGrade.BLOCKER


@pytest.mark.parametrize("planned", [0, 2, 3])
def test_planned_second_writer_blocks_an_affected_release(planned: int) -> None:
    """AR-D-07 / AR-DB-02: several writers turn the grade into BLOCKER on an affected release."""
    record = grade("3.50.4", planned_writers=planned)
    assert record.grade is SqliteGrade.BLOCKER
    assert any("planned" in reason for reason in record.reasons)


def test_planned_second_writer_is_harmless_on_a_fixed_release() -> None:
    assert grade("3.51.3", planned_writers=2).grade is SqliteGrade.PASS


def test_incomplete_duplicate_or_unknown_invariant_reports_are_blockers() -> None:
    complete = invariants()
    assert grade("3.50.4", complete[:-1]).grade is SqliteGrade.BLOCKER
    assert grade("3.50.4", ()).grade is SqliteGrade.BLOCKER
    assert grade("3.50.4", (*complete, complete[0])).grade is SqliteGrade.BLOCKER
    extra = InvariantResult(
        invariant_id="SW-6", status=InvariantStatus.VERIFIED, evidence="not in the table"
    )
    assert grade("3.50.4", (*complete, extra)).grade is SqliteGrade.BLOCKER


def test_record_carries_timestamp_planned_writers_and_the_report() -> None:
    record = grade("3.50.4")
    assert record.ts_utc_ns == STEP_1B_NS
    assert record.planned_writers_per_file == 1
    assert [row.invariant_id for row in record.invariants] == list(INVARIANT_IDS)


def test_record_is_immutable() -> None:
    record = grade("3.50.4")
    with pytest.raises(ValueError, match="frozen"):
        record.grade = SqliteGrade.PASS  # type: ignore[misc]


def test_audit_payload_is_plain_json_and_round_trips() -> None:
    record = grade("3.50.4")
    payload = record.to_audit_payload()
    text = json.dumps(payload, sort_keys=True)
    assert json.loads(text) == payload
    assert payload["version"] == "3.50.4"
    assert payload["grade"] == "WARN"
    assert payload["label"] == "WAL_RESET_EXPOSURE"
    assert SqliteGradeRecord.model_validate(payload) == record


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3.50.4", (3, 50, 4)),
        (" 3.50.4\n", (3, 50, 4)),
        ("3.8.11.1", (3, 8, 11)),
        ("3.51.3", (3, 51, 3)),
        ("3.50.4-rc1", None),
        ("3..4", None),
        ("-3.50.4", None),
    ],
)
def test_parse_sqlite_version(text: str, expected: tuple[int, int, int] | None) -> None:
    assert parse_sqlite_version(text) == expected


versions = st.tuples(
    st.integers(min_value=0, max_value=5),
    st.integers(min_value=0, max_value=60),
    st.integers(min_value=0, max_value=30),
)


@given(versions)
def test_property_fixed_set_equals_the_independent_oracle(version: tuple[int, int, int]) -> None:
    assert is_fixed_release(version) is oracle_is_fixed(*version)


@given(versions, st.sampled_from(list(InvariantStatus)), st.integers(min_value=0, max_value=3))
def test_property_grade_follows_the_table(
    version: tuple[int, int, int], status: InvariantStatus, planned: int
) -> None:
    text = ".".join(str(part) for part in version)
    record = grade(text, invariants(status), planned_writers=planned)
    if oracle_is_fixed(*version):
        expected = SqliteGrade.PASS
    elif status in {InvariantStatus.VERIFIED, InvariantStatus.BUILD_VERIFIED} and planned == 1:
        expected = SqliteGrade.WARN
    else:
        expected = SqliteGrade.BLOCKER
    assert record.grade is expected
    assert (record.label == WAL_RESET_EXPOSURE_LABEL) is (expected is SqliteGrade.WARN)


@given(versions)
def test_property_parse_round_trip(version: tuple[int, int, int]) -> None:
    text = ".".join(str(part) for part in version)
    assert parse_sqlite_version(text) == version
    assert parse_sqlite_version(text + ".7") == version


@given(st.integers(min_value=0, max_value=40))
def test_property_a_later_patch_of_a_fixed_line_stays_fixed(patch: int) -> None:
    """Fixes are never lost by a later patch release of the same line."""
    for line, first_fixed in (((3, 50), 7), ((3, 44), 6)):
        fixed = is_fixed_release((*line, patch))
        assert fixed is (patch >= first_fixed)
