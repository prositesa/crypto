"""MV18: the OKX V5 swap write table of core's keyless request builders.

Owner document: .cache/mv-design/PLAN.md task MV18 and the SafeBox allow-list rows of task SI2
    (``trader_safebox/data/allowlist/okx.json``).
Filled in: multi-venue task MV18.

Only the row id, method and path vocabulary of the allow-list rows core may name, as literals; not
an active or approved SafeBox registry, an HTTP route or a parameter proof. OKX keeps conditional
orders in their own store (order-algo), so the algo verbs have their own rows. No account-mode row
(MV22), no batch, no cancel-all. The row ids equal the builder's (``trader_domain.okx_write``).
"""

from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.venue_write_binding import WriteOperation, WriteRow

_SEGMENT: Final = ContractVenue.OKX_SWAP

WRITE_TABLE: tuple[WriteRow, ...] = (
    WriteRow("OK-ORDER", _SEGMENT, WriteOperation.ORDER_NEW, "POST", "/api/v5/trade/order", None),
    WriteRow(
        "OK-CANCEL",
        _SEGMENT,
        WriteOperation.ORDER_CANCEL,
        "POST",
        "/api/v5/trade/cancel-order",
        None,
    ),
    WriteRow(
        "OK-ALGO", _SEGMENT, WriteOperation.ALGO_NEW, "POST", "/api/v5/trade/order-algo", None
    ),
    WriteRow(
        "OK-CANCEL-ALGOS",
        _SEGMENT,
        WriteOperation.ALGO_CANCEL,
        "POST",
        "/api/v5/trade/cancel-algos",
        None,
    ),
    WriteRow(
        "OK-SET-LEVERAGE",
        _SEGMENT,
        WriteOperation.LEVERAGE,
        "POST",
        "/api/v5/account/set-leverage",
        None,
    ),
)
"""The rows of the OKX trade face, in the order of the verbs."""
