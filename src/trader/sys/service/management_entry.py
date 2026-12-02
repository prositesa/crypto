"""Closed management-entry DATA captured by the actual PRIMARY composition.

The accepted-decision owner supplies its existing decision and journal entries.
This module neither accepts a brain answer nor observes configuration generations.
Its bytes belong in the original PRIMARY FULL, before TX2; calling this builder
with Settings DATA alone proves no production capture or execution permission.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from pydantic import TypeAdapter

from trader.config.settings import Settings
from trader.sys.service.management_settings import management_settings
from trader_domain.brain_ids import Sha256Hex
from trader_domain.brain_outputs import DecisionAction, DecisionV2, structured_view
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV3,
    DecisionRecordV2,
    DecisionRecordV3,
    JournalEntry,
    chain,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.learn_adapt import ParamValue
from trader_domain.manage_entry import EntryRefusal, entry_exit_profile
from trader_domain.manage_params import checked_values
from trader_domain.manage_vocab import ExitProfile, ManageFilters
from trader_domain.plan_fire import split_plan_origin
from trader_domain.risk_intent import IntentAction, RiskBook, TradeIntent
from trader_domain.risk_money import FundingModel, funding_model_of

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader.execution.protection import Cover
    from trader.positions.manager import ManagedTrade, ManagementRecord
    from trader.store.repos.paper_protection import PaperManagementCurrentCut, PaperProtectionOrigin
    from trader.sys.service.management_fill_progress import PaperManagementFillCut
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader_domain.paper_ports import PaperFillFacts, PaperSaved
    from trader_domain.venue_models import OrderRequest, VenueFill

_FORMAT: Final = "trader.native-management-entry-origin.v1"
_ACCEPTED_ENTRY_FIELDS: Final = 3
_FIELDS: Final = frozenset(
    {
        "format",
        "intent",
        "decision",
        "decision_record_hash",
        "final_call_record_hash",
        "parameter_values",
        "tradfi_weekend_hold",
        "btc_shock_be",
    }
)
_ENTRY_ACTIONS: Final = {
    IntentAction.ENTER_LONG: DecisionAction.ENTER_LONG,
    IntentAction.ENTER_SHORT: DecisionAction.ENTER_SHORT,
}


@runtime_checkable
class AcceptedManagementEntries(Protocol):
    """The existing book-bound P9 read method, without a new authority projection."""

    def accepted_entry(
        self, decision_id: str
    ) -> tuple[DecisionV2, JournalEntry, JournalEntry] | None: ...


def _check_flag(value: object) -> None:
    if type(value) is not bool:
        raise TypeError("management entry flags are native bools")


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeManagementEntryOrigin:
    """One durable original-entry record, without current review-queue settings."""

    intent: TradeIntent
    decision: DecisionV2
    decision_record_hash: str
    final_call_record_hash: str
    parameter_values: tuple[ParamValue, ...]
    tradfi_weekend_hold: bool
    btc_shock_be: bool

    def __post_init__(self) -> None:
        if type(self.intent) is not TradeIntent or type(self.decision) is not DecisionV2:
            raise TypeError("native original intent and DecisionV2 required")
        intent, decision = self.intent, self.decision
        if (
            intent.book is not RiskBook.PAPER
            or decision.book is not intent.book
            or intent.decision_id is None
            or intent.symbol != decision.symbol
            or _ENTRY_ACTIONS.get(intent.action) is not decision.action
        ):
            raise ValueError("management entry belongs to one original PAPER decision")
        if (
            intent.protection is None
            or intent.protection.stop is None
            or intent.protection.stop.trigger_price != Decimal(decision.stop.price)
        ):
            raise ValueError("management entry preserves the original decision stop")
        for record_hash in (self.decision_record_hash, self.final_call_record_hash):
            TypeAdapter(Sha256Hex).validate_python(record_hash, strict=True)
        if type(self.parameter_values) is not tuple:
            raise TypeError("management entry values are an immutable tuple")
        checked_values(self.parameter_values)
        _check_flag(self.tradfi_weekend_hold)
        _check_flag(self.btc_shock_be)

    def entry_profile(
        self,
        *,
        fill_price: Decimal,
        fill_quantity: Decimal,
        fill_side: PositionDirection,
        expiry_close_ns: int | None = None,
        tradfi_session: bool = False,
        exchange_trail: bool = True,
    ) -> ExitProfile | EntryRefusal:
        """Use saved entry values and the actual first fill; never reread Settings."""
        return entry_exit_profile(
            self.decision,
            fill_price=fill_price,
            fill_quantity=fill_quantity,
            fill_side=fill_side,
            values=self.parameter_values,
            expiry_close_ns=expiry_close_ns,
            tradfi_session=tradfi_session,
            exchange_trail=exchange_trail,
            tradfi_weekend_hold=self.tradfi_weekend_hold,
            btc_shock_be=self.btc_shock_be,
        )


def capture_management_entry(
    settings: Settings,
    intent: TradeIntent,
    accepted: tuple[DecisionV2, JournalEntry, JournalEntry],
) -> NativeManagementEntryOrigin:
    """Bind the accepted owner's existing result; no parser or authority fallback."""
    if (
        type(settings) is not Settings
        or type(intent) is not TradeIntent
        or type(accepted) is not tuple
        or len(accepted) != _ACCEPTED_ENTRY_FIELDS
    ):
        raise TypeError("original Settings and accepted-entry tuple required")
    decision, decision_entry, final_entry = accepted
    if type(decision) is not DecisionV2:
        raise TypeError("the accepted owner's original DecisionV2 required")
    for entry in (decision_entry, final_entry):
        if (
            type(entry) is not JournalEntry
            or chain(entry.prev_hash, entry.record) != entry.record_hash
        ):
            raise ValueError("management entry preserves sealed original journal identities")
    record, final = decision_entry.record, final_entry.record
    if isinstance(record, DecisionRecordV2) and isinstance(final, AiCallRecord):
        book: str = record.book
    elif isinstance(record, DecisionRecordV3) and isinstance(final, AiCallRecordV3):
        origin = record.final_origin
        if origin is None or record.final_call_record_hash != final_entry.record_hash:
            raise ValueError("management entry requires the original PAPER FINAL origin")
        book = origin.book.value
    else:
        raise TypeError("original matching decision and FINAL call entry families required")
    link = record.outcome.final
    if (
        link is None
        or record.decision_id != intent.decision_id
        or book != intent.book.value
        or record.outcome.symbol != intent.symbol
        or record.outcome.action is not decision.action
        or (record.episode_id, record.cycle_id) != (final.episode_id, final.cycle_id)
        or (link.request_id, link.provider, link.account_id)
        != (final.request_id, final.result.provider_id, final.result.account_id)
        or record.outcome.pack_ref != final.pack_ref
        or link.structured_sha256 != canonical_sha256(structured_view(decision))
    ):
        raise ValueError("management entry references differ from the accepted original decision")
    selected = management_settings(settings)
    return NativeManagementEntryOrigin(
        intent=intent,
        decision=decision,
        decision_record_hash=decision_entry.record_hash,
        final_call_record_hash=final_entry.record_hash,
        parameter_values=selected.parameter_values,
        tradfi_weekend_hold=selected.tradfi_weekend_hold,
        btc_shock_be=selected.btc_shock_be,
    )


def management_entry_bytes(origin: NativeManagementEntryOrigin) -> bytes:
    """Canonical closed origin bytes; no raw FINAL call or lifetime token is copied."""
    if type(origin) is not NativeManagementEntryOrigin:
        raise TypeError("native management entry origin required")
    return canonical_bytes(
        {
            "format": _FORMAT,
            "intent": loads_strict(TypeAdapter(TradeIntent).dump_json(origin.intent)),
            "decision": loads_strict(TypeAdapter(DecisionV2).dump_json(origin.decision)),
            "decision_record_hash": origin.decision_record_hash,
            "final_call_record_hash": origin.final_call_record_hash,
            "parameter_values": loads_strict(
                TypeAdapter(tuple[ParamValue, ...]).dump_json(origin.parameter_values)
            ),
            "tradfi_weekend_hold": origin.tradfi_weekend_hold,
            "btc_shock_be": origin.btc_shock_be,
        }
    )


def decode_management_entry(raw: bytes) -> NativeManagementEntryOrigin:
    """Read only explicit stored values; absent legacy origins have no reconstruction."""
    data = loads_strict(raw)
    if (
        type(data) is not dict
        or set(data) != _FIELDS
        or data["format"] != _FORMAT
        or canonical_bytes(data) != raw
    ):
        raise ValueError("canonical closed management entry origin required")
    origin = NativeManagementEntryOrigin(
        intent=TypeAdapter(TradeIntent).validate_json(canonical_bytes(data["intent"]), strict=True),
        decision=TypeAdapter(DecisionV2).validate_json(
            canonical_bytes(data["decision"]), strict=True
        ),
        decision_record_hash=TypeAdapter(Sha256Hex).validate_python(
            data["decision_record_hash"], strict=True
        ),
        final_call_record_hash=TypeAdapter(Sha256Hex).validate_python(
            data["final_call_record_hash"], strict=True
        ),
        parameter_values=TypeAdapter(tuple[ParamValue, ...]).validate_json(
            canonical_bytes(data["parameter_values"]), strict=True
        ),
        tradfi_weekend_hold=TypeAdapter(bool).validate_python(
            data["tradfi_weekend_hold"], strict=True
        ),
        btc_shock_be=TypeAdapter(bool).validate_python(data["btc_shock_be"], strict=True),
    )
    if management_entry_bytes(origin) != raw:
        raise ValueError("management entry origin spelling differs")
    return origin


def _first_primary_fill(
    saved: PaperSaved, request: OrderRequest, fills: tuple[VenueFill, ...]
) -> PaperFillFacts:
    """The saved native tuple preserves Core fill order and its exact UTC ns."""
    rows = tuple(row for row in saved.transition.fills if row.fill.client_id == request.client_id)
    if not rows:
        raise ValueError("MANAGEMENT_FIRST_FILL_ORIGINAL_SAVED_FACT_REQUIRED")
    first = rows[0]
    fill = first.fill
    if (
        fill.scope != request.scope
        or fill.key != request.key
        or fill.side is not request.side
        or fill.ownership is not Ownership.OWN
        or fill not in fills
        or first.utc_ns // NS_PER_MS != fill.event_time_ms
    ):
        raise ValueError("MANAGEMENT_FIRST_FILL_NATIVE_IDENTITY_CHANGED")
    return first


def protected_primary_trade(
    entry: NativeManagementEntryOrigin,
    origin: PaperProtectionOrigin,
    cover: Cover,
    *,
    funding_model: FundingModel,
    expiry_close_ns: int | None,
    tradfi_session: bool,
    exchange_trail: bool,
) -> ManagedTrade | EntryRefusal:
    """Build initial management DATA from the saved policy and first own fill.

    The Store/Source must supply its verified current checkpoint. This pure
    agreement check grants no ownership, freshness, send or completion authority.
    Later cumulative PRIMARY quantity remains in origin/cover; it does not
    replace the immutable first-fill quantity, entry price or initial risk.
    """
    from trader.execution.protection import Cover, ProtectionStatus  # noqa: PLC0415 -- Load concrete checkpoint models only at the first-fill boundary.
    from trader.positions.manager import ManagedTrade  # noqa: PLC0415 -- Avoid loading manager/runtime dependencies during pre-TX2 entry capture.
    from trader.store.repos.paper_protection import PaperProtectionOrigin  # noqa: PLC0415 -- The Store does not import this Core leaf.

    if (
        type(entry) is not NativeManagementEntryOrigin
        or type(origin) is not PaperProtectionOrigin
        or type(cover) is not Cover
        or type(funding_model) is not FundingModel
    ):
        raise TypeError("native saved entry, protection origin, cover and funding model required")
    legacy_plan, _pending_fire = split_plan_origin(origin.plan_json.encode("ascii"))
    document = loads_strict(legacy_plan)
    if (
        type(document) is not dict
        or document.get("format") != "trader.native-plan-origin.v2"
        or document.get("management_entry_json") != management_entry_bytes(entry).decode("ascii")
        or canonical_bytes(document) != legacy_plan
    ):
        raise ValueError("MANAGEMENT_FIRST_FILL_SAVED_ENTRY_REQUIRED")
    spec = origin.spec
    if (
        origin.dispatch.key.purpose is not DispatchPurpose.PRIMARY
        or origin.dispatch.scope.book is not RiskBook.PAPER
        or spec.venue is not ContractVenue.USD_M
        or spec.min_notional is None
        or funding_model is not funding_model_of(spec.margin_model)
    ):
        raise ValueError("MANAGEMENT_FIRST_FILL_ORIGINAL_INSTRUMENT_REQUIRED")
    if (
        cover.status is not ProtectionStatus.VERIFIED
        or cover.trade.trade_id != origin.trade_id
        or cover.binding.intent_id != entry.intent.intent_id
        or origin.dispatch.key.intent_id != entry.intent.intent_id
        or entry.intent.instrument_key != origin.dispatch.instrument
        or cover.trade.scope != origin.dispatch.scope
        or cover.trade.key != spec.key
        or cover.trade.entry_client_ids != (origin.order.client_id,)
        or cover.binding.spec != spec
        or cover.binding.capabilities != origin.facts.capabilities
        or cover.trade.stop != origin.approval.stop
        or cover.fills != origin.fills
    ):
        raise ValueError("MANAGEMENT_FIRST_FILL_PROTECTED_ORIGIN_CHANGED")
    first = _first_primary_fill(origin.saved, origin.request, origin.fills)
    if first.fill.order_id != origin.order.order_id:
        raise ValueError("MANAGEMENT_FIRST_FILL_NATIVE_ORDER_CHANGED")
    profile = entry.entry_profile(
        fill_price=first.fill.price,
        fill_quantity=first.fill.quantity,
        fill_side=PositionDirection.LONG
        if first.fill.side is Side.BUY
        else PositionDirection.SHORT,
        expiry_close_ns=expiry_close_ns,
        tradfi_session=tradfi_session,
        exchange_trail=exchange_trail,
    )
    if isinstance(profile, EntryRefusal):
        return profile
    if profile.stop != origin.approval.stop.trigger_price:
        raise ValueError("MANAGEMENT_FIRST_FILL_ORIGINAL_STOP_CHANGED")
    return ManagedTrade(
        trade_ref=origin.trade_id,
        entry=entry.intent,
        profile=profile,
        funding_model=funding_model,
        filters=ManageFilters(
            tick=spec.tick,
            step=spec.market_step,
            min_qty=spec.market_min_qty,
            min_notional=spec.min_notional,
            contract_size=spec.contract_size,
        ),
        fill_ns=first.utc_ns,
        entry_client_id=origin.order.client_id,
    )


async def _collect_original_management_call(
    runtime: NativeManagementRuntime,
    key: tuple[object, ...],
    operation: Callable[[], Awaitable[ManagementRecord]],
) -> ManagementRecord:
    """Retain this call's actual child through timeout/cancellation cleanup.

    Collection reads the captured child's original result, even if another
    observer already retired its slot. It never re-enters the operation or
    renews a horizon. A foreign BUSY stays with its actual owner.
    """
    from trader.sys.service.management_runtime import join_management_original  # noqa: PLC0415 -- Keep pre-TX2 policy capture independent of the concrete Core runtime.

    previous = runtime._job  # noqa: SLF001 -- Same native composition, never a new task ledger.
    try:
        return await operation()
    except BaseException as original:
        job = runtime._job  # noqa: SLF001
        captured_key = runtime._key  # noqa: SLF001 -- This original child's actual runtime key.
        if previous is None and job is not None and captured_key == key:
            try:
                await join_management_original(job)
            except BaseException as physical:
                if physical is original:
                    raise
                raise BaseExceptionGroup(
                    "management observation and original operation failed", [original, physical]
                ) from None
            finally:
                runtime._retire(job, captured_key)  # noqa: SLF001 -- Identity retirement cannot touch another current financial child.
        raise


def _stored_management_entry(origin: PaperProtectionOrigin) -> NativeManagementEntryOrigin:
    from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError  # noqa: PLC0415 -- Concrete native boundary, outside pre-TX2 capture.

    document = loads_strict(origin.plan_json.encode("ascii"))
    if type(document) is not dict or not isinstance(
        image := document.get("management_entry_json"), str
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_MANAGEMENT_SAVED_ENTRY_POLICY_UNAVAILABLE"
        )
    return decode_management_entry(image.encode("ascii"))


def _management_fill_capture(current: PaperManagementCurrentCut) -> PaperManagementFillCut:
    from trader.sys.service.management_fill_progress import (  # noqa: PLC0415 -- Load the Core fill consumer only after the original Paper DATA read.
        PaperManagementFillCut,
        take_profit_binding_from_bytes,
    )

    return PaperManagementFillCut(
        saved=current.saved,
        trade=current.trade,
        dispatches=current.dispatches,
        take_profits=tuple(
            take_profit_binding_from_bytes(document)
            for document in current.take_profit_bindings or ()
        ),
    )


async def observe_management_current_cut(
    runtime: NativeManagementRuntime,
    source: NativePaperFinancialSource,
    trade_ref: str,
    *,
    deadline_ns: int,
) -> ManagementRecord:
    """After recovery/Paper FULL, ingest actual fills outside all Writer/Exec locks."""
    from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError  # noqa: PLC0415 -- Keep the pre-TX2 entry capture independent of native Source construction.

    current = await source.management_current_cut(trade_ref, deadline_ns=deadline_ns)
    if current is None:
        raise NativePaperFinancialUnavailableError(
            "PAPER_MANAGEMENT_CURRENT_WHOLE_DEBT_CLOSURE_REQUIRED"
        )
    return await _management_fill_capture(current).deliver(
        runtime,
        trade_ref=trade_ref,
        journal_deadline_ns=deadline_ns,
    )


async def open_protected_primary(
    runtime: NativeManagementRuntime,
    protection: NativePaperProtection,
    source: NativePaperFinancialSource,
    trade_ref: str,
    *,
    deadline_ns: int,
) -> None:
    """Join actual native DATA to one Core runtime, outside execution locks.

    The caller is the existing retained MARKET/request Task. The Paper Writer
    closes before Core I/O; neither database lock spans the other's operation.
    Only the saved first fill/policy creates a new record. Existing records are
    read first and recovered without recalculating their profile or deadline.
    """
    from trader.positions.native_journal import management_record_from_bytes  # noqa: PLC0415 -- Load the concrete codec only at the protected first-fill boundary.
    from trader.sys.service import paper_financial_source, paper_protection_records  # noqa: PLC0415 -- Keep pre-TX2 policy capture independent of native Source lifetimes.

    unavailable = paper_financial_source.NativePaperFinancialUnavailableError
    original, _binding = paper_financial_source._economic_bound(source)  # noqa: SLF001 -- Actual Source-owned Store binding.
    if runtime._owner._store is not original.store:  # noqa: SLF001 -- The factory borrows the SAME Core Store.
        raise unavailable("PAPER_MANAGEMENT_SAME_CORE_STORE_REQUIRED")
    core = runtime._owner  # noqa: SLF001 -- Same Core owner installed by the service factory.
    try:
        previous = await core.read_state(trade_ref, deadline_ns=deadline_ns)
    except BaseException as original_error:
        if core._caller is asyncio.current_task():  # noqa: SLF001 -- Drain only this caller's retained original READ.
            try:
                await core.drain_original()
            except BaseException as physical_error:
                if physical_error is original_error:
                    raise
                raise BaseExceptionGroup(
                    "management read and original Writer operation failed",
                    [original_error, physical_error],
                ) from None
        raise
    if previous is not None:
        record = management_record_from_bytes(previous)
        if (
            record.trade.trade_ref != trade_ref
            or record.trade.entry.book is not RiskBook.PAPER
            or record.trade.entry.instrument_key not in original.keys
        ):
            raise unavailable("PAPER_MANAGEMENT_SAVED_CORE_ENTRY_CHANGED")
        await recover_management_entry(runtime, trade_ref, deadline_ns=deadline_ns)
        await observe_management_current_cut(runtime, source, trade_ref, deadline_ns=deadline_ns)
        return
    captured = await source.management_current_cut(trade_ref, deadline_ns=deadline_ns)
    if captured is None:
        raise unavailable("PAPER_MANAGEMENT_CURRENT_WHOLE_DEBT_CLOSURE_REQUIRED")
    origin, raw = captured.origin, captured.cover_json
    entry = _stored_management_entry(origin)
    cover = paper_protection_records.decode_cover(
        raw,
        origin,
        current_boot_id=protection._owner.engine._boot_id,  # noqa: SLF001 -- Actual current native engine boot, never historical backfill.
        verify_deadline_ms=paper_protection_records.original_verify_deadline_ms(origin),
    )
    # This production adapter only admits Binance USD-M perpetuals. Its existing
    # entry contract has no dated expiry or TradFi session, and uses the existing
    # exchange-trailing policy. Other venues/segments need their actual producer.
    trade = protected_primary_trade(
        entry,
        origin,
        cover,
        funding_model=funding_model_of(origin.spec.margin_model),
        expiry_close_ns=None,
        tradfi_session=False,
        exchange_trail=True,
    )
    if isinstance(trade, EntryRefusal):
        raise unavailable("PAPER_MANAGEMENT_ENTRY_PROFILE_UNAVAILABLE")
    # Policy Q/Pe/R are frozen at the actual first fill. Initial current size and
    # the external cumulative baseline come together from this SAME current cut;
    # an equal current Q never implies that earlier exits were zero.
    opening, target = _management_fill_capture(captured).opening(trade)
    await _collect_original_management_call(
        runtime,
        ("open", trade, deadline_ns, opening, target),
        lambda: runtime.open(
            trade, journal_deadline_ns=deadline_ns, opening_fills=opening, take_profit=target
        ),
    )


async def recover_management_entry(
    runtime: NativeManagementRuntime, trade_ref: str, *, deadline_ns: int
) -> ManagementRecord:
    """Collect actual saved outcomes before any NEW-entry/current-Cover checks."""
    return await _collect_original_management_call(
        runtime,
        ("recover", trade_ref, deadline_ns),
        lambda: runtime.recover(trade_ref, journal_deadline_ns=deadline_ns),
    )
