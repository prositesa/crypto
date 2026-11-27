"""MV17: the Bybit V5 linear write table of core's keyless request builders.

Owner document: .cache/mv-design/PLAN.md task MV17 ("trade_endpoints.py (WRITE_TABLE)") and the
    SafeBox allow-list rows of task SI2 (``trader_safebox/data/allowlist/bybit.json``).
Filled in: multi-venue task MV17.

Only the row id, method and path vocabulary of the allow-list rows core may name, as literals (the
security tests read them without importing this module). This table is not an active or approved
SafeBox registry, an HTTP route or a parameter proof: the pinned registry producer is required
before any RPC, and the SafeBox builds and signs the request itself. No mode, asset or account path
(MV22 owns the mode setup), no cancel-all and no batch row.

Bybit keeps conditional orders in the same store as normal orders (``order/create`` with a
``triggerPrice``), so ORDER_NEW and ALGO_NEW share the create row and both cancels share the
cancel row; the position-level trailing stop is ``position/trading-stop``. The row ids equal the
builder's (``trader_domain.bybit_write``); a test pins that.
"""

from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.venue_write_binding import WriteOperation, WriteRow

_SEGMENT: Final = ContractVenue.BYBIT_LINEAR

WRITE_TABLE: tuple[WriteRow, ...] = (
    WriteRow(
        "BY-ORDER-CREATE", _SEGMENT, WriteOperation.ORDER_NEW, "POST", "/v5/order/create", None
    ),
    WriteRow(
        "BY-ORDER-CREATE", _SEGMENT, WriteOperation.ALGO_NEW, "POST", "/v5/order/create", None
    ),
    WriteRow(
        "BY-TRADING-STOP",
        _SEGMENT,
        WriteOperation.ALGO_NEW,
        "POST",
        "/v5/position/trading-stop",
        None,
    ),
    WriteRow(
        "BY-ORDER-CANCEL", _SEGMENT, WriteOperation.ORDER_CANCEL, "POST", "/v5/order/cancel", None
    ),
    WriteRow(
        "BY-ORDER-CANCEL", _SEGMENT, WriteOperation.ALGO_CANCEL, "POST", "/v5/order/cancel", None
    ),
    WriteRow(
        "BY-TRADING-STOP",
        _SEGMENT,
        WriteOperation.ALGO_CANCEL,
        "POST",
        "/v5/position/trading-stop",
        None,
    ),
    WriteRow(
        "BY-SET-LEVERAGE",
        _SEGMENT,
        WriteOperation.LEVERAGE,
        "POST",
        "/v5/position/set-leverage",
        None,
    ),
)
"""The rows of the Bybit trade face, in the order of the verbs."""
