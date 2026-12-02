"""The M§9 provider performance view (``provperf``) on journals built by the real record builders.

Every value is SYNTHETIC: cycles two hours apart from ``pack_builders.AS_OF_MS`` (the boundaries,
label times and journal sealing of ``test_scores``), the default two-symbol pack with typed
regime statistics, forecast answers parsed by ``ForecastV1`` and labels made by
``OutcomeLabelRecord.of_direction``. Expected numbers are exact ``Fraction`` oracles computed
here, quantised as ``brain_scoring`` quantises them. Each named control runs the view on a
concrete journal and is shown RED on one in-memory mutant of ``provperf.py`` or of the
``scores.py`` join it reads (lesson 81).
"""

from __future__ import annotations

import ast
import hashlib
import sys
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from functools import cache, partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain.pack_builders import (
    ACCOUNT,
    evidence_pack,
    symbol_facts,
    symbol_stats,
    text,
)
from tests.unit.brain.test_scores import (
    CADENCE_MS,
    HOUR_S,
    NOW_NS,
    NS_PER_MS,
    REF_DELAY_MS,
    boundary,
    loaded,
    ready_ms,
    red,
    runtime_imports,
    sealed,
    trade_result_names,
)
from trader.agent.brain import provperf, scores
from trader_domain.brain_catalog import ProviderId, Role, TermsStatus
from trader_domain.brain_ids import cycle_id_of, episode_id_of, request_id_of
from trader_domain.brain_outputs import ForecastV1, PlanSide
from trader_domain.brain_pack import INSUFFICIENT_DATA, OutcomeClass, RegimeBucket
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    BrainAdminRecord,
    CheckStatus,
    CycleStartedRecord,
    DisabledReason,
    ForecastCall,
    OutcomeLabelRecord,
    PredictionRecord,
    ProviderBookState,
    ProviderStateRecord,
    SwitchReason,
)
from trader_domain.brain_scoring import ScoreCell, wilson_interval
from trader_domain.brain_targets import DirectionLabel, LabelStatus, VoidReason
from trader_domain.brain_weights import WeightPolicy
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
)
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from types import ModuleType

    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry, JournalRecord

A: Final = ProviderId.CLAUDE_CLI
B: Final = ProviderId.CODEX_CLI
C: Final = ProviderId.GROK_CLI
A3_CLI: Final = "3.0.1"
"""A's successor CLI major version (C32): its cell is a new learning cell."""
B_CLI: Final = "1.4.0"
C_CLI: Final = "0.9.3"
BTC: Final = "BTCUSDT"
ETH: Final = "ETHUSDT"
SYMBOLS: Final = ((BTC, "67000"), (ETH, "2500"))
UP: Final = OutcomeClass.UP
FLAT: Final = OutcomeClass.FLAT
DOWN: Final = OutcomeClass.DOWN
RIGHT_UP: Final = (60, 20, 20)
RIGHT_DOWN: Final = (20, 20, 60)
LEAN_UP: Final = (40, 35, 25)
LUCKY_UP: Final = (80, 10, 10)
UP_NORMAL: Final = ("1.2", "1.1")
"""(z24, vol_ratio) of the regime bucket UP_NORMAL (trend z24 >= 1, ratio below 1.3)."""
DOWN_HIGH: Final = ("-1.5", "1.4")
"""(z24, vol_ratio) of the regime bucket DOWN_HIGH (z24 <= -1, ratio >= 1.3)."""
FLOOR_CYCLES: Final = 25
"""Two labelled symbols a cycle: 50 rows, so an n_eff of 50 (HAC lag 0 at a 2 h cadence)."""
NEWCOMER: Final = 20
"""The first cycle of the newcomer C: 5 cycles, 10 rows shared with A, below the paired floor."""
RESTED: Final = 3
"""The cycle starts after cycle 24 that leave B out (cycles 25-27): one start in four names B,
the shape of a 3600 s cadence ramp against a 15-minute cycle."""
LAST: Final = 2 * FLOOR_CYCLES - 1
"""The last cycle of the 50-cycle journals (``successor`` and ``core_stopped``)."""
ACCOUNT_2: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ2"
"""A second account of B, added and never activated."""
ENROLLED_NS: Final = boundary(0) * NS_PER_MS - 100
"""Before cycle 0: B's account is added and activated, and its canary passes."""
STOP_NS: Final = boundary(FLOOR_CYCLES) * NS_PER_MS - 1
"""Just before the start of cycle 25: core journals B's row."""
START_DELAY_MS: Final = 20_000
"""How long after its boundary a start is journaled where a check says so: the default
``ai.early.cycle_offset_s``. ``cycle.py`` journals a start at the pack's ``as_of_exch_ms``, at or
after the boundary plus that offset."""
SETTINGS_BEFORE: Final = hashlib.sha256(b"settings before").hexdigest()
SETTINGS_AFTER: Final = hashlib.sha256(b"settings after").hexdigest()
SOURCE_PATH: Final = Path(provperf.__file__)
RUNTIME_PATH: Final = SOURCE_PATH.with_name("runtime.py")
BRAIN_ADMIN_PATH: Final = SOURCE_PATH.parents[2] / "sys" / "service" / "brain_admin.py"
SOURCE: Final = SOURCE_PATH.read_text(encoding="utf-8")
SCORES_SOURCE: Final = Path(scores.__file__).read_text(encoding="utf-8")
SCORES_IMPORT: Final = "from trader.agent.brain.scores import "
BOUND: Final = "scores_bound_for_provperf"
PROVPERF: Final = "provperf.py"
SCORES: Final = "scores.py"
GRID: Final = Decimal("1E-9")
PLANS: Final = {
    (BTC, PlanSide.LONG): ("LIMIT", "66900", "66000", "68500"),
    (BTC, PlanSide.SHORT): ("LIMIT", "67100", "68000", "65500"),
    (ETH, PlanSide.LONG): ("LIMIT", "2490", "2400", "2600"),
    (ETH, PlanSide.SHORT): ("LIMIT", "2510", "2600", "2400"),
}
"""Entry, stop and take-profit on the correct sides of each mark (stop as invalidation)."""


# --- the journal builders -----------------------------------------------------------------------


@dataclass(frozen=True)
class Row:
    """One brain's row of one symbol and its 1h label: ``h1`` None is the brain's own ABSTAIN;
    a VOID or EXCLUDED_LATE label has no outcome."""

    h1: tuple[int, int, int] | None = RIGHT_UP
    outcome: OutcomeClass = UP
    label: LabelStatus = LabelStatus.RESOLVED
    side: PlanSide = PlanSide.LONG
    confidence: int = 60


@dataclass(frozen=True)
class Brain:
    """One brain's FORECASTER call in a cycle: answered and parsed, failed (``failure``), or
    answered and refused by core's check (``refused``)."""

    provider: ProviderId
    rows: tuple[Row, Row] = (Row(), Row())
    cli_version: str = "2.1.292"
    latency_ms: int = 1
    failure: BrainReason | None = None
    refused: BrainReason | None = None


@dataclass(frozen=True)
class Cycle:
    """One cycle: its brains, the pack's regime statistics of both symbols, failed BULL calls of
    round 1 about BTCUSDT, and how long after its boundary its start is journaled (``started_ms``;
    only the start record moves: the view cuts calls by the boundary and labels by ``ready_ms``)."""

    brains: tuple[Brain, ...]
    stats: tuple[str, str] = UP_NORMAL
    regime: RegimeBucket = RegimeBucket.UP_NORMAL
    advisors: tuple[Brain, ...] = ()
    started_ms: int = 0


@dataclass(frozen=True)
class Journal:
    records: tuple[JournalRecord, ...]
    entries: tuple[JournalEntry, ...]
    packs: dict[str, EvidencePack]

    def without(self, kind: type[JournalRecord]) -> Journal:
        kept = tuple(row for row in self.records if type(row) is not kind)
        return Journal(kept, sealed(kept), self.packs)

    def plus(self, *records: JournalRecord) -> Journal:
        merged = (*self.records, *records)
        return Journal(merged, sealed(merged), self.packs)


def answer_row(symbol: str, row: Row) -> dict[str, Any]:
    """The JSON row of ``symbol`` as a CLI writes it (the keys of ``pack_builders``)."""
    side = PlanSide.NONE if row.h1 is None else row.side
    kind, entry, stop, take_profit = PLANS.get((symbol, side), ("NONE", "", "", ""))
    up, flat, down = RIGHT_UP if row.h1 is None else row.h1
    triplet = {"up_pct": up, "flat_pct": flat, "down_pct": down}
    return {
        "symbol": symbol,
        "status": "ABSTAIN" if row.h1 is None else "FORECAST",
        "abstain_reason": "INSUFFICIENT_DATA" if row.h1 is None else "NONE",
        "h1": triplet,
        "h4": triplet,
        "regime_view": "UPTREND",
        "plan": {
            "side": side.value,
            "order_kind": kind,
            "entry": entry,
            "stop": stop,
            "take_profit": take_profit,
            "timeframe": "1h",
            "max_hold_min": 240,
            "p_tp_first_pct": 55,
        },
        "confidence_pct": row.confidence,
        "rationale": "Higher lows on 1h; volume above its mean.",
        "invalidation": {"price": stop, "condition": "a 1h close beyond the stop"},
        "data_used": [f"{symbol}.stats", f"{symbol}.bars1h"],
    }


def result_of(request: str, brain: Brain, raw: str | None, at: int) -> BrainCallResult:
    ok = brain.failure is None
    return BrainCallResult(
        request_id=request,
        outcome=CallOutcome.OK if ok else CallOutcome.ABSTAIN,
        reason=brain.failure,
        detail_code=None,
        provider_id=brain.provider,
        account_id=ACCOUNT,
        model="model-a",
        model_reported=None,
        cli_version=brain.cli_version,
        output_json=raw if ok else None,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest() if ok and raw else None,
        started_utc_ns=at,
        received_utc_ns=at + brain.latency_ms * NS_PER_MS,
        latency_ms=brain.latency_ms,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0 if ok else None,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )


def forecast_call(index: int, brain: Brain, pack: EvidencePack, raw: str) -> AiCallRecord:
    cycle_id = cycle_id_of(boundary(index))
    request = request_id_of(cycle_id, Role.FORECASTER, brain.provider, 0)
    at = boundary(index) * NS_PER_MS
    check = CheckStatus.PARSED
    if brain.failure is not None:
        check = CheckStatus.NOT_CHECKED
    elif brain.refused is not None:
        check = CheckStatus.ABSTAIN
    return AiCallRecord(
        at_utc_ns=at + brain.latency_ms * NS_PER_MS + 2,
        request_id=request,
        cycle_id=cycle_id,
        episode_id=None,
        symbol=None,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="brain.forecast.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        prompt_sha256="a" * 64,
        deadline_utc_ns=at + 600 * 1_000 * NS_PER_MS,
        result=result_of(request, brain, raw, at),
        check=check,
        check_reason=brain.refused,
        check_message=None,
    )


def advisor_call(index: int, brain: Brain, pack: EvidencePack) -> AiCallRecord:
    """A failed BULL call of round 1 about BTCUSDT in cycle ``index``."""
    cycle_id = cycle_id_of(boundary(index))
    episode = episode_id_of(cycle_id, BTC)
    request = request_id_of(episode, Role.BULL, brain.provider, 0, round_no=1)
    at = boundary(index) * NS_PER_MS + 10 * 1_000 * NS_PER_MS
    return AiCallRecord(
        at_utc_ns=at + brain.latency_ms * NS_PER_MS + 2,
        request_id=request,
        cycle_id=cycle_id,
        episode_id=episode,
        symbol=BTC,
        role=Role.BULL,
        purpose=CallPurpose.DECISION,
        round_no=1,
        attempt=0,
        output_schema_id="brain.advisor.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        prompt_sha256="b" * 64,
        deadline_utc_ns=at + 150 * 1_000 * NS_PER_MS,
        result=result_of(request, brain, None, at),
        check=CheckStatus.NOT_CHECKED,
        check_reason=None,
        check_message=None,
    )


def probe_call(index: int, brain: Brain) -> AiCallRecord:
    """An answered canary (PROBE) call; no cycle start is journaled for ``index``."""
    cycle_id = cycle_id_of(boundary(index))
    request = request_id_of(cycle_id, Role.FORECASTER, brain.provider, 0)
    at = boundary(index) * NS_PER_MS
    return AiCallRecord(
        at_utc_ns=at + brain.latency_ms * NS_PER_MS + 2,
        request_id=request,
        cycle_id=cycle_id,
        episode_id=None,
        symbol=None,
        role=Role.FORECASTER,
        purpose=CallPurpose.PROBE,
        round_no=0,
        attempt=0,
        output_schema_id="brain.forecast.v1",
        pack_sha256=None,
        pack_ref=None,
        prompt_sha256="c" * 64,
        deadline_utc_ns=at + 60 * 1_000 * NS_PER_MS,
        result=result_of(request, brain, '{"ok": true}', at),
        check=CheckStatus.NOT_CHECKED,
        check_reason=None,
        check_message=None,
    )


def switch(provider: ProviderId, verb: AdminVerb, at_utc_ns: int) -> BrainAdminRecord:
    """The user's ``brain.provider.enable`` or ``brain.provider.disable`` of ``provider``, as
    ``brain_admin`` journals it before it takes effect (C5): an enable names the active account
    and the terms shown."""
    enable = verb is AdminVerb.PROVIDER_ENABLE
    return BrainAdminRecord(
        at_utc_ns=at_utc_ns,
        verb=verb,
        actor="HUMAN",
        device_id="phone-1",
        provider_id=provider,
        account_id=ACCOUNT if enable else None,
        before_sha256=SETTINGS_BEFORE,
        after_sha256=SETTINGS_AFTER,
        terms_status=TermsStatus.ALLOWED if enable else None,
        switch_reason=None,
        code_chars=None,
    )


def out_of_quota(provider: ProviderId, at_utc_ns: int, until_utc_ns: int) -> ProviderStateRecord:
    """``provider``'s account, OK until then, hits its subscription quota until
    ``until_utc_ns``."""
    return ProviderStateRecord(
        at_utc_ns=at_utc_ns,
        provider_id=provider,
        account_id=ACCOUNT,
        previous=ProviderBookState.OK,
        state=ProviderBookState.QUOTA,
        until_utc_ns=until_utc_ns,
        disabled_reason=None,
        cause=None,
        consecutive_faults=0,
    )


def account_act(verb: AdminVerb, account: str, at_utc_ns: int) -> BrainAdminRecord:
    """The user's ``brain.account.add`` or ``brain.account.activate`` of B's ``account``, as
    ``brain_admin`` journals it: an add names the terms shown, an activation its switch reason."""
    return BrainAdminRecord(
        at_utc_ns=at_utc_ns,
        verb=verb,
        actor="HUMAN",
        device_id="phone-1",
        provider_id=B,
        account_id=account,
        before_sha256=SETTINGS_BEFORE,
        after_sha256=SETTINGS_AFTER,
        terms_status=TermsStatus.ALLOWED if verb is AdminVerb.ACCOUNT_ADD else None,
        switch_reason=SwitchReason.OTHER if verb is AdminVerb.ACCOUNT_ACTIVATE else None,
        code_chars=None,
    )


CAUSES: Final = {
    ProviderBookState.DISABLED: BrainReason.ACCOUNT_BLOCKED,
    ProviderBookState.SIGN_IN_NEEDED: BrainReason.NOT_SIGNED_IN,
}
"""The result reason after which ``runtime._state`` journals the state."""


def moved(
    account: str | None,
    previous: ProviderBookState | None,
    state: ProviderBookState,
    at_utc_ns: int,
) -> ProviderStateRecord:
    """B's row of ``account`` (None: provider-level) from ``previous`` to ``state``, as
    ``runtime._set_state`` journals it; DISABLED after ACCOUNT_BLOCKED names BLOCKED."""
    return ProviderStateRecord(
        at_utc_ns=at_utc_ns,
        provider_id=B,
        account_id=account,
        previous=previous,
        state=state,
        until_utc_ns=None,
        disabled_reason=DisabledReason.BLOCKED if state is ProviderBookState.DISABLED else None,
        cause=CAUSES.get(state),
        consecutive_faults=0,
    )


def enrolled(*, second: bool = False) -> tuple[JournalRecord, ...]:
    """Before cycle 0: the user adds B's account (``brain_admin`` journals NEW) and activates it,
    and its canary passes (CHECKING, then OK). ``second``: the user also adds a second account,
    never activated (NEW)."""
    at = ENROLLED_NS
    records: list[JournalRecord] = [
        account_act(AdminVerb.ACCOUNT_ADD, ACCOUNT, at),
        moved(ACCOUNT, None, ProviderBookState.NEW, at + 1),
        account_act(AdminVerb.ACCOUNT_ACTIVATE, ACCOUNT, at + 2),
        moved(ACCOUNT, ProviderBookState.NEW, ProviderBookState.CHECKING, at + 3),
        moved(ACCOUNT, ProviderBookState.CHECKING, ProviderBookState.OK, at + 4),
    ]
    if second:
        records += [
            account_act(AdminVerb.ACCOUNT_ADD, ACCOUNT_2, at + 5),
            moved(ACCOUNT_2, None, ProviderBookState.NEW, at + 6),
        ]
    return tuple(records)


def label_of(index: int, prediction: PredictionRecord, row: Row) -> OutcomeLabelRecord:
    resolved = row.label is LabelStatus.RESOLVED
    reference = boundary(index) + REF_DELAY_MS
    return OutcomeLabelRecord.of_direction(
        DirectionLabel(
            status=row.label,
            void_reason=VoidReason.GAP if row.label is LabelStatus.VOID else None,
            outcome=row.outcome if resolved else None,
            log_return=Decimal("0.004987542") if resolved else None,
            p_ref=Decimal(67000) if resolved else None,
            p_end=Decimal(67335) if resolved else None,
            ref_open_ms=reference,
            end_ms=reference + HOUR_S * 1_000,
            ready_ms=ready_ms(index),
        ),
        subject_id=prediction.prediction_id,
        horizon_s=HOUR_S,
        at_utc_ns=boundary(index) * NS_PER_MS + 4_000_000_000,
    )


def pack_of(index: int, cycle: Cycle) -> EvidencePack:
    z24, vol_ratio = cycle.stats
    stats = symbol_stats().model_copy(update={"z24": Decimal(z24), "vol_ratio": Decimal(vol_ratio)})
    facts = [
        symbol_facts(symbol, mark).model_copy(update={"stats": stats, "regime": cycle.regime})
        for symbol, mark in SYMBOLS
    ]
    return evidence_pack(*facts, as_of_ms=boundary(index))


def brain_records(index: int, brain: Brain, pack: EvidencePack) -> list[JournalRecord]:
    """The brain's call, then (answered and parsed) its predictions and their 1h labels."""
    raw = text(
        {
            "schema_id": "brain.forecast.v1",
            "pack_hash": pack.pack_ref,
            "forecasts": [
                answer_row(symbol, row)
                for (symbol, _), row in zip(SYMBOLS, brain.rows, strict=True)
            ],
        }
    )
    call = forecast_call(index, brain, pack, raw)
    if call.check is not CheckStatus.PARSED:
        return [call]
    forecast = ForecastCall(
        call.cycle_id,
        call.request_id,
        brain.provider,
        ACCOUNT,
        "model-a",
        Role.FORECASTER,
        pack.pack_ref,
        boundary(index),
        boundary(index) + 4_000,
    )
    predictions = [
        PredictionRecord.of_row(row, forecast, at_utc_ns=boundary(index) * NS_PER_MS + 3)
        for row in ForecastV1.model_validate_json(raw).forecasts
    ]
    labels = [
        label_of(index, prediction, row)
        for prediction, row in zip(predictions, brain.rows, strict=True)
    ]
    return [call, *predictions, *labels]


def journal(*cycles: Cycle, extra: Sequence[JournalRecord] = ()) -> Journal:
    records: list[JournalRecord] = []
    packs: dict[str, EvidencePack] = {}
    for index, cycle in enumerate(cycles):
        pack = pack_of(index, cycle)
        packs[pack.content_sha256()] = pack
        records.append(
            CycleStartedRecord(
                at_utc_ns=(boundary(index) + cycle.started_ms) * NS_PER_MS,
                cycle_id=cycle_id_of(boundary(index)),
                boundary_exch_ms=boundary(index),
                pack_sha256=pack.content_sha256(),
                pack_ref=pack.pack_ref,
                symbols=(BTC, ETH),
                providers=tuple(sorted({brain.provider for brain in cycle.brains}, key=str)),
            )
        )
        for brain in cycle.brains:
            records += brain_records(index, brain, pack)
        records += [advisor_call(index, brain, pack) for brain in cycle.advisors]
    merged = (*records, *extra)
    return Journal(merged, sealed(merged), packs)


def both(row: Row) -> tuple[Row, Row]:
    return row, row


def right(outcome: OutcomeClass, confidence: int = 60) -> Row:
    """The forecast that puts 60% on the outcome, with the plan of its side."""
    if outcome is UP:
        return Row(RIGHT_UP, UP, side=PlanSide.LONG, confidence=confidence)
    return Row(RIGHT_DOWN, outcome, side=PlanSide.SHORT, confidence=confidence)


def wrong(outcome: OutcomeClass) -> Row:
    """The forecast that puts 60% on the other side of the outcome, with the plan of that side."""
    if outcome is UP:
        return Row(RIGHT_DOWN, UP, side=PlanSide.SHORT)
    return Row(RIGHT_UP, outcome, side=PlanSide.LONG)


def lean(outcome: OutcomeClass, confidence: int = 60) -> Row:
    """A mild LONG forecast whatever the outcome."""
    return Row(LEAN_UP, outcome, side=PlanSide.LONG, confidence=confidence)


def sure(outcome: OutcomeClass, percent: int = 80) -> Row:
    """The forecast that puts ``percent`` on the outcome (UP or DOWN) and splits the rest."""
    rest = (100 - percent) // 2
    if outcome is UP:
        return Row((percent, rest, rest), UP, side=PlanSide.LONG)
    return Row((rest, rest, percent), outcome, side=PlanSide.SHORT)


def outcomes(count: int = FLOOR_CYCLES) -> list[OutcomeClass]:
    return [UP if index % 2 == 0 else DOWN for index in range(count)]


@cache
def separated(confidence_a: int, confidence_b: int) -> Journal:
    """25 cycles: A puts 60% on every outcome, B always leans UP (both symbols labelled)."""
    return journal(
        *(
            Cycle(
                (
                    Brain(A, both(right(outcome, confidence_a))),
                    Brain(B, both(lean(outcome, confidence_b)), cli_version=B_CLI),
                )
            )
            for outcome in outcomes()
        )
    )


@cache
def wrong_side() -> Journal:
    """25 cycles of A alone, 60% on the wrong side every time: worse than the climatology."""
    return journal(*(Cycle((Brain(A, both(wrong(outcome))),)) for outcome in outcomes()))


@cache
def near_tie() -> Journal:
    """25 cycles: B forecasts exactly as A except one row (cycle 0, BTCUSDT), where it leans."""
    cycles = []
    for index, outcome in enumerate(outcomes()):
        rows = both(right(outcome))
        others = (lean(outcome), rows[1]) if index == 0 else rows
        cycles.append(Cycle((Brain(A, rows), Brain(B, others, cli_version=B_CLI))))
    return journal(*cycles)


def successor_cycles(rival: Callable[[OutcomeClass], Row], *, stays: bool) -> list[Cycle]:
    """The 50 cycles of ``successor``: B forecasts ``rival`` rows beside A2 in cycles 0-24 and,
    from cycle 25, is no longer asked or, ``stays``, is asked and every call of B times out."""
    cycles: list[Cycle] = []
    for index, outcome in enumerate(outcomes(2 * FLOOR_CYCLES)):
        brains: tuple[Brain, ...]
        if index < FLOOR_CYCLES:
            brains = (
                Brain(A, both(right(outcome))),
                Brain(B, both(rival(outcome)), cli_version=B_CLI),
            )
        else:
            failing = Brain(B, cli_version=B_CLI, failure=BrainReason.TIMEOUT)
            brains = (
                Brain(A, both(right(outcome)), cli_version=A3_CLI),
                *((failing,) if stays else ()),
            )
        cycles.append(Cycle(brains))
    return cycles


@cache
def successor(rival: Callable[[OutcomeClass], Row] = lean, *, stays: bool = False) -> Journal:
    """50 cycles: A puts 60% on every outcome, on CLI 2 in the first 25 cycles and on CLI 3 in the
    last 25 (C32: a new cell); B forecasts ``rival`` rows (by default it leans UP) beside A2. When
    A3 comes, the user has switched B off (a ``brain.provider.disable`` journaled just before the
    start of cycle 25) and B is no longer asked (the newest cycle starts name A only), or,
    ``stays``, B stays enabled, is still asked and every call of B times out. A2 has one UP cycle
    more than A3 (13 against 12), so the larger mean skill of the two."""
    off = switch(B, AdminVerb.PROVIDER_DISABLE, boundary(FLOOR_CYCLES) * NS_PER_MS - 1)
    return journal(*successor_cycles(rival, stays=stays), extra=() if stays else (off,))


@cache
def core_stopped(
    state: ProviderBookState = ProviderBookState.DISABLED, account: str | None = ACCOUNT
) -> Journal:
    """``successor(sure)``, but core stops B instead of the user (the r4c rereview's case): B's
    account is enrolled before cycle 0 and, just before the start of cycle 25, core journals B's
    row ``state`` (DISABLED with BLOCKED after ACCOUNT_BLOCKED, SIGN_IN_NEEDED after
    NOT_SIGNED_IN, as ``runtime._state`` writes them) for ``account``: the account in effect,
    ``ACCOUNT_2`` (a second account, added and never activated) or None (a provider-level row).
    B is never switched off; the starts of cycles 25-49 name A only."""
    previous: ProviderBookState | None = None
    if account == ACCOUNT:
        previous = ProviderBookState.OK
    elif account == ACCOUNT_2:
        previous = ProviderBookState.NEW
    stop = moved(account, previous, state, STOP_NS)
    extra = (*enrolled(second=account == ACCOUNT_2), stop)
    return journal(*successor_cycles(sure, stays=False), extra=extra)


@cache
def re_enabled() -> Journal:
    """``core_stopped()``, and the user switches B off in cycle 26 and on again just before the
    start of cycle 49. No row follows core's stop: ``_prepare`` refuses even B's canary through
    ``_eligible_state``, so B cannot forecast again until a human repairs its account."""
    return core_stopped().plus(
        switch(B, AdminVerb.PROVIDER_DISABLE, boundary(FLOOR_CYCLES + 1) * NS_PER_MS),
        switch(B, AdminVerb.PROVIDER_ENABLE, boundary(LAST) * NS_PER_MS - 1),
    )


@cache
def repaired() -> Journal:
    """``core_stopped()``, and just before the start of cycle 49 a human repairs B's account: its
    sign-in journals SIGNING_IN, then CHECKING, and its canary passes (OK)."""
    at = boundary(LAST) * NS_PER_MS - 3
    return core_stopped().plus(
        moved(ACCOUNT, ProviderBookState.DISABLED, ProviderBookState.SIGNING_IN, at),
        moved(ACCOUNT, ProviderBookState.SIGNING_IN, ProviderBookState.CHECKING, at + 1),
        moved(ACCOUNT, ProviderBookState.CHECKING, ProviderBookState.OK, at + 2),
    )


@cache
def visited(visitor: Brain, cycles: int) -> Journal:
    """25 cycles of A putting 60% on every outcome; ``visitor`` forecasts beside A in the last
    ``cycles`` cycles, so the newest cycle start still names it (its rows are written for the
    outcome UP of the last cycle, 24, or VOID)."""
    return journal(
        *(
            Cycle(
                (
                    Brain(A, both(right(outcome))),
                    *((visitor,) if index >= FLOOR_CYCLES - cycles else ()),
                )
            )
            for index, outcome in enumerate(outcomes())
        )
    )


@cache
def newcomer() -> Journal:
    """25 cycles of A putting 60% on every outcome; C comes in cycle ``NEWCOMER`` and puts 80%
    (BTCUSDT) and 70% (ETHUSDT) on every outcome: 10 rows shared with A, each better than A's by
    a Brier difference of -0.18 or -0.105."""
    return journal(
        *(
            Cycle(
                (
                    Brain(A, both(right(outcome))),
                    *(
                        (Brain(C, (sure(outcome), sure(outcome, 70)), cli_version=C_CLI),)
                        if index >= NEWCOMER
                        else ()
                    ),
                )
            )
            for index, outcome in enumerate(outcomes())
        )
    )


@cache
def rested() -> Journal:
    """29 cycles of A putting 60% on every outcome; B puts 80% (BTCUSDT) and 70% (ETHUSDT) on
    every outcome beside A in cycles 0-24 and 28: 50 rows shared with A by cycle 24, each better
    than A's by a Brier difference of -0.18 or -0.105. Just before cycle 25, B's account hits its
    subscription quota until cycle 28 (a journaled QUOTA transition), so the starts of cycles
    25-27 name A only (``RESTED``) and cycle 28 names B again. B is never switched off."""
    cycles: list[Cycle] = []
    for index, outcome in enumerate(outcomes(FLOOR_CYCLES + RESTED + 1)):
        rival = Brain(B, (sure(outcome), sure(outcome, 70)), cli_version=B_CLI)
        resting = FLOOR_CYCLES <= index < FLOOR_CYCLES + RESTED
        cycles.append(Cycle((Brain(A, both(right(outcome))), *(() if resting else (rival,)))))
    quota = out_of_quota(
        B,
        boundary(FLOOR_CYCLES) * NS_PER_MS - 1,
        boundary(FLOOR_CYCLES + RESTED) * NS_PER_MS - 1,
    )
    return journal(*cycles, extra=(*enrolled(), quota))


VOID_RIVAL: Final = Brain(B, both(Row(label=LabelStatus.VOID)), cli_version=B_CLI)
"""B in every cycle, every label VOID: rows, no loss, no scored row shared with A."""
TINY_RIVAL: Final = Brain(B, (lean(UP), wrong(UP)), cli_version=B_CLI)
"""B in the last cycle only, worse than A on both rows by two different Brier differences."""
LUCKY_ONE: Final = Brain(C, both(Row(LUCKY_UP, UP)), cli_version=C_CLI)
"""C in the last cycle only, 80% on the outcome: a larger mean skill than A's, on two rows (the
same Brier difference on both: no variance, so no paired statistic)."""


# --- running the view ---------------------------------------------------------------------------


def perf(
    module: ModuleType,
    given: Journal,
    as_of_ms: int,
    *,
    min_n_eff: int | None = None,
    entries: Sequence[JournalEntry] | None = None,
) -> Any:
    weights = WeightPolicy() if min_n_eff is None else WeightPolicy(min_n_eff=min_n_eff)
    return module.provider_performance(
        given.entries if entries is None else entries,
        load_pack=given.packs.get,
        as_of_ms=as_of_ms,
        policy=module.ScorePolicy(cadence_s=CADENCE_MS // 1_000, weights=weights),
    )


def refusal(module: ModuleType, run: Callable[[], object]) -> str:
    try:
        run()
    except module.ScoreRefusedError as error:
        return str(error.code)
    raise AssertionError("the view did not refuse")


def cell(provider: ProviderId = A, cli_major: int = 2) -> ScoreCell:
    return ScoreCell(
        provider=provider,
        model_id="model-a",
        cli_major=cli_major,
        role=Role.FORECASTER,
        horizon_s=HOUR_S,
    )


def row_of(result: Any, provider: ProviderId, view: str, bucket: str) -> Any:
    (found,) = [
        row
        for row in result.rows
        if (row.cell.provider, row.view.value, row.bucket) == (provider, view, bucket)
    ]
    return found


def row_at(result: Any, at: ScoreCell, view: str, bucket: str) -> Any:
    (found,) = [
        row for row in result.rows if (row.cell, row.view.value, row.bucket) == (at, view, bucket)
    ]
    return found


def leader_of(result: Any, regime: RegimeBucket) -> Any:
    (found,) = [row for row in result.strongest if row.regime is regime]
    return found


def buckets(result: Any, provider: ProviderId = A) -> list[tuple[str, str, int]]:
    return [
        (row.view.value, row.bucket, row.labelled)
        for row in result.rows
        if row.cell.provider is provider
    ]


def q(value: Fraction) -> Decimal:
    """``value`` at 1E-9, half to even, through the 50-digit context of ``brain_scoring``."""
    with localcontext(Context(prec=50, rounding=ROUND_HALF_EVEN)):
        exact = Decimal(value.numerator) / Decimal(value.denominator)
        return exact.quantize(GRID, rounding=ROUND_HALF_EVEN)


def brier(triplet: tuple[int, int, int], outcome: OutcomeClass) -> Fraction:
    """The 3-class Brier score of integer percents summing to 100, by hand."""
    position = (UP, FLAT, DOWN).index(outcome)
    return sum(
        (
            (Fraction(value, 100) - (1 if index == position else 0)) ** 2
            for index, value in enumerate(triplet)
        ),
        Fraction(0),
    )


CLIM: Final = (200, 300, 220)
"""The pack's 30-day 1h class counts (``pack_builders.symbol_stats``)."""


def clim_brier(outcome: OutcomeClass) -> Fraction:
    total = sum(CLIM)
    position = (UP, FLAT, DOWN).index(outcome)
    return sum(
        (
            (Fraction(count, total) - (1 if index == position else 0)) ** 2
            for index, count in enumerate(CLIM)
        ),
        Fraction(0),
    )


# --- in-memory mutants --------------------------------------------------------------------------


def on_scores(scores_module: ModuleType, source: str = SOURCE) -> ModuleType:
    """``source`` (``provperf.py``) run in memory over ``scores_module``."""
    assert source.count(SCORES_IMPORT) == 1
    assert BOUND not in sys.modules
    sys.modules[BOUND] = scores_module
    try:
        code = compile(source.replace(SCORES_IMPORT, f"from {BOUND} import "), "pp.py", "exec")
        return loaded("provperf_mutant", code)
    finally:
        del sys.modules[BOUND]


def mutant(target: str, old: str, new: str) -> ModuleType:
    """The view with exactly one occurrence of ``old`` replaced in ``target``'s source."""
    if target == PROVPERF:
        assert SOURCE.count(old) == 1, old
        return on_scores(scores, SOURCE.replace(old, new))
    assert SCORES_SOURCE.count(old) == 1, old
    code = compile(SCORES_SOURCE.replace(old, new), "scores_mutant.py", "exec")
    return on_scores(loaded("scores_mutant_for_provperf", code))


# --- the controls: each holds on the view and is RED on its mutant -------------------------------


def counts(entry: Any) -> tuple[int, int, int, int, int, int]:
    """(rivals, beaten, uncompared, ahead, superseded, departed) of a ``Strongest``."""
    return (
        entry.rivals,
        entry.beaten,
        entry.uncompared,
        entry.ahead,
        entry.superseded,
        entry.departed,
    )


def check_the_strongest_needs_the_floor(module: ModuleType) -> None:
    """M§9: a brain clearly ahead on 50 effective rows is not named below a floor of 150 (and its
    50 paired rows with B are below that floor too); at a floor of 50 it is, B beaten."""
    given = separated(40, 90)
    as_of = ready_ms(FLOOR_CYCLES - 1)
    below = leader_of(perf(module, given, as_of), RegimeBucket.UP_NORMAL)
    assert below.leader == INSUFFICIENT_DATA
    assert (below.candidate, below.n_eff, counts(below)) == (cell(), 50, (0, 0, 1, 0, 0, 0))
    assert below.lcb90 > 0
    reached = leader_of(perf(module, given, as_of, min_n_eff=50), RegimeBucket.UP_NORMAL)
    assert (reached.leader, counts(reached)) == (cell(), (1, 1, 0, 0, 0, 0))


def check_the_strongest_beats_the_climatology(module: ModuleType) -> None:
    """A lone brain on 50 rows that does worse than the pack's climatology is never named."""
    result = perf(module, wrong_side(), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.candidate, entry.n_eff, entry.rivals) == (cell(), 50, 0)
    assert entry.lcb90 < 0
    assert entry.leader == INSUFFICIENT_DATA


def check_the_strongest_clears_every_rival(module: ModuleType) -> None:
    """A brain ahead of the climatology but tied with another brain except on one row: the
    paired difference's lower bound is not above 0, so nobody is named."""
    result = perf(module, near_tie(), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.candidate, entry.n_eff, counts(entry)) == (cell(), 50, (1, 0, 0, 0, 0, 0))
    assert entry.lcb90 > 0
    assert entry.leader == INSUFFICIENT_DATA


def check_a_successor_replaces_its_predecessor(module: ModuleType) -> None:
    """C32: A moves from CLI 2 to CLI 3 and B is no longer asked when A3 comes. A2, the larger
    mean skill, is superseded: it neither leads nor blocks. B has departed. A3 is named on its own
    50 effective rows."""
    result = perf(module, successor(), ready_ms(2 * FLOOR_CYCLES - 1), min_n_eff=50)
    old = row_at(result, cell(A, 2), "REGIME", "UP_NORMAL")
    new = row_at(result, cell(A, 3), "REGIME", "UP_NORMAL")
    assert (old.skill_all.n_eff, new.skill_all.n_eff) == (50, 50)
    assert old.skill_all.mean > new.skill_all.mean > 0
    assert result.providers == (A,)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (cell(A, 3), cell(A, 3), 50)
    assert counts(entry) == (0, 0, 0, 0, 1, 1)


def check_a_rival_without_shared_rows_never_blocks(module: ModuleType) -> None:
    """B forecasts beside A2 and is still asked when A3 comes, but every call of B times out: B
    is current, at its own floor (50 rows), and shares no row with A3. It is uncompared, never
    blocking: A3 is named on its own 50 effective rows."""
    result = perf(module, successor(stays=True), ready_ms(2 * FLOOR_CYCLES - 1), min_n_eff=50)
    assert result.providers == (A, B)
    rival = row_at(result, cell(B, 1), "REGIME", "UP_NORMAL")
    assert rival.skill_all.n_eff == 50
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (cell(A, 3), cell(A, 3), 50)
    assert counts(entry) == (0, 0, 1, 0, 1, 0)


def check_a_departed_provider_never_leads(module: ModuleType) -> None:
    """A provider the user switched off (``brain.provider.disable``) never leads and never
    blocks. B puts 80% on the outcome beside A2 in cycles 0-24, the largest mean skill of all, and
    is disabled just before the start of cycle 25. While the newest cycle start at or before
    ``as_of_ms`` precedes that disable, B is current and the candidate; after it, B has departed
    and A3 is named. Enabled again before the start of cycle 49, B is current again."""
    given = successor(sure)
    asked = perf(module, given, ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    assert asked.providers == (A, B)
    before = leader_of(asked, RegimeBucket.UP_NORMAL)
    assert (before.candidate, before.departed) == (cell(B, 1), 0)
    last = 2 * FLOOR_CYCLES - 1
    result = perf(module, given, ready_ms(last), min_n_eff=50)
    gone = row_at(result, cell(B, 1), "REGIME", "UP_NORMAL")
    new = row_at(result, cell(A, 3), "REGIME", "UP_NORMAL")
    assert (gone.skill_all.n_eff, new.skill_all.n_eff) == (50, 50)
    assert gone.skill_all.mean > new.skill_all.mean > 0
    assert gone.skill_all.lcb90 > 0
    assert result.providers == (A,)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (cell(A, 3), cell(A, 3), 50)
    assert counts(entry) == (0, 0, 0, 0, 1, 1)
    on = switch(B, AdminVerb.PROVIDER_ENABLE, boundary(last) * NS_PER_MS - 1)
    back = perf(module, given.plus(on), ready_ms(last), min_n_eff=50)
    assert back.providers == (A, B)
    again = leader_of(back, RegimeBucket.UP_NORMAL)
    assert (again.candidate, again.departed) == (cell(B, 1), 0)


def check_a_skipped_provider_stays_current(module: ModuleType) -> None:
    """M§9's strongest does not change with the cycle phase. B beats A on 50 paired rows, then is
    out of quota for three cycles: the newest one, two and three cycle starts name A only (a
    cycle start names that cycle's routes, ``runtime.forecast_routes``), as a 3600 s cadence ramp
    leaves a provider out of three starts in four against a 15-minute cycle. B is never switched
    off, so it stays current: in every cycle start, routed or not, B is the candidate and named
    over A, beaten; A is never named."""
    given = rested()
    named = {
        row.boundary_exch_ms: row.providers
        for row in given.records
        if isinstance(row, CycleStartedRecord)
    }
    phases = range(FLOOR_CYCLES - 1, FLOOR_CYCLES + RESTED + 1)
    assert [named[boundary(index)] for index in phases] == [(A, B), (A,), (A,), (A,), (A, B)]
    for index in phases:
        result = perf(module, given, ready_ms(index), min_n_eff=50)
        assert result.providers == (A, B)
        entry = leader_of(result, RegimeBucket.UP_NORMAL)
        assert (entry.leader, entry.candidate) == (cell(B, 1), cell(B, 1))
        assert entry.n_eff >= 50
        assert counts(entry) == (1, 1, 0, 0, 0, 0)


def check_core_stops_depart_only_the_current_provider_or_account(module: ModuleType) -> None:
    """The three native hard stops remove B's old winning cell. A stop on an inactive
    account does not remove B, and a human enable does not clear a native hard stop."""
    for state in (
        ProviderBookState.DISABLED,
        ProviderBookState.UNAVAILABLE,
        ProviderBookState.NOT_INSTALLED,
    ):
        for account in (ACCOUNT, None):
            result = perf(module, core_stopped(state, account), ready_ms(LAST), min_n_eff=50)
            assert result.providers == (A,)
            entry = leader_of(result, RegimeBucket.UP_NORMAL)
            assert (entry.leader, entry.candidate, counts(entry)) == (
                cell(A, 3),
                cell(A, 3),
                (0, 0, 0, 0, 1, 1),
            )
        inactive = perf(module, core_stopped(state, ACCOUNT_2), ready_ms(LAST), min_n_eff=50)
        assert inactive.providers == (A, B)
        assert leader_of(inactive, RegimeBucket.UP_NORMAL).candidate == cell(B, 1)
    enabled = perf(module, re_enabled(), ready_ms(LAST), min_n_eff=50)
    assert enabled.providers == (A,)
    assert leader_of(enabled, RegimeBucket.UP_NORMAL).leader == cell(A, 3)
    restored = perf(module, repaired(), ready_ms(LAST), min_n_eff=50)
    assert restored.providers == (A, B)
    assert leader_of(restored, RegimeBucket.UP_NORMAL).candidate == cell(B, 1)


def check_switch_ties_and_the_native_cut_are_inclusive(module: ModuleType) -> None:
    """A same-instant enable/disable stays enabled; a disable at the cut counts. Native
    state rows at that same cut count too, and a state one nanosecond later waits."""
    given = journal(Cycle((Brain(A), Brain(B, cli_version=B_CLI))), Cycle((Brain(A),)))
    last = next(row for row in reversed(given.records) if isinstance(row, CycleStartedRecord))
    tied = given.plus(
        switch(B, AdminVerb.PROVIDER_DISABLE, last.at_utc_ns),
        switch(B, AdminVerb.PROVIDER_ENABLE, last.at_utc_ns),
    )
    assert perf(module, tied, ready_ms(1)).providers == (A, B)
    disabled = given.plus(switch(B, AdminVerb.PROVIDER_DISABLE, last.at_utc_ns))
    assert perf(module, disabled, ready_ms(1)).providers == (A,)
    native = given.plus(
        *enrolled(),
        moved(ACCOUNT, ProviderBookState.OK, ProviderBookState.DISABLED, last.at_utc_ns),
    )
    assert perf(module, native, ready_ms(1)).providers == (A,)
    future = given.plus(
        *enrolled(),
        moved(ACCOUNT, ProviderBookState.OK, ProviderBookState.DISABLED, last.at_utc_ns + 1),
    )
    assert perf(module, future, ready_ms(1)).providers == (A, B)


def check_a_roster_start_at_as_of_is_not_read(module: ModuleType) -> None:
    """The roster uses the same strict cycle-boundary cut as calls. At the boundary
    even its first start is excluded; only a later as-of may use its roster."""
    given = journal(Cycle((Brain(A), Brain(B, cli_version=B_CLI))))
    assert perf(module, given, boundary(0)).providers == ()
    assert perf(module, given, boundary(0) + 1).providers == (A, B)


def check_two_unequal_shared_rows_can_block_naming(module: ModuleType) -> None:
    """The original MIN_SERIES=2 policy: a one-cycle newcomer beats A by -0.18
    and -0.105. Nonzero variance produces evidence against naming A, even below
    the paired floor. This pins the existing policy without increasing its threshold."""
    visitor = Brain(C, (Row((80, 10, 10)), Row((70, 15, 15))), cli_version=C_CLI)
    result = perf(module, visited(visitor, 1), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (INSUFFICIENT_DATA, cell(), 50)
    assert counts(entry) == (0, 0, 1, 1, 0, 0)


def check_a_strong_unpaired_rival_blocks_naming(module: ModuleType) -> None:
    """C comes in cycle 20 and beats A on each of their 10 shared rows: below the paired floor,
    so C is uncompared, but its Diebold-Mariano statistic against A is far below -1.2816. A, the
    candidate at the floor with a positive lcb90, is not named."""
    result = perf(module, newcomer(), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    assert result.providers == (A, C)
    strong = row_at(result, cell(C, 0), "REGIME", "UP_NORMAL")
    steady = row_at(result, cell(), "REGIME", "UP_NORMAL")
    assert (strong.skill_all.n, steady.skill_all.n_eff) == (10, 50)
    assert strong.skill_all.mean > steady.skill_all.mean
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.candidate, entry.n_eff) == (cell(), 50)
    assert entry.lcb90 > 0
    assert entry.leader == INSUFFICIENT_DATA
    assert counts(entry) == (0, 0, 1, 1, 0, 0)


def check_a_forecasting_successor_supersedes_before_its_labels(module: ModuleType) -> None:
    """C32 as ScoreBook chains it: A forecasts on CLI 3 from cycle 25, and B is no longer asked.
    A2 remains current until A3's original exchange receipt. From that receipt until its first
    final label A3 has no scored row but supersedes A2; B has departed and nobody leads."""
    given = successor()
    receipt = min(
        row.receipt_exch_ms
        for row in given.records
        if isinstance(row, PredictionRecord)
        and row.provider is A
        and row.cycle_id == cycle_id_of(boundary(FLOOR_CYCLES))
    )
    before = leader_of(perf(module, given, receipt - 1, min_n_eff=50), RegimeBucket.UP_NORMAL)
    assert (before.leader, before.candidate) == (cell(A, 2), cell(A, 2))
    assert counts(before) == (0, 0, 0, 0, 0, 1)
    for as_of in (receipt, ready_ms(FLOOR_CYCLES) - 1):
        result = perf(module, given, as_of, min_n_eff=50)
        assert row_at(result, cell(A, 2), "REGIME", "UP_NORMAL").skill_all.n_eff == 50
        assert [row for row in result.rows if row.cell == cell(A, 3)] == []
        assert result.providers == (A,)
        entry = leader_of(result, RegimeBucket.UP_NORMAL)
        assert (entry.leader, entry.candidate) == (INSUFFICIENT_DATA, None)
        assert counts(entry) == (0, 0, 0, 0, 1, 1)


def check_a_void_only_rival_never_blocks(module: ModuleType) -> None:
    """B's every label is VOID: rows, no loss, no scored row shared with A. B is uncompared, never
    beaten, and A is named."""
    result = perf(
        module, visited(VOID_RIVAL, FLOOR_CYCLES), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50
    )
    rival = row_at(result, cell(B, 1), "REGIME", "UP_NORMAL")
    assert (rival.labelled, rival.void, rival.skill_all.n) == (50, 50, 0)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (cell(), cell(), 50)
    assert counts(entry) == (0, 0, 1, 0, 0, 0)


def check_a_tiny_overlap_is_never_beaten(module: ModuleType) -> None:
    """B forecasts only in the last cycle, worse than A on both rows: two shared rows are below
    the paired floor, so B is uncompared, not beaten (its 2-point paired statistic is not
    evidence)."""
    result = perf(module, visited(TINY_RIVAL, 1), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    assert result.providers == (A, B)
    rival = row_at(result, cell(B, 1), "REGIME", "UP_NORMAL")
    assert (rival.skill_all.n, rival.skill_all.n_eff) == (2, 2)
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (cell(), cell(), 50)
    assert counts(entry) == (0, 0, 1, 0, 0, 0)


def check_a_lucky_small_sample_never_leads(module: ModuleType) -> None:
    """C forecasts only in the last cycle with 80% on the outcome: a larger mean skill than A's,
    on two rows with identical Brier differences: zero variance gives no paired statistic.
    The candidate comes from the cells at the floor first: A is named, C is uncompared."""
    result = perf(module, visited(LUCKY_ONE, 1), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    assert result.providers == (A, C)
    lucky = row_at(result, cell(C, 0), "REGIME", "UP_NORMAL")
    steady = row_at(result, cell(), "REGIME", "UP_NORMAL")
    assert (lucky.skill_all.n_eff, steady.skill_all.n_eff) == (2, 50)
    assert lucky.skill_all.mean > steady.skill_all.mean
    entry = leader_of(result, RegimeBucket.UP_NORMAL)
    assert (entry.leader, entry.candidate, entry.n_eff) == (cell(), cell(), 50)
    assert counts(entry) == (0, 0, 1, 0, 0, 0)


def check_regimes_are_not_mixed(module: ModuleType) -> None:
    """Cycle 0 is UP_NORMAL (both rows right), cycle 1 DOWN_HIGH (both rows wrong): each regime
    keeps its own rows and scores; the SYMBOL view holds one row of each."""
    given = journal(
        Cycle((Brain(A),)),
        Cycle((Brain(A, both(Row(outcome=DOWN))),), stats=DOWN_HIGH, regime=RegimeBucket.DOWN_HIGH),
    )
    result = perf(module, given, ready_ms(1))
    assert buckets(result) == [
        ("REGIME", "DOWN_HIGH", 2),
        ("REGIME", "UP_NORMAL", 2),
        ("SYMBOL", BTC, 2),
        ("SYMBOL", ETH, 2),
    ]
    down = row_of(result, A, "REGIME", "DOWN_HIGH")
    up = row_of(result, A, "REGIME", "UP_NORMAL")
    assert down.mean_brier == q(brier(RIGHT_UP, DOWN))
    assert up.mean_brier == q(brier(RIGHT_UP, UP))
    assert (down.correct, down.incorrect, up.correct, up.incorrect) == (0, 2, 2, 0)
    btc = row_of(result, A, "SYMBOL", BTC)
    assert btc.mean_brier == q((brier(RIGHT_UP, UP) + brier(RIGHT_UP, DOWN)) / 2)
    assert [(entry.regime.value, entry.candidate) for entry in result.strongest] == [
        ("DOWN_HIGH", cell()),
        ("DOWN_NORMAL", None),
        ("RANGE_HIGH", None),
        ("RANGE_NORMAL", None),
        ("UP_HIGH", None),
        ("UP_NORMAL", cell()),
    ]
    assert {entry.leader for entry in result.strongest} == {INSUFFICIENT_DATA}


def check_a_void_label_is_not_a_miss(module: ModuleType) -> None:
    """A VOID and an EXCLUDED_LATE label are counted and never judged: one hit and one miss
    stay a hit rate of 1/2."""
    given = journal(
        Cycle((Brain(A, (Row(), Row(label=LabelStatus.VOID))),)),
        Cycle((Brain(A, (Row(outcome=DOWN), Row(label=LabelStatus.EXCLUDED_LATE))),)),
    )
    row = row_of(perf(module, given, ready_ms(1)), A, "REGIME", "UP_NORMAL")
    assert (row.labelled, row.resolved, row.void, row.excluded_late) == (4, 2, 1, 1)
    assert (row.correct, row.incorrect, row.hit_rate) == (1, 1, Fraction(1, 2))
    assert (row.hit_low, row.hit_high) == wilson_interval(1, 2)
    assert row.mean_brier == q((brier(RIGHT_UP, UP) + brier(RIGHT_UP, DOWN)) / 2)
    assert row.skill_all.n == 2


def check_nothing_is_read_before_as_of(module: ModuleType) -> None:
    """M54: a label final after ``as_of_ms`` gives no row, and a call of a cycle that starts at
    or after it is not counted (a cycle starting at ``as_of_ms`` has not called yet)."""
    given = journal(Cycle((Brain(A, latency_ms=30),)), Cycle((Brain(A, latency_ms=10),)))
    early = perf(module, given, boundary(1) - 1)
    assert buckets(early)[0] == ("REGIME", "UP_NORMAL", 2)
    assert [(row.calls, row.latency.max_ms) for row in early.calls] == [(1, 30)]
    starting = perf(module, given, boundary(1))
    assert buckets(starting)[0] == ("REGIME", "UP_NORMAL", 2)
    assert [(row.calls, row.latency.max_ms) for row in starting.calls] == [(1, 30)]
    pending = perf(module, given, ready_ms(1) - 1)
    assert buckets(pending)[0] == ("REGIME", "UP_NORMAL", 2)
    assert [(row.calls, row.latency.min_ms) for row in pending.calls] == [(2, 10)]
    final = perf(module, given, ready_ms(1))
    assert buckets(final)[0] == ("REGIME", "UP_NORMAL", 4)
    before = perf(module, given, boundary(0) - 1)
    assert (before.providers, before.rows, before.strongest, before.calls) == ((), (), (), ())


def check_confidence_is_stated_adequacy(module: ModuleType) -> None:
    """C7, BR-REF-20261026-5: ``confidence_pct`` is reported as stated adequacy in percentage
    points, ranks nobody and enters no score: two journals that differ only in it give the same
    rows, apart from that mean, and the same strongest brain."""
    stated = perf(module, separated(40, 90), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    same = perf(module, separated(70, 70), ready_ms(FLOOR_CYCLES - 1), min_n_eff=50)
    assert row_of(stated, A, "REGIME", "UP_NORMAL").stated_adequacy_pct == 40
    assert row_of(stated, B, "REGIME", "UP_NORMAL").stated_adequacy_pct == 90
    assert row_of(same, B, "SYMBOL", ETH).stated_adequacy_pct == 70
    assert leader_of(stated, RegimeBucket.UP_NORMAL).leader == cell()
    blind = [replace(row, stated_adequacy_pct=None) for row in stated.rows]
    assert blind == [replace(row, stated_adequacy_pct=None) for row in same.rows]
    assert stated.strongest == same.strongest


CONTROLS: Final[tuple[tuple[str, Callable[[ModuleType], None], str, str, str], ...]] = (
    (
        "strongest-needs-the-floor",
        check_the_strongest_needs_the_floor,
        PROVPERF,
        "skill.n_eff >= min_n_eff",
        "skill.n_eff >= 0",
    ),
    (
        "strongest-beats-the-climatology",
        check_the_strongest_beats_the_climatology,
        PROVPERF,
        "skill.lcb90 > 0",
        "skill.lcb90 > -1",
    ),
    (
        "strongest-clears-every-rival",
        check_the_strongest_clears_every_rival,
        PROVPERF,
        "beaten == len(rivals)",
        "beaten >= 0",
    ),
    (
        "successor-replaces-its-predecessor",
        check_a_successor_replaces_its_predecessor,
        PROVPERF,
        "new.successor_of(old) and age(new) > age(old)",
        "False",
    ),
    (
        "rival-without-shared-rows-never-blocks",
        check_a_rival_without_shared_rows_never_blocks,
        PROVPERF,
        "beaten == len(rivals)",
        "beaten == len(others)",
    ),
    (
        "departed-provider-never-leads",
        check_a_departed_provider_never_leads,
        PROVPERF,
        "member.row.cell.provider not in departed",
        "True",
    ),
    (
        "disable-counts-from-the-next-cycle-start",
        check_a_departed_provider_never_leads,
        PROVPERF,
        "        and entry.record.at_utc_ns <= newest.at_utc_ns\n",
        "",
    ),
    (
        "re-enabled-provider-is-current",
        check_a_departed_provider_never_leads,
        PROVPERF,
        "> last(AdminVerb.PROVIDER_ENABLE)",
        "> -1",
    ),
    (
        "skipped-provider-stays-current",
        check_a_skipped_provider_stays_current,
        PROVPERF,
        "if _switched_off(provider, switches)",
        "if provider not in newest.providers",
    ),
    (
        "native-hard-stop-removes-winning-cell",
        check_core_stops_depart_only_the_current_provider_or_account,
        PROVPERF,
        " or provider in stopped",
        "",
    ),
    (
        "switch-equal-time-stays-enabled",
        check_switch_ties_and_the_native_cut_are_inclusive,
        PROVPERF,
        "> last(AdminVerb.PROVIDER_ENABLE)",
        ">= last(AdminVerb.PROVIDER_ENABLE)",
    ),
    (
        "switch-at-the-cut-counts",
        check_switch_ties_and_the_native_cut_are_inclusive,
        PROVPERF,
        "and entry.record.at_utc_ns <= newest.at_utc_ns",
        "and entry.record.at_utc_ns < newest.at_utc_ns",
    ),
    (
        "native-state-at-the-cut-counts",
        check_switch_ties_and_the_native_cut_are_inclusive,
        PROVPERF,
        "if row.at_utc_ns <= cut_utc_ns",
        "if row.at_utc_ns < cut_utc_ns",
    ),
    (
        "roster-start-at-as-of-not-read",
        check_a_roster_start_at_as_of_is_not_read,
        PROVPERF,
        "entry.record.boundary_exch_ms < as_of_ms",
        "entry.record.boundary_exch_ms <= as_of_ms",
    ),
    (
        "two-unequal-shared-rows-block-naming",
        check_two_unequal_shared_rows_can_block_naming,
        PROVPERF,
        "and ahead == 0",
        "and ahead >= 0",
    ),
    (
        "strong-unpaired-rival-blocks-naming",
        check_a_strong_unpaired_rival_blocks_naming,
        PROVPERF,
        "and ahead == 0",
        "and ahead >= 0",
    ),
    (
        "newest-cell-as-scorebook-chains-it",
        check_a_forecasting_successor_supersedes_before_its_labels,
        SCORES,
        "            or prediction.status is not ForecastStatus.FORECAST\n",
        "            or True\n",
    ),
    (
        "void-only-rival-never-blocks",
        check_a_void_only_rival_never_blocks,
        PROVPERF,
        "beaten == len(rivals)",
        "beaten == len(others)",
    ),
    (
        "tiny-overlap-is-never-beaten",
        check_a_tiny_overlap_is_never_beaten,
        PROVPERF,
        "_paired_n_eff(best.losses, rival.losses, lag) >= min_n_eff",
        "_paired_n_eff(best.losses, rival.losses, lag) >= 0",
    ),
    (
        "lucky-small-sample-never-leads",
        check_a_lucky_small_sample_never_leads,
        PROVPERF,
        "member.row.skill_all.n_eff < min_n_eff",
        "False",
    ),
    (
        "regimes-are-not-mixed",
        check_regimes_are_not_mixed,
        PROVPERF,
        "regime = regime_of(item.stats.z24, item.stats.vol_ratio)",
        "regime = RegimeBucket.UP_NORMAL",
    ),
    (
        "void-is-not-a-miss",
        check_a_void_label_is_not_a_miss,
        PROVPERF,
        "judged = [row for row in forecasts if row.label is LabelStatus.RESOLVED]",
        "judged = [row for row in forecasts if row.label is not LabelStatus.EXCLUDED_LATE]",
    ),
    (
        "label-not-read-before-ready",
        check_nothing_is_read_before_as_of,
        SCORES,
        "            or label.ready_ms > as_of_ms\n",
        "",
    ),
    (
        "call-not-read-before-its-cycle",
        check_nothing_is_read_before_as_of,
        PROVPERF,
        "        if boundary >= as_of_ms:\n            continue\n",
        "",
    ),
    (
        "call-of-a-cycle-starting-at-as-of-not-read",
        check_nothing_is_read_before_as_of,
        PROVPERF,
        "if boundary >= as_of_ms:",
        "if boundary > as_of_ms:",
    ),
    (
        "confidence-is-not-a-probability",
        check_confidence_is_stated_adequacy,
        PROVPERF,
        "Fraction(sum(levels), len(levels))",
        "Fraction(sum(levels), 100 * len(levels))",
    ),
    (
        "confidence-never-ranks",
        check_confidence_is_stated_adequacy,
        PROVPERF,
        "-member.row.skill_all.mean",
        "-(member.row.stated_adequacy_pct or 0)",
    ),
)
"""The control's name, its check, the file its mutant changes and the text it replaces."""


@pytest.mark.parametrize(
    ("check", "target", "old", "new"),
    [control[1:] for control in CONTROLS],
    ids=[control[0] for control in CONTROLS],
)
def test_a_control_holds_and_its_mutant_turns_it_red(
    check: Callable[[ModuleType], None], target: str, old: str, new: str
) -> None:
    check(provperf)
    assert red(check, mutant(target, old, new))


def test_the_unchanged_sources_as_mutant_modules_stay_green() -> None:
    """The in-memory modules are faithful copies: identity mutants of either file pass."""
    same_view = mutant(PROVPERF, "_P95: Final = 95", "_P95: Final = 95")
    same_join = mutant(
        SCORES, '_PREDICTION_PREFIX: Final = "prd_"', '_PREDICTION_PREFIX: Final = "prd_"'
    )
    for control in CONTROLS:
        assert not red(control[1], same_view)
        assert not red(control[1], same_join)


def test_each_new_mutant_names_the_cell_its_rule_keeps_out() -> None:
    """The departure, skipped-start, ahead and newest-cell mutants turn their controls RED for
    the intended reason: each names exactly the cell its rule keeps from leading (the departed B,
    the A that a current B out of quota still beats, the A that a strong unpaired newcomer blocks,
    the superseded A2)."""
    controls = {control[0]: control[2:] for control in CONTROLS}
    cases = (
        (
            "departed-provider-never-leads",
            successor(sure),
            ready_ms(2 * FLOOR_CYCLES - 1),
            cell(B, 1),
        ),
        ("skipped-provider-stays-current", rested(), ready_ms(FLOOR_CYCLES), cell()),
        ("strong-unpaired-rival-blocks-naming", newcomer(), ready_ms(FLOOR_CYCLES - 1), cell()),
        ("newest-cell-as-scorebook-chains-it", successor(), ready_ms(FLOOR_CYCLES) - 1, cell(A, 2)),
    )
    for name, given, as_of, kept_out in cases:
        target, old, new = controls[name]
        wrong = perf(mutant(target, old, new), given, as_of, min_n_eff=50)
        assert leader_of(wrong, RegimeBucket.UP_NORMAL).leader == kept_out
        right_now = perf(provperf, given, as_of, min_n_eff=50)
        assert leader_of(right_now, RegimeBucket.UP_NORMAL).leader != kept_out


# --- the rows -----------------------------------------------------------------------------------


def test_abstain_and_plan_sides_are_counts_and_shares() -> None:
    """M§9 'too conservative' and 'overtrades' as counts: an ABSTAIN scores as climatology
    (C20) and is never judged; each FORECAST row's plan side is counted."""
    given = journal(
        Cycle((Brain(A, (Row(), Row(h1=None))),)),
        Cycle(
            (
                Brain(
                    A,
                    (
                        Row(RIGHT_DOWN, DOWN, side=PlanSide.SHORT, confidence=80),
                        Row(side=PlanSide.NONE, confidence=30),
                    ),
                ),
            )
        ),
    )
    row = row_of(perf(provperf, given, ready_ms(1)), A, "REGIME", "UP_NORMAL")
    assert (row.labelled, row.resolved, row.forecasts, row.abstains) == (4, 4, 3, 1)
    assert (row.plan_none, row.plan_long, row.plan_short) == (1, 1, 1)
    assert row.abstain_share == Fraction(1, 4)
    assert [row.plan_share(side) for side in PlanSide] == [Fraction(1, 3)] * 3
    assert row.stated_adequacy_pct == Fraction(60 + 80 + 30, 3)
    assert (row.correct, row.incorrect) == (3, 0)
    scored = [
        brier(RIGHT_UP, UP),
        clim_brier(UP),
        brier(RIGHT_DOWN, DOWN),
        brier(RIGHT_UP, UP),
    ]
    assert row.mean_brier == q(sum(scored, Fraction(0)) / 4)
    climatology = [clim_brier(UP), clim_brier(UP), clim_brier(DOWN), clim_brier(UP)]
    assert row.mean_brier_clim == q(sum(climatology, Fraction(0)) / 4)
    assert row.skill_all.n == 4


def test_the_rows_are_scorebooks_rows() -> None:
    """``scored_join`` is ScoreBook's join: per cell, the rows it gives are the rows a SCORE
    record counts, each bound to its prediction, call and pack statistics."""
    given = journal(
        Cycle((Brain(A), Brain(B, (Row(h1=None), Row(label=LabelStatus.VOID)), cli_version=B_CLI))),
        Cycle((Brain(A, both(Row(outcome=DOWN))), Brain(B, cli_version=B_CLI))),
    )
    as_of = ready_ms(1)
    joined = scores.scored_join(given.entries, load_pack=given.packs.get, as_of_ms=as_of)
    books = book(given, as_of)
    counted = {
        record.score.cell: record.score.n_forecast
        + record.score.n_abstain
        + record.score.n_void
        + record.score.n_late
        for record in books.scores
    }
    assert counted == {cell(A): 4, cell(B, 1): 4}
    found: dict[ScoreCell, int] = {}
    for item in joined.rows:
        found[item.cell] = found.get(item.cell, 0) + 1
    assert found == counted
    for item in joined.rows:
        assert item.prediction.request_id == item.call.request_id
        assert item.row.symbol == item.prediction.symbol
        facts = given.packs[item.call.pack_sha256 or ""].facts_of(item.row.symbol)
        assert facts is not None
        assert item.stats == facts.stats
    assert [call.request_id for call in joined.calls] == sorted(
        row.request_id for row in given.records if isinstance(row, AiCallRecord)
    )


def test_the_newest_cells_are_scorebooks_members() -> None:
    """``ScoredJoin.seen`` is ScoreBook's own: per (provider, pool) its newest cell is the member
    of ScoreBook's weight snapshot. Before A3's first label is final, A3 (CLI 3) is already the
    member of A in both pools, from its FORECASTs alone."""
    given = successor()
    as_of = ready_ms(FLOOR_CYCLES) - 1
    joined = scores.scored_join(given.entries, load_pack=given.packs.get, as_of_ms=as_of)
    newest: dict[tuple[str, str, int, int], tuple[int, int, str, ScoreCell]] = {}
    for known, cycle_ms in joined.seen:
        slot = (known.provider.value, known.role.value, known.target_version, known.horizon_s)
        age = (cycle_ms, known.cli_major, known.model_id, known)
        if slot not in newest or age[:3] > newest[slot][:3]:
            newest[slot] = age
    members = {
        (snapshot.snapshot.horizon_s, member.provider, member.model_id, member.cli_major)
        for snapshot in book(given, as_of).weights
        for member in snapshot.snapshot.members
    }
    assert members == {
        (age[3].horizon_s, age[3].provider, age[3].model_id, age[3].cli_major)
        for age in newest.values()
    }
    assert {(horizon, provider, major) for horizon, provider, _, major in members} == {
        (HOUR_S, A, 3),
        (HOUR_S, B, 1),
        (4 * HOUR_S, A, 3),
        (4 * HOUR_S, B, 1),
    }
    assert [row for row in joined.rows if row.cell.cli_major == 3] == []


def test_calls_give_latency_order_statistics_and_failures_by_reason() -> None:
    """Per (provider, model, role): nearest-rank latency of the answered calls in integer ms,
    failures by ``result.reason`` and core's refusals by ``check_reason``; a PROBE is no task."""
    given = journal(
        Cycle(
            (Brain(A, latency_ms=30),), advisors=(Brain(A, failure=BrainReason.SERVER_THROTTLED),)
        ),
        Cycle((Brain(A, latency_ms=10),)),
        Cycle((Brain(A, latency_ms=40),)),
        Cycle(
            (
                Brain(A, latency_ms=20),
                Brain(B, cli_version=B_CLI, latency_ms=7, refused=BrainReason.INVALID_OUTPUT),
            )
        ),
        Cycle(
            (
                Brain(A, latency_ms=99, failure=BrainReason.TIMEOUT),
                Brain(B, cli_version=B_CLI, latency_ms=5),
            )
        ),
        extra=[probe_call(40, Brain(A, latency_ms=3))],
    )
    result = perf(provperf, given, ready_ms(4))
    summary = [
        (
            row.provider,
            row.role,
            row.calls,
            row.answered,
            row.parsed,
            None
            if row.latency is None
            else (
                row.latency.n,
                row.latency.min_ms,
                row.latency.p50_ms,
                row.latency.p95_ms,
                row.latency.max_ms,
            ),
            row.failures,
            row.check_refusals,
        )
        for row in result.calls
    ]
    assert summary == [
        (A, Role.BULL, 1, 0, 0, None, ((BrainReason.SERVER_THROTTLED, 1),), ()),
        (A, Role.FORECASTER, 5, 4, 4, (4, 10, 20, 40, 40), ((BrainReason.TIMEOUT, 1),), ()),
        (B, Role.FORECASTER, 2, 2, 1, (2, 5, 5, 7, 7), (), ((BrainReason.INVALID_OUTPUT, 1),)),
    ]
    for row in result.calls:
        if row.latency is not None:
            values = (row.latency.min_ms, row.latency.p50_ms, row.latency.p95_ms)
            assert {type(value) for value in (*values, row.latency.max_ms)} == {int}


def test_any_input_order_gives_the_same_view() -> None:
    given = journal(
        Cycle((Brain(A, latency_ms=3), Brain(B, both(lean(UP)), cli_version=B_CLI))),
        Cycle(
            (Brain(A, both(right(DOWN))), Brain(B, both(lean(DOWN)), cli_version=B_CLI)),
            stats=DOWN_HIGH,
            regime=RegimeBucket.DOWN_HIGH,
        ),
    )
    expected = perf(provperf, given, ready_ms(1))
    entries = given.entries
    for other in (
        entries[::-1],
        entries[7:] + entries[:7],
        tuple(sorted(entries, key=lambda entry: entry.record_hash)),
    ):
        assert perf(provperf, given, ready_ms(1), entries=other) == expected
    keys = [(row.cell.provider.value, row.view.value, row.bucket) for row in expected.rows]
    assert keys == sorted(keys)
    assert [row.provider for row in expected.calls] == [A, B]


# --- refusals -----------------------------------------------------------------------------------


def book(given: Journal, as_of_ms: int) -> Any:
    """ScoreBook's books of the same journal."""
    return scores.score_books(
        given.entries,
        load_pack=given.packs.get,
        as_of_ms=as_of_ms,
        at_utc_ns=NOW_NS,
        policy=scores.ScorePolicy(cadence_s=CADENCE_MS // 1_000, weights=WeightPolicy()),
    )


def foreign_account(given: Journal) -> Journal:
    call = next(row for row in given.records if isinstance(row, AiCallRecord))
    other = call.result.model_copy(update={"account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"})
    return given.plus(
        AiCallRecord.model_validate_json(
            canonical_bytes(call.model_copy(update={"result": other}).body())
        )
    )


def test_a_broken_join_is_refused_exactly_as_scorebook_refuses() -> None:
    given = journal(Cycle((Brain(A),)))
    as_of = ready_ms(0)
    cases: dict[str, Journal] = {
        "SCORE_CALL_UNAVAILABLE": given.without(AiCallRecord),
        "SCORE_PREDICTION_UNAVAILABLE": given.without(PredictionRecord),
        "SCORE_ORIGINAL_PACK_UNAVAILABLE": Journal(given.records, given.entries, {}),
        "SCORE_CLI_MAJOR_UNAVAILABLE": journal(Cycle((Brain(A, cli_version="v2"),))),
        "SCORE_CALL_AMBIGUOUS": foreign_account(given),
    }
    for code, broken in cases.items():
        view = partial(perf, provperf, broken, as_of)
        assert refusal(provperf, view) == refusal(scores, partial(book, broken, as_of)) == code


def test_a_decision_call_needs_its_cycle_and_the_arguments_are_checked() -> None:
    given = journal(Cycle((Brain(A),)))
    as_of = ready_ms(0)
    unstarted = given.without(CycleStartedRecord)
    code = refusal(provperf, lambda: perf(provperf, unstarted, as_of))
    assert code == "PROVPERF_CYCLE_UNAVAILABLE"
    assert perf(provperf, given, as_of).calls[0].calls == 1
    assert refusal(provperf, lambda: perf(provperf, given, True)) == "SCORE_AS_OF_REQUIRED"  # noqa: FBT003
    code = refusal(
        provperf,
        lambda: provperf.provider_performance(
            given.entries,
            load_pack=given.packs.get,
            as_of_ms=as_of,
            policy=WeightPolicy(),  # type: ignore[arg-type]
        ),
    )
    assert code == "SCORE_POLICY_REQUIRED"


def test_the_current_providers_come_from_the_cycle_starts_and_the_switches() -> None:
    """The current providers are those named by a cycle start before ``as_of_ms`` and not
    switched off by the newest of them: the same start record twice is one start; two different
    start records of the newest cycle (its UTC time is the cut of the switches) are refused; a
    difference in an older cycle, or in a cycle after ``as_of_ms``, is not refused; a disable
    counts from the first cycle start after it."""
    given = journal(Cycle((Brain(A), Brain(B, cli_version=B_CLI))), Cycle((Brain(A),)))
    first, last = [row for row in given.records if isinstance(row, CycleStartedRecord)]
    assert (first.providers, last.providers) == ((A, B), (A,))
    assert perf(provperf, given, ready_ms(1)).providers == (A, B)
    assert perf(provperf, given.plus(last), ready_ms(1)).providers == (A, B)
    updates: tuple[dict[str, object], ...] = (
        {"providers": (A, B)},
        {"at_utc_ns": last.at_utc_ns + 1},
    )
    for update in updates:
        other = CycleStartedRecord.model_validate_json(
            canonical_bytes(last.model_copy(update=update).body())
        )
        code = refusal(provperf, partial(perf, provperf, given.plus(other), ready_ms(1)))
        assert code == "PROVPERF_CYCLE_AMBIGUOUS"
        assert perf(provperf, given.plus(other), boundary(1) - 1).providers == (A, B)
    older = CycleStartedRecord.model_validate_json(
        canonical_bytes(first.model_copy(update={"providers": (A,)}).body())
    )
    assert perf(provperf, given.plus(older), ready_ms(1)).providers == (A, B)
    off = given.plus(switch(B, AdminVerb.PROVIDER_DISABLE, last.at_utc_ns - 1))
    assert perf(provperf, off, boundary(1) - 1).providers == (A, B)
    assert perf(provperf, off, ready_ms(1)).providers == (A,)


# --- the source ---------------------------------------------------------------------------------


def test_the_view_reads_no_trade_result_and_writes_nothing() -> None:
    """M57 and 'no journal write, no weight or routing change': no trade-result name, and at load
    only the standard library, domain and original read-only score/account/state projectors."""
    assert trade_result_names(SOURCE) == set()
    modules = runtime_imports(SOURCE)
    assert {name for name in modules if not name.startswith("trader_domain.")} == {
        "__future__",
        "dataclasses",
        "decimal",
        "enum",
        "fractions",
        "typing",
        "trader.agent.brain.scores",
        "trader.agent.brain.accounts",
        "trader.agent.brain.journal",
        "trader.agent.brain.providers_state",
    }
    assert "trader_domain.clock" not in modules
    assert "trader_domain.brain_weights" not in modules

    def journal_symbols(source: str) -> tuple[str, ...]:
        return tuple(
            name.name
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.ImportFrom) and node.module == "trader.agent.brain.journal"
            for name in node.names
        )

    assert journal_symbols(SOURCE) == ("JournalBrokenError",)
    writing = SOURCE.replace("import JournalBrokenError", "import BrainJournal")
    assert journal_symbols(writing) == ("BrainJournal",)


def test_sign_in_needed_does_not_invent_a_provider_wide_runtime_stop() -> None:
    """Core removes only the failed model's canary; SIGN_IN_NEEDED alone cannot
    prove that another current model's canary is unavailable. No runtime grant is inferred."""
    result = perf(
        provperf, core_stopped(ProviderBookState.SIGN_IN_NEEDED), ready_ms(LAST), min_n_eff=50
    )
    assert result.providers == (A, B)
    assert leader_of(result, RegimeBucket.UP_NORMAL).candidate == cell(B, 1)


def test_provider_history_keeps_its_original_native_refusals() -> None:
    """An inconsistent previous state, a fork, and a disconnected prefix are not
    silently reinterpreted as a stopped or healthy provider. A fork after a shared prefix (one
    branch disables B, the other enables it) is the view's own chain refusal; a fork that gives
    one request two answers is refused earlier, by ScoreBook's join, with ScoreBook's code."""
    given = core_stopped()
    wrong = given.plus(
        moved(ACCOUNT, ProviderBookState.OK, ProviderBookState.SIGNING_IN, STOP_NS + 1)
    )
    assert (
        refusal(provperf, partial(perf, provperf, wrong, ready_ms(LAST)))
        == "PROVPERF_JOURNAL_BROKEN"
    )
    base = journal(Cycle((Brain(A),)))
    after = boundary(0) * NS_PER_MS + 5_000_000_000
    disabled = base.plus(switch(B, AdminVerb.PROVIDER_DISABLE, after))
    enabled = base.plus(switch(B, AdminVerb.PROVIDER_ENABLE, after))
    for entries in (base.entries[1:], (*disabled.entries, *enabled.entries)):
        assert (
            refusal(provperf, partial(perf, provperf, base, ready_ms(0), entries=entries))
            == "PROVPERF_JOURNAL_BROKEN"
        )
    answered = journal(Cycle((Brain(A, latency_ms=9),)))
    forked = (*base.entries, *answered.entries)
    assert (
        refusal(provperf, partial(perf, provperf, base, ready_ms(0), entries=forked))
        == "SCORE_CALL_AMBIGUOUS"
    )


def test_fixture_vocabulary_is_bound_to_independent_literal_values() -> None:
    """Collected literal pins keep fixture and expected-row vocabulary independent
    from enum members used to construct both sides of the behavioral controls."""
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
    assert ProviderId.CODEX_CLI.value == "codex_cli"
    assert ProviderId.GROK_CLI.value == "grok_cli"
    assert PlanSide.LONG.value == "LONG"
    assert PlanSide.SHORT.value == "SHORT"
    assert PlanSide.NONE.value == "NONE"
    assert OutcomeClass.UP.value == "UP"
    assert OutcomeClass.FLAT.value == "FLAT"
    assert OutcomeClass.DOWN.value == "DOWN"
    assert LabelStatus.RESOLVED.value == "RESOLVED"
    assert LabelStatus.VOID.value == "VOID"
    assert LabelStatus.EXCLUDED_LATE.value == "EXCLUDED_LATE"
    assert RegimeBucket.UP_NORMAL.value == "UP_NORMAL"
    assert RegimeBucket.DOWN_HIGH.value == "DOWN_HIGH"
    assert CheckStatus.PARSED.value == "PARSED"
    assert CheckStatus.ABSTAIN.value == "ABSTAIN"
    assert CheckStatus.NOT_CHECKED.value == "NOT_CHECKED"
    assert ProviderBookState.NEW.value == "NEW"
    assert ProviderBookState.CHECKING.value == "CHECKING"
    assert ProviderBookState.OK.value == "OK"
    assert ProviderBookState.QUOTA.value == "QUOTA"
    assert ProviderBookState.SIGN_IN_NEEDED.value == "SIGN_IN_NEEDED"
    assert ProviderBookState.SIGNING_IN.value == "SIGNING_IN"
    assert ProviderBookState.DISABLED.value == "DISABLED"
    assert ProviderBookState.NOT_INSTALLED.value == "NOT_INSTALLED"
    assert ProviderBookState.UNAVAILABLE.value == "UNAVAILABLE"
    assert BrainReason.ACCOUNT_BLOCKED.value == "PROV.ACCOUNT_BLOCKED"
    assert BrainReason.NOT_SIGNED_IN.value == "PROV.NOT_SIGNED_IN"
    assert BrainReason.INVALID_OUTPUT.value == "PROV.INVALID_OUTPUT"
    assert BrainReason.SERVER_THROTTLED.value == "PROV.SERVER_THROTTLED"
    assert BrainReason.TIMEOUT.value == "PROV.TIMEOUT"
    assert Role.BULL.value == "BULL"
    assert Role.FORECASTER.value == "FORECASTER"
    assert TermsStatus.ALLOWED.value == "ALLOWED"
    assert AdminVerb.PROVIDER_ENABLE.value == "brain.provider.enable"
    assert AdminVerb.PROVIDER_DISABLE.value == "brain.provider.disable"
    assert AdminVerb.ACCOUNT_ADD.value == "brain.account.add"
    assert AdminVerb.ACCOUNT_ACTIVATE.value == "brain.account.activate"
    assert DisabledReason.BLOCKED.value == "BLOCKED"
    assert SwitchReason.OTHER.value == "OTHER"
    assert VoidReason.GAP.value == "GAP"
    assert CallOutcome.ABSTAIN.value == "ABSTAIN"
    assert CallOutcome.OK.value == "OK"
    assert CallPurpose.DECISION.value == "DECISION"
    assert CallPurpose.PROBE.value == "PROBE"
    assert INSUFFICIENT_DATA == "INSUFFICIENT_DATA"


def test_active_account_switch_is_read_at_the_original_cut() -> None:
    """The second account is blocked. Its activation one nanosecond before or
    exactly at the newest start removes B, while activation just after it waits.
    A switch back to the healthy original account applies at the next cut."""
    given = journal(
        Cycle((Brain(A), Brain(B, cli_version=B_CLI))),
        Cycle((Brain(A),)),
        Cycle((Brain(A),)),
        extra=(
            *enrolled(second=True),
            moved(ACCOUNT_2, ProviderBookState.NEW, ProviderBookState.DISABLED, ENROLLED_NS + 10),
        ),
    )
    starts = [row for row in given.records if isinstance(row, CycleStartedRecord)]
    cut = starts[1].at_utc_ns
    for delta, expected in ((-1, (A,)), (0, (A,)), (1, (A, B))):
        switched = given.plus(account_act(AdminVerb.ACCOUNT_ACTIVATE, ACCOUNT_2, cut + delta))
        assert perf(provperf, switched, ready_ms(1)).providers == expected
        assert perf(provperf, switched, ready_ms(2)).providers == (A,)
    back = given.plus(
        account_act(AdminVerb.ACCOUNT_ACTIVATE, ACCOUNT_2, cut - 1),
        account_act(AdminVerb.ACCOUNT_ACTIVATE, ACCOUNT, starts[2].at_utc_ns),
    )
    assert perf(provperf, back, ready_ms(1)).providers == (A,)
    assert perf(provperf, back, ready_ms(2)).providers == (A, B)
