"""Selected PAPER display facts; no execution input or financial arithmetic.

The Store keeps original FinancialCut/ResultBatch objects private to Core. This
shape alone crosses the display boundary. Cash is an exact original scalar or
an explicit unavailable value, always beside its original asset coordinate.
"""

from dataclasses import asdict, dataclass
from typing import Literal

from trader_domain.risk_records import JsonObject, plain_object


@dataclass(frozen=True, slots=True)
class PaperAmountView:
    value: str | None
    status: Literal["KNOWN", "UNKNOWN", "SCALAR_UNAVAILABLE"]


@dataclass(frozen=True, slots=True)
class PaperAccountSourceRef:
    sequence: int
    event_id: str
    kind: str
    audit_sequence: int
    audit_sha256: str
    payload_sha256: str
    revision: int | None
    transition_sha256: str | None


@dataclass(frozen=True, slots=True)
class PaperAccountReadCut:
    venue_id: str
    segment: str
    source_sequence: int
    financial_revision: int | None
    financial_sha256: str | None
    financial_as_of_utc_ns: int | None
    scope_head: PaperAccountSourceRef | None
    financial_source: PaperAccountSourceRef | None
    coverage_complete: bool
    audit_database: str
    audit_sequence: int
    audit_sha256: str

    def source_identity(self) -> tuple[object, ...]:
        """Delivery ACKs can advance the audit head without changing display facts."""
        return (
            self.venue_id,
            self.segment,
            self.source_sequence,
            self.financial_revision,
            self.financial_sha256,
            self.scope_head,
            self.financial_source,
            self.coverage_complete,
        )


@dataclass(frozen=True, slots=True)
class PaperBalanceView:
    venue_id: str
    segment: str
    pool_id: str
    asset: str
    wallet: PaperAmountView
    available_cash: PaperAmountView
    margin: PaperAmountView
    realized_pnl: PaperAmountView
    unrealized_pnl: PaperAmountView
    commissions: PaperAmountView
    funding: PaperAmountView


@dataclass(frozen=True, slots=True)
class PaperPositionView:
    key: str
    quantity_unit: str
    signed_quantity: PaperAmountView
    entry_price: PaperAmountView
    stored_mark: PaperAmountView
    stored_mark_utc_ns: int | None
    leverage: int
    source: PaperAccountSourceRef


@dataclass(frozen=True, slots=True)
class PaperOrderView:
    key: str
    kind: Literal["ORDER", "ALGO"]
    order_id: str
    client_id: str | None
    side: str
    quantity_unit: str | None
    margin_asset: str | None
    order_type: str
    status: str
    quantity: PaperAmountView
    executed_quantity: PaperAmountView
    price: PaperAmountView
    trigger_price: PaperAmountView
    update_time_ms: int | None
    source: PaperAccountSourceRef


@dataclass(frozen=True, slots=True)
class PaperFillView:
    key: str
    trade_id: str
    order_id: str
    client_id: str | None
    side: str
    quantity_unit: str | None
    quantity: PaperAmountView
    price: PaperAmountView
    commission: PaperAmountView
    commission_asset: str | None
    realized_pnl: PaperAmountView
    realized_pnl_asset: str | None
    event_time_ms: int
    gap_replay: bool
    source: PaperAccountSourceRef


@dataclass(frozen=True, slots=True)
class PaperGapView:
    key: str
    saved_event_id: str
    saved_sequence: int
    saved_revision: int
    processed_utc_ns: int
    restart_utc_ns: int


@dataclass(frozen=True, slots=True)
class PaperResultView:
    source: PaperAccountSourceRef
    from_utc_ns: int
    through_utc_ns: int
    quality: str
    coverage_complete: bool
    unreplayed_gaps: tuple[PaperGapView, ...]


@dataclass(frozen=True, slots=True)
class PaperAccountFrame:
    cut: PaperAccountReadCut
    initialized: bool
    after_sequence: int
    next_sequence: int
    has_more: bool
    balances: tuple[PaperBalanceView, ...]
    positions: tuple[PaperPositionView, ...]
    orders: tuple[PaperOrderView, ...]
    fills: tuple[PaperFillView, ...]
    results: tuple[PaperResultView, ...]
    source_bytes: int
    source_budget_basis: Literal["ORIGINAL_REPLAY_PAYLOAD_PREFIX"]
    schema: Literal["paper.account.page.v1"] = "paper.account.page.v1"
    book: Literal["PAPER"] = "PAPER"

    def payload(self) -> JsonObject:
        """Only these selected fields are transportable, never a FinancialCut dump."""
        return plain_object(asdict(self))
