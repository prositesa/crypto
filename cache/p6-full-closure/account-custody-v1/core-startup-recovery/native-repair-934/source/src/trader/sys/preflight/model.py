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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections.abc import Mapping
from enum import StrEnum
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader.admin.ctl.preflight.model import (
    CHECK_ID_PATTERN,
    MAX_TEXT_CHARS,
    PASSING_STATUSES,
    CheckResult,
    CheckStatus,
    NotVerified,
    PreflightReport,
    ProbeAnswer,
    ProbeResult,
)

__all__ = [
    "CHECK_ID_PATTERN",
    "MAX_TEXT_CHARS",
    "PASSING_STATUSES",
    "BaseModel",
    "CheckResult",
    "CheckStatus",
    "ConfigDict",
    "Field",
    "Final",
    "Mapping",
    "NotVerified",
    "PreflightReport",
    "ProbeAnswer",
    "ProbeResult",
    "Self",
    "StrEnum",
    "model_validator",
]
