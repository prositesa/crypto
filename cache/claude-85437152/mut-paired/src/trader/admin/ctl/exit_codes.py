"""Exit codes of the ``exchange`` commands and the rule that maps a report to one.

Owner document: the task of Phase 2 (AR-P-02: "exit code 0 only when every mandatory check
    passed; any failure or UNKNOWN is non-zero"), DEPLOYMENT_DESKTOP.md 8.3 (BLOCKER lines stop,
    WARN lines allow), trader.admin.vault.commands (0 done, 1 refused or failed, 2 usage).
Filled in: Phase 2 (AR-P-02).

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
"""

from typing import Final

from trader.sys.preflight.model import PreflightReport

EXIT_OK: Final = 0
EXIT_CHECK_FAILED: Final = 1
EXIT_USAGE: Final = 2
EXIT_UNVERIFIED: Final = 3
EXIT_NOT_RUN: Final = 4


def exit_code_for(report: PreflightReport) -> int:
    """0 only when every check is PASS or WARN; FAIL gives 1; UNKNOWN without FAIL gives 3."""
    if report.failed:
        return EXIT_CHECK_FAILED
    if report.unknown or not report.passed:
        return EXIT_UNVERIFIED
    return EXIT_OK
