"""Preflight of the Binance connection: read the account, judge it, say what is not verified.

Owner document: research/binance.md BX-DC-13 and BX-DC-14 (the checks), DEPLOYMENT_DESKTOP.md 8.3
    (DP-HC01, DP-HC05, DP-HC07: name, measured value and fix), RECONCILIATION.md RC-R04,
    ARCHITECTURE.md section 6 (``sys/`` holds Sys, Power, preflight) and AR-P-02.
Filled in: Phase 2 (AR-P-02, graded SQLite preflight and the read-side Binance preflight).

Read side only. The package reads through the ``ExchangeAdapter`` Protocol (no method of which
writes) and decides nothing about orders. Layers:

* ``model``      ``PreflightReport``, ``CheckResult``, ``CheckStatus`` (PASS, WARN, FAIL, UNKNOWN),
                 ``NotVerified``, ``ProbeAnswer``;
* ``facts``      ``StatusOptions``, ``ExchangeFacts``, ``PublicFacts``, ``ReadFailure``;
* ``gather``     the reads, in order, stopping where going on would only repeat a refusal;
* ``checks``     pure functions, one per check;
* ``report``     the report builders and the unverified items;
* ``runner``     ``run_exchange_status`` and ``run_public_probe``.

A report passes only if every check is PASS or WARN: UNKNOWN (a fact not read, a flag not sent) and
FAIL both stop it. Things the run cannot establish at all are listed as ``NotVerified`` and do not
change the verdict, which is why the verdict is never "the account is ready", only "these checks
passed".
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from trader.sys.preflight.facts import ExchangeFacts as ExchangeFacts
from trader.sys.preflight.facts import PublicFacts as PublicFacts
from trader.sys.preflight.facts import ReadFailure as ReadFailure
from trader.sys.preflight.facts import StatusOptions as StatusOptions
from trader.sys.preflight.model import CheckResult as CheckResult
from trader.sys.preflight.model import CheckStatus as CheckStatus
from trader.sys.preflight.model import NotVerified as NotVerified
from trader.sys.preflight.model import PreflightReport as PreflightReport
from trader.sys.preflight.model import ProbeAnswer as ProbeAnswer
from trader.sys.preflight.model import ProbeResult as ProbeResult
from trader.sys.preflight.runner import PublicRun as PublicRun
from trader.sys.preflight.runner import StatusRun as StatusRun
from trader.sys.preflight.runner import run_exchange_status as run_exchange_status
from trader.sys.preflight.runner import run_public_probe as run_public_probe

__all__ = [
    "CheckResult",
    "CheckStatus",
    "ExchangeFacts",
    "NotVerified",
    "PreflightReport",
    "ProbeAnswer",
    "ProbeResult",
    "PublicFacts",
    "PublicRun",
    "ReadFailure",
    "StatusOptions",
    "StatusRun",
    "run_exchange_status",
    "run_public_probe",
]
