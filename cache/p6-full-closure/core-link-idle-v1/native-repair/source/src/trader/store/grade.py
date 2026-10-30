"""SQLite release grading (ARCHITECTURE.md AR-D-07, GLOSSARY.md 1.10, DP-HC01, VP-07).

The WAL-reset bug lives in 3.7.0 through 3.51.2 and is fixed in 3.51.3, with the backports 3.50.7
and 3.44.6 (research/runtime.md DB-04). It can only be reached while two connections of one WAL
database write or checkpoint at the same instant. The grade therefore depends on the measured
release and, for an affected one, on the single-writer invariants SW-1..SW-5:

=======================================  =============================================  =======
Measured release                         Invariants                                     Grade
=======================================  =============================================  =======
3.51.3+, 3.50.7+ (3.50 line), 3.44.6+    not needed                                     PASS
any other release                        all verified (one writer, nothing planned)     WARN
any other release                        one unverified or violated, or a second        BLOCKER
                                         writer or checkpointer planned
version unreadable                                                                      BLOCKER
=======================================  =============================================  =======

This module is pure: it measures nothing and opens nothing. ``trader.store.store.Store`` feeds it
the invariant results of its own handles.
"""

import re
from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from trader.store.constants import (
    BACKPORT_FIRST_FIXED_PATCH,
    INVARIANT_IDS,
    MAINLINE_FIRST_FIXED,
    SINGLE_WRITER_COUNT,
    WAL_RESET_EXPOSURE_LABEL,
    SqliteVersion,
)

# Three components, optionally a fourth for the rare patch releases such as 3.8.11.1.
_VERSION_PATTERN = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+)(?:\.[0-9]+)?$")


class SqliteGrade(StrEnum):
    """Outcome of the release check (DP-HC01)."""

    PASS = "PASS"  # noqa: S105 - a grade name, not a credential
    WARN = "WARN"
    BLOCKER = "BLOCKER"


class InvariantStatus(StrEnum):
    """State of one single-writer invariant.

    VERIFIED: checked at runtime against this process's own handles.
    BUILD_VERIFIED: enforced by construction and by a named test that runs in CI; a running
        process cannot re-check it (for example "no other package opens a database").
    UNVERIFIED: could not be checked. Counts as not verified.
    VIOLATED: the check ran and failed.
    """

    VERIFIED = "VERIFIED"
    BUILD_VERIFIED = "BUILD_VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    VIOLATED = "VIOLATED"


_ACCEPTED_STATUSES = frozenset({InvariantStatus.VERIFIED, InvariantStatus.BUILD_VERIFIED})


class InvariantResult(BaseModel):
    """One row of the AR-D-07 invariant table with the evidence for its status."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invariant_id: str
    status: InvariantStatus
    evidence: str


class SqliteGradeRecord(BaseModel):
    """The measured version, the grade and the reasons: what is written to ``audit_log`` at start.

    ARCHITECTURE.md AR-D-07: "each start writes the measured version and the grade to
    ``audit_log``". The audit chain does not exist in Step 1b, so the Store returns this record
    and ``to_audit_payload`` gives the plain-JSON form the later writer stores.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str | None
    grade: SqliteGrade
    label: str | None = Field(
        default=None, description="Health-check label of the WARN grade, else None."
    )
    fixed_release: bool
    planned_writers_per_file: int
    invariants: tuple[InvariantResult, ...]
    reasons: tuple[str, ...]
    ts_utc_ns: int

    def to_audit_payload(self) -> dict[str, object]:
        """Plain JSON-compatible dict (strings, ints, lists) for the audit row."""
        return self.model_dump(mode="json")


def parse_sqlite_version(text: str | None) -> SqliteVersion | None:
    """Parse ``"3.50.4"`` (or ``"3.8.11.1"``) into ``(3, 50, 4)``; None when unreadable.

    Only the first three components decide the grade; a fourth is accepted and ignored.
    """
    if text is None:
        return None
    match = _VERSION_PATTERN.fullmatch(text.strip())
    if match is None:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def is_fixed_release(version: SqliteVersion) -> bool:
    """True for 3.51.3 or later, 3.50.7 or later in the 3.50 line, 3.44.6 or later in 3.44.

    Every other release, including all of 3.45 to 3.49 and 3.51.0 to 3.51.2, is affected.
    """
    if version >= MAINLINE_FIRST_FIXED:
        return True
    first_patch = BACKPORT_FIRST_FIXED_PATCH.get((version[0], version[1]))
    return first_patch is not None and version[2] >= first_patch


def _invariant_problems(invariants: Sequence[InvariantResult]) -> list[str]:
    """Reasons why the invariant set does not count as verified (empty when it does)."""
    problems: list[str] = []
    by_id: dict[str, InvariantResult] = {}
    for result in invariants:
        if result.invariant_id in by_id:
            problems.append(f"{result.invariant_id} reported more than once")
        by_id[result.invariant_id] = result
    for invariant_id in INVARIANT_IDS:
        found = by_id.get(invariant_id)
        if found is None:
            problems.append(f"{invariant_id} not reported")
        elif found.status not in _ACCEPTED_STATUSES:
            problems.append(f"{invariant_id} {found.status.value}: {found.evidence}")
    known = set(INVARIANT_IDS)
    problems.extend(f"unknown invariant {key}" for key in by_id if key not in known)
    return problems


def grade_release(
    *,
    version_text: str | None,
    invariants: Sequence[InvariantResult],
    planned_writers_per_file: int,
    ts_utc_ns: int,
) -> SqliteGradeRecord:
    """Grade the measured release per AR-D-07 (table in the module docstring)."""
    parsed = parse_sqlite_version(version_text)
    results = tuple(invariants)

    def record(
        grade: SqliteGrade, reasons: list[str], *, fixed: bool, label: str | None = None
    ) -> SqliteGradeRecord:
        return SqliteGradeRecord(
            version=version_text,
            grade=grade,
            label=label,
            fixed_release=fixed,
            planned_writers_per_file=planned_writers_per_file,
            invariants=results,
            reasons=tuple(reasons),
            ts_utc_ns=ts_utc_ns,
        )

    if parsed is None:
        return record(SqliteGrade.BLOCKER, ["SQLite version unreadable"], fixed=False)
    if is_fixed_release(parsed):
        return record(
            SqliteGrade.PASS,
            [f"SQLite {version_text} carries the WAL-reset fix; invariants not needed"],
            fixed=True,
        )
    problems = _invariant_problems(results)
    if planned_writers_per_file != SINGLE_WRITER_COUNT:
        problems.append(
            f"{planned_writers_per_file} writers or checkpointers per file planned "
            f"(only {SINGLE_WRITER_COUNT} is allowed on an affected release, AR-DB-02)"
        )
    if problems:
        return record(
            SqliteGrade.BLOCKER,
            [f"SQLite {version_text} is an affected release (WAL-reset bug)", *problems],
            fixed=False,
        )
    return record(
        SqliteGrade.WARN,
        [
            (
                f"SQLite {version_text} is an affected release (WAL-reset bug, fixed in 3.51.3, "
                "3.50.7 and 3.44.6); all single-writer invariants verified"
            )
        ],
        fixed=False,
        label=WAL_RESET_EXPOSURE_LABEL,
    )
