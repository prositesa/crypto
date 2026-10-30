"""MV18: the OKX V5 swap write table of core's keyless request builders.

Owner document: .cache/mv-design/PLAN.md task MV18 and the SafeBox allow-list rows of task SI2
    (``trader_safebox/data/allowlist/okx.json``).
Filled in: multi-venue task MV18.

Only the row id, method and path vocabulary of the allow-list rows core may name; not an active
or approved SafeBox registry, an HTTP route or a parameter proof. OKX keeps conditional orders in
their own store (order-algo), so the algo verbs have their own rows. No account-mode row (MV22), no
batch, no cancel-all.
"""

from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.okx_write import ALGO, CANCEL, CANCEL_ALGOS, ORDER, SET_LEVERAGE
from trader_domain.venue_write_binding import WriteOperation, WriteRow

_SEGMENT: Final = ContractVenue.OKX_SWAP
_POST: Final = "POST"

WRITE_TABLE: Final[tuple[WriteRow, ...]] = (
    WriteRow(ORDER, _SEGMENT, WriteOperation.ORDER_NEW, _POST, "/api/v5/trade/order", None),
    WriteRow(
        CANCEL, _SEGMENT, WriteOperation.ORDER_CANCEL, _POST, "/api/v5/trade/cancel-order", None
    ),
    WriteRow(ALGO, _SEGMENT, WriteOperation.ALGO_NEW, _POST, "/api/v5/trade/order-algo", None),
    WriteRow(
        CANCEL_ALGOS,
        _SEGMENT,
        WriteOperation.ALGO_CANCEL,
        _POST,
        "/api/v5/trade/cancel-algos",
        None,
    ),
    WriteRow(
        SET_LEVERAGE,
        _SEGMENT,
        WriteOperation.LEVERAGE,
        _POST,
        "/api/v5/account/set-leverage",
        None,
    ),
)
"""The rows of the OKX trade face, in the order of the verbs."""
