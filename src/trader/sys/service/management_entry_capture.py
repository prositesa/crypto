"""Closed entry DATA for the original before-PRIMARY-FULL capture.

This is a Core leaf because selection uses the caller's actual Settings. It
owns no journal, first-fill actor, configuration observer or execution grant.
The caller supplies the accepted owner's original sealed entries.
"""

from __future__ import annotations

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
from trader_domain.learn_adapt import ParamValue
from trader_domain.manage_entry import EntryRefusal, entry_exit_profile
from trader_domain.manage_params import checked_values
from trader_domain.risk_intent import IntentAction, RiskBook, TradeIntent

if TYPE_CHECKING:
    from trader_domain.exchange_models import PositionDirection
    from trader_domain.manage_vocab import ExitProfile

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
