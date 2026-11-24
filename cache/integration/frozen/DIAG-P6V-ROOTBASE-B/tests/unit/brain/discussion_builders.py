"""Builders shared by the pool, routing, discussion and record tests (brain plan task B4).

Not a test module. Every value is SYNTHETIC and typed in here, on the default pack of
``pack_builders`` (BTCUSDT at 67000, ETHUSDT at 2500): forecasts of the pool, the parsed answers
of the discussion roles (one per stance, objection level and action, built once and reused), and
one valid journal record of every kind. Tests change one thing at a time.
"""

import json
from decimal import Decimal
from fractions import Fraction
from functools import cache
from typing import TYPE_CHECKING, Final

from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    CYCLE,
    JsonObject,
    advisor_answer,
    changed,
    decision_answer,
    evidence_pack,
    forecast_answer,
    no_trade_answer,
)
from tests.unit.brain.score_builders import brain, cell, observation
from trader_domain.brain_calibration import (
    CalibrationSnapshot,
    calibrate_cell,
    calibration_snapshot,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import (
    DebateCounters,
    PoolForecast,
    PoolSubject,
    RoleAnswer,
    Voter,
)
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_outputs import (
    AdvisorV1,
    DecisionV1,
    ForecastStatus,
    ForecastV1,
)
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_scoring import CellScore, Probs, cell_score
from trader_domain.brain_targets import HOUR_MS
from trader_domain.brain_weights import WeightSnapshot, weight_snapshot
from trader_domain.brain_wire import BrainReason

if TYPE_CHECKING:
    from collections.abc import Callable

PACK: Final = evidence_pack()
PACK_REF: Final = PACK.pack_ref
OLD_PACK_REF: Final = "pk_00000000000000aa"
"""The short reference of another (older) pack."""
SYMBOL: Final = "BTCUSDT"
SUBJECT: Final = PoolSubject(PACK_REF, SYMBOL, 3_600)
EPISODE: Final = episode_id_of(CYCLE, SYMBOL)
ACCOUNT_2: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
CLIM: Final[Probs] = (Fraction(3, 10), Fraction(4, 10), Fraction(3, 10))
W_CLIM: Final = Decimal("0.25")
NO_COUNTERS: Final = DebateCounters(now_ms=AS_OF_MS, started_today=0)

P = ProviderId
CLI_PROVIDERS: Final = (
    P.CLAUDE_CLI,
    P.AGY_CLI,
    P.CODEX_CLI,
    P.GROK_CLI,
    P.COPILOT_CLI,
    P.KIMI_CLI,
    P.OLLAMA,
)
"""The providers a test pool draws from (no reserved API-key adapter)."""


def probs(up: int, flat: int, down: int) -> Probs:
    """A triplet from integer parts (``probs(6, 2, 2)`` is 0.6, 0.2, 0.2)."""
    total = up + flat + down
    return (Fraction(up, total), Fraction(flat, total), Fraction(down, total))


def voter(
    provider: ProviderId,
    *,
    account: str = ACCOUNT,
    a: Decimal = Decimal(1),
) -> Voter:
    return Voter(provider, account, f"model-{provider.value}", a)


def forecast(
    provider: ProviderId,
    value: Probs | None,
    *,
    account: str = ACCOUNT,
    pack_ref: str = PACK_REF,
    a: Decimal = Decimal(1),
) -> PoolForecast:
    """A FORECAST of ``provider`` on the subject (an ABSTAIN when ``value`` is None)."""
    status = ForecastStatus.FORECAST if value is not None else ForecastStatus.ABSTAIN
    return PoolForecast(
        voter(provider, account=account, a=a), SYMBOL, 3_600, pack_ref, status, value
    )


def equal_weights(*providers: ProviderId) -> dict[ProviderId, Decimal]:
    return dict.fromkeys(providers, Decimal("0.2"))


def forecast_model(answer: JsonObject | None = None) -> ForecastV1:
    """The parsed default forecast answer (BTCUSDT and ETHUSDT)."""
    return ForecastV1.model_validate_json(json.dumps(answer or forecast_answer(PACK)))


# --- the parsed answers of the discussion roles ---------------------------------------------------

_SHORT_ADVICE: Final = {"target": "65000", "invalidation": {"price": "68000", "condition": "x"}}


@cache
def advice(role: str, stance: str = "LONG", objection: str = "NONE") -> AdvisorV1:
    """A parsed advisor answer about BTCUSDT (built once per argument set)."""
    answer = changed(advisor_answer(PACK, role), "stance", stance)
    answer = changed(answer, "objection_level", objection)
    if stance == "SHORT":
        answer.update(_SHORT_ADVICE)
    return AdvisorV1.model_validate_json(json.dumps(answer))


def _short_decision() -> JsonObject:
    answer = decision_answer(PACK)
    answer.update(
        action="ENTER_SHORT",
        entry={
            "order_kind": "LIMIT",
            "price": "67100",
            "price_low": "67000",
            "price_high": "67200",
            "time_in_force": "GTC",
            "ttl_min": 30,
        },
        stop={"price": "68000", "working_type": "MARK_PRICE"},
        take_profits=[
            {"price": "66000", "fraction_pct": 60},
            {"price": "65000", "fraction_pct": 40},
        ],
        invalidation={"price": "67800", "condition": "a 1h close above 67800"},
        triggers=[],
    )
    return answer


@cache
def ruling(action: str = "ENTER_LONG") -> DecisionV1:
    """A parsed FINAL answer about BTCUSDT: ENTER_LONG, ENTER_SHORT or NO_TRADE."""
    builders: dict[str, Callable[[], JsonObject]] = {
        "ENTER_LONG": lambda: decision_answer(PACK),
        "ENTER_SHORT": _short_decision,
        "NO_TRADE": lambda: no_trade_answer(PACK),
    }
    return DecisionV1.model_validate_json(json.dumps(builders[action]()))


_ROUND: Final = {Role.BULL: 1, Role.BEAR: 1, Role.RISK: 1, Role.PORTFOLIO: 1, Role.FINAL: 3}


def role_answer(
    role: Role,
    provider: ProviderId,
    answer: AdvisorV1 | DecisionV1 | None,
    *,
    reason: BrainReason | None = None,
    account: str = ACCOUNT,
    pack_ref: str = PACK_REF,
) -> RoleAnswer:
    """``provider``'s answer in ``role`` (None with a reason: the call gave none)."""
    missing = answer is None and reason is None
    return RoleAnswer(
        role,
        provider,
        account,
        request_id_of(EPISODE, role, provider, 0, round_no=_ROUND[role]),
        pack_ref,
        answer,
        BrainReason.TIMEOUT if missing else reason,
    )


def full_quorum(action: str = "ENTER_LONG", risk_objection: str = "NONE") -> list[RoleAnswer]:
    """BULL (agy), BEAR (claude), RISK (codex) and FINAL (claude), all OK."""
    return [
        role_answer(Role.BULL, P.AGY_CLI, advice("BULL")),
        role_answer(Role.BEAR, P.CLAUDE_CLI, advice("BEAR", "SHORT", "MINOR")),
        role_answer(Role.RISK, P.CODEX_CLI, advice("RISK", "HOLD", risk_objection)),
        role_answer(Role.FINAL, P.CLAUDE_CLI, ruling(action)),
    ]


# --- snapshots for the score, weight and calibration records --------------------------------------


@cache
def score_snapshot() -> CellScore:
    """A cell's score over three resolved UP rows (climatology a third each)."""
    rows = [observation(AS_OF_MS + index * HOUR_MS, OutcomeClass.UP) for index in range(3)]
    return cell_score(cell(), rows, as_of_ms=AS_OF_MS + 10 * HOUR_MS, cadence_s=900)


@cache
def weights() -> WeightSnapshot:
    """The first weight snapshot of two FORECASTER brains (below the n_eff floor: equal)."""
    members = [brain(P.CLAUDE_CLI, "0.01", "120"), brain(P.AGY_CLI, "0.0", "40")]
    return weight_snapshot(members, previous=None, w_clim=W_CLIM, as_of_ms=AS_OF_MS)


@cache
def calibration() -> CalibrationSnapshot:
    """The identity map of one cell without evidence."""
    mapped = calibrate_cell(cell(), (), n_eff=Decimal(0), as_of_ms=AS_OF_MS)
    return calibration_snapshot([mapped], AS_OF_MS)
