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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections.abc import Iterable as Iterable
from collections.abc import Mapping as Mapping
from collections.abc import Sequence as Sequence
from dataclasses import dataclass as dataclass
from types import MappingProxyType as MappingProxyType
from typing import Final as Final

from trader.admin.ctl.marketcheck.common import (
    _FROM_VERDICT as _FROM_VERDICT,
)
from trader.admin.ctl.marketcheck.common import (
    _STATUS_RANK as _STATUS_RANK,
)
from trader.admin.ctl.marketcheck.common import (
    ELLIPSIS as ELLIPSIS,
)
from trader.admin.ctl.marketcheck.common import (
    LIST_SEPARATOR as LIST_SEPARATOR,
)
from trader.admin.ctl.marketcheck.common import (
    MAX_NAMES as MAX_NAMES,
)
from trader.admin.ctl.marketcheck.common import (
    MS_PER_TENTH as MS_PER_TENTH,
)
from trader.admin.ctl.marketcheck.common import (
    NO_REASON_TEXT as NO_REASON_TEXT,
)
from trader.admin.ctl.marketcheck.common import (
    TENTHS_PER_SECOND as TENTHS_PER_SECOND,
)
from trader.admin.ctl.marketcheck.common import (
    Finding as Finding,
)
from trader.admin.ctl.marketcheck.common import (
    ascii_text as ascii_text,
)
from trader.admin.ctl.marketcheck.common import (
    check_status_of as check_status_of,
)
from trader.admin.ctl.marketcheck.common import (
    clip as clip,
)
from trader.admin.ctl.marketcheck.common import (
    conclude as conclude,
)
from trader.admin.ctl.marketcheck.common import (
    counts_text as counts_text,
)
from trader.admin.ctl.marketcheck.common import (
    evidence_text as evidence_text,
)
from trader.admin.ctl.marketcheck.common import (
    fail as fail,
)
from trader.admin.ctl.marketcheck.common import (
    finding_of_input as finding_of_input,
)
from trader.admin.ctl.marketcheck.common import (
    input_of as input_of,
)
from trader.admin.ctl.marketcheck.common import (
    name_list as name_list,
)
from trader.admin.ctl.marketcheck.common import (
    passed as passed,
)
from trader.admin.ctl.marketcheck.common import (
    plural as plural,
)
from trader.admin.ctl.marketcheck.common import (
    reasons_text as reasons_text,
)
from trader.admin.ctl.marketcheck.common import (
    seconds_text as seconds_text,
)
from trader.admin.ctl.marketcheck.common import (
    unknown as unknown,
)
from trader.admin.ctl.marketcheck.common import (
    warn as warn,
)
from trader.admin.ctl.marketcheck.common import (
    worst as worst,
)
from trader.sys.preflight.model import MAX_TEXT_CHARS as MAX_TEXT_CHARS
from trader.sys.preflight.model import CheckResult as CheckResult
from trader.sys.preflight.model import CheckStatus as CheckStatus
from trader_domain.market_quality import InputKind as InputKind
from trader_domain.market_quality import InputVerdict as InputVerdict
from trader_domain.market_quality import VerdictStatus as VerdictStatus
