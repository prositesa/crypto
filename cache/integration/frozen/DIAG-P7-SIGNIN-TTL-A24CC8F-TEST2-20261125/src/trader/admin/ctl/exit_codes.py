"""Exit codes of the ``exchange`` and ``risk`` commands and the rules that map a result to one.

Owner document: the task of Phase 2 (AR-P-02: "exit code 0 only when every mandatory check
    passed; any failure or UNKNOWN is non-zero"), DEPLOYMENT_DESKTOP.md 8.3 (BLOCKER lines stop,
    WARN lines allow), trader.admin.vault.commands (0 done, 1 refused or failed, 2 usage); the
    Phase 4 plan of 2026-10-15, task R12 (the exit codes of ``risk check``).
Filled in: Phase 2 (AR-P-02). Phase 4 (AR-P-04), task R12, added ``exit_code_for_verdict``.

========  ==============================================================================
Code      Meaning
========  ==============================================================================
0         every check is PASS or WARN (WARN passes and says why)
1         at least one check FAILED (the exchange or this PC is not as required)
2         usage error: the arguments do not fit the command (nothing was done)
3         nothing failed, but at least one check is UNKNOWN (a fact could not be read or
          the exchange did not say): not verified is never a pass
4         the command could not run: no interactive console for ``exchange status``, the
          read key is not ready, the Vault is unavailable or the adapter could not be built
          (nothing was read)
========  ==============================================================================

A script that wants "everything is fine" tests for 0 and nothing else. That is safe because every
mandatory item of BX-DC-13 and BX-DC-14 is a check: one that cannot be read (the COIN-M side, when
its read is refused or fails) is UNKNOWN, so ``exchange status`` ends in 3 at best then (F2); the
leverage cap is judged against the limit set's caps or ``--max-leverage`` (Phase 4 plan R13). WARN
passes by
design (DEPLOYMENT_DESKTOP 8.3: WARN lines allow), so the result names every
WARN check. Under SEPARATE_READ_TRADE the READ key's futures permission is a FAIL, not a WARN
(SAFE-05, F4). Under the single-key models (answer "Key model 2026-10-10") a held trading
permission and ``BX-DC-14.key_model`` are WARN: they do not change the exit code and are always
named in the result, while withdrawals, internal transfer and portfolio margin stay FAIL (1).

The verdict of the risk engine (Phase 4 plan R12) maps onto the same five codes:

========  ==============================================================================
Code      Verdict
========  ==============================================================================
0         APPROVED or APPROVED_CLIPPED
1         REJECTED by a limit or a validity code
2         usage (the argument parser's; no verdict exists)
3         REJECTED only because an input was unverifiable: every rejecting code is a
          no-trade condition ``NTC.*``, ``RISK.STATS_UNAVAILABLE`` or ``RISK.CALC_FAILURE``
4         not run (no verdict was produced)
========  ==============================================================================

A code rejects when its kind in the verdict's book is R (``risk_codes.code_kind``): an
information code (``RISK.SIZE_CLIPPED``, ``RISK.KELLY_NO_EDGE`` outside LIVE) never decides
between 1 and 3, and one limit or validity code among unverifiable ones gives 1.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from trader_domain.risk_codes import CodeDomain, CodeKind, RiskCode, code_kind
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision

if TYPE_CHECKING:
    # Only the annotation: the ``risk`` route (no Vault, no store) imports these codes without
    # loading the preflight package and the store behind it.
    from trader.admin.ctl.preflight.model import PreflightReport

EXIT_OK: Final = 0
EXIT_CHECK_FAILED: Final = 1
EXIT_USAGE: Final = 2
EXIT_UNVERIFIED: Final = 3
EXIT_NOT_RUN: Final = 4

UNVERIFIABLE_CODES: Final = frozenset(
    code
    for code in RiskCode
    if code.domain is CodeDomain.NTC or code in {RiskCode.STATS_UNAVAILABLE, RiskCode.CALC_FAILURE}
)
"""The codes that say an input could not be verified (Phase 4 plan R12, exit code 3): every
no-trade condition, the statistics that could not be computed and a calculation that failed."""


def exit_code_for(report: PreflightReport) -> int:
    """0 only when every check is PASS or WARN; FAIL gives 1; UNKNOWN without FAIL gives 3."""
    if report.failed:
        return EXIT_CHECK_FAILED
    if report.unknown or not report.passed:
        return EXIT_UNVERIFIED
    return EXIT_OK


def exit_code_for_verdict(verdict: RiskVerdict | None) -> int:
    """The exit code of one verdict (Phase 4 plan R12): 0 approved (clipped or not), 1 rejected
    by a limit or validity code, 3 rejected only on unverifiable inputs, 4 when no verdict was
    produced (None). 2 is the argument parser's and never comes from here.

    Raises:
        TypeError: ``verdict`` is neither None nor exactly a ``RiskVerdict``.
    """
    if verdict is None:
        return EXIT_NOT_RUN
    if type(verdict) is not RiskVerdict:
        raise TypeError("an exit code is read from an exact RiskVerdict")
    if verdict.decision is not VerdictDecision.REJECTED:
        return EXIT_OK
    live = verdict.book is RiskBook.LIVE
    rejecting = [code for code in verdict.reason_codes if CodeKind.R in code_kind(code, live=live)]
    if rejecting and all(code in UNVERIFIABLE_CODES for code in rejecting):
        return EXIT_UNVERIFIED
    return EXIT_CHECK_FAILED
