"""Idempotent intent admission with explicit ownership and injected risk decisions."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Final, Protocol

from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, IntentAction, IntentOrigin, TradeIntent
from trader_domain.risk_ports import GateAnswer, RiskGate
from trader_domain.venues import InstrumentKey


class EntryRefusalFence(Protocol):
    """A restrictive current-startup check; no result can grant risk or execution."""

    def check(self, intent: TradeIntent) -> None: ...


@dataclass(frozen=True, slots=True)
class OccupiedInstruments:
    """Authoritative ownership facts, keyed by venue segment and symbol."""

    owners: Mapping[InstrumentKey, IntentOrigin]

    def __post_init__(self) -> None:
        if not isinstance(self.owners, Mapping):
            raise TypeError("occupancy must be an explicit instrument mapping")
        for key, origin in self.owners.items():
            if type(key) is not InstrumentKey:
                raise ValueError("every occupancy key must be an InstrumentKey")
            if type(origin) is not IntentOrigin:
                raise ValueError("every occupied instrument must have an explicit native origin")
        object.__setattr__(self, "owners", MappingProxyType(dict(self.owners)))

    def owner(self, key: InstrumentKey) -> IntentOrigin | None:
        return self.owners.get(key)


@dataclass(frozen=True, slots=True)
class IntakeResult:
    """The latest native risk answer or a local admission refusal."""

    intent: TradeIntent
    answer: GateAnswer | None = None
    refusal: RiskCode | None = None
    replayed: bool = False

    def __post_init__(self) -> None:
        if type(self.intent) is not TradeIntent:
            raise ValueError("a native TradeIntent is required")
        if self.answer is not None and type(self.answer) is not GateAnswer:
            raise ValueError("a native GateAnswer is required")
        if self.refusal is not None and type(self.refusal) is not RiskCode:
            raise ValueError("a native RiskCode is required")
        if (self.answer is None) == (self.refusal is None):
            raise ValueError("an intake result has exactly one answer or refusal")
        if type(self.replayed) is not bool:
            raise ValueError("the replay marker must be boolean")


@dataclass(slots=True)
class _IntentRecord:
    intent: TradeIntent
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    result: IntakeResult | None = None


class IntentIntake:
    """Serialize each intent id while keeping unrelated ids independent."""

    def __init__(self, risk_gate: RiskGate) -> None:
        if not isinstance(risk_gate, RiskGate):
            raise TypeError("a native RiskGate implementation is required")
        self._risk_gate = risk_gate
        self._records: dict[str, _IntentRecord] = {}
        self._entry_fence: EntryRefusalFence | None = None
        self._owned_entry_fence: EntryRefusalFence | None = None

    def bind_entry_refusal(self, fence: EntryRefusalFence) -> None:
        """Bind once; an existing restrictive check can never be replaced or cleared."""
        if (
            self._entry_fence is not None
            or self._owned_entry_fence is not None
            or not callable(getattr(fence, "check", None))
        ):
            raise ValueError("INTAKE_ENTRY_FENCE_BINDING_REFUSED")
        self._entry_fence = self._owned_entry_fence = fence

    def _check_entry_refusal(self, intent: TradeIntent) -> None:
        if intent.action not in NEW_TRADE_ACTIONS:
            return
        if self._entry_fence is not self._owned_entry_fence:
            raise ValueError("INTAKE_ENTRY_FENCE_CHANGED")
        if self._entry_fence is not None:
            self._entry_fence.check(intent)

    async def evaluate(self, intent: TradeIntent, occupancy: OccupiedInstruments) -> IntakeResult:
        """Evaluate once, returning the current result for an exact replay."""
        if type(intent) is not TradeIntent or type(occupancy) is not OccupiedInstruments:
            raise ValueError("native intent and explicit occupancy are required")
        self._check_entry_refusal(intent)
        record = self._records.get(intent.intent_id)
        if record is not None and record.intent != intent:
            return IntakeResult(intent, refusal=RiskCode.DUPLICATE_INTENT, replayed=True)
        if record is None:
            record = _IntentRecord(intent)
            self._records[intent.intent_id] = record
        async with record.lock:
            self._check_entry_refusal(intent)
            if record.result is not None:
                return replace(record.result, replayed=True)
            result = await self._decide(intent, occupancy)
            record.result = result
            return result

    def latest(self, intent: TradeIntent) -> IntakeResult | None:
        """The latest answer this intake gave ``intent``, or None when it never answered it.

        DATA for the ExecEngine's H5-02 recheck before dispatch: an answer for another request
        under the same intent id is the DUPLICATE_INTENT refusal, never that request's answer.
        """
        if type(intent) is not TradeIntent:
            raise ValueError("a native TradeIntent is required")
        record = self._records.get(intent.intent_id)
        if record is None or record.result is None:
            return None
        if record.intent != intent:
            return IntakeResult(intent, refusal=RiskCode.DUPLICATE_INTENT, replayed=True)
        return record.result

    async def recheck(self, prior: IntakeResult, occupancy: OccupiedInstruments) -> IntakeResult:
        """Recheck only the latest prior answer, never a stale or foreign receipt."""
        if type(prior) is not IntakeResult or type(occupancy) is not OccupiedInstruments:
            raise ValueError("a native prior result and explicit occupancy are required")
        record = self._records.get(prior.intent.intent_id)
        if record is None:
            raise ValueError("the intake does not hold this prior result")
        async with record.lock:
            if record.result is None or record.result.answer is not prior.answer:
                raise ValueError("only the latest prior result may be rechecked")
            if prior.answer is None:
                raise ValueError("a local refusal cannot be rechecked as a risk answer")
            result = await self._decide(record.intent, occupancy, prior.answer)
            record.result = result
            return result

    async def _decide(
        self,
        intent: TradeIntent,
        occupancy: OccupiedInstruments,
        prior: GateAnswer | None = None,
    ) -> IntakeResult:
        self._check_entry_refusal(intent)
        refusal = _ownership_refusal(intent, occupancy.owner(intent.instrument_key))
        if refusal is not None:
            return IntakeResult(intent, refusal=refusal)
        answer = (
            await self._risk_gate.evaluate(intent)
            if prior is None
            else await self._risk_gate.recheck(intent, prior)
        )
        self._check_entry_refusal(intent)
        if type(answer) is not GateAnswer:
            raise ValueError("RiskGate must return a native GateAnswer")
        if (answer.verdict.intent_id, answer.verdict.book, answer.verdict.venue) != (
            intent.intent_id,
            intent.book,
            intent.venue,
        ):
            raise ValueError("the risk answer belongs to another intent")
        if answer.approval is not None:
            answer.approval.verify()
        if answer.protection_approval is not None:
            answer.protection_approval.verify()
        return IntakeResult(intent, answer=answer)


MANUAL_ON_AI_ACTIONS: Final = frozenset(
    {IntentAction.CLOSE, IntentAction.REDUCE, IntentAction.CANCEL_ENTRY}
)
"""What his MANUAL intent may do on an AI-owned instrument (readme Q17, p17 PLAN 1055: he may
close a brain-managed position; widening its stop stays impossible). Only the actions that
``classify_effect`` always calls RISK_REDUCING pass to the RiskGate. Every entry, ADD, entry
replacement and MOVE_PROTECTION is refused here: intake holds no protection facts, so it cannot
tell a tightening move from a widening one."""


def ownership_refusal(intent: TradeIntent, occupancy: OccupiedInstruments) -> RiskCode | None:
    """The manual symbol lock and one-way netting of one intent against current ownership.

    An AI-origin intent on an instrument with his MANUAL trade or working order is refused
    RISK.SYMBOL_LOCKED_MANUAL; a MANUAL intent on an AI-owned instrument may only close, reduce
    or cancel an entry, else RISK.POSITION_CONFLICT; a second entry of the owner's own origin is
    RISK.POSITION_CONFLICT (P5 E11). The ExecEngine applies it under its instrument lock.
    """
    if type(intent) is not TradeIntent or type(occupancy) is not OccupiedInstruments:
        raise ValueError("native intent and explicit occupancy are required")
    return _ownership_refusal(intent, occupancy.owner(intent.instrument_key))


def _ownership_refusal(intent: TradeIntent, owner: IntentOrigin | None) -> RiskCode | None:
    if owner is None:
        return None
    if intent.origin is IntentOrigin.AI and owner is IntentOrigin.MANUAL:
        return RiskCode.SYMBOL_LOCKED_MANUAL
    if intent.origin is IntentOrigin.MANUAL and owner is IntentOrigin.AI:
        return None if intent.action in MANUAL_ON_AI_ACTIONS else RiskCode.POSITION_CONFLICT
    if intent.action in NEW_TRADE_ACTIONS:
        return RiskCode.POSITION_CONFLICT
    return None
