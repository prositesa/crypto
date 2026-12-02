"""Shared pieces of the market checks: statuses, findings and ASCII texts (pure).

"How does a check turn what it found into one PASS, WARN, FAIL or UNKNOWN with a reason?" Every
check of the market check builds a few ``Finding`` values (a status and, for anything but PASS, a
sentence) and ``conclude`` makes the ``CheckResult`` of the preflight model out of them. The worst
finding decides, in the order FAIL, UNKNOWN, WARN, PASS: an unproven fact outranks a warning and a
failure outranks both. A finding that is not PASS and says nothing is refused loudly by the model
(a verdict without a reason does not exist), so ``conclude`` supplies a fail-closed sentence rather
than let a check disappear.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09: what is judged and what it
    means); research/binance.md BX-DC-06 (a failed read is UNKNOWN, never "nothing there");
    DEPLOYMENT_DESKTOP.md 8.3 (every failure prints the check name, the measured value and the fix);
    the Phase 3 design of 2026-10-10 (task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Every text that reaches the report is ASCII: the PC console is cp1256 and five TRADING symbols have
Chinese names (LIVE 2026-10-10), so a symbol is written with ``name_list`` or ``ascii_text`` and a
non-ASCII character becomes a ``\\uXXXX`` escape. A check id never contains symbol text.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.admin.ctl.marketcheck.common import (
    _FROM_VERDICT as __FROM_VERDICT,
)
from trader.admin.ctl.marketcheck.common import (
    _STATUS_RANK as __STATUS_RANK,
)
from trader.admin.ctl.marketcheck.common import (
    ELLIPSIS,
    LIST_SEPARATOR,
    MAX_NAMES,
    MS_PER_TENTH,
    NO_REASON_TEXT,
    TENTHS_PER_SECOND,
    Finding,
    ascii_text,
    check_status_of,
    clip,
    conclude,
    counts_text,
    evidence_text,
    fail,
    finding_of_input,
    input_of,
    name_list,
    passed,
    plural,
    reasons_text,
    seconds_text,
    unknown,
    warn,
    worst,
)
from trader.sys.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus
from trader_domain.market_quality import InputKind, InputVerdict, VerdictStatus

_STATUS_RANK = __STATUS_RANK

_FROM_VERDICT = __FROM_VERDICT

__all__ = [
    "ELLIPSIS",
    "LIST_SEPARATOR",
    "MAX_NAMES",
    "MAX_TEXT_CHARS",
    "MS_PER_TENTH",
    "NO_REASON_TEXT",
    "TENTHS_PER_SECOND",
    "CheckResult",
    "CheckStatus",
    "Final",
    "Finding",
    "InputKind",
    "InputVerdict",
    "Iterable",
    "Mapping",
    "MappingProxyType",
    "Sequence",
    "VerdictStatus",
    "ascii_text",
    "check_status_of",
    "clip",
    "conclude",
    "counts_text",
    "dataclass",
    "evidence_text",
    "fail",
    "finding_of_input",
    "input_of",
    "name_list",
    "passed",
    "plural",
    "reasons_text",
    "seconds_text",
    "unknown",
    "warn",
    "worst",
]
