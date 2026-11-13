from pydantic import TypeAdapter  # noqa: PLC0415 -- Imports confined to the two leased test functions.

from trader.store.repos.events import OutboxEvent  # noqa: PLC0415 -- Exact two-function lease.
from trader.store.repos.paper_risk import (  # noqa: PLC0415 -- Exact two-function lease.
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    PaperPrimaryEffectCompletionV2,
    PaperPrimaryEffectRefusedError,
    PaperRiskEvent,
    VerifiedPrimaryQuery,
    derive_primary_effect_completion_v2,
)
from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415 -- Exact two-function lease.
from trader_domain.exec_machine import (  # noqa: PLC0415 -- Exact two-function lease.
    EffectKind, OrderRecord, OrderState,
)
from trader_domain.paper_financial import encode_financial  # noqa: PLC0415 -- Exact two-function lease.

type DebtRows = tuple[tuple[native_paper.PaperPrimaryEffectDebt, OutboxEvent], ...]
