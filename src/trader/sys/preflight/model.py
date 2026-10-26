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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections.abc import Mapping as Mapping
from enum import StrEnum as StrEnum
from typing import Final as Final
from typing import Self as Self

from pydantic import BaseModel as BaseModel
from pydantic import ConfigDict as ConfigDict
from pydantic import Field as Field
from pydantic import model_validator as model_validator

from trader.admin.ctl.preflight.model import (
    CHECK_ID_PATTERN as CHECK_ID_PATTERN,
)
from trader.admin.ctl.preflight.model import (
    MAX_TEXT_CHARS as MAX_TEXT_CHARS,
)
from trader.admin.ctl.preflight.model import (
    PASSING_STATUSES as PASSING_STATUSES,
)
from trader.admin.ctl.preflight.model import (
    CheckResult as CheckResult,
)
from trader.admin.ctl.preflight.model import (
    CheckStatus as CheckStatus,
)
from trader.admin.ctl.preflight.model import (
    NotVerified as NotVerified,
)
from trader.admin.ctl.preflight.model import (
    PreflightReport as PreflightReport,
)
from trader.admin.ctl.preflight.model import (
    ProbeAnswer as ProbeAnswer,
)
from trader.admin.ctl.preflight.model import (
    ProbeResult as ProbeResult,
)
