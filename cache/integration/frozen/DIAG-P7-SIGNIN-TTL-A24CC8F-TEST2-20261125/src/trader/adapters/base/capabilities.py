"""What an adapter says about itself: the read-side ``AdapterCapabilities``.

Owner document: EXECUTION.md 10 (session group: ``capabilities``, ``AdapterCapabilities``).
Filled in: Phase 2 (AR-P-02).

EXECUTION 10 lists flags for writes as well (``preplaced_stop``, ``reduce_only``, ``amend``,
``trailing``, ``order_test``, ``dead_man``, ``close_position_stop``). They describe the TRADE face,
which does not exist before Phase 5 (AR-P-05); a flag that is absent means "not supported", and
``ExecEngine`` refuses an action the adapter does not declare, so omitting them is fail closed.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr


class AdapterAccess(StrEnum):
    """What the adapter may do at the venue. Phase 2 has exactly one value."""

    READ_ONLY = "READ_ONLY"


class AdapterCapabilities(BaseModel):
    """Venue facts the engines consult before they rely on a read (EXECUTION 10, 12).

    ``separate_conditional_store`` is true on Binance USD-M: stops live in the Algo Service, so a
    protection check must read both stores (BX-ALG-01, BX-DC-06). ``permission_read`` says that
    ``api_permissions`` can be called (BX-SEC-05; whether a futures-only key may call it is
    REQUIRES_VERIFICATION, BX-PROBE-15). ``client_id_rule`` is the venue's regex for client ids,
    for example BX-ORD-03, or None.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    venue: StrictStr
    access: Literal[AdapterAccess.READ_ONLY] = AdapterAccess.READ_ONLY
    algo_orders: StrictBool
    separate_conditional_store: StrictBool
    permission_read: StrictBool
    client_id_rule: StrictStr | None = None
