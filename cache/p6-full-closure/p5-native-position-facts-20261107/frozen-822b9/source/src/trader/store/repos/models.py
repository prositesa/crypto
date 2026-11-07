"""Explicit E4 row shapes with native types, not unstructured replacement records."""

from __future__ import annotations

from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, ClassVar, Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationInfo,
    field_validator,
    model_validator,
)

from trader_domain.canonical_json import loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json
from trader_domain.venues import VenueId, venue_of

if TYPE_CHECKING:
    from collections.abc import Mapping

MAX_SQL_INT = (1 << 63) - 1
Money = Annotated[Decimal, Field(strict=True, allow_inf_nan=False)]
Count = Annotated[StrictInt, Field(ge=0, le=MAX_SQL_INT)]
Revision = Annotated[StrictInt, Field(ge=1, le=MAX_SQL_INT)]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", validate_by_name=True)
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def scoped_listing(self) -> Record:
        venue = getattr(self, "venue", None)
        account = getattr(self, "venue_id", None)
        if venue is not None and account is not None and venue_of(venue) is not account:
            raise ValueError("repository account and listing segment differ")
        return self

    @field_validator("*", mode="after")
    @classmethod
    def canonical_documents(cls, value: object, info: ValidationInfo) -> object:
        if (
            info.field_name
            and info.field_name.endswith("_json")
            and value is not None
            and (
                type(value) is not str
                or canonical_json(loads_strict(value.encode("utf-8"))) != value
            )
        ):
            raise ValueError("repository JSON must use the accepted canonical encoder")
        return value


class TradeIntentRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "entry_price",
        "reduce_fraction",
        "leverage_request",
        "invalidation_price",
        "raw_confidence",
        "risk_reward",
        "expected_value_r",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ()
    intent_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    reference_symbol: StrictStr
    origin: StrictStr
    action: StrictStr
    state: StrictStr
    strategy_version_id: StrictStr
    decision_id: StrictStr | None = None
    trade_ref: StrictStr
    target_ref: StrictStr
    trigger_ref: StrictStr
    leg: Count
    order_kind: StrictStr | None = None
    entry_price: Money | None = None
    time_in_force: StrictStr | None = None
    sizing_json: StrictStr | None = None
    reduce_fraction: Money | None = None
    leverage_request: Money | None = None
    margin_type_pref: StrictStr | None = None
    protection_json: StrictStr | None = None
    invalidation_price: Money | None = None
    timeframe: StrictStr | None = None
    raw_confidence: Money | None = None
    risk_reward: Money | None = None
    expected_value_r: Money | None = None
    evidence_refs_json: StrictStr
    authority_ref: StrictStr | None = None
    authority_kind: StrictStr | None = None
    authority_valid_until_utc_ns: Count | None = None
    authority_scope_json: StrictStr | None = None
    opportunity_id: StrictStr | None = None
    created_utc_ns: Count
    content_hash: StrictStr
    intent_json: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class DispatchRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ("qty",)
    flag_fields: ClassVar[tuple[str, ...]] = ("reduce_only", "safety_exit")
    dk: StrictStr
    client_id: StrictStr | None = None
    intent_id: StrictStr
    purpose: StrictStr
    attempt: Count
    slice: Count
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    family: ContractFamily
    kind: StrictStr | None = None
    side: StrictStr | None = None
    qty: Money | None = None
    reduce_only: StrictBool
    origin: StrictStr
    trade_id: StrictStr | None = None
    safety_exit: StrictBool
    canonical_request: StrictStr
    request_hash: StrictStr
    sign_ts_ms: Count | None = None
    sign_ts: Count | None = None
    recv_window_ms: Count
    horizon_local_ns: Count
    state: StrictStr
    outcome_class: StrictStr | None = None
    exchange_id: StrictStr | None = None
    journal_source: StrictStr
    gate_request_sha256: StrictStr
    tx2_boot_id: StrictStr
    record_json: StrictStr
    reserved_utc_ns: Count
    sent_utc_ns: Count | None = None
    revision: Revision = 1
    ts_utc_ns: Count


class OrderRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "qty",
        "price",
        "trigger",
        "cum_qty",
        "avg_price",
        "terminal_unfilled_qty",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ("reduce_only", "close_position")
    client_id: StrictStr
    intent_id: StrictStr
    order_id: StrictStr | None = None
    algo_id: StrictStr | None = None
    kind: StrictStr
    side: StrictStr | None = None
    order_type: StrictStr | None = Field(default=None, alias="type")
    tif: StrictStr | None = None
    qty: Money | None = None
    price: Money | None = None
    trigger: Money | None = None
    reduce_only: StrictBool
    close_position: StrictBool | None = None
    state: StrictStr
    pending_op: StrictStr
    cum_qty: Money
    avg_price: Money | None = None
    terminal_unfilled_qty: Money | None = None
    er: StrictStr | None = None
    last_source: StrictStr | None = None
    last_exchange_T: Count | None = None  # noqa: N815 - exact planned SQL column  # noqa: N815 - exact planned SQL column
    origin: StrictStr
    purpose: StrictStr
    attempt: Count
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    family: ContractFamily
    margin_asset: StrictStr | None = None
    limit_set_hash: StrictStr | None = None
    verdict_id: StrictStr | None = None
    reservation_id: StrictStr | None = None
    strategy_version_id: StrictStr | None = None
    decision_id: StrictStr | None = None
    live_stage: StrictStr | None = None
    journal_source: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class OrderMachineRow(Record):
    """Audited PRIMARY machine DATA; never admission, send or absence authority."""

    dk: StrictStr
    client_id: StrictStr
    intent_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    request_hash: StrictStr
    boot_id: StrictStr
    baseline_json: StrictStr
    baseline_hash: StrictStr
    baseline_financial_head: StrictStr
    reservation_id: StrictStr
    current_json: StrictStr
    current_hash: StrictStr
    stage: StrictStr
    original_horizon_mono_ns: Count
    claim_mono_ns: Count | None = None
    claim_utc_ns: Count | None = None
    signed_ts_ms: Count | None = None
    horizon_mono_ns: Count | None = None
    clock_json: StrictStr | None = None
    financial_head: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class OrderEventRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    event_id: StrictStr
    dispatch_key: StrictStr | None = None
    client_id: StrictStr | None = None
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    source: StrictStr | None = None
    event_kind: StrictStr
    exchange_T: Count | None = None  # noqa: N815 - exact planned SQL column
    evidence_json: StrictStr
    evidence_hash: StrictStr
    ts_utc_ns: Count


class FillRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ("qty", "price", "commission", "realized_pnl")
    flag_fields: ClassVar[tuple[str, ...]] = ()
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    trade_id: StrictStr
    order_id: StrictStr
    client_id: StrictStr | None = None
    trade_ref: StrictStr | None = None
    side: StrictStr
    qty: Money
    price: Money
    commission: Money | None = None
    commission_asset: StrictStr | None = None
    realized_pnl: Money | None = None
    event_time_ms: Count
    ownership: StrictStr
    ts_utc_ns: Count


class ProtectionCheckRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "required_qty",
        "covered_qty",
        "declared_stop",
        "observed_stop",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ("verified",)
    check_id: StrictStr
    trade_id: StrictStr | None = None
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    stop_client_id: StrictStr | None = None
    stop_order_id: StrictStr | None = None
    required_qty: Money
    covered_qty: Money
    declared_stop: Money | None = None
    observed_stop: Money | None = None
    verified: StrictBool
    reason: StrictStr
    evidence_json: StrictStr
    ts_utc_ns: Count


class GuardJobRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ("quantity",)
    flag_fields: ClassVar[tuple[str, ...]] = ()
    job_id: StrictStr
    kind: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    trade_id: StrictStr | None = None
    state: StrictStr
    quantity: Money | None = None
    deadline_utc_ns: Count
    reason: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class PositionRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "signed_qty",
        "entry_price",
        "mark_price",
        "liquidation_price",
        "leverage",
        "unrealized_pnl",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ()
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    family: ContractFamily
    signed_qty: Money
    qty_unit: StrictStr
    entry_price: Money | None = None
    mark_price: Money | None = None
    liquidation_price: Money | None = None
    leverage: Money | None = None
    margin_type: StrictStr
    margin_asset: StrictStr
    unrealized_pnl: Money | None = None
    update_time_ms: Count | None = None
    owned_trade_id: StrictStr | None = None
    revision: Revision = 1
    ts_utc_ns: Count


class TradeRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "opened_qty",
        "closed_qty",
        "entry_price",
        "exit_price",
        "realized_pnl",
        "fees",
        "funding",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ()
    trade_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    side: StrictStr
    family: ContractFamily
    opened_qty: Money
    closed_qty: Money
    entry_price: Money | None = None
    exit_price: Money | None = None
    realized_pnl: Money | None = None
    fees: Money | None = None
    funding: Money | None = None
    margin_asset: StrictStr
    state: StrictStr
    opened_utc_ns: Count
    closed_utc_ns: Count | None = None
    revision: Revision = 1
    ts_utc_ns: Count


class TradeLegRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ("qty", "price", "fee")
    flag_fields: ClassVar[tuple[str, ...]] = ()
    leg_id: StrictStr
    trade_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    client_id: StrictStr | None = None
    kind: StrictStr
    qty: Money
    price: Money | None = None
    fee: Money | None = None
    fee_asset: StrictStr | None = None
    ts_utc_ns: Count


class AccountSnapshotRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "wallet_balance",
        "available_balance",
        "unrealized_pnl",
        "maker_fee",
        "taker_fee",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ()
    snapshot_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    margin_asset: StrictStr
    wallet_balance: Money
    available_balance: Money | None = None
    unrealized_pnl: Money | None = None
    maker_fee: Money | None = None
    taker_fee: Money | None = None
    fee_tier: Count | None = None
    exchange_time_ms: Count | None = None
    ts_utc_ns: Count


class IncomeRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ("amount",)
    flag_fields: ClassVar[tuple[str, ...]] = ()
    income_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr | None = None
    transaction_id: StrictStr
    income_type: StrictStr
    asset: StrictStr
    amount: Money
    event_time_ms: Count
    ts_utc_ns: Count


class QuarantineRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    quarantine_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    reason: StrictStr
    state: StrictStr
    report_id: StrictStr | None = None
    opened_utc_ns: Count
    closed_utc_ns: Count | None = None
    revision: Revision = 1
    ts_utc_ns: Count


class ExchangeCursorRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    cursor_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr | None = None
    kind: StrictStr
    cursor_value: StrictStr
    covered_until_ms: Count | None = None
    revision: Revision = 1
    ts_utc_ns: Count


class ReconciliationRunRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    report_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    trigger: StrictStr
    scope: StrictStr
    result: StrictStr
    exchange_as_of_utc_ns: Count
    ntc_json: StrictStr
    instructions_json: StrictStr
    report_json: StrictStr
    report_hash: StrictStr
    ts_utc_ns: Count


class ReconFindingRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    finding_id: StrictStr
    report_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue | None = None
    symbol: StrictStr | None = None
    drift: StrictStr
    severity: StrictStr
    action: StrictStr
    evidence_json: StrictStr
    ts_utc_ns: Count


class SecurityEventRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    event_id: StrictStr
    severity: StrictStr
    kind: StrictStr
    refs_json: StrictStr
    ts_utc_ns: Count


class SystemStateLogRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    state_id: StrictStr
    state: StrictStr
    ceiling: StrictStr
    aal: StrictStr
    reason: StrictStr
    ts_utc_ns: Count


class NtcWindowRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    window_id: StrictStr
    code: StrictStr
    book: RiskBook | None = None
    venue_id: VenueId | None = None
    start_utc_ns: Count
    end_utc_ns: Count | None = None
    reason: StrictStr
    ts_utc_ns: Count


class PhaseGateRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ("passed",)
    gate_id: StrictStr
    phase: Count
    name: StrictStr
    passed: StrictBool
    source_commit: StrictStr
    evidence_hash: StrictStr
    ts_utc_ns: Count


class LiveAuthorizationRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    authorization_id: StrictStr
    actor: StrictStr
    boot_id: StrictStr
    limit_set_hash: StrictStr
    scope_json: StrictStr
    expires_utc_ns: Count
    history_state: StrictStr
    evidence_ref: StrictStr
    ts_utc_ns: Count


class ConfigRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    key: StrictStr
    version: Count
    class_tag: StrictStr
    value_json: StrictStr
    value_hash: StrictStr
    actor: StrictStr
    ts_utc_ns: Count


class RiskLimitSetRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    limit_set_hash: StrictStr
    version: Count | None = None
    status: StrictStr | None = None
    label: StrictStr | None = None
    object_hash: StrictStr
    limits_json: StrictStr
    record_hash: StrictStr
    record_json: StrictStr
    ts_utc_ns: Count


class RiskCheckRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    check_id: StrictStr
    verdict_id: StrictStr | None = None
    intent_id: StrictStr
    book: RiskBook
    venue_id: VenueId | None = None
    venue: ContractVenue | None = None
    symbol: StrictStr | None = None
    decision: StrictStr | None = None
    effect: StrictStr | None = None
    inputs_hash: StrictStr | None = None
    limit_set_hash: StrictStr | None = None
    reservation_id: StrictStr | None = None
    limit_set_version: Count | None = None
    valid_until_utc_ns: Count | None = None
    intent_json: StrictStr
    verdict_json: StrictStr
    record_hash: StrictStr
    record_json: StrictStr
    ts_utc_ns: Count


class RiskEventRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    event_id: StrictStr
    book: RiskBook | None = None
    venue_id: VenueId | None = None
    kind: StrictStr
    event_json: StrictStr
    record_hash: StrictStr
    record_json: StrictStr
    ts_utc_ns: Count


class RiskStateRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "equity",
        "reference_capital",
        "risk_per_trade",
        "daily_loss",
        "drawdown",
        "fast",
        "f_cert",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ("durable", "day_latched")
    book: RiskBook
    scope_key: StrictStr
    scope_kind: StrictStr
    venue_id: VenueId | None = None
    durable: StrictBool
    status: StrictStr
    equity: Money
    reference_capital: Money
    nav_num: StrictStr
    nav_den: StrictStr
    hwm_nav_num: StrictStr
    hwm_nav_den: StrictStr
    hwm_closed_num: StrictStr
    hwm_closed_den: StrictStr
    day_latched: StrictBool
    day_key: Count
    risk_per_trade: Money
    daily_loss: Money
    drawdown: Money
    fast: Money
    f_cert: Money
    trips_json: StrictStr
    consecutive_losses: Count
    state_json: StrictStr
    state_hash: StrictStr
    record_hash: StrictStr
    record_json: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class RiskReservationRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "quantity",
        "filled_quantity",
        "retained_quantity",
        "worst_loss",
        "notional",
        "entry_price",
        "stop_price",
        "margin",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ()
    reservation_id: StrictStr
    intent_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    client_id: StrictStr | None = None
    quantity: Money
    filled_quantity: Money | None = None
    retained_quantity: Money | None = None
    worst_loss: Money | None = None
    notional: Money | None = None
    state: StrictStr
    valid_until_utc_ns: Count
    ledger_revision: Count
    entry_price: Money
    stop_price: Money
    margin: Money
    margin_asset: StrictStr
    direction: StrictStr
    trade_ref: StrictStr | None = None
    scope_kind: StrictStr
    scope_venue_id: VenueId | None = None
    filled_num: StrictStr
    filled_den: StrictStr
    retained_num: StrictStr
    retained_den: StrictStr
    reservation_json: StrictStr
    reservation_hash: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class ScenarioSetRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ()
    flag_fields: ClassVar[tuple[str, ...]] = ()
    scenario_set_hash: StrictStr
    version: Count | None = None
    scenarios_json: StrictStr
    record_hash: StrictStr
    record_json: StrictStr
    ts_utc_ns: Count


class PaperOrderRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "qty",
        "price",
        "trigger",
        "cum_qty",
        "avg_price",
        "terminal_unfilled_qty",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ("reduce_only", "close_position")
    client_id: StrictStr
    intent_id: StrictStr
    order_id: StrictStr | None = None
    algo_id: StrictStr | None = None
    kind: StrictStr
    side: StrictStr | None = None
    order_type: StrictStr | None = Field(default=None, alias="type")
    tif: StrictStr | None = None
    qty: Money | None = None
    price: Money | None = None
    trigger: Money | None = None
    reduce_only: StrictBool
    close_position: StrictBool | None = None
    state: StrictStr
    pending_op: StrictStr
    cum_qty: Money
    avg_price: Money | None = None
    terminal_unfilled_qty: Money | None = None
    er: StrictStr | None = None
    last_source: StrictStr | None = None
    last_exchange_T: Count | None = None  # noqa: N815 - exact planned SQL column  # noqa: N815 - exact planned SQL column
    origin: StrictStr
    purpose: StrictStr
    attempt: Count
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    family: ContractFamily
    margin_asset: StrictStr | None = None
    limit_set_hash: StrictStr | None = None
    verdict_id: StrictStr | None = None
    reservation_id: StrictStr | None = None
    strategy_version_id: StrictStr | None = None
    decision_id: StrictStr | None = None
    live_stage: StrictStr | None = None
    journal_source: StrictStr
    revision: Revision = 1
    ts_utc_ns: Count


class PaperFillRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = ("qty", "price", "commission", "realized_pnl")
    flag_fields: ClassVar[tuple[str, ...]] = ()
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    trade_id: StrictStr
    order_id: StrictStr
    client_id: StrictStr | None = None
    trade_ref: StrictStr | None = None
    side: StrictStr
    qty: Money
    price: Money
    commission: Money | None = None
    commission_asset: StrictStr | None = None
    realized_pnl: Money | None = None
    event_time_ms: Count
    ownership: StrictStr
    ts_utc_ns: Count


class PaperTradeRow(Record):
    money_fields: ClassVar[tuple[str, ...]] = (
        "opened_qty",
        "closed_qty",
        "entry_price",
        "exit_price",
        "realized_pnl",
        "fees",
        "funding",
    )
    flag_fields: ClassVar[tuple[str, ...]] = ()
    trade_id: StrictStr
    book: RiskBook
    venue_id: VenueId
    venue: ContractVenue
    symbol: StrictStr
    side: StrictStr
    family: ContractFamily
    opened_qty: Money
    closed_qty: Money
    entry_price: Money | None = None
    exit_price: Money | None = None
    realized_pnl: Money | None = None
    fees: Money | None = None
    funding: Money | None = None
    margin_asset: StrictStr
    state: StrictStr
    opened_utc_ns: Count
    closed_utc_ns: Count | None = None
    revision: Revision = 1
    ts_utc_ns: Count


# Exact row classes are the only SQL identifier source, never caller input.
RowDefinition = tuple[str, tuple[str, ...], bool]
ROW_TABLES: Final[Mapping[type[Record], RowDefinition]] = MappingProxyType(
    {
        TradeIntentRow: ("trade_intent", ("intent_id",), False),
        DispatchRow: ("dispatch", ("dk",), False),
        OrderRow: ("order", ("client_id",), False),
        OrderMachineRow: ("order_machine", ("dk",), False),
        OrderEventRow: ("order_event", ("event_id",), True),
        FillRow: ("fill", ("venue_id", "venue", "symbol", "trade_id"), True),
        ProtectionCheckRow: ("protection_check", ("check_id",), True),
        GuardJobRow: ("guard_job", ("job_id",), False),
        PositionRow: ("position", ("book", "venue_id", "venue", "symbol"), False),
        TradeRow: ("trade", ("trade_id",), False),
        TradeLegRow: ("trade_leg", ("leg_id",), True),
        AccountSnapshotRow: ("account_snapshot", ("snapshot_id",), True),
        IncomeRow: ("income", ("income_id",), True),
        QuarantineRow: ("quarantine", ("quarantine_id",), False),
        ExchangeCursorRow: ("exchange_cursor", ("cursor_id",), False),
        ReconciliationRunRow: ("reconciliation_run", ("report_id",), True),
        ReconFindingRow: ("recon_finding", ("finding_id",), True),
        SecurityEventRow: ("security_event", ("event_id",), True),
        SystemStateLogRow: ("system_state_log", ("state_id",), True),
        NtcWindowRow: ("ntc_window", ("window_id",), True),
        PhaseGateRow: ("phase_gate", ("gate_id",), True),
        LiveAuthorizationRow: ("live_authorization", ("authorization_id",), True),
        ConfigRow: ("config", ("key", "version"), True),
        RiskLimitSetRow: ("risk_limit_set", ("record_hash",), True),
        RiskCheckRow: ("risk_check", ("check_id",), True),
        RiskEventRow: ("risk_event", ("event_id",), True),
        RiskStateRow: ("risk_state", ("book", "scope_key"), False),
        RiskReservationRow: ("risk_reservation", ("reservation_id",), False),
        ScenarioSetRow: ("scenario_set", ("scenario_set_hash",), True),
        PaperOrderRow: ("paper_order", ("client_id",), False),
        PaperFillRow: ("paper_fill", ("venue_id", "venue", "symbol", "trade_id"), True),
        PaperTradeRow: ("paper_trade", ("trade_id",), False),
    }
)
