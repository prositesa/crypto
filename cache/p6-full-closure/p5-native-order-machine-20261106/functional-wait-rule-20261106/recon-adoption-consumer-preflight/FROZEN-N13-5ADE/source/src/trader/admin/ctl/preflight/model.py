"""The preflight report: checks with a status, what could not be verified, recorded probe answers.

Owner document: research/binance.md BX-DC-13 and BX-DC-14 (what the Binance preflight checks),
    DEPLOYMENT_DESKTOP.md 8.3 (DP-HC01, DP-HC05, DP-HC07: every failure prints the check name, the
    measured value and the fix), RECONCILIATION.md RC-R02 and RC-R04, ARCHITECTURE.md AR-P-02.
Filled in: Phase 2 (AR-P-02).

Rules of the report (fail closed):

* A check is PASS, WARN (passes, with a reason), FAIL (the exchange or the machine is not as
  required) or UNKNOWN (the fact could not be read or is not reported). Only PASS and WARN count
  as passed. A report with no check does not pass.
* Anything but PASS carries a reason. A report that says FAIL or UNKNOWN without saying why is
  refused at construction.
* ``NotVerified`` is a NOTE about what this run cannot prove and no check can settle (a field
  whose meaning is unproven, a grade computed without a database handle). It never changes the
  verdict, so it must never hold a mandatory item: a check that BX-DC-13 or BX-DC-14 requires and
  the run could not make is a ``CheckResult`` with status UNKNOWN, and that stops the report from
  passing (F2). A consumer of ``passed`` or of the exit code then needs no other field.
* Nothing in a report is a secret, an API key id or a full account identifier: the models take
  text, and the renderer and the callers are written not to put those in.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

CHECK_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$"
MAX_TEXT_CHARS: Final = 600
"""A line of the report is a sentence, not a response body. Engineering bound, no document id."""


class CheckStatus(StrEnum):
    """Outcome of one check."""

    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
    WARN = "WARN"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN})
"""The statuses that do not stop a run. UNKNOWN is deliberately not among them (fail closed)."""


class ProbeResult(StrEnum):
    """What this run found out about a probe of research/binance.md section 16."""

    ANSWERED = "ANSWERED"  # the exchange answered the question this run
    NOT_ACCEPTED = "NOT_ACCEPTED"  # the exchange refused; the code says how
    NOT_RUN = "NOT_RUN"  # this run did not ask, or could not; the reason says why


class CheckResult(BaseModel):
    """One check: what was required, what was observed, the verdict and the reason."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    check_id: str = Field(pattern=CHECK_ID_PATTERN)
    title: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    status: CheckStatus
    observed: str = Field(max_length=MAX_TEXT_CHARS)
    required: str = Field(max_length=MAX_TEXT_CHARS)
    detail: str = Field(default="", max_length=MAX_TEXT_CHARS)
    sources: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _a_verdict_other_than_pass_says_why(self) -> Self:
        if self.status is not CheckStatus.PASS and not self.detail.strip():
            raise ValueError("a check that is not PASS must carry a reason")
        return self


class NotVerified(BaseModel):
    """A note: something this run does not prove, why, and how it can be closed.

    It does not change the verdict. A mandatory check that was not made is not a note: it is an
    UNKNOWN ``CheckResult`` (F2).
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    item_id: str = Field(pattern=CHECK_ID_PATTERN)
    statement: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    reason: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    to_close: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


class ProbeAnswer(BaseModel):
    """The answer (or the absence of one) that this run gives to a probe question."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    probe_id: str = Field(pattern=CHECK_ID_PATTERN)
    question: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    result: ProbeResult
    detail: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


class PreflightReport(BaseModel):
    """Checks, unverified items and probe answers of one run, stamped with the host moment."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    subject: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    created_utc_ns: int = Field(gt=0)
    checks: tuple[CheckResult, ...] = Field(min_length=1)
    not_verified: tuple[NotVerified, ...] = ()
    probes: tuple[ProbeAnswer, ...] = ()

    @model_validator(mode="after")
    def _identifiers_are_unique(self) -> Self:
        for label, ids in (
            ("check", [check.check_id for check in self.checks]),
            ("not-verified item", [item.item_id for item in self.not_verified]),
            ("probe", [probe.probe_id for probe in self.probes]),
        ):
            if len(set(ids)) != len(ids):
                raise ValueError(f"duplicate {label} id")
        return self

    def with_status(self, status: CheckStatus) -> tuple[CheckResult, ...]:
        """The checks that ended with ``status``, in report order."""
        return tuple(check for check in self.checks if check.status is status)

    @property
    def failed(self) -> tuple[CheckResult, ...]:
        """Checks that ended FAIL."""
        return self.with_status(CheckStatus.FAIL)

    @property
    def unknown(self) -> tuple[CheckResult, ...]:
        """Checks that ended UNKNOWN."""
        return self.with_status(CheckStatus.UNKNOWN)

    @property
    def passed(self) -> bool:
        """True only if every check is PASS or WARN."""
        return all(check.status in PASSING_STATUSES for check in self.checks)

    def counts(self) -> Mapping[CheckStatus, int]:
        """How many checks ended in each status (all four keys are present)."""
        return {status: len(self.with_status(status)) for status in CheckStatus}
