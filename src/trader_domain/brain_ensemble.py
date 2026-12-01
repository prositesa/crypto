"""The brains together: the forecast pool, the candidate gate, role routing and the discussion (L0).

"When several brains answered, what do they say together, which symbol is worth a discussion,
which brain sits in which role, and when has the discussion decided?" Pure functions over values
that core (tasks B8 and B9) hands in; nothing here calls a brain, reads a clock or keeps state.

THE POOL (``pool``, brain plan task B4 and C20). For one (pack, symbol, horizon)::

    p_pool = w_clim * c + (1 - w_clim) * sum_i w~_i * g_i(p_i)

``c`` is the pack's climatology, ``g_i`` the calibration power map of brain ``i``'s cell
(``brain_calibration.power_map``), ``w_i`` the brain's weight of the day (``brain_weights``) and
``w~_i`` that weight RE-NORMALISED OVER THE BRAINS THAT ANSWERED OK ONLY: an ABSTAIN (the brain's
own, or a call that gave no usable answer) is ABSENT, so removing it changes no byte of the pool
(C20; mutations M38, M39). Two accounts of one provider are ONE voter (C12, mutation M34): their
calibrated forecasts are averaged and carry the provider's one weight. An answer whose ``pack_ref``
is not the cycle's is never used (an answer reused from an older pack, mutation M45). The local
model's share is capped at ``ensemble.local.weight_cap`` (0.15, C21) AFTER the re-normalisation;
the excess goes to the other brains in proportion, or to climatology when there is none. When no
brain that answered carries weight, the pool is climatology. Every share is an exact
``Fraction`` (no float, mutation M44); members are sorted by provider, so the order of the answers
never changes a byte. Diversity is LOW when fewer than 2 providers answered OK (C22); the quorum
of the pool is ``ensemble.pool.min_ok`` providers (default 1: one OK forecast proceeds).

THE CANDIDATE GATE (``candidate_gate``). A pooled symbol becomes a CANDIDATE for a discussion
only when its data-quality verdict is PASS or WARN, its session is open (NO_TRADING and UNKNOWN are
closed), the pool's quorum is met and its EDGE reaches ``ensemble.candidate.min_edge`` (0.15, a
strategy parameter, not a risk limit), and the debate counters allow it (``debate.max_per_day``,
and ``debate.dedupe_s`` for the same symbol unless the side flips; task B9's settings). The edge is
the directional tilt of the pool BEYOND climatology: ``(p_up - p_down) - (c_up - c_down)``; LONG
when it is positive, SHORT when negative. Climatology alone therefore never makes a candidate, and
a tilt of exactly zero has no side (a tie is never broken by order). Otherwise ``Skip(reason)``.

ROLE ROUTING (``RoleRouting``, routing.mode CONFIG). Each role has a written fallback order across
providers (readme row "A brain that is down must not cost the opportunity"): BULL agy > grok >
codex > claude; BEAR claude > codex > grok > agy; RISK agy > codex > grok > claude; FINAL claude >
codex > agy > grok; FORECASTER is every READY brain. ``chain(role, states)`` is the seat and at
most 2 fallback hops among the READY brains. BEAR prefers a family other than the BULL seat's
when there is one; RISK never shares the FINAL seat's family when 2 or more brains that may hold
RISK are READY. The local model holds LOCAL_ROLES only (FORECASTER, SCREENER; C21, mutation M43),
and Copilot on its Free plan (or an unknown plan) is never FINAL.

THE DISCUSSION. ``DiscussionState`` walks FORECASTS -> POOLED -> CANDIDATE -> ADVISORS_R1 ->
CRITIQUE_R2 -> FINAL -> CHECKED, or ends SKIPPED (the gate's Skip: the pool stands, nobody is
asked) or NO_DECISION(reason). Each round has an answer deadline (``accepts``); the episode has an
overall deadline after which every transition ends NO_DECISION LATE. ``decide_quorum`` needs an OK
FINAL, an OK RISK and at least one OK BULL or BEAR (C22, mutation M40); otherwise NO_DECISION
AI_UNAVAILABLE, never an invented decision. An advisor whose stance is ABSTAIN is absent, never a
HOLD (mutation M38). ``risk_veto``: a BLOCKING objection of RISK gives NO_TRADE with source SYSTEM
whatever the other answers say (mutation M42), unless exactly one FAMILY blocks and a second
RISK opinion from another family is NONE or MINOR. The counted answers of one family in one role
are ONE voting unit (``voting_units``, brain plan BR-REF-20261026-3): its objection is the most
severe of its answers, so the children of one family add evidence, never a vote, a relief or
diversity. ``discussion_outcome`` combines both. It reads
the STRUCTURED fields only (``brain_outputs.structured_view``): free text never changes a decision
(mutation M47). NO_DECISION is never an AI's NO_TRADE.

Owner document: the brain plan of 2026-10-15, task B4 (pool, routing, discussion), C6 (forecaster
    pool plus a gated discussion), C12 (two accounts are one voter), C20 (ABSTAIN is absent from
    the pool), C21 (the local model: FORECASTER at most 0.15 and SCREENER only), C22 (the quorum is
    about roles), section 5.4 (``ensemble.pool.min_ok``, ``ensemble.candidate.min_edge``,
    ``routing.*``, ``debate.*``, ``episode.timeout_s.*``, ``ai.early.forecast_deadline_s``) and
    section 6 (determinism, fail closed); readme-answers "The brains talk to each other" and "A
    brain that is down must not cost the opportunity" (2026-10-15).
Filled in: the early brain (brain plan task B4, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Self

from trader_domain.brain_calibration import A_GRID, IDENTITY_A, power_map
from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    FAMILY_OF,
    LOCAL_ROLES,
    PLANS_OF,
    ProviderFamily,
    ProviderId,
    Role,
    VendorPlan,
)
from trader_domain.brain_ids import (
    ACCOUNT_ID_PATTERN,
    MAX_INT64,
    MODEL_ID_PATTERN,
    PACK_REF_PATTERN,
    REQUEST_ID_PATTERN,
)
from trader_domain.brain_outputs import (
    AdvisorV1,
    DecisionAction,
    DecisionV1,
    DecisionV2,
    ForecastStatus,
    ForecastV1,
    ObjectionLevel,
    PlanSide,
    Stance,
    structured_view,
)
from trader_domain.brain_pack import HORIZONS_S, PACK_SYMBOL_PATTERN, STAT_QUANTUM, PackSession
from trader_domain.brain_scoring import Probs, probs_of
from trader_domain.brain_weights import (
    DEFAULT_LOCAL_WEIGHT_CAP,
    MAX_LOCAL_WEIGHT_CAP,
    MAX_W_CLIM,
    WeightSnapshot,
)
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import canonical_sha256
from trader_domain.market_quality import VerdictStatus

POOL_SCHEMA_ID: Final = "brain.pool.v1"
"""The schema id of a pool's canonical view (``PoolResult.view``)."""

DEFAULT_MIN_OK: Final = 1
MIN_MIN_OK: Final = 1
MAX_MIN_OK: Final = 9
"""Brain plan section 5.4: ``ensemble.pool.min_ok`` default 1, range 1..9 (C22)."""
DEFAULT_MIN_EDGE: Final = Decimal("0.15")
MIN_MIN_EDGE: Final = Decimal("0.05")
MAX_MIN_EDGE: Final = Decimal("0.5")
"""Brain plan section 5.4: ``ensemble.candidate.min_edge`` default 0.15, range 0.05..0.5."""
DEFAULT_DEBATE_MAX_PER_DAY: Final = 12
MAX_DEBATE_MAX_PER_DAY: Final = 48
"""Brain plan section 5.4: ``debate.max_per_day`` default 12, range 0..48."""
DEFAULT_DEBATE_DEDUPE_S: Final = 3_600
MAX_DEBATE_DEDUPE_S: Final = 86_400
"""Brain plan section 5.4: ``debate.dedupe_s`` default 3600, range 0..86400."""
DEFAULT_DEBATE_ROUNDS: Final = 2
MIN_DEBATE_ROUNDS: Final = 1
MAX_DEBATE_ROUNDS: Final = 2
"""Brain plan section 5.4: ``debate.rounds`` default 2, range 1..2."""
DEFAULT_FORECAST_DEADLINE_S: Final = 300
MIN_FORECAST_DEADLINE_S: Final = 120
MAX_FORECAST_DEADLINE_S: Final = 600
"""Brain plan section 5.4: ``ai.early.forecast_deadline_s`` default 300, range 120..600."""
DEFAULT_ADVISOR_TIMEOUT_S: Final = 150
DEFAULT_FINAL_TIMEOUT_S: Final = 210
MIN_ROUND_TIMEOUT_S: Final = 30
MAX_ROUND_TIMEOUT_S: Final = 300
"""Brain plan section 5.4: ``episode.timeout_s.advisor`` 150 and ``.final`` 210, range 30..300
(C9: round 1 and round 2 150 s, the FINAL moderator 210 s)."""
MAX_HOPS: Final = 2
"""Brain plan task B4: a role's fallback chain is its seat and at most 2 hops."""
DIVERSE_VOTERS: Final = 2
"""Brain plan C22: diversity is LOW when fewer than 2 forecasts are OK."""
SECOND_MS: Final = 1_000
PROBABILITY_UNITS: Final = 1_000_000_000
"""Probabilities and shares are written on the 1E-9 grid (brain plan section 6)."""
FORECAST_HORIZONS_S: Final[Mapping[int, str]] = MappingProxyType({3_600: "h1", 14_400: "h4"})
"""The horizons a ``brain.forecast.v1`` answer carries a triplet for (``h1``, ``h4``)."""

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)
_ACCOUNT: Final = re.compile(ACCOUNT_ID_PATTERN)
_MODEL: Final = re.compile(MODEL_ID_PATTERN)
_PACK_REF: Final = re.compile(PACK_REF_PATTERN)
_REQUEST: Final = re.compile(REQUEST_ID_PATTERN)
_SYMBOL: Final = re.compile(PACK_SYMBOL_PATTERN)
_CLASS_KEYS: Final = ("UP", "FLAT", "DOWN")
_CLIMATOLOGY_KEY: Final = "~climatology"
"""Sorts after every provider id: the climatology's line of a grid of shares."""
_OPEN_VERDICTS: Final = frozenset({VerdictStatus.PASS, VerdictStatus.WARN})
_CLOSED_SESSIONS: Final = frozenset({PackSession.NO_TRADING, PackSession.UNKNOWN})
_DIRECTIONAL: Final = frozenset({PlanSide.LONG, PlanSide.SHORT})


def _whole(value: object, low: int, high: int, name: str) -> int:
    """``value`` if it is a plain ``int`` (never a ``bool``) in ``low..high``; else ValueError."""
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")
    return value


def _decimal_in(value: object, low: Decimal, high: Decimal, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or not low <= value <= high:
        raise ValueError(f"{name} must be a Decimal in {low}..{high}")
    return value


def _text(value: object, pattern: re.Pattern[str], name: str) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ValueError(f"{name} is malformed")
    return value


def _member(value: object, kind: type[StrEnum], name: str) -> None:
    if not isinstance(value, kind):
        raise TypeError(f"{name} must be a {kind.__name__} member")


def grid_value(value: Fraction) -> Decimal:
    """``value`` as a Decimal on the 1E-9 grid, half to even (brain plan section 6)."""
    with localcontext(_CTX):
        exact = Decimal(value.numerator) / Decimal(value.denominator)
        return exact.quantize(STAT_QUANTUM, rounding=ROUND_HALF_EVEN)


def grid_shares(values: Sequence[Fraction], keys: Sequence[str]) -> tuple[Decimal, ...]:
    """Non-negative shares that sum to 1 on the 1E-9 grid, the sum kept (largest remainder).

    A tie of remainders goes to the smaller key: a property of the values, never of their order.

    Raises:
        ValueError: the keys are not unique, a share is negative, or the shares do not sum to 1.
    """
    if len(set(keys)) != len(keys) or len(keys) != len(values):
        raise ValueError("one unique key per share")
    if any(value < 0 for value in values) or sum(values, _ZERO) != 1:
        raise ValueError("shares are non-negative and sum to 1")
    scaled = [value * PROBABILITY_UNITS for value in values]
    floors = [int(value) for value in scaled]
    order = sorted(
        range(len(values)), key=lambda index: (floors[index] - scaled[index], keys[index])
    )
    for index in order[: PROBABILITY_UNITS - sum(floors)]:
        floors[index] += 1
    with localcontext(_CTX):
        return tuple(Decimal(units) / PROBABILITY_UNITS for units in floors)


def grid_probs(probs: Probs) -> tuple[Decimal, Decimal, Decimal]:
    """Up, flat and down on the 1E-9 grid, summing to exactly 1."""
    up, flat, down = grid_shares(probs_of(*probs), _CLASS_KEYS)
    return up, flat, down


# --- the policy ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EnsemblePolicy:
    """The settings of the pool, the gate and the discussion (brain plan section 5.4).

    The keys are class H with AI reach NEVER; task B7 hands their values in (``BrainSettings``).

    Raises:
        ValueError: a value is out of its range.
    """

    min_ok: int = DEFAULT_MIN_OK
    min_edge: Decimal = DEFAULT_MIN_EDGE
    local_weight_cap: Decimal = DEFAULT_LOCAL_WEIGHT_CAP
    debate_max_per_day: int = DEFAULT_DEBATE_MAX_PER_DAY
    debate_dedupe_s: int = DEFAULT_DEBATE_DEDUPE_S
    debate_rounds: int = DEFAULT_DEBATE_ROUNDS
    forecast_deadline_s: int = DEFAULT_FORECAST_DEADLINE_S
    advisor_timeout_s: int = DEFAULT_ADVISOR_TIMEOUT_S
    final_timeout_s: int = DEFAULT_FINAL_TIMEOUT_S

    def __post_init__(self) -> None:
        _whole(self.min_ok, MIN_MIN_OK, MAX_MIN_OK, "min_ok")
        _decimal_in(self.min_edge, MIN_MIN_EDGE, MAX_MIN_EDGE, "min_edge")
        _decimal_in(self.local_weight_cap, Decimal(0), MAX_LOCAL_WEIGHT_CAP, "local_weight_cap")
        _whole(self.debate_max_per_day, 0, MAX_DEBATE_MAX_PER_DAY, "debate_max_per_day")
        _whole(self.debate_dedupe_s, 0, MAX_DEBATE_DEDUPE_S, "debate_dedupe_s")
        _whole(self.debate_rounds, MIN_DEBATE_ROUNDS, MAX_DEBATE_ROUNDS, "debate_rounds")
        _whole(
            self.forecast_deadline_s,
            MIN_FORECAST_DEADLINE_S,
            MAX_FORECAST_DEADLINE_S,
            "forecast_deadline_s",
        )
        for name in ("advisor_timeout_s", "final_timeout_s"):
            _whole(getattr(self, name), MIN_ROUND_TIMEOUT_S, MAX_ROUND_TIMEOUT_S, name)


DEFAULT_ENSEMBLE_POLICY: Final = EnsemblePolicy()


# --- the pool -----------------------------------------------------------------------------------


class Diversity(StrEnum):
    """LOW when fewer than 2 providers answered OK (C22: the pool proceeds, flagged)."""

    NORMAL = "NORMAL"
    LOW = "LOW"


@dataclass(frozen=True, slots=True)
class PoolSubject:
    """What one pool is about: the cycle's pack (its short reference), a symbol and a horizon.

    Raises:
        ValueError: a field is malformed, or the horizon is not one of ``HORIZONS_S``.
    """

    pack_ref: str
    symbol: str
    horizon_s: int

    def __post_init__(self) -> None:
        _text(self.pack_ref, _PACK_REF, "pack_ref")
        _text(self.symbol, _SYMBOL, "symbol")
        if type(self.horizon_s) is not int or self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")


@dataclass(frozen=True, slots=True)
class Voter:
    """Who answered: the provider, the account it answered from, its model, and the calibration
    ``a`` of its cell (``brain_calibration``; 1 is the identity).

    Raises:
        ValueError: the account or model id is malformed, or ``a`` is not on the grid.
        TypeError: ``provider`` is not a ``ProviderId``.
    """

    provider: ProviderId
    account_id: str
    model_id: str
    calibration_a: Decimal = IDENTITY_A

    def __post_init__(self) -> None:
        _member(self.provider, ProviderId, "provider")
        _text(self.account_id, _ACCOUNT, "account_id")
        _text(self.model_id, _MODEL, "model_id")
        if self.calibration_a not in A_GRID:
            raise ValueError("calibration_a is on the grid 0.20..1.50, step 0.01")


@dataclass(frozen=True, slots=True)
class PoolForecast:
    """One brain's answer for one (symbol, horizon) as the pool reads it.

    ``status`` is FORECAST with the brain's probabilities, or ABSTAIN without any: the brain's own
    ABSTAIN for the symbol, or a call that gave no usable answer. ``pack_ref`` is the pack the
    answer names.

    Raises:
        ValueError: probabilities are given for an ABSTAIN or missing for a FORECAST, are not a
            probability triplet, or a field is malformed.
        TypeError: ``voter`` is not a ``Voter`` or ``status`` not a ``ForecastStatus``.
    """

    voter: Voter
    symbol: str
    horizon_s: int
    pack_ref: str
    status: ForecastStatus
    probs: Probs | None

    def __post_init__(self) -> None:
        if not isinstance(self.voter, Voter):
            raise TypeError("voter must be a Voter")
        _member(self.status, ForecastStatus, "status")
        _text(self.symbol, _SYMBOL, "symbol")
        _text(self.pack_ref, _PACK_REF, "pack_ref")
        if type(self.horizon_s) is not int or self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        if (self.status is ForecastStatus.FORECAST) != (self.probs is not None):
            raise ValueError("probabilities are given for a FORECAST and only for it")
        if self.probs is not None:
            probs_of(*self.probs)

    @property
    def ok(self) -> bool:
        """True for a FORECAST (an answer with probabilities)."""
        return self.status is ForecastStatus.FORECAST

    @classmethod
    def from_answer(cls, answer: ForecastV1 | None, *, voter: Voter, subject: PoolSubject) -> Self:
        """The pool's view of ``voter``'s parsed forecast about ``subject``.

        ``answer`` is None when the call gave no usable answer (ABSTAIN). The probabilities are
        the triplet of the subject's horizon (``h1`` or ``h4``), renormalised over its percents.

        Raises:
            ValueError: the subject's horizon has no triplet in ``brain.forecast.v1`` (900 s).
        """
        name = FORECAST_HORIZONS_S.get(subject.horizon_s)
        if name is None:
            raise ValueError("brain.forecast.v1 carries the 3600 s and 14400 s horizons only")
        row = None
        if answer is not None:
            row = next((item for item in answer.forecasts if item.symbol == subject.symbol), None)
        if answer is None or row is None or row.status is not ForecastStatus.FORECAST:
            return cls(
                voter,
                subject.symbol,
                subject.horizon_s,
                subject.pack_ref if answer is None else answer.pack_hash,
                ForecastStatus.ABSTAIN,
                None,
            )
        triplet = row.h1 if name == "h1" else row.h4
        return cls(
            voter,
            subject.symbol,
            subject.horizon_s,
            answer.pack_hash,
            ForecastStatus.FORECAST,
            triplet.probabilities(),
        )


@dataclass(frozen=True, slots=True)
class PoolMember:
    """One provider in the pool: its models and accounts, its re-normalised weight ``w~`` and its
    calibrated forecast ``g(p)`` (the mean over its accounts)."""

    provider: ProviderId
    models: tuple[str, ...]
    accounts: tuple[str, ...]
    weight: Fraction
    probs: Probs


@dataclass(frozen=True, slots=True)
class PoolResult:
    """The pool of one subject. ``probs`` are exact; ``view`` is the canonical form.

    The members' weights and ``unweighted`` sum to 1: ``unweighted`` is the part of the brains'
    share that no weighted brain took (all of it when none carries weight; the local model's
    excess when no other brain can take it), and it goes to climatology.
    """

    subject: PoolSubject
    w_clim: Decimal
    clim: Probs
    members: tuple[PoolMember, ...]
    unweighted: Fraction
    probs: Probs
    ok_voters: int
    quorum_met: bool
    diversity: Diversity

    @property
    def clim_share(self) -> Fraction:
        """The climatology's whole share of ``probs``: ``w_clim`` plus the unweighted part."""
        share = Fraction(self.w_clim)
        return share + (_ONE - share) * self.unweighted

    def view(self) -> dict[str, object]:
        """The pool as canonical-JSON-ready data (weights and probabilities on the 1E-9 grid)."""
        keys = [member.provider.value for member in self.members]
        weights = grid_shares(
            [*(member.weight for member in self.members), self.unweighted],
            [*keys, _CLIMATOLOGY_KEY],
        )
        return {
            "schema_id": POOL_SCHEMA_ID,
            "pack_ref": self.subject.pack_ref,
            "symbol": self.subject.symbol,
            "horizon_s": self.subject.horizon_s,
            "w_clim": self.w_clim,
            "clim": list(grid_probs(self.clim)),
            "members": [
                {
                    "provider": member.provider.value,
                    "models": list(member.models),
                    "accounts": list(member.accounts),
                    "weight": weight,
                    "probs": list(grid_probs(member.probs)),
                }
                for member, weight in zip(self.members, weights, strict=False)
            ],
            "unweighted": weights[-1],
            "clim_share": grid_value(self.clim_share),
            "probs": list(grid_probs(self.probs)),
            "ok_voters": self.ok_voters,
            "quorum_met": self.quorum_met,
            "diversity": self.diversity.value,
        }

    def sha256(self) -> str:
        """The SHA-256 of the canonical view."""
        return canonical_sha256(self.view())


def weights_of(snapshot: WeightSnapshot) -> Mapping[ProviderId, Decimal]:
    """The weight of each member of a weight snapshot (``brain_weights``), read-only."""
    return MappingProxyType({member.provider: member.weight for member in snapshot.members})


def _is_local(provider: ProviderId) -> bool:
    return FAMILY_OF[provider] is ProviderFamily.LOCAL


@dataclass(slots=True)
class _Voting:
    """The OK answers of one provider while the pool is formed (internal)."""

    models: set[str] = field(default_factory=set)
    accounts: set[str] = field(default_factory=set)
    forecasts: list[Probs] = field(default_factory=list)


def _voters(forecasts: Sequence[PoolForecast], subject: PoolSubject) -> dict[ProviderId, _Voting]:
    """The providers that answered OK on the subject's pack, each ONE voter (C12)."""
    voters: dict[ProviderId, _Voting] = {}
    for item in forecasts:
        if not isinstance(item, PoolForecast):
            raise TypeError("forecasts must be PoolForecast values")
        if (item.symbol, item.horizon_s) != (subject.symbol, subject.horizon_s):
            raise ValueError("every forecast of a pool is about its symbol and horizon")
        if not item.ok or item.pack_ref != subject.pack_ref or item.probs is None:
            continue
        voting = voters.setdefault(item.voter.provider, _Voting())
        voting.models.add(item.voter.model_id)
        voting.accounts.add(item.voter.account_id)
        voting.forecasts.append(power_map(item.probs, item.voter.calibration_a))
    return voters


def _mean(forecasts: Sequence[Probs]) -> Probs:
    count = len(forecasts)
    up, flat, down = (
        sum((probs[index] for probs in forecasts), _ZERO) / count for index in range(3)
    )
    return probs_of(up, flat, down)


def _shares(raw: Mapping[ProviderId, Fraction], cap: Fraction) -> dict[ProviderId, Fraction]:
    """The weights re-normalised over the voters, the local model capped (C20, C21).

    The local model's excess goes to the other voters in proportion to their shares; when none
    of them carries weight, it is left to climatology (the shares then sum to less than 1).
    """
    total = sum(raw.values(), _ZERO)
    if total == 0:
        return dict.fromkeys(raw, _ZERO)
    shares = {provider: weight / total for provider, weight in raw.items()}
    over = [provider for provider, share in shares.items() if _is_local(provider) and share > cap]
    if not over:
        return shares
    excess = sum((shares[provider] - cap for provider in over), _ZERO)
    for provider in over:
        shares[provider] = cap
    receivers = [p for p, share in shares.items() if not _is_local(p) and share > 0]
    mass = sum((shares[provider] for provider in receivers), _ZERO)
    for provider in receivers:
        shares[provider] += excess * shares[provider] / mass
    return shares


def _weight(value: object, provider: ProviderId) -> Fraction:
    if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value <= 1:
        raise ValueError(f"the weight of {provider.value} is a Decimal in 0..1")
    return Fraction(value)


def pool(
    forecasts: Sequence[PoolForecast],
    weights: Mapping[ProviderId, Decimal],
    clim: Probs,
    w_clim: Decimal,
    *,
    subject: PoolSubject,
    policy: EnsemblePolicy = DEFAULT_ENSEMBLE_POLICY,
) -> PoolResult:
    """The pool of the brains that answered OK on ``subject`` (the module docstring).

    ``weights`` are the providers' weights of the day (``weights_of``); a provider without one
    carries no weight. ``clim`` is the pack's climatology, ``w_clim`` its share (0..0.5).

    Raises:
        ValueError: a forecast is about another symbol or horizon, a weight is not in 0..1,
            ``clim`` is not a probability triplet or ``w_clim`` is out of range.
        TypeError: a forecast is not a ``PoolForecast``.
    """
    climatology = probs_of(*clim)
    share_clim = Fraction(_decimal_in(w_clim, Decimal(0), MAX_W_CLIM, "w_clim"))
    voters = _voters(forecasts, subject)
    raw = {provider: _weight(weights.get(provider, Decimal(0)), provider) for provider in voters}
    shares = _shares(raw, Fraction(policy.local_weight_cap))
    calibrated = {provider: _mean(voting.forecasts) for provider, voting in voters.items()}
    leftover = _ONE - sum(shares.values(), _ZERO)
    brains = [
        sum((shares[provider] * calibrated[provider][index] for provider in voters), _ZERO)
        + leftover * climatology[index]
        for index in range(3)
    ]
    up, flat, down = (
        share_clim * climatology[index] + (_ONE - share_clim) * brains[index] for index in range(3)
    )
    members = tuple(
        PoolMember(
            provider=provider,
            models=tuple(sorted(voters[provider].models)),
            accounts=tuple(sorted(voters[provider].accounts)),
            weight=shares[provider],
            probs=calibrated[provider],
        )
        for provider in sorted(voters, key=lambda item: item.value)
    )
    return PoolResult(
        subject=subject,
        w_clim=w_clim,
        clim=climatology,
        members=members,
        unweighted=leftover,
        probs=probs_of(up, flat, down),
        ok_voters=len(members),
        quorum_met=len(members) >= policy.min_ok,
        diversity=Diversity.LOW if len(members) < DIVERSE_VOTERS else Diversity.NORMAL,
    )


# --- the candidate gate -------------------------------------------------------------------------


class SkipReason(StrEnum):
    """Why a pooled symbol is not discussed (``candidate_gate`` checks the first six in this
    order).

    EPISODE_TAKEN is appended for the candidate owner (brain plan tasks B4 and B9, 2026-11-12) and
    is never returned by ``candidate_gate``: the gate would admit this pool, but its symbol's one
    discussion of the cycle (``brain_ids.episode_id_of`` has no horizon) is already the CANDIDATE
    of an earlier horizon, so a second CANDIDATE of the same episode is never recorded.

    This is the closed value domain of the durable CANDIDATE/version1 ``skip_reason``
    (``brain_records.CandidateRecord``). EPISODE_TAKEN widens it without a reader revision: a
    reader from before EPISODE_TAKEN refuses such a CANDIDATE line as BAD_RECORD
    (``brain_records.read_entry``) and its ``BrainJournal`` latches JOURNAL_BROKEN on restore,
    while ``RECORD_READER_REVISION`` 6 and ``record_capability_sha256`` name readers by
    kind/version pairs only. BLOCKING: no release may compose ``candidates.CandidateBook`` into a
    deployed runtime until a reader-revision bump covering this value lands (the proposed hunk:
    docs/evidence/phase-9/candidate-skip-reason-reader-hunk.md). The members and their order are
    pinned by ``tests/unit/brain/test_candidates.py``.
    """

    DATA_QUALITY = "DATA_QUALITY"
    SESSION_CLOSED = "SESSION_CLOSED"
    NO_QUORUM = "NO_QUORUM"
    NO_EDGE = "NO_EDGE"
    DEDUPED = "DEDUPED"
    DEBATE_CAP = "DEBATE_CAP"
    EPISODE_TAKEN = "EPISODE_TAKEN"


@dataclass(frozen=True, slots=True)
class DebateCounters:
    """What the discussion engine (task B9) counted, at ``now_ms`` (exchange time).

    ``started_today`` is the number of discussions started this UTC day; ``last_side`` and
    ``last_start_ms`` are those of the last discussion of this symbol (None when there was none).

    Raises:
        ValueError: a number is out of range, or the last discussion is half given or in the
            future.
    """

    now_ms: int
    started_today: int
    last_side: PlanSide | None = None
    last_start_ms: int | None = None

    def __post_init__(self) -> None:
        _whole(self.now_ms, 0, MAX_INT64, "now_ms")
        _whole(self.started_today, 0, MAX_INT64, "started_today")
        if (self.last_side is None) != (self.last_start_ms is None):
            raise ValueError("last_side and last_start_ms come together")
        if self.last_side is not None and self.last_side not in _DIRECTIONAL:
            raise ValueError("last_side is LONG or SHORT")
        if self.last_start_ms is not None:
            _whole(self.last_start_ms, 0, self.now_ms, "last_start_ms")


@dataclass(frozen=True, slots=True)
class Candidate:
    """A symbol worth a discussion: its side, its edge beyond climatology and its pool."""

    subject: PoolSubject
    side: PlanSide
    edge: Fraction
    diversity: Diversity
    pool_sha256: str


@dataclass(frozen=True, slots=True)
class Skip:
    """No discussion for this symbol, and why."""

    reason: SkipReason


def pool_edge(result: PoolResult) -> Fraction:
    """The pool's directional tilt beyond climatology: ``(p_up - p_down) - (c_up - c_down)``."""
    up, _, down = result.probs
    clim_up, _, clim_down = result.clim
    return (up - down) - (clim_up - clim_down)


def candidate_gate(
    result: PoolResult,
    dq: VerdictStatus,
    session: PackSession,
    counters: DebateCounters,
    *,
    policy: EnsemblePolicy = DEFAULT_ENSEMBLE_POLICY,
) -> Candidate | Skip:
    """CANDIDATE or ``Skip(reason)`` for one pooled symbol (the module docstring).

    Raises:
        TypeError: ``dq`` or ``session`` is not a member of its enumeration.
    """
    _member(dq, VerdictStatus, "dq")
    _member(session, PackSession, "session")
    if not isinstance(counters, DebateCounters):
        raise TypeError("counters must be DebateCounters")
    edge = pool_edge(result)
    checks = (
        (dq in _OPEN_VERDICTS, SkipReason.DATA_QUALITY),
        (session not in _CLOSED_SESSIONS, SkipReason.SESSION_CLOSED),
        (result.quorum_met, SkipReason.NO_QUORUM),
        (edge != 0 and abs(edge) >= Fraction(policy.min_edge), SkipReason.NO_EDGE),
    )
    failed = next((reason for holds, reason in checks if not holds), None)
    if failed is not None:
        return Skip(failed)
    side = PlanSide.LONG if edge > 0 else PlanSide.SHORT
    deduped = (
        counters.last_start_ms is not None
        and counters.last_side is side
        and counters.now_ms - counters.last_start_ms < policy.debate_dedupe_s * SECOND_MS
    )
    if deduped:
        return Skip(SkipReason.DEDUPED)
    if counters.started_today >= policy.debate_max_per_day:
        return Skip(SkipReason.DEBATE_CAP)
    return Candidate(result.subject, side, edge, result.diversity, result.sha256())


# --- role routing -------------------------------------------------------------------------------

_P = ProviderId

DEFAULT_CHAINS: Final[Mapping[Role, tuple[ProviderId, ...]]] = MappingProxyType(
    {
        Role.BULL: (_P.AGY_CLI, _P.GROK_CLI, _P.CODEX_CLI, _P.CLAUDE_CLI),
        Role.BEAR: (_P.CLAUDE_CLI, _P.CODEX_CLI, _P.GROK_CLI, _P.AGY_CLI),
        Role.RISK: (_P.AGY_CLI, _P.CODEX_CLI, _P.GROK_CLI, _P.CLAUDE_CLI),
        Role.FINAL: (_P.CLAUDE_CLI, _P.CODEX_CLI, _P.AGY_CLI, _P.GROK_CLI),
    }
)
"""Brain plan task B4: the written fallback order of each discussion role (``routing.<ROLE>``)."""

_NEVER_FINAL_PLANS: Final = frozenset({VendorPlan.COPILOT_FREE})
"""Brain plan section 4: Copilot Free picks its model automatically, so it is never FINAL."""


@dataclass(frozen=True, slots=True)
class SeatState:
    """What routing needs to know about a provider now: READY or not, and its active account's
    vendor plan (None when unknown; an unknown plan never passes a plan rule)."""

    ready: bool
    plan: VendorPlan | None = None


def _check_chain(role: Role, chain: tuple[ProviderId, ...]) -> None:
    given: object = chain
    if not isinstance(given, tuple) or len(set(chain)) != len(chain):
        raise ValueError(f"the chain of {role} is a tuple of distinct providers")
    for provider in chain:
        _member(provider, ProviderId, "provider")
        if provider in API_KEY_PROVIDERS:
            raise ValueError(f"{provider.value} is a reserved API-key adapter and holds no role")
        if _is_local(provider) and role not in LOCAL_ROLES:
            raise ValueError(f"the local model holds FORECASTER and SCREENER only, not {role}")


@dataclass(frozen=True, slots=True)
class RoleRouting:
    """The configured fallback order of each role (``routing.mode`` CONFIG).

    ``chains`` names the roles other than FORECASTER (BULL, BEAR, RISK, FINAL by default; a role
    without a chain has no seat); ``forecasters`` limits the FORECASTER role to a set of providers
    (None: every READY brain).

    Raises:
        ValueError: a chain repeats a provider, names an API-key adapter, or puts the local model
            outside LOCAL_ROLES; FORECASTER has a chain.
        TypeError: a role or provider is not a member of its enumeration.
    """

    chains: Mapping[Role, tuple[ProviderId, ...]] = DEFAULT_CHAINS
    forecasters: frozenset[ProviderId] | None = None

    def __post_init__(self) -> None:
        for role, chain in self.chains.items():
            _member(role, Role, "role")
            if role is Role.FORECASTER:
                raise ValueError("FORECASTER has no chain: every READY brain forecasts")
            _check_chain(role, chain)
        if self.forecasters is not None:
            _check_chain(Role.FORECASTER, tuple(sorted(self.forecasters, key=str)))
        # A copy the caller cannot change afterwards (the routing of a cycle is fixed).
        object.__setattr__(self, "chains", MappingProxyType(dict(self.chains)))

    def eligible(
        self, provider: ProviderId, role: Role, states: Mapping[ProviderId, SeatState]
    ) -> bool:
        """True when ``provider`` is READY and may hold ``role`` now.

        Raises:
            ValueError: a state names a vendor plan of another provider.
        """
        state = states.get(provider)
        if state is None or not state.ready or provider in API_KEY_PROVIDERS:
            return False
        if state.plan is not None and state.plan not in PLANS_OF[provider]:
            raise ValueError(f"{state.plan} is not a plan of {provider.value}")
        if _is_local(provider) and role not in LOCAL_ROLES:
            return False
        never_final = state.plan is None or state.plan in _NEVER_FINAL_PLANS
        return not (role is Role.FINAL and provider is ProviderId.COPILOT_CLI and never_final)

    def _ready_in_order(
        self, role: Role, states: Mapping[ProviderId, SeatState]
    ) -> list[ProviderId]:
        return [p for p in self.chains.get(role, ()) if self.eligible(p, role, states)]

    def chain(self, role: Role, states: Mapping[ProviderId, SeatState]) -> tuple[ProviderId, ...]:
        """The providers that hold ``role`` in turn: the seat, then at most 2 fallback hops.

        FORECASTER: every READY brain allowed to forecast, by provider id (no hops).

        Raises:
            TypeError: ``role`` is not a ``Role``.
            ValueError: a state names a vendor plan of another provider.
        """
        _member(role, Role, "role")
        if role is Role.FORECASTER:
            allowed = self.forecasters if self.forecasters is not None else frozenset(ProviderId)
            ready = [p for p in allowed if self.eligible(p, role, states)]
            return tuple(sorted(ready, key=lambda provider: provider.value))
        ordered = self._ready_in_order(role, states)
        if role is Role.BEAR:
            ordered = self._apart_from(Role.BULL, ordered, states, strict=False)
        elif role is Role.RISK and len(ordered) >= DIVERSE_VOTERS:
            ordered = self._apart_from(Role.FINAL, ordered, states, strict=True)
        return tuple(ordered[: 1 + MAX_HOPS])

    def _apart_from(
        self,
        other: Role,
        ordered: list[ProviderId],
        states: Mapping[ProviderId, SeatState],
        *,
        strict: bool,
    ) -> list[ProviderId]:
        """``ordered`` with the family of ``other``'s seat moved last (or, ``strict``, removed)."""
        seats = self._ready_in_order(other, states)
        if not seats:
            return ordered
        family = FAMILY_OF[seats[0]]
        apart = [provider for provider in ordered if FAMILY_OF[provider] is not family]
        same = [provider for provider in ordered if FAMILY_OF[provider] is family]
        if strict and apart:
            return apart
        return apart + same

    def seats(
        self, states: Mapping[ProviderId, SeatState]
    ) -> Mapping[Role, tuple[ProviderId, ...]]:
        """The chain of every role, read-only."""
        return MappingProxyType({role: self.chain(role, states) for role in Role})


DEFAULT_ROUTING: Final = RoleRouting()


# --- the discussion state machine ----------------------------------------------------------------


class DiscussionPhase(StrEnum):
    """Where the work on one (cycle, symbol) stands (brain plan task B4)."""

    FORECASTS = "FORECASTS"
    POOLED = "POOLED"
    CANDIDATE = "CANDIDATE"
    ADVISORS_R1 = "ADVISORS_R1"
    CRITIQUE_R2 = "CRITIQUE_R2"
    FINAL = "FINAL"
    CHECKED = "CHECKED"
    SKIPPED = "SKIPPED"
    NO_DECISION = "NO_DECISION"


class NoDecisionReason(StrEnum):
    """Why no decision exists. Never presented as an AI's NO_TRADE (brain plan section 6)."""

    AI_UNAVAILABLE = "AI_UNAVAILABLE"
    """The roles that decide could not be filled with OK answers (C22)."""
    MALFORMED_AI_RESPONSE = "MALFORMED_AI_RESPONSE"
    """The moderator's answer, repaired once at most, was still not usable."""
    LATE = "LATE"
    """The episode passed its deadline."""
    STALE_MOVED = "STALE_MOVED"
    """The mark moved too far from the pack's before the decision was recorded (task B9)."""


_D = DiscussionPhase
_NEXT: Final[Mapping[DiscussionPhase, frozenset[DiscussionPhase]]] = MappingProxyType(
    {
        _D.FORECASTS: frozenset({_D.POOLED}),
        _D.POOLED: frozenset({_D.CANDIDATE, _D.SKIPPED}),
        _D.CANDIDATE: frozenset({_D.ADVISORS_R1}),
        _D.ADVISORS_R1: frozenset({_D.CRITIQUE_R2, _D.FINAL}),
        _D.CRITIQUE_R2: frozenset({_D.FINAL}),
        _D.FINAL: frozenset({_D.CHECKED}),
        _D.CHECKED: frozenset(),
        _D.SKIPPED: frozenset(),
        _D.NO_DECISION: frozenset(),
    }
)
"""The transitions of the plan; any phase that is not final may also end NO_DECISION."""
FINAL_PHASES: Final = frozenset({_D.CHECKED, _D.SKIPPED, _D.NO_DECISION})
ROUND_PHASES: Final = frozenset({_D.FORECASTS, _D.ADVISORS_R1, _D.CRITIQUE_R2, _D.FINAL})
"""The phases in which answers are awaited until a deadline."""


@dataclass(frozen=True, slots=True)
class DiscussionState:
    """The state of one (cycle, symbol). Every transition returns a new state.

    ``round_deadline_ms`` is the last moment an answer of the open round counts (None outside a
    round); ``episode_deadline_ms`` the moment after which the discussion ends NO_DECISION LATE
    (set when it becomes a CANDIDATE). Times are exchange milliseconds from the caller's clock.

    Raises:
        ValueError: the fields do not fit the phase.
    """

    phase: DiscussionPhase
    rounds: int
    round_deadline_ms: int | None = None
    episode_deadline_ms: int | None = None
    skip: SkipReason | None = None
    reason: NoDecisionReason | None = None

    def __post_init__(self) -> None:
        _member(self.phase, DiscussionPhase, "phase")
        _whole(self.rounds, MIN_DEBATE_ROUNDS, MAX_DEBATE_ROUNDS, "rounds")
        if (self.phase in ROUND_PHASES) != (self.round_deadline_ms is not None):
            raise ValueError("a round phase, and only a round phase, has a round deadline")
        if (self.phase is _D.SKIPPED) != (self.skip is not None):
            raise ValueError("a SKIPPED state, and only it, names its skip reason")
        if (self.phase is _D.NO_DECISION) != (self.reason is not None):
            raise ValueError("a NO_DECISION state, and only it, names its reason")
        for value in (self.round_deadline_ms, self.episode_deadline_ms):
            if value is not None:
                _whole(value, 0, MAX_INT64, "a deadline")

    @classmethod
    def start(cls, now_ms: int, *, policy: EnsemblePolicy = DEFAULT_ENSEMBLE_POLICY) -> Self:
        """FORECASTS, the forecast round open until ``ai.early.forecast_deadline_s``."""
        now = _whole(now_ms, 0, MAX_INT64, "now_ms")
        return cls(
            _D.FORECASTS,
            policy.debate_rounds,
            round_deadline_ms=now + policy.forecast_deadline_s * SECOND_MS,
        )

    @property
    def done(self) -> bool:
        """True in CHECKED, SKIPPED and NO_DECISION."""
        return self.phase in FINAL_PHASES

    def accepts(self, received_ms: int) -> bool:
        """True when an answer received at ``received_ms`` counts in the open round."""
        received = _whole(received_ms, 0, MAX_INT64, "received_ms")
        return self.round_deadline_ms is not None and received <= self.round_deadline_ms

    def _to(
        self,
        phase: DiscussionPhase,
        now_ms: int,
        *,
        round_deadline_ms: int | None = None,
        skip: SkipReason | None = None,
    ) -> Self:
        now = _whole(now_ms, 0, MAX_INT64, "now_ms")
        if phase not in _NEXT[self.phase]:
            raise ValueError(f"no transition from {self.phase} to {phase}")
        if self.episode_deadline_ms is not None and now > self.episode_deadline_ms:
            return self.no_decision(NoDecisionReason.LATE)
        return replace(self, phase=phase, round_deadline_ms=round_deadline_ms, skip=skip)

    def pooled(self, now_ms: int) -> Self:
        """FORECASTS -> POOLED: the forecast round is closed and pooled."""
        return self._to(_D.POOLED, now_ms)

    def skipped(self, reason: SkipReason, now_ms: int) -> Self:
        """POOLED -> SKIPPED: the gate's ``Skip``."""
        _member(reason, SkipReason, "reason")
        return self._to(_D.SKIPPED, now_ms, skip=reason)

    def candidate(self, now_ms: int, *, episode_deadline_ms: int) -> Self:
        """POOLED -> CANDIDATE, with the episode's overall deadline (task B9: t0_next + 300 s).

        Raises:
            ValueError: the episode deadline is not after ``now_ms``.
        """
        now = _whole(now_ms, 0, MAX_INT64, "now_ms")
        _whole(episode_deadline_ms, now + 1, MAX_INT64, "episode_deadline_ms")
        moved = self._to(_D.CANDIDATE, now)
        return replace(moved, episode_deadline_ms=episode_deadline_ms)

    def open_round(self, now_ms: int, *, policy: EnsemblePolicy = DEFAULT_ENSEMBLE_POLICY) -> Self:
        """The next round: CANDIDATE -> ADVISORS_R1 -> CRITIQUE_R2 (two rounds) -> FINAL.

        The round's answers count until ``now`` plus its timeout (``episode.timeout_s``), never
        after the episode's deadline.

        Raises:
            ValueError: no round follows the current phase.
        """
        follows = {
            _D.CANDIDATE: _D.ADVISORS_R1,
            _D.ADVISORS_R1: _D.CRITIQUE_R2 if self.rounds == MAX_DEBATE_ROUNDS else _D.FINAL,
            _D.CRITIQUE_R2: _D.FINAL,
        }
        phase = follows.get(self.phase)
        if phase is None:
            raise ValueError(f"no round follows {self.phase}")
        timeout = policy.final_timeout_s if phase is _D.FINAL else policy.advisor_timeout_s
        deadline = _whole(now_ms, 0, MAX_INT64, "now_ms") + timeout * SECOND_MS
        if self.episode_deadline_ms is not None:
            deadline = min(deadline, self.episode_deadline_ms)
        return self._to(phase, now_ms, round_deadline_ms=deadline)

    def checked(self, now_ms: int) -> Self:
        """FINAL -> CHECKED: the moderator's answer was checked and the outcome is known."""
        return self._to(_D.CHECKED, now_ms)

    def no_decision(self, reason: NoDecisionReason) -> Self:
        """Any phase that is not final -> NO_DECISION(reason).

        Raises:
            ValueError: the state is already final.
        """
        _member(reason, NoDecisionReason, "reason")
        if self.done:
            raise ValueError(f"{self.phase} is final")
        return replace(self, phase=_D.NO_DECISION, round_deadline_ms=None, reason=reason)

    def expire(self, now_ms: int) -> Self:
        """NO_DECISION LATE when the episode's deadline has passed; else unchanged."""
        now = _whole(now_ms, 0, MAX_INT64, "now_ms")
        late = self.episode_deadline_ms is not None and now > self.episode_deadline_ms
        return self.no_decision(NoDecisionReason.LATE) if late and not self.done else self


# --- the discussion's answers, the quorum and the risk veto ---------------------------------------

_ADVISOR_ROLES: Final = frozenset({Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO})
_SIDE_ROLES: Final = frozenset({Role.BULL, Role.BEAR})
_RELIEVING: Final = frozenset({ObjectionLevel.NONE, ObjectionLevel.MINOR})
_SEVERITY: Final = (
    ObjectionLevel.NONE,
    ObjectionLevel.MINOR,
    ObjectionLevel.MATERIAL,
    ObjectionLevel.BLOCKING,
)
"""The objection levels from the mildest to the most severe (a unit takes its most severe)."""
_ROLE_ORDER: Final = tuple(Role)


@dataclass(frozen=True, slots=True)
class RoleAnswer:
    """One brain's last answer in one discussion role, or its absence.

    ``answer`` is the parsed answer (``brain_outputs.parse_output``) or None with the
    ``reason`` the call or the check gave. ``pack_ref`` is the pack the request named.

    Raises:
        ValueError: the answer does not fit the role, or answer and reason are both given or both
            missing, or a field is malformed.
        TypeError: a field is not of its type.
    """

    role: Role
    provider: ProviderId
    account_id: str
    request_id: str
    pack_ref: str
    answer: AdvisorV1 | DecisionV1 | DecisionV2 | None
    reason: BrainReason | None = None

    def __post_init__(self) -> None:
        _member(self.role, Role, "role")
        _member(self.provider, ProviderId, "provider")
        _text(self.account_id, _ACCOUNT, "account_id")
        _text(self.request_id, _REQUEST, "request_id")
        _text(self.pack_ref, _PACK_REF, "pack_ref")
        if (self.answer is None) == (self.reason is None):
            raise ValueError("an answer, or the reason there is none: exactly one of the two")
        if self.reason is not None:
            _member(self.reason, BrainReason, "reason")
        if self.role is Role.FINAL:
            if not isinstance(self.answer, DecisionV1 | DecisionV2 | None):
                raise TypeError("a FINAL answer is a supported brain decision")
        elif self.role in _ADVISOR_ROLES:
            if not isinstance(self.answer, AdvisorV1 | None):
                raise TypeError("an advisor's answer is a brain.advisor.v1")
            if self.answer is not None and self.answer.role.value != self.role.value:
                raise ValueError("the advisor answered in another role")
        else:
            raise ValueError(f"{self.role} does not answer in a discussion")


def _counts(answer: RoleAnswer, pack_ref: str, symbol: str) -> bool:
    """True when ``answer`` is an OK answer of this discussion that may be counted.

    Not counted: no answer; another pack (an answer reused from an older pack, mutation M45);
    another symbol; the local model outside LOCAL_ROLES (mutation M43); an advisor's ABSTAIN
    (absent, never a HOLD: mutation M38).
    """
    given = answer.answer
    if given is None or answer.pack_ref != pack_ref or given.pack_hash != pack_ref:
        return False
    if given.symbol != symbol or (_is_local(answer.provider) and answer.role not in LOCAL_ROLES):
        return False
    return not (isinstance(given, AdvisorV1) and given.stance is Stance.ABSTAIN)


def _answer_key(answer: RoleAnswer) -> tuple[int, str, str, str]:
    """The identity of an answer: its role, provider, account and request (one call)."""
    return (
        _ROLE_ORDER.index(answer.role),
        answer.provider.value,
        answer.account_id,
        answer.request_id,
    )


def _advice(answer: RoleAnswer) -> AdvisorV1:
    given = answer.answer
    if not isinstance(given, AdvisorV1):
        raise TypeError("an advisor's answer is a brain.advisor.v1")
    return given


@dataclass(frozen=True, slots=True)
class VotingUnit:
    """The counted answers of ONE family in ONE advisor role: one voting unit.

    ``members`` are the unit's answers sorted by call; ``objection_level`` is the most severe
    objection among them. However many children a family has, it is one unit (brain plan
    BR-REF-20261026-3: children add evidence, never extra votes or synthetic diversity).
    """

    role: Role
    family: ProviderFamily
    members: tuple[RoleAnswer, ...]
    objection_level: ObjectionLevel

    @property
    def relieving(self) -> bool:
        """True when every answer of the unit is NONE or MINOR."""
        return self.objection_level in _RELIEVING


def voting_units(answers: Sequence[RoleAnswer]) -> tuple[VotingUnit, ...]:
    """Advisor answers that count, folded into one unit per role and family.

    The units are sorted by role, then family; the order of ``answers`` changes nothing, and a
    further answer of a family already present adds a member, never a unit.

    Raises:
        TypeError: an answer is not a ``RoleAnswer`` holding an advisor's answer.
    """
    groups: dict[tuple[int, str], list[RoleAnswer]] = {}
    for item in answers:
        if not isinstance(item, RoleAnswer):
            raise TypeError("answers must be RoleAnswer values")
        _advice(item)
        groups.setdefault(
            (_ROLE_ORDER.index(item.role), FAMILY_OF[item.provider].value), []
        ).append(item)
    units = []
    for _, group in sorted(groups.items()):
        members = tuple(sorted(group, key=_answer_key))
        level = max((_advice(item).objection_level for item in members), key=_SEVERITY.index)
        units.append(VotingUnit(members[0].role, FAMILY_OF[members[0].provider], members, level))
    return tuple(units)


@dataclass(frozen=True, slots=True)
class Quorum:
    """The counted answers of a discussion that has its quorum: one FINAL, the RISK answers and
    the BULL and BEAR answers (at least one), each sorted by provider."""

    final: RoleAnswer
    risks: tuple[RoleAnswer, ...]
    sides: tuple[RoleAnswer, ...]

    @property
    def risk_units(self) -> tuple[VotingUnit, ...]:
        """The RISK answers as voting units: one per family."""
        return voting_units(self.risks)

    @property
    def side_units(self) -> tuple[VotingUnit, ...]:
        """The BULL and BEAR answers as voting units: one per role and family."""
        return voting_units(self.sides)


@dataclass(frozen=True, slots=True)
class NoDecision:
    """No decision, and why (never an AI's NO_TRADE)."""

    reason: NoDecisionReason


def decide_quorum(
    answers: Sequence[RoleAnswer], *, pack_ref: str, symbol: str
) -> Quorum | NoDecision:
    """The quorum of a discussion about ``symbol`` on pack ``pack_ref`` (C22).

    An OK FINAL, an OK RISK and at least one OK BULL or BEAR; otherwise NO_DECISION
    AI_UNAVAILABLE. Only answers that count are read (``_counts``).

    Raises:
        ValueError: two answers of one call (role, provider, account and request) are given, or
            two FINAL answers count (the engine seats one moderator at a time): neither is ever
            settled by the order of the answers.
        TypeError: an answer is not a ``RoleAnswer``.
    """
    _text(pack_ref, _PACK_REF, "pack_ref")
    _text(symbol, _SYMBOL, "symbol")
    if not all(isinstance(item, RoleAnswer) for item in answers):
        raise TypeError("answers must be RoleAnswer values")
    calls = [_answer_key(item) for item in answers]
    if len(set(calls)) != len(calls):
        raise ValueError("one answer per call: a role, provider, account and request occur twice")
    counted = sorted((item for item in answers if _counts(item, pack_ref, symbol)), key=_answer_key)
    finals = [item for item in counted if item.role is Role.FINAL]
    if len(finals) > 1:
        raise ValueError("two FINAL answers count in one discussion")
    risks = tuple(item for item in counted if item.role is Role.RISK)
    sides = tuple(item for item in counted if item.role in _SIDE_ROLES)
    if not finals or not risks or not sides:
        return NoDecision(NoDecisionReason.AI_UNAVAILABLE)
    return Quorum(final=finals[0], risks=risks, sides=sides)


@dataclass(frozen=True, slots=True)
class RiskVeto:
    """The risk veto of a quorum: the BLOCKING RISK answers, and the answer that relieved the
    only family of them (a second RISK opinion of another family whose answers are all NONE or
    MINOR)."""

    blocking: tuple[str, ...]
    relieved_by: str | None

    @property
    def vetoed(self) -> bool:
        """True when a BLOCKING objection stands."""
        return bool(self.blocking) and self.relieved_by is None


def risk_veto(quorum: Quorum) -> RiskVeto:
    """The veto of the RISK answers of ``quorum`` (the module docstring; mutation M42).

    Judged on the voting units: a blocking family stands unless it is the only one and another
    family's unit is wholly relieving. A family's own children can neither relieve its BLOCKING
    nor, by answering it again, turn one blocking family into two.
    """
    units = voting_units(quorum.risks)
    blocking = tuple(
        item.request_id
        for item in quorum.risks
        if _advice(item).objection_level is ObjectionLevel.BLOCKING
    )
    blockers = [unit for unit in units if unit.objection_level is ObjectionLevel.BLOCKING]
    if len(blockers) != 1:
        return RiskVeto(blocking, None)
    relieving = {unit.family for unit in units if unit.relieving}
    relief = [item for item in quorum.risks if FAMILY_OF[item.provider] in relieving]
    return RiskVeto(blocking, relief[0].request_id if relief else None)


# --- the outcome of a discussion ----------------------------------------------------------------


class OutcomeKind(StrEnum):
    """A discussion DECIDED (the moderator's action, or the risk veto) or reached NO_DECISION."""

    DECIDED = "DECIDED"
    NO_DECISION = "NO_DECISION"


class DecisionSource(StrEnum):
    """Who the action of a DECIDED outcome comes from: the moderator, or the system's veto."""

    FINAL = "FINAL"
    SYSTEM = "SYSTEM"


@dataclass(frozen=True, slots=True)
class RoleVote:
    """One counted answer as the outcome records it: structured fields only, no free text."""

    role: Role
    provider: ProviderId
    account_id: str
    request_id: str
    stance: Stance | None
    objection_level: ObjectionLevel | None
    structured_sha256: str

    def view(self) -> dict[str, object]:
        """The vote as canonical-JSON-ready data."""
        return {
            "role": self.role.value,
            "provider": self.provider.value,
            "account_id": self.account_id,
            "request_id": self.request_id,
            "stance": None if self.stance is None else self.stance.value,
            "objection_level": None if self.objection_level is None else self.objection_level.value,
            "structured_sha256": self.structured_sha256,
        }


def _vote(answer: RoleAnswer) -> RoleVote:
    given = answer.answer
    if given is None:
        raise ValueError("only an answer is a vote")
    advice = given if isinstance(given, AdvisorV1) else None
    return RoleVote(
        role=answer.role,
        provider=answer.provider,
        account_id=answer.account_id,
        request_id=answer.request_id,
        stance=None if advice is None else advice.stance,
        objection_level=None if advice is None else advice.objection_level,
        structured_sha256=canonical_sha256(structured_view(given)),
    )


@dataclass(frozen=True, slots=True)
class DiscussionOutcome:
    """What a discussion about ``symbol`` on ``pack_ref`` decided, built from structured fields.

    DECIDED: ``action`` is the moderator's (source FINAL), or NO_TRADE by the risk veto (source
    SYSTEM). NO_DECISION: no action at all, and the reason.
    """

    pack_ref: str
    symbol: str
    kind: OutcomeKind
    action: DecisionAction | None
    source: DecisionSource | None
    reason: NoDecisionReason | None
    final: RoleVote | None
    votes: tuple[RoleVote, ...]
    veto: RiskVeto | None

    @property
    def direction(self) -> DecisionAction | None:
        """ENTER_LONG or ENTER_SHORT when the outcome is an entry; None otherwise."""
        entry = self.action is not None and self.action is not DecisionAction.NO_TRADE
        return self.action if entry else None

    def view(self) -> dict[str, object]:
        """The outcome as canonical-JSON-ready data."""
        return {
            "pack_ref": self.pack_ref,
            "symbol": self.symbol,
            "kind": self.kind.value,
            "action": None if self.action is None else self.action.value,
            "source": None if self.source is None else self.source.value,
            "reason": None if self.reason is None else self.reason.value,
            "final": None if self.final is None else self.final.view(),
            "votes": [vote.view() for vote in self.votes],
            "blocking": [] if self.veto is None else list(self.veto.blocking),
            "relieved_by": None if self.veto is None else self.veto.relieved_by,
        }

    def sha256(self) -> str:
        """The SHA-256 of the canonical view."""
        return canonical_sha256(self.view())


def _decision(answer: RoleAnswer) -> DecisionV1 | DecisionV2:
    given = answer.answer
    if not isinstance(given, DecisionV1 | DecisionV2):
        raise TypeError("a FINAL answer is a supported brain decision")
    return given


def discussion_outcome(
    answers: Sequence[RoleAnswer], *, pack_ref: str, symbol: str
) -> DiscussionOutcome:
    """The outcome of a discussion: the quorum, then the risk veto, then the moderator's action.

    Raises:
        ValueError: two FINAL answers count (``decide_quorum``).
        TypeError: an answer is not a ``RoleAnswer``.
    """
    quorum = decide_quorum(answers, pack_ref=pack_ref, symbol=symbol)
    if isinstance(quorum, NoDecision):
        return DiscussionOutcome(
            pack_ref, symbol, OutcomeKind.NO_DECISION, None, None, quorum.reason, None, (), None
        )
    veto = risk_veto(quorum)
    advisors = (
        item for item in answers if item.role in _ADVISOR_ROLES and _counts(item, pack_ref, symbol)
    )
    votes = tuple(_vote(item) for item in sorted(advisors, key=_answer_key))
    if veto.vetoed:
        action, source = DecisionAction.NO_TRADE, DecisionSource.SYSTEM
    else:
        action, source = _decision(quorum.final).action, DecisionSource.FINAL
    return DiscussionOutcome(
        pack_ref,
        symbol,
        OutcomeKind.DECIDED,
        action,
        source,
        None,
        _vote(quorum.final),
        votes,
        veto,
    )


def no_decision_outcome(
    reason: NoDecisionReason, *, pack_ref: str, symbol: str
) -> DiscussionOutcome:
    """The outcome of a discussion that ended NO_DECISION before its quorum was judged (LATE,
    STALE_MOVED, MALFORMED_AI_RESPONSE)."""
    _member(reason, NoDecisionReason, "reason")
    _text(pack_ref, _PACK_REF, "pack_ref")
    _text(symbol, _SYMBOL, "symbol")
    return DiscussionOutcome(
        pack_ref, symbol, OutcomeKind.NO_DECISION, None, None, reason, None, (), None
    )
