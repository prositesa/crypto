"""Pure E8 builder vocabulary shared across the service composition boundary.

Same Row/Operation data definitions, no endpoint table, I/O, producer, licence,
activation or authority. The actual pinned registry and service supply all rows.
"""

from dataclasses import dataclass
from enum import StrEnum

from trader_domain.contract_family import ContractVenue


class WriteOperation(StrEnum):
    ORDER_NEW = "ORDER_NEW"
    ORDER_CANCEL = "ORDER_CANCEL"
    ORDER_AMEND = "ORDER_AMEND"
    ALGO_NEW = "ALGO_NEW"
    ALGO_CANCEL = "ALGO_CANCEL"
    LEVERAGE = "LEVERAGE"
    MARGIN_TYPE = "MARGIN_TYPE"


@dataclass(frozen=True, slots=True)
class WriteRow:
    """Immutable builder DATA, without activation, authority or a usable URL."""

    endpoint_id: str
    segment: ContractVenue
    operation: WriteOperation
    method: str
    path: str
    algo_params_verified: bool | None
