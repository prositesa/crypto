"""Every brain through the Phase 9 lane kernels: no brain may be left out silently.

The user asked where Gemini, Codex and Meta's Llama are and said no brain may be left out
(readme-answers "All providers, connected from the portal", 2026-10-15, and decision
P8-CODEX-COPILOT-LLAMA-20261112: Qwen stays and Llama is added beside it). This module drives
every brain through each lane kernel on concrete inputs:

* the external brains: Claude (``claude_cli``), ChatGPT/Codex (``codex_cli``), Gemini
  (``agy_cli``), Grok (``grok_cli``), Copilot (``copilot_cli``), Kimi (``kimi_cli``) and Mistral
  (``vibe_cli``);
* the local family (``ollama``) with TWO SYNTHETIC model ids, one Qwen-shaped and one
  Llama-shaped (``QWEN_SYNTHETIC``, ``LLAMA_SYNTHETIC``). No real Llama file is chosen here: its
  exact model, source and size are proposed to the user first (P8-CODEX-COPILOT-LLAMA-20261112);
* the reserved API-key adapters (``anthropic_api``, ``openai_api``, ``gemini_api``) take part in
  nothing: routing refuses them and the AAL never counts them.

Every value is SYNTHETIC; the builders of ``pack_builders``, ``record_builders``,
``discussion_builders`` and ``score_builders`` are used read only. The controls:

1. Routing (``brain_ensemble.RoleRouting``, ``DEFAULT_CHAINS``), every provider READY: FORECASTER
   is every brain that is not an API-key adapter, the local model included; BULL, BEAR, RISK and
   FINAL never seat the local model or an API-key adapter; Gemini and Codex are in the written
   order of each of them and either one alone holds every one of them; Copilot Free (or an
   unknown plan) is never FINAL. The default seats are pinned as data (``WRITTEN_CHAINS``,
   ``SEATS_ALL_READY``): Kimi, Copilot and Mistral have no default discussion seat.
2. Pool (``brain_ensemble.pool``): forecasts of all 8 forecasting providers, the local family
   twice (Qwen and Llama): 8 members, the local member lists both model ids and is ONE voter
   (C12), its share is capped at ``local_weight_cap`` and diversity is NORMAL.
3. Voting units, quorum and veto (``voting_units``, ``decide_quorum``, ``risk_veto``): every
   external family is one unit, a BLOCKING of any one family stands, and Gemini or Codex alone
   fills the side seat of the quorum.
4. Labels (``labels.plan_labels``): one v2 cycle with a prediction of every forecasting provider,
   both local models included, labels all of them at both horizons.
5. Scores (``scores.score_books``, its public signature only): one ScoreCell per (provider,
   model), so the two local models are two cells, and both weight snapshots name every labelled
   provider.
6. AAL (``brain_availability.aal_view``): Gemini alone is AI_SINGLE, Gemini and Codex AI_FULL,
   the local family alone AI_LOCAL_ONLY, an API-key adapter never counts, and a row set missing
   any ``ProviderId`` is refused with its typed code.

Each control runs its real kernel on concrete inputs and has at least one NAMED MUTANT: the
kernel's own source with one exact text replaced, compiled in memory as a module of its own
(nothing on disk changes; ``MUTANTS``). The control holds on the real module and on an unchanged
in-memory copy, and fails one of its own assertions on each of its mutants (lesson 81). A missing
or repeated anchor is ``MutantNotAppliedError``, never an AssertionError.

What stays BLOCKED, and who owns it:

* Llama beside Qwen in ONE cycle. The runtime's route table holds one FORECASTER model per
  provider (``trader.agent.brain.runtime``, ``forecast_routes``:
  ``self._models.get((provider, "forecaster"))``), and ``brain_ids.request_id_of`` has no model
  field, so two local models of one cycle share one request id; such records are not released.
  The labels kernel labels both rows, while the score kernel refuses the whole book with
  ``SCORE_CALL_AMBIGUOUS`` (pinned below as the measured blocker). The two local models are
  therefore scored here across two cycles (a model switch, C32). Owner: the user's choice of the
  Llama file (P8-CODEX-COPILOT-LLAMA-20261112), then a route-table and request-id change.
* The CLI SPECS of Copilot, Kimi, Mistral (vibe) and the local model: Phase 8 B13/B14.
* Default discussion seats for Kimi, Copilot and Mistral: a decision (``routing.<ROLE>`` is an
  unregistered HUMAN key). Adding a seat must change ``WRITTEN_CHAINS`` on purpose.
* Every sign-in: the user.
* The Core canary producer that opens a READY span for the AAL: an owner is to be assigned.
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass, fields
from decimal import Decimal
from fractions import Fraction
from functools import cache, partial
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.discussion_builders import (
    ACCOUNT_2,
    CLIM,
    EPISODE,
    PACK,
    PACK_REF,
    SYMBOL,
    W_CLIM,
    advice,
    forecast_model,
    probs,
    ruling,
)
from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    CYCLE,
    evidence_pack,
    forecast_answer,
    text,
)
from tests.unit.brain.score_builders import candle
from trader.agent.brain import labels, scores
from trader_domain import brain_availability, brain_ensemble
from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    FAMILY_OF,
    ProviderFamily,
    ProviderId,
    Role,
    VendorPlan,
)
from trader_domain.brain_ids import MODEL_ID_PATTERN, cycle_id_of, request_id_of
from trader_domain.brain_outputs import DecisionAction, ForecastStatus, ForecastV1
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecordV2,
    ForecastCall,
    JournalEntry,
    OutcomeLabelRecord,
    PredictionRecord,
)
from trader_domain.brain_targets import MINUTE_MS, DirectionLabel, LabelPolicy, LabelStatus
from trader_domain.brain_weights import WeightPolicy
from trader_domain.brain_wire import BrainCallResult, CallOutcome, CallPurpose, CallUsage
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from trader_domain.brain_outputs import AdvisorV1, DecisionV1
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalRecord
    from trader_domain.brain_scoring import Probs
    from trader_domain.candles import Candle

P = ProviderId
F = ProviderFamily
HOUR_S: Final = 3_600
FOUR_HOURS_S: Final = 14_400
HORIZONS: Final = (HOUR_S, FOUR_HOURS_S)
EMBARGO_MS: Final = 120_000
"""The default ``ai.label.embargo_s`` (120 s), in milliseconds."""
NS_PER_MS: Final = 1_000_000

QWEN_SYNTHETIC: Final = "qwen-synthetic:2b-q4_K_M"
"""A SYNTHETIC Qwen-shaped local model id (no file is named or downloaded)."""
LLAMA_SYNTHETIC: Final = "llama-synthetic:3b-q4_K_M"
"""A SYNTHETIC Llama-shaped local model id: no real Llama file is chosen here (the user is asked
first, P8-CODEX-COPILOT-LLAMA-20261112)."""

EXTERNAL: Final = (
    P.CLAUDE_CLI,
    P.CODEX_CLI,
    P.AGY_CLI,
    P.GROK_CLI,
    P.COPILOT_CLI,
    P.KIMI_CLI,
    P.VIBE_CLI,
)
"""Every external brain, by name: Claude, Codex, Gemini (agy), Grok, Copilot, Kimi, Mistral."""
FORECASTING: Final = (
    P.AGY_CLI,
    P.CLAUDE_CLI,
    P.CODEX_CLI,
    P.COPILOT_CLI,
    P.GROK_CLI,
    P.KIMI_CLI,
    P.OLLAMA,
    P.VIBE_CLI,
)
"""Every brain that may forecast, sorted by id (the order of every provider-sorted output)."""
API_KEYS: Final = (P.ANTHROPIC_API, P.GEMINI_API, P.OPENAI_API)
"""The reserved API-key adapters: they take part in nothing."""
ALL_PROVIDERS: Final = tuple(ProviderId)
EXTERNAL_FAMILIES: Final = (F.CHATGPT, F.CLAUDE, F.COPILOT, F.GEMINI, F.GROK, F.KIMI, F.MISTRAL)
"""The external families, sorted by value (the order of the voting units)."""
MODEL_OF: Final[Mapping[ProviderId, str]] = MappingProxyType(
    {provider: f"{provider.value}-synthetic-model" for provider in EXTERNAL}
)
"""A SYNTHETIC model id for each external brain."""


def brains(*local_models: str) -> tuple[tuple[ProviderId, str], ...]:
    """Every external brain with its model, then the local family with each of ``local_models``."""
    return (
        *((provider, MODEL_OF[provider]) for provider in EXTERNAL),
        *((P.OLLAMA, model) for model in local_models),
    )


def by_id(provider: ProviderId) -> str:
    return provider.value


def sealed(records: Sequence[JournalRecord]) -> tuple[JournalEntry, ...]:
    """``records`` hash-linked from the genesis, as the journal links them."""
    entries: list[JournalEntry] = []
    for record in records:
        tip = entries[-1].record_hash if entries else GENESIS_HASH
        entries.append(JournalEntry.seal(tip, record))
    return tuple(entries)


def raises(error: type[Exception], run: Callable[[], object]) -> bool:
    """True when ``run`` raises ``error``."""
    try:
        run()
    except error:
        return True
    return False


def refusal_code(error: type[Exception], run: Callable[[], object]) -> str | None:
    """The ``code`` of the typed refusal ``run`` raises, or None when it does not refuse."""
    try:
        run()
    except error as refused:
        return str(getattr(refused, "code", ""))
    return None


# --- the in-memory copies and mutants of the kernels ----------------------------------------------


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or repeated: never an AssertionError, so a broken mutant
    cannot pass for a control that bites."""


def compiled(subject: ModuleType, old_text: str = "", new_text: str = "") -> ModuleType:
    """``subject``'s own source with exactly one ``old_text`` replaced by ``new_text`` (unchanged
    when both are empty), run as a module of its own. Nothing on disk changes."""
    path = subject.__file__
    if path is None:
        raise MutantNotAppliedError(subject.__name__)
    source = Path(path).read_text(encoding="utf-8")
    if old_text or new_text:
        if old_text == new_text or source.count(old_text) != 1:
            raise MutantNotAppliedError(old_text)
        source = source.replace(old_text, new_text)
    name = subject.__name__.rpartition(".")[2] + "_all_brains_copy"
    if name in sys.modules:
        raise MutantNotAppliedError(name)
    module = ModuleType(name)
    sys.modules[name] = module  # dataclasses resolve annotations through the defining module
    try:
        exec(compile(source, path, "exec"), module.__dict__)  # noqa: S102 - the project's own source
    finally:
        del sys.modules[name]
    return module


def turns_red(control: Callable[[ModuleType], None], module: ModuleType) -> bool:
    """True when one of ``control``'s own assertions fails on ``module``."""
    try:
        control(module)
    except AssertionError:
        return True
    return False


# --- 1. routing -----------------------------------------------------------------------------------

DISCUSSION_ROLES: Final = (Role.BULL, Role.BEAR, Role.RISK, Role.FINAL)
NO_DEFAULT_SEAT: Final = frozenset({P.COPILOT_CLI, P.KIMI_CLI, P.VIBE_CLI})
"""No default discussion seat today: an open decision (``routing.<ROLE>``, HUMAN, unregistered)."""
WRITTEN_CHAINS: Final[Mapping[Role, tuple[ProviderId, ...]]] = MappingProxyType(
    {
        Role.BULL: (P.AGY_CLI, P.GROK_CLI, P.CODEX_CLI, P.CLAUDE_CLI),
        Role.BEAR: (P.CLAUDE_CLI, P.CODEX_CLI, P.GROK_CLI, P.AGY_CLI),
        Role.RISK: (P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI, P.CLAUDE_CLI),
        Role.FINAL: (P.CLAUDE_CLI, P.CODEX_CLI, P.AGY_CLI, P.GROK_CLI),
    }
)
"""The written fallback order of each discussion role, pinned as data: a new seat (Kimi, Copilot
or Mistral) changes this table on purpose."""
SEATS_ALL_READY: Final[Mapping[Role, tuple[ProviderId, ...]]] = MappingProxyType(
    {
        Role.FORECASTER: FORECASTING,
        Role.BULL: (P.AGY_CLI, P.GROK_CLI, P.CODEX_CLI),
        Role.BEAR: (P.CLAUDE_CLI, P.CODEX_CLI, P.GROK_CLI),
        Role.RISK: (P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI),
        Role.PORTFOLIO: (),
        Role.FINAL: (P.CLAUDE_CLI, P.CODEX_CLI, P.AGY_CLI),
        Role.SCREENER: (),
    }
)
"""The seats with every provider READY: the seat and at most 2 hops; BEAR moves the BULL seat's
family (Gemini) last, RISK leaves out the FINAL seat's family (Claude)."""
COPILOT_FINAL_SEATS: Final[Mapping[VendorPlan | None, tuple[ProviderId, ...]]] = MappingProxyType(
    {
        None: (P.CLAUDE_CLI,),
        VendorPlan.COPILOT_FREE: (P.CLAUDE_CLI,),
        VendorPlan.COPILOT_PRO: (P.COPILOT_CLI, P.CLAUDE_CLI),
        VendorPlan.COPILOT_PRO_PLUS: (P.COPILOT_CLI, P.CLAUDE_CLI),
        VendorPlan.COPILOT_MAX: (P.COPILOT_CLI, P.CLAUDE_CLI),
    }
)
"""The FINAL chain ``(copilot, claude)`` by Copilot's plan: Free and an unknown plan never FINAL."""


def seat_states(
    module: ModuleType,
    ready: Iterable[ProviderId],
    plans: Mapping[ProviderId, VendorPlan | None] | None = None,
) -> dict[ProviderId, Any]:
    """A seat state for EVERY provider: READY when in ``ready``, with the plan of ``plans``."""
    chosen = frozenset(ready)
    given = {} if plans is None else dict(plans)
    return {
        provider: module.SeatState(ready=provider in chosen, plan=given.get(provider))
        for provider in ProviderId
    }


def routing_seats_control(module: ModuleType) -> None:
    """Every brain forecasts; the discussion seats are the written ones; Gemini and Codex are in
    every discussion role and either one alone holds all of them."""
    routing = module.DEFAULT_ROUTING
    every = seat_states(module, ALL_PROVIDERS)
    assert dict(routing.seats(every)) == dict(SEATS_ALL_READY)
    outside = {
        role: tuple(p for p in (P.OLLAMA, *API_KEYS) if routing.eligible(p, role, every))
        for role in DISCUSSION_ROLES
    }
    assert outside == dict.fromkeys(DISCUSSION_ROLES, ())
    assert dict(routing.chains) == dict(WRITTEN_CHAINS)
    assert dict(module.DEFAULT_CHAINS) == dict(WRITTEN_CHAINS)
    for role in DISCUSSION_ROLES:
        written = set(routing.chains[role])
        assert {P.AGY_CLI, P.CODEX_CLI} <= written, role
        assert not written & NO_DEFAULT_SEAT, role
    for alone in (P.AGY_CLI, P.CODEX_CLI):
        states = seat_states(module, (alone, P.OLLAMA))
        held = {role: routing.chain(role, states) for role in DISCUSSION_ROLES}
        assert held == dict.fromkeys(DISCUSSION_ROLES, (alone,)), alone
        forecasters = tuple(sorted((alone, P.OLLAMA), key=by_id))
        assert routing.chain(Role.FORECASTER, states) == forecasters, alone


def routing_refusals_control(module: ModuleType) -> None:
    """Copilot Free (or an unknown plan) is never FINAL; the local model and the API-key adapters
    are refused from every discussion chain."""
    trial = module.RoleRouting(chains={Role.FINAL: (P.COPILOT_CLI, P.CLAUDE_CLI)})
    seated = {
        plan: trial.chain(Role.FINAL, seat_states(module, ALL_PROVIDERS, {P.COPILOT_CLI: plan}))
        for plan in COPILOT_FINAL_SEATS
    }
    assert seated == dict(COPILOT_FINAL_SEATS)
    admitted = [
        (role, provider)
        for role in DISCUSSION_ROLES
        for provider in (P.OLLAMA, *API_KEYS)
        if not raises(ValueError, partial(module.RoleRouting, chains={role: (provider,)}))
    ]
    assert admitted == []


# --- 2. the pool ----------------------------------------------------------------------------------

EXTERNAL_PROBS: Final = probs(4, 3, 3)
LOCAL_ANSWERS: Final = ((QWEN_SYNTHETIC, probs(5, 3, 2)), (LLAMA_SYNTHETIC, probs(3, 3, 4)))
LOCAL_MEAN: Final = (Fraction(2, 5), Fraction(3, 10), Fraction(3, 10))
"""The mean of the two local answers (calibration ``a`` 1 is the identity)."""
POOL_WEIGHTS: Final[Mapping[ProviderId, Decimal]] = MappingProxyType(
    {**dict.fromkeys(EXTERNAL, Decimal("0.1")), P.OLLAMA: Decimal("0.9")}
)
"""Uncapped, the local share would be 0.9 / 1.6: far above the cap."""


def pool_forecast(module: ModuleType, provider: ProviderId, model: str, value: Probs) -> Any:
    voter = module.Voter(provider, ACCOUNT, model)
    return module.PoolForecast(voter, SYMBOL, HOUR_S, PACK_REF, ForecastStatus.FORECAST, value)


def pool_control(module: ModuleType) -> None:
    """All 8 forecasting providers, the local family with a Qwen and a Llama answer: 8 members,
    the local member is one voter with both models, capped, and diversity is NORMAL."""
    subject = module.PoolSubject(PACK_REF, SYMBOL, HOUR_S)
    policy = module.EnsemblePolicy()
    answers = [
        *(pool_forecast(module, p, MODEL_OF[p], EXTERNAL_PROBS) for p in EXTERNAL),
        *(pool_forecast(module, P.OLLAMA, model, value) for model, value in LOCAL_ANSWERS),
    ]
    result = module.pool(answers, POOL_WEIGHTS, CLIM, W_CLIM, subject=subject, policy=policy)
    assert tuple(member.provider for member in result.members) == FORECASTING
    assert (result.ok_voters, result.quorum_met) == (len(FORECASTING), True)
    assert result.diversity is module.Diversity.NORMAL
    local = result.members[FORECASTING.index(P.OLLAMA)]
    assert local.models == (LLAMA_SYNTHETIC, QWEN_SYNTHETIC)
    assert local.accounts == (ACCOUNT,)
    assert local.probs == LOCAL_MEAN
    cap = Fraction(policy.local_weight_cap)
    uncapped = Fraction(POOL_WEIGHTS[P.OLLAMA]) / sum(map(Fraction, POOL_WEIGHTS.values()))
    assert uncapped > cap
    assert local.weight == cap
    assert all(member.weight > 0 for member in result.members)
    assert sum((member.weight for member in result.members), Fraction(0)) == 1
    assert result.unweighted == 0
    again = module.pool(answers[::-1], POOL_WEIGHTS, CLIM, W_CLIM, subject=subject, policy=policy)
    assert again.sha256() == result.sha256()


# --- 3. voting units, quorum and veto -------------------------------------------------------------

ROUND_OF: Final[Mapping[Role, int]] = MappingProxyType(
    {Role.BULL: 1, Role.BEAR: 1, Role.RISK: 1, Role.FINAL: 3}
)


def seat_answer(
    module: ModuleType,
    role: Role,
    provider: ProviderId,
    given: AdvisorV1 | DecisionV1,
    *,
    account: str = ACCOUNT,
) -> Any:
    """``provider``'s OK answer in ``role`` about the default subject."""
    request = request_id_of(EPISODE, role, provider, 0, round_no=ROUND_OF[role])
    return module.RoleAnswer(role, provider, account, request, PACK_REF, given)


def families_count_once_control(module: ModuleType) -> None:
    """Every external family is ONE unit in RISK and in BULL; a second account adds a member,
    never a unit, and the local model's RISK answer is not counted."""
    answers = [
        seat_answer(module, Role.FINAL, P.CLAUDE_CLI, ruling()),
        seat_answer(module, Role.RISK, P.OLLAMA, advice("RISK", "HOLD", "NONE")),
        *(seat_answer(module, Role.BULL, p, advice("BULL")) for p in EXTERNAL),
        *(seat_answer(module, Role.RISK, p, advice("RISK", "HOLD", "NONE")) for p in EXTERNAL),
        *(
            seat_answer(module, Role.RISK, p, advice("RISK", "HOLD", "MINOR"), account=ACCOUNT_2)
            for p in EXTERNAL
        ),
    ]
    found = module.decide_quorum(answers, pack_ref=PACK_REF, symbol=SYMBOL)
    assert isinstance(found, module.Quorum)
    risk_units = [(unit.role, unit.family, len(unit.members)) for unit in found.risk_units]
    assert risk_units == [(Role.RISK, family, 2) for family in EXTERNAL_FAMILIES]
    side_units = [(unit.role, unit.family, len(unit.members)) for unit in found.side_units]
    assert side_units == [(Role.BULL, family, 1) for family in EXTERNAL_FAMILIES]
    assert module.risk_veto(found) == module.RiskVeto((), None)


def risk_round(module: ModuleType, blocker: ProviderId) -> list[Any]:
    """A RISK answer of every external brain: ``blocker`` BLOCKING, every other one MATERIAL."""
    return [
        seat_answer(
            module, Role.RISK, p, advice("RISK", "HOLD", "BLOCKING" if p is blocker else "MATERIAL")
        )
        for p in EXTERNAL
    ]


def each_family_blocks_control(module: ModuleType) -> None:
    """A BLOCKING of any one external family stands when no other family relieves it."""
    seats = [
        seat_answer(module, Role.FINAL, P.CLAUDE_CLI, ruling()),
        seat_answer(module, Role.BULL, P.AGY_CLI, advice("BULL")),
    ]
    vetoed = (module.OutcomeKind.DECIDED, DecisionAction.NO_TRADE, module.DecisionSource.SYSTEM)
    for blocker in EXTERNAL:
        answers = [*seats, *risk_round(module, blocker)]
        found = module.decide_quorum(answers, pack_ref=PACK_REF, symbol=SYMBOL)
        assert isinstance(found, module.Quorum), blocker
        own = request_id_of(EPISODE, Role.RISK, blocker, 0, round_no=ROUND_OF[Role.RISK])
        assert module.risk_veto(found) == module.RiskVeto((own,), None), blocker
        result = module.discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)
        assert (result.kind, result.action, result.source) == vetoed, blocker


def side_seat_control(module: ModuleType) -> None:
    """Gemini alone, or Codex alone, as BULL or as BEAR fills the side seat of the quorum."""
    final = seat_answer(module, Role.FINAL, P.CLAUDE_CLI, ruling())
    risk = seat_answer(module, Role.RISK, P.GROK_CLI, advice("RISK", "HOLD", "NONE"))
    unavailable = module.NoDecision(module.NoDecisionReason.AI_UNAVAILABLE)
    assert module.decide_quorum([final, risk], pack_ref=PACK_REF, symbol=SYMBOL) == unavailable
    sides = [
        *(seat_answer(module, Role.BULL, p, advice("BULL")) for p in (P.AGY_CLI, P.CODEX_CLI)),
        *(
            seat_answer(module, Role.BEAR, p, advice("BEAR", "SHORT", "MINOR"))
            for p in (P.AGY_CLI, P.CODEX_CLI)
        ),
    ]
    decided = (module.OutcomeKind.DECIDED, DecisionAction.ENTER_LONG, module.DecisionSource.FINAL)
    for side in sides:
        answers = [final, risk, side]
        found = module.decide_quorum(answers, pack_ref=PACK_REF, symbol=SYMBOL)
        assert isinstance(found, module.Quorum), (side.role, side.provider)
        assert found.sides == (side,)
        assert [unit.family for unit in found.side_units] == [FAMILY_OF[side.provider]]
        result = module.discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)
        assert (result.kind, result.action, result.source) == decided


# --- 4. labels ------------------------------------------------------------------------------------

LABEL_BRAINS: Final = brains(QWEN_SYNTHETIC, LLAMA_SYNTHETIC)
"""Every forecasting provider in ONE cycle, the local family with both model ids."""
LABEL_REF_OPEN_MS: Final = AS_OF_MS + MINUTE_MS
"""The answers arrive 4 s after the boundary, so the reference bar is the next minute."""
LABELS_NOW_MS: Final = LABEL_REF_OPEN_MS + FOUR_HOURS_S * 1_000 + EMBARGO_MS
"""Exchange time when the four-hour labels are final (horizon plus embargo)."""
FIRST_OPEN: Final = Decimal(67000)
LEVEL: Final = Decimal(67168)
"""ln(67168 / 67000) lies above the pack's theta_1h and below its theta_4h."""
LABEL_OUTCOMES: Final = frozenset(
    {
        (HOUR_S, LabelStatus.RESOLVED, OutcomeClass.UP),
        (FOUR_HOURS_S, LabelStatus.RESOLVED, OutcomeClass.FLAT),
    }
)


@cache
def label_bars() -> tuple[Candle, ...]:
    """240 closed 1m bars from the reference bar: it opens at 67000, every bar closes at 67168."""
    return tuple(
        candle(
            LABEL_REF_OPEN_MS + index * MINUTE_MS,
            (FIRST_OPEN, LEVEL, FIRST_OPEN, LEVEL) if index == 0 else (LEVEL, LEVEL, LEVEL, LEVEL),
        )
        for index in range(240)
    )


def label_candles(symbol: str, start_ms: int, end_ms: int) -> list[Candle]:
    return [
        bar
        for bar in label_bars()
        if bar.symbol == symbol and start_ms <= bar.open_time_ms < end_ms
    ]


def label_pack(pack_sha256: str) -> EvidencePack | None:
    return PACK if pack_sha256 == PACK.content_sha256() else None


def finished_requests() -> tuple[CycleRequestFinish, ...]:
    """One recorded forecast call per forecasting provider, sorted by request id."""
    requests = (
        CycleRequestFinish(
            provider_id=provider,
            request_id=request_id_of(CYCLE, Role.FORECASTER, provider, 0),
            attempt=0,
            state=CycleRequestState.RESULT_RECORDED,
            result_record_hash="f" * 64,
            reason_code=None,
        )
        for provider in FORECASTING
    )
    return tuple(sorted(requests, key=lambda request: request.request_id))


@cache
def labelled_cycle() -> tuple[tuple[JournalEntry, ...], tuple[PredictionRecord, ...]]:
    """START/v2, the BTCUSDT prediction of every brain of ``LABEL_BRAINS``, then FINISHED."""
    row = next(item for item in forecast_model().forecasts if item.symbol == SYMBOL)
    rows = tuple(
        PredictionRecord.of_row(
            row,
            old.forecast_call(
                request_id=request_id_of(CYCLE, Role.FORECASTER, provider, 0),
                provider=provider,
                model_id=model,
            ),
            at_utc_ns=old.AT_NS,
        )
        for provider, model in LABEL_BRAINS
    )
    start = CycleStartedRecordV2(
        at_utc_ns=old.AT_NS,
        cycle_id=CYCLE,
        boundary_exch_ms=AS_OF_MS,
        pack_sha256=PACK.content_sha256(),
        pack_ref=PACK.pack_ref,
        symbols=PACK.symbol_names(),
        providers=FORECASTING,
        horizons_s=HORIZONS,
        pool_min_ok=1,
    )
    finish = CycleFinishedRecord(
        at_utc_ns=old.AT_NS,
        cycle_id=CYCLE,
        started_record_hash=sealed([start])[-1].record_hash,
        pack_sha256=PACK.content_sha256(),
        state=CycleFinishState.COMPLETE,
        requests=finished_requests(),
        prediction_ids=tuple(sorted(item.prediction_id for item in rows)),
    )
    return sealed([start, *rows, finish]), rows


def labels_control(module: ModuleType) -> None:
    """Every forecasting provider's prediction, both local models included, gets its final
    label at both horizons of the cycle."""
    entries, rows = labelled_cycle()
    subjects = {row.prediction_id: (row.provider, row.model_id) for row in rows}
    assert len(subjects) == len(LABEL_BRAINS)
    # The two local rows share ONE request id (request_id_of has no model field).
    assert len({row.request_id for row in rows if row.provider is P.OLLAMA}) == 1
    records = module.plan_labels(
        entries,
        load_pack=label_pack,
        candles=label_candles,
        now_ms=LABELS_NOW_MS,
        at_utc_ns=old.AT_NS + 1,
        policy=LabelPolicy(),
    )
    keys = [(record.subject_id, record.horizon_s) for record in records]
    assert keys == sorted((subject, horizon) for subject in subjects for horizon in HORIZONS)
    assert sorted({subjects[record.subject_id] for record in records}) == sorted(LABEL_BRAINS)
    outcomes = {
        (record.horizon_s, record.status, getattr(record.direction, "outcome", None))
        for record in records
    }
    assert outcomes == LABEL_OUTCOMES


# --- 5. scores ------------------------------------------------------------------------------------

CADENCE_MS: Final = 7_200_000
NOW_NS: Final = (AS_OF_MS + 5 * 3_600_000) * NS_PER_MS
"""The envelope time of the produced books."""


def boundary(index: int) -> int:
    return AS_OF_MS + index * CADENCE_MS


def score_ready_ms(index: int) -> int:
    """When the one-hour label of cycle ``index`` is final: reference bar, horizon, embargo."""
    return boundary(index) + MINUTE_MS + HOUR_S * 1_000 + EMBARGO_MS


def forecast_call_record(
    index: int, provider: ProviderId, model: str, pack: EvidencePack, raw: str
) -> AiCallRecord:
    """The parsed OK forecast call of ``provider``'s ``model`` in cycle ``index``."""
    at = boundary(index) * NS_PER_MS
    cycle = cycle_id_of(boundary(index))
    request = request_id_of(cycle, Role.FORECASTER, provider, 0)
    result = BrainCallResult(
        request_id=request,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=provider,
        account_id=ACCOUNT,
        model=model,
        model_reported=None,
        cli_version="0.9.1" if provider is P.OLLAMA else "2.1.292",
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=at,
        received_utc_ns=at + 1,
        latency_ms=1,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )
    return AiCallRecord(
        at_utc_ns=at + 2,
        request_id=request,
        cycle_id=cycle,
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
        deadline_utc_ns=at + 10,
        result=result,
        check=CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
    )


def scored_cycle(
    index: int, members: Sequence[tuple[ProviderId, str]]
) -> tuple[EvidencePack, list[JournalRecord]]:
    """Cycle ``index``: each brain's call, its two prediction rows and the final one-hour UP
    label of its BTCUSDT row."""
    pack = evidence_pack(as_of_ms=boundary(index))
    raw = text(forecast_answer(pack))
    answer = ForecastV1.model_validate_json(raw)
    cycle = cycle_id_of(boundary(index))
    reference = boundary(index) + MINUTE_MS
    label = DirectionLabel(
        status=LabelStatus.RESOLVED,
        void_reason=None,
        outcome=OutcomeClass.UP,
        log_return=Decimal("0.004987542"),
        p_ref=Decimal(67000),
        p_end=Decimal(67335),
        ref_open_ms=reference,
        end_ms=reference + HOUR_S * 1_000,
        ready_ms=score_ready_ms(index),
    )
    records: list[JournalRecord] = []
    for provider, model in members:
        call = ForecastCall(
            cycle,
            request_id_of(cycle, Role.FORECASTER, provider, 0),
            provider,
            ACCOUNT,
            model,
            Role.FORECASTER,
            pack.pack_ref,
            boundary(index),
            boundary(index) + 4_000,
        )
        at = boundary(index) * NS_PER_MS
        rows = [PredictionRecord.of_row(row, call, at_utc_ns=at + 3) for row in answer.forecasts]
        subject = next(row.prediction_id for row in rows if row.symbol == SYMBOL)
        labelled = OutcomeLabelRecord.of_direction(
            label, subject_id=subject, horizon_s=HOUR_S, at_utc_ns=at + 4_000_000_000
        )
        records.extend((forecast_call_record(index, provider, model, pack, raw), *rows, labelled))
    return pack, records


def score_world(
    *cycles: Sequence[tuple[ProviderId, str]],
) -> tuple[tuple[JournalEntry, ...], dict[str, EvidencePack]]:
    """The sealed records of the cycles (two hours apart) and their packs by content hash."""
    records: list[JournalRecord] = []
    packs: dict[str, EvidencePack] = {}
    for index, members in enumerate(cycles):
        pack, rows = scored_cycle(index, members)
        packs[pack.content_sha256()] = pack
        records.extend(rows)
    return sealed(records), packs


def books(
    module: ModuleType,
    entries: tuple[JournalEntry, ...],
    packs: Mapping[str, EvidencePack],
    as_of_ms: int,
) -> Any:
    """``score_books`` through its public signature only."""
    policy = module.ScorePolicy(cadence_s=CADENCE_MS // 1_000, weights=WeightPolicy())
    return module.score_books(
        entries, load_pack=packs.get, as_of_ms=as_of_ms, at_utc_ns=NOW_NS, policy=policy
    )


def scored_cells() -> list[tuple[ProviderId, str, int]]:
    """The expected SCORE cells, in the kernel's order: each external brain with its two rows,
    each local model with its one row."""
    cells = [
        (provider, model, 1 if provider is P.OLLAMA else 2)
        for provider, model in brains(QWEN_SYNTHETIC, LLAMA_SYNTHETIC)
    ]
    return sorted(cells, key=lambda cell: (cell[0].value, cell[1]))


def scores_control(module: ModuleType) -> None:
    """Qwen in cycle 0, Llama in cycle 1 (a model switch): one ScoreCell per (provider, model),
    so the local family has two cells; both weight snapshots name every labelled provider."""
    entries, packs = score_world(brains(QWEN_SYNTHETIC), brains(LLAMA_SYNTHETIC))
    result = books(module, entries, packs, score_ready_ms(1))
    cells = [
        (record.score.cell.provider, record.score.cell.model_id, record.score.n_forecast)
        for record in result.scores
    ]
    assert cells == scored_cells()
    assert {record.score.cell.horizon_s for record in result.scores} == {HOUR_S}
    assert [record.snapshot.horizon_s for record in result.weights] == list(HORIZONS)
    for record in result.weights:
        horizon_s, members = record.snapshot.horizon_s, record.snapshot.members
        assert tuple(member.provider for member in members) == FORECASTING, horizon_s
        assert members[FORECASTING.index(P.OLLAMA)].model_id == LLAMA_SYNTHETIC, horizon_s
    assert result.calibration is not None


def one_cycle_two_local_models_control(module: ModuleType) -> None:
    """The BLOCKED case, measured: Qwen and Llama in ONE cycle share one request id, and the
    score kernel refuses the whole book (its calls are keyed by request id)."""
    entries, packs = score_world(brains(QWEN_SYNTHETIC, LLAMA_SYNTHETIC))
    run = partial(books, module, entries, packs, score_ready_ms(0))
    assert refusal_code(module.ScoreRefusedError, run) == "SCORE_CALL_AMBIGUOUS"


# --- 6. the AI Availability Level -----------------------------------------------------------------

AAL_AS_OF: Final = 20_000 * 86_400 * NS_PER_S + 3_600 * NS_PER_S
HOLD_NS: Final = 300 * NS_PER_S
"""The default ``ai.aal.recover_hold_s`` (300 s): a READY span this old with its canary counts."""
READINESS_FIELDS: Final = frozenset(
    {"provider_id", "ready", "ready_since_utc_ns", "canary_ok_utc_ns"}
)
"""A readiness row names a provider, never a model: the local row is the same whatever local
model (Qwen or Llama) it serves."""


def readiness(module: ModuleType, ready: Iterable[ProviderId]) -> list[Any]:
    """One row per ``ProviderId``: READY (eligible, with its canary) when in ``ready``."""
    chosen = frozenset(ready)
    since = AAL_AS_OF - HOLD_NS
    return [
        module.ProviderReadiness(
            provider_id=provider, ready=True, ready_since_utc_ns=since, canary_ok_utc_ns=since
        )
        if provider in chosen
        else module.ProviderReadiness(provider_id=provider, ready=False)
        for provider in ProviderId
    ]


def aal_of(module: ModuleType, rows: Sequence[Any]) -> Any:
    return module.aal_view(rows, previous=None, as_of_utc_ns=AAL_AS_OF)


def aal_control(module: ModuleType) -> None:
    """Gemini alone AI_SINGLE, Gemini and Codex AI_FULL, the local family alone AI_LOCAL_ONLY,
    API-key adapters never counted, a missing provider row refused."""
    level = module.AalLevel
    gemini = aal_of(module, readiness(module, (P.AGY_CLI,)))
    assert (gemini.level, gemini.ready_families, gemini.entries_allowed) == (
        level.AI_SINGLE,
        frozenset({F.GEMINI}),
        True,
    )
    both = aal_of(module, readiness(module, (P.AGY_CLI, P.CODEX_CLI)))
    assert (both.level, both.ready_families) == (level.AI_FULL, frozenset({F.GEMINI, F.CHATGPT}))
    local = aal_of(module, readiness(module, (P.OLLAMA,)))
    assert (local.level, local.ready_families, local.entries_allowed, local.management) == (
        level.AI_LOCAL_ONLY,
        frozenset({F.LOCAL}),
        False,
        module.AalManagement.REDUCE_ONLY,
    )
    singles = {p: aal_of(module, readiness(module, (p,))) for p in EXTERNAL}
    assert {p: (view.level, view.ready_families) for p, view in singles.items()} == {
        p: (level.AI_SINGLE, frozenset({FAMILY_OF[p]})) for p in EXTERNAL
    }
    keys = {p: aal_of(module, readiness(module, (p,))).level for p in API_KEYS}
    assert keys == dict.fromkeys(API_KEYS, level.AI_NONE)
    assert aal_of(module, readiness(module, API_KEYS)).level is level.AI_NONE
    assert aal_of(module, readiness(module, (*API_KEYS, P.OLLAMA))).level is level.AI_LOCAL_ONLY
    everyone = aal_of(module, readiness(module, ALL_PROVIDERS))
    assert (everyone.level, everyone.ready_families) == (level.AI_FULL, frozenset(ProviderFamily))
    rows = readiness(module, ALL_PROVIDERS)
    codes = {
        missing: refusal_code(
            module.AvailabilityRefusedError,
            partial(aal_of, module, [row for row in rows if row.provider_id is not missing]),
        )
        for missing in ProviderId
    }
    assert codes == dict.fromkeys(ProviderId, "AAL_READINESS_INCOMPLETE")
    assert {field.name for field in fields(module.ProviderReadiness)} == READINESS_FIELDS


# --- the controls and their named mutants ---------------------------------------------------------


@dataclass(frozen=True)
class Mutant:
    """One exact replacement in ``subject``'s source and the control it must turn RED."""

    name: str
    subject: ModuleType
    control: Callable[[ModuleType], None]
    old: str
    new: str


CONTROLS: Final[tuple[tuple[Callable[[ModuleType], None], ModuleType], ...]] = (
    (routing_seats_control, brain_ensemble),
    (routing_refusals_control, brain_ensemble),
    (pool_control, brain_ensemble),
    (families_count_once_control, brain_ensemble),
    (each_family_blocks_control, brain_ensemble),
    (side_seat_control, brain_ensemble),
    (labels_control, labels),
    (scores_control, scores),
    (one_cycle_two_local_models_control, scores),
    (aal_control, brain_availability),
)
"""Every control and the kernel it runs."""

E: Final = brain_ensemble
MUTANTS: Final = (
    Mutant(
        "the local model never forecasts",
        E,
        routing_seats_control,
        "role not in LOCAL_ROLES:\n            return False",
        "True:\n            return False",
    ),
    Mutant(
        "Gemini dropped from the written BEAR order",
        E,
        routing_seats_control,
        "Role.BEAR: (_P.CLAUDE_CLI, _P.CODEX_CLI, _P.GROK_CLI, _P.AGY_CLI),",
        "Role.BEAR: (_P.CLAUDE_CLI, _P.CODEX_CLI, _P.GROK_CLI),",
    ),
    Mutant(
        "Kimi given a FINAL seat without a decision",
        E,
        routing_seats_control,
        "Role.FINAL: (_P.CLAUDE_CLI, _P.CODEX_CLI, _P.AGY_CLI, _P.GROK_CLI),",
        "Role.FINAL: (_P.CLAUDE_CLI, _P.CODEX_CLI, _P.AGY_CLI, _P.GROK_CLI, _P.KIMI_CLI),",
    ),
    Mutant(
        "an API-key adapter forecasts",
        E,
        routing_seats_control,
        "if state is None or not state.ready or provider in API_KEY_PROVIDERS:",
        "if state is None or not state.ready:",
    ),
    Mutant(
        "Copilot Free may be FINAL",
        E,
        routing_refusals_control,
        "_NEVER_FINAL_PLANS: Final = frozenset({VendorPlan.COPILOT_FREE})",
        "_NEVER_FINAL_PLANS: Final = frozenset()",
    ),
    Mutant(
        "the local model admitted to a discussion chain",
        E,
        routing_refusals_control,
        'raise ValueError(f"the local model holds FORECASTER and SCREENER only, not {role}")',
        "pass",
    ),
    Mutant(
        "an API-key adapter admitted to a discussion chain",
        E,
        routing_refusals_control,
        'raise ValueError(f"{provider.value} is a reserved API-key adapter and holds no role")',
        "pass",
    ),
    Mutant(
        "the local brain dropped from the pool",
        E,
        pool_control,
        "or item.probs is None:",
        "or item.probs is None or _is_local(item.voter.provider):",
    ),
    Mutant(
        "only the last local model is kept",
        E,
        pool_control,
        "voting.models.add(item.voter.model_id)",
        "voting.models = {item.voter.model_id}",
    ),
    Mutant(
        "the local cap is not applied",
        E,
        pool_control,
        "over = [provider for provider, share in shares.items()"
        " if _is_local(provider) and share > cap]",
        "over: list[ProviderId] = []",
    ),
    Mutant(
        "two local models count as two voters",
        E,
        pool_control,
        "ok_voters=len(members),",
        "ok_voters=sum(len(member.models) for member in members),",
    ),
    Mutant(
        "every family folded into one unit per role",
        E,
        families_count_once_control,
        "(_ROLE_ORDER.index(item.role), FAMILY_OF[item.provider].value), []",
        '(_ROLE_ORDER.index(item.role), ""), []',
    ),
    Mutant(
        "the local model counted at RISK",
        E,
        families_count_once_control,
        " or (_is_local(answer.provider) and answer.role not in LOCAL_ROLES)",
        "",
    ),
    Mutant(
        "any family relieves a blocking family",
        E,
        each_family_blocks_control,
        "relieving = {unit.family for unit in units if unit.relieving}",
        "relieving = {unit.family for unit in units}",
    ),
    Mutant(
        "the quorum demands two side answers",
        E,
        side_seat_control,
        "if not finals or not risks or not sides:",
        "if not finals or not risks or len(sides) < 2:",
    ),
    Mutant(
        "a cycle keeps one row per request id",
        labels,
        labels_control,
        "    return tuple(sorted(rows, key=lambda row: row.prediction_id))",
        "    return tuple(\n"
        "        sorted({row.request_id: row for row in rows}.values(),"
        " key=lambda row: row.prediction_id)\n"
        "    )",
    ),
    Mutant(
        "the model left out of the score cell",
        scores,
        scores_control,
        "        cell.role.value,\n        cell.model_id,\n",
        "        cell.role.value,\n",
    ),
    Mutant(
        "the last brain left out of the weights",
        scores,
        scores_control,
        "    for chain in _chains(seen):\n        current = scores[chain[-1]]",
        "    for chain in _chains(seen)[:-1]:\n        current = scores[chain[-1]]",
    ),
    Mutant(
        "calls keyed by request and model",
        scores,
        one_cycle_two_local_models_control,
        "((row.request_id, row) for row in records if type(row) is AiCallRecord),",
        "(((row.request_id, row.result.model), row) for row in records"
        " if type(row) is AiCallRecord),",
    ),
    Mutant(
        "an API-key adapter counts",
        brain_availability,
        aal_control,
        "if not row.ready or since is None or row.provider_id in API_KEY_PROVIDERS:",
        "if not row.ready or since is None:",
    ),
    Mutant(
        "a missing provider row is accepted",
        brain_availability,
        aal_control,
        "if set(by_provider) != set(ProviderId):",
        "if not set(by_provider) <= set(ProviderId):",
    ),
    Mutant(
        "two external families are not FULL",
        brain_availability,
        aal_control,
        "if len(external) >= FULL_FAMILIES:",
        "if len(external) > FULL_FAMILIES:",
    ),
    Mutant(
        "the local family alone is NONE",
        brain_availability,
        aal_control,
        "if ProviderFamily.LOCAL in families:",
        "if ProviderFamily.LOCAL not in families:",
    ),
)


@pytest.mark.parametrize("mutant", MUTANTS, ids=[mutant.name for mutant in MUTANTS])
def test_each_control_holds_and_its_named_mutant_turns_it_red(mutant: Mutant) -> None:
    mutant.control(mutant.subject)
    assert turns_red(mutant.control, compiled(mutant.subject, mutant.old, mutant.new))


def test_an_unchanged_copy_of_each_kernel_passes_every_control() -> None:
    """The in-memory copy is faithful: a RED mutant is caused by its one replacement only."""
    subjects = dict.fromkeys(subject for _, subject in CONTROLS)
    copies = {subject.__name__: compiled(subject) for subject in subjects}
    assert len(copies) == 4
    for control, subject in CONTROLS:
        control(copies[subject.__name__])


def test_every_control_has_a_mutant_of_its_own_kernel() -> None:
    kernels = dict(CONTROLS)
    assert {mutant.control for mutant in MUTANTS} == set(kernels)
    assert all(kernels[mutant.control] is mutant.subject for mutant in MUTANTS)
    assert len({mutant.name for mutant in MUTANTS}) == len(MUTANTS)


def test_a_missing_or_repeated_anchor_is_never_a_mutant() -> None:
    for old_text, new_text in (
        ("no such anchor in the kernel", "x"),
        ("_P.CLAUDE_CLI", "_P.KIMI_CLI"),
        ("def pool(", "def pool("),
    ):
        with pytest.raises(MutantNotAppliedError):
            compiled(brain_ensemble, old_text, new_text)
    with pytest.raises(MutantNotAppliedError):
        compiled(scores, "def score_books(", "def score_books(")


# --- the census: no brain of the catalog is left out here -----------------------------------------


def test_every_brain_of_the_catalog_is_named_here() -> None:
    """A new ``ProviderId`` or family must be named in this module on purpose."""
    assert tuple(sorted(set(ProviderId) - API_KEY_PROVIDERS, key=by_id)) == FORECASTING
    assert set(EXTERNAL) == set(FORECASTING) - {P.OLLAMA}
    assert frozenset(API_KEYS) == API_KEY_PROVIDERS
    assert set(ALL_PROVIDERS) == set(FORECASTING) | API_KEY_PROVIDERS
    assert tuple(sorted({FAMILY_OF[p] for p in EXTERNAL}, key=str)) == EXTERNAL_FAMILIES
    assert {FAMILY_OF[p] for p in FORECASTING} == set(ProviderFamily)
    assert {FAMILY_OF[p] for p in API_KEYS} <= {FAMILY_OF[p] for p in EXTERNAL}


def test_the_two_local_model_ids_are_synthetic_and_well_formed() -> None:
    for model in (QWEN_SYNTHETIC, LLAMA_SYNTHETIC, *MODEL_OF.values()):
        assert re.fullmatch(MODEL_ID_PATTERN, model), model
        assert "synthetic" in model, model
    assert QWEN_SYNTHETIC.startswith("qwen")
    assert LLAMA_SYNTHETIC.startswith("llama")
