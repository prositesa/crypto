"""ExchangeAdapter interface (data face, trade face, capability flags) and HttpTransport seam.

Owner document: EXECUTION.md and ARCHITECTURE.md AR-D-06.
Filled in: Phase 2 (AR-P-02).
Step 1b adds nothing here unless the phase above names Phase 1.

Read side (Phase 2): ``interface`` (the ``ExchangeAdapter`` Protocol), ``capabilities``,
``readonly`` (the guard that proves a surface has no write name). The read models and the outcome
classes are in ``trader_domain`` (``exchange_models``, ``outcomes``) because the engines may not
import this package (AR-R-01); the clock-offset estimator is in ``trader_domain.clock``. The
``HttpTransport`` seam is the sub-package ``transport``.
"""

from trader.adapters.base.capabilities import AdapterAccess, AdapterCapabilities
from trader.adapters.base.interface import (
    COIN_M_METHODS,
    READ_METHODS,
    CoinMSource,
    DiagnosticsSource,
    ExchangeAdapter,
    ReadDiagnostics,
    UnknownValue,
)
from trader.adapters.base.readonly import (
    ReadOnlyAdapterView,
    ReadOnlyCapability,
    WriteSurfaceError,
    is_write_name,
    prove_read_only,
    public_surface,
    write_names,
)

__all__ = (
    "COIN_M_METHODS",
    "READ_METHODS",
    "AdapterAccess",
    "AdapterCapabilities",
    "CoinMSource",
    "DiagnosticsSource",
    "ExchangeAdapter",
    "ReadDiagnostics",
    "ReadOnlyAdapterView",
    "ReadOnlyCapability",
    "UnknownValue",
    "WriteSurfaceError",
    "is_write_name",
    "prove_read_only",
    "public_surface",
    "write_names",
)
