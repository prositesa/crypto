"""B7/B8/B9 HUMAN brain configuration; no quota discovery or activation.

PLAN5.4/C8/C33 published defaults are counts, never money. Only the approved
Claude/Gemini/Codex weekly bound is1050 to admit its published default; other
period/provider upper bounds stay1000. Unset local weekly cap explicitly means
no weekly budget per PLAN497, not unknown vendor quota. Models have no default.
Ensemble choices and round limits retain the plan's proposed defaults; registering
a mode does not implement or activate its runtime kernel.
"""

import re
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final

from pydantic import BeforeValidator, Field, StrictInt, StrictStr, StringConstraints

from trader.config.ollama_settings import OLLAMA_KEYS
from trader.config.registry import AnyKey, Key, unset, with_default
from trader.config.vocab import KeyClass
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import ModelId
from trader_domain.candles import Timeframe

_SOURCE: Final = (
    "brain PLAN5.4 B7/B8 C8/C33; proposed defaults to be calibrated; HUMAN-owned call counts"
)
_P9_SOURCE: Final = (
    "brain PLAN5.4 B4/B6/B9; proposed defaults to be calibrated; HUMAN-owned ensemble settings"
)
_PROVIDERS: Final = (
    ProviderId.CLAUDE_CLI,
    ProviderId.AGY_CLI,
    ProviderId.CODEX_CLI,
    ProviderId.GROK_CLI,
    ProviderId.KIMI_CLI,
    ProviderId.COPILOT_CLI,
    ProviderId.OLLAMA,
)
_CAPS: Final = (
    (12, 45, 150, 1050),
    (12, 45, 150, 1050),
    (12, 45, 150, 1050),
    (6, 20, 60, 300),
    (6, 20, 60, 300),
    (2, 6, 12, 80),
    (2, 10, 24, None),
)
_PERIODS: Final = ("max_calls_hour", "max_calls_5h", "max_calls_day", "max_calls_week")
_HIGH_WEEK: Final = frozenset({ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI, ProviderId.CODEX_CLI})


def _integer(
    name: str, default: int | None, low: int, high: int, *, source: str = _SOURCE
) -> Key[int]:
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True, ge=low, le=high)],
        type_name="int",
        default=unset() if default is None else with_default(default),
        source=source,
    )


def _boolean(name: str, *, default: bool) -> Key[bool]:
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[bool, Field(strict=True)],
        type_name="bool",
        default=with_default(default),
        source=_SOURCE,
    )


CALL_CAP_KEYS: Final = MappingProxyType(
    {
        (provider, period): _integer(
            f"budget.{provider.value}.{period}",
            value,
            0,
            1050 if period == "max_calls_week" and provider in _HIGH_WEEK else 1000,
        )
        for provider, values in zip(_PROVIDERS, _CAPS, strict=True)
        for period, value in zip(_PERIODS, values, strict=True)
    }
)
MIN_GAP_KEYS: Final = MappingProxyType(
    {
        p: _integer(
            f"budget.{p.value}.min_gap_s",
            300 if p is ProviderId.COPILOT_CLI else 0 if p is ProviderId.OLLAMA else 20,
            0,
            3600,
        )
        for p in _PROVIDERS
    }
)
RAMP_KEYS: Final = MappingProxyType(
    {p: _boolean(f"budget.{p.value}.ramp", default=True) for p in _PROVIDERS}
)
PARALLEL_KEYS: Final = MappingProxyType(
    {p: _integer(f"budget.{p.value}.max_parallel", 1, 1, 1) for p in _PROVIDERS}
)
MODEL_KEYS: Final = MappingProxyType(
    {
        (p, role): Key[str](
            name=f"provider.{p.value}.models.{role}",
            cls=KeyClass.H,
            annotation=ModelId,
            type_name="str",
            default=unset(),
            source=(
                "brain PLAN464: explicitly selected before enable; "
                "installed provider spec still validates model"
            ),
        )
        for p in _PROVIDERS
        for role in ("forecaster", "advisor", "final")
    }
)
AI_EARLY_ENABLED: Final = _boolean("ai.early.enabled", default=False)
AI_EARLY_CADENCE_S: Final = _integer("ai.early.cadence_s", 900, 300, 86400)
EPISODE_MAX_REPAIR: Final = _integer("episode.max_repair", 1, 0, 1)
ENSEMBLE_POOL_MIN_OK: Final = _integer("ensemble.pool.min_ok", 1, 1, 9)


class AiBook(StrEnum):
    """PLAN5.4 HUMAN selection; this release has no LIVE authority."""

    PREDICT_ONLY = "PREDICT_ONLY"
    PAPER = "PAPER"
    LIVE = "LIVE"


def _book_choice(value: object) -> str | None:
    return "LIVE requires the separate live locks" if value is AiBook.LIVE else None


AI_BOOK: Final = Key[AiBook](
    name="ai.book",
    cls=KeyClass.H,
    annotation=AiBook,
    type_name="enum:AiBook",
    default=with_default(AiBook.PREDICT_ONLY),
    source="brain PLAN5.4 B8/B17: HUMAN only; LIVE held by B18",
    check=_book_choice,
)


class EnsembleMode(StrEnum):
    """Declared configuration choices; only DISCUSSION has an existing kernel."""

    SINGLE = "SINGLE"
    MULTI = "MULTI"
    DISCUSSION = "DISCUSSION"


class RoutingMode(StrEnum):
    """PLAN5.4 keeps automatic routing deferred to L9."""

    CONFIG = "CONFIG"


_DECIMAL_TEXT: Final = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


def _decimal_from_text(value: object) -> Decimal:
    # Match the registry's existing GL0.5 decimal-string contract without
    # importing keys.py (which imports this module to build its registry).
    if not isinstance(value, str) or _DECIMAL_TEXT.fullmatch(value) is None:
        raise ValueError('a decimal is a plain decimal string such as "1.50"')
    return Decimal(value)


def _decimal(
    name: str, default: str, low: str, high: str, *, source: str = _P9_SOURCE
) -> Key[Decimal]:
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[
            Decimal,
            BeforeValidator(_decimal_from_text),
            Field(strict=True, ge=Decimal(low), le=Decimal(high), allow_inf_nan=False),
        ],
        type_name="decimal",
        default=with_default(Decimal(default)),
        source=source,
    )


AI_EV_MIN_R: Final = _decimal(
    "ai.ev_min_r",
    "0.10",
    "0",
    "1",
    source="brain PLAN5.4/B17: HUMAN minimum independently evaluated net expected R",
)
ENSEMBLE_MODE: Final = Key[EnsembleMode](
    name="ensemble.mode",
    cls=KeyClass.H,
    annotation=EnsembleMode,
    type_name="enum:EnsembleMode",
    default=with_default(EnsembleMode.DISCUSSION),
    source=_P9_SOURCE,
)
ENSEMBLE_LOCAL_WEIGHT_CAP: Final = _decimal("ensemble.local.weight_cap", "0.15", "0", "0.3")
ENSEMBLE_CANDIDATE_MIN_EDGE: Final = _decimal("ensemble.candidate.min_edge", "0.15", "0.05", "0.5")
DEBATE_ROUNDS: Final = _integer("debate.rounds", 2, 1, 2, source=_P9_SOURCE)
DEBATE_MAX_PER_DAY: Final = _integer("debate.max_per_day", 12, 0, 48, source=_P9_SOURCE)
DEBATE_DEDUPE_S: Final = _integer("debate.dedupe_s", 3600, 0, 86400, source=_P9_SOURCE)
DEBATE_DRIFT_SIGMA: Final = _decimal("debate.drift_sigma", "0.25", "0.05", "2")
EPISODE_ADVISOR_TIMEOUT_S: Final = _integer(
    "episode.timeout_s.advisor", 150, 30, 300, source=_P9_SOURCE
)
EPISODE_FINAL_TIMEOUT_S: Final = _integer(
    "episode.timeout_s.final", 210, 30, 300, source=_P9_SOURCE
)
ROUTING_MODE: Final = Key[RoutingMode](
    name="routing.mode",
    cls=KeyClass.H,
    annotation=RoutingMode,
    type_name="enum:RoutingMode",
    default=with_default(RoutingMode.CONFIG),
    source=_P9_SOURCE,
)
ENSEMBLE_POOL_W_CLIM_INITIAL: Final = _decimal("ensemble.pool.w_clim_initial", "0.25", "0", "0.5")
ENSEMBLE_WEIGHTS_MIN_N_EFF: Final = _integer(
    "ensemble.weights.min_n_eff", 150, 50, 2000, source=_P9_SOURCE
)
ENSEMBLE_WEIGHTS_SHRINK_N0: Final = _integer(
    "ensemble.weights.shrink_n0", 300, 50, 5000, source=_P9_SOURCE
)
ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS: Final = _integer(
    "ensemble.weights.half_life_days", 30, 7, 365, source=_P9_SOURCE
)
ENSEMBLE_WEIGHTS_STEP_CAP: Final = _decimal("ensemble.weights.step_cap", "0.10", "0.01", "0.5")
P9_H_KEYS: Final[tuple[AnyKey, ...]] = (
    AI_EV_MIN_R,
    ENSEMBLE_MODE,
    ENSEMBLE_LOCAL_WEIGHT_CAP,
    ENSEMBLE_CANDIDATE_MIN_EDGE,
    DEBATE_ROUNDS,
    DEBATE_MAX_PER_DAY,
    DEBATE_DEDUPE_S,
    DEBATE_DRIFT_SIGMA,
    EPISODE_ADVISOR_TIMEOUT_S,
    EPISODE_FINAL_TIMEOUT_S,
    ROUTING_MODE,
    ENSEMBLE_POOL_W_CLIM_INITIAL,
    ENSEMBLE_WEIGHTS_MIN_N_EFF,
    ENSEMBLE_WEIGHTS_SHRINK_N0,
    ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS,
    ENSEMBLE_WEIGHTS_STEP_CAP,
)
# PLAN5.4/B8: code defaults only; symbols are admitted against the actual Hub
# before any forecast. Static configuration never claims exchangeInfo presence.
_EARLY_SYMBOL = Annotated[StrictStr, StringConstraints(pattern=r"^[A-Z0-9]{2,32}$")]


def _early_symbols(value: object) -> str | None:
    if type(value) is not tuple or len(set(value)) != len(value):
        return "early symbols must be distinct"
    return None


def _early_horizons(value: object) -> str | None:
    if (
        type(value) is not tuple
        or value != tuple(sorted(set(value)))
        or not set(value) <= {900, 3600, 14400}
    ):
        return "early horizons must be a sorted distinct declared subset"
    return None


AI_EARLY_SYMBOLS: Final = Key[tuple[str, ...]](
    name="ai.early.symbols",
    cls=KeyClass.H,
    annotation=Annotated[tuple[_EARLY_SYMBOL, ...], Field(min_length=1, max_length=8)],
    type_name="tuple[str]",
    default=with_default(("BTCUSDT", "ETHUSDT", "XAUUSDT")),
    source="brain PLAN467/B8; actual exchangeInfo membership required by runtime pack owner",
    check=_early_symbols,
)
AI_EARLY_CYCLE_OFFSET_S: Final = _integer("ai.early.cycle_offset_s", 20, 5, 120)
AI_EARLY_FORECAST_DEADLINE_S: Final = _integer("ai.early.forecast_deadline_s", 300, 120, 600)
AI_EARLY_HORIZONS_S: Final = Key[tuple[int, ...]](
    name="ai.early.horizons_s",
    cls=KeyClass.H,
    annotation=Annotated[tuple[StrictInt, ...], Field(min_length=1, max_length=3)],
    type_name="tuple[int]",
    default=with_default((3600, 14400)),
    source="brain PLAN470/B8; horizon900 requires a later authoritative output capability",
    check=_early_horizons,
)


AI_MAX_CONCURRENT_CALLS: Final = _integer("ai.max_concurrent_calls", 3, 1, 6)
AI_JOURNAL_PACK_RETENTION_DAYS: Final = _integer("ai.journal.pack_retention_days", 365, 30, 3650)
PACK_BAR_KEYS: Final = MappingProxyType(
    {
        tf: _integer(f"ai.pack.bars.{tf.value}", count, 0, 200)
        for tf, count in (
            (Timeframe.M5, 24),
            (Timeframe.M15, 32),
            (Timeframe.H1, 48),
            (Timeframe.H4, 30),
            (Timeframe.D1, 30),
        )
    }
)
BRAIN_KEYS: Final[tuple[AnyKey, ...]] = (
    *CALL_CAP_KEYS.values(),
    *MIN_GAP_KEYS.values(),
    *RAMP_KEYS.values(),
    *PARALLEL_KEYS.values(),
    *MODEL_KEYS.values(),
    AI_BOOK,
    AI_EARLY_ENABLED,
    AI_EARLY_CADENCE_S,
    EPISODE_MAX_REPAIR,
    ENSEMBLE_POOL_MIN_OK,
    AI_EARLY_SYMBOLS,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_MAX_CONCURRENT_CALLS,
    AI_JOURNAL_PACK_RETENTION_DAYS,
    *PACK_BAR_KEYS.values(),
    *P9_H_KEYS,
    *OLLAMA_KEYS,
)
