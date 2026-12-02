"""Builders shared by the data-quality tests (Phase 3, task T9): a policy, facts and verdicts.

The policy comes from the registry defaults (``trader.config.keys``), never from numbers typed here:
``trader_domain`` holds no defaults, so a test obtains them the way the composition root does. The
two ``book.*`` thresholds (registered by task T12) are typed in from the Phase 3 design (App. A).
Times are monotonic nanoseconds; ``NOW`` is large enough that "N seconds ago" is never negative.
"""

from decimal import Decimal
from typing import Any, Final

from tests.unit.domain.market_support import make_record
from trader.config.keys import PHASE_3_KEYS
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractRecord
from trader_domain.market_quality import (
    GLOBAL_KINDS,
    Admission,
    BarLookup,
    BookFacts,
    BookPolicy,
    ConnectionFacts,
    DataState,
    GlobalVerdict,
    InputKind,
    InputVerdict,
    LagStats,
    LinkPhase,
    QualityPolicy,
    Reason,
    RestProof,
    SeriesFacts,
    SymbolRequirements,
    SymbolVerdict,
    TopFacts,
    aggregate_global,
    aggregate_symbol,
    status_of,
)
from trader_domain.order_book import BookState

S: Final = NS_PER_S
MS: Final = NS_PER_MS
NOW: Final = 10_000 * S
"""A monotonic reading far from zero: every "ago" in a test stays positive."""

REGISTRY_VALUES: Final = {
    key.name: key.default.value for key in PHASE_3_KEYS if key.default.kind.value == "VALUE"
}
"""Every ``data.*`` key with its registry default (the values the composition root would use)."""


def make_policy(**overrides: Any) -> QualityPolicy:
    """The default policy (registry defaults), with any field replaced by keyword."""
    base = QualityPolicy.from_values(REGISTRY_VALUES)
    return QualityPolicy.model_validate({**base.model_dump(), **overrides})


POLICY: Final = make_policy()
BOOK_POLICY: Final = BookPolicy(verify_max_age_s=180, max_resyncs_per_hour=6)
"""``book.verify_max_age_s`` 180 and ``book.max_resyncs_per_hour`` 6 (Appendix A of the design)."""


def verdict(
    kind: InputKind = InputKind.MARK,
    state: DataState = DataState.FRESH,
    *,
    reasons: tuple[Reason, ...] | None = None,
    hold_ms: int = 0,
    since: int | None = None,
) -> InputVerdict:
    """An input verdict of ``kind`` and ``state``; a non-PASS state gets a stock reason."""
    if reasons is None:
        reasons = () if status_of(state).value == "PASS" else (Reason.HEARTBEAT_MISSING,)
    return InputVerdict(
        kind=kind,
        state=state,
        status=status_of(state),
        reasons=reasons,
        since_mono_ns=since,
        enter_hold_ms=hold_ms,
    )


def global_inputs(**overrides: InputVerdict) -> list[InputVerdict]:
    """All six global inputs FRESH; ``overrides`` replace one by the lower-case kind name."""
    inputs = {kind: verdict(kind, DataState.FRESH) for kind in GLOBAL_KINDS}
    for name, replacement in overrides.items():
        inputs[InputKind(name.upper())] = replacement
    return list(inputs.values())


def make_global(
    *overrides: InputVerdict, now: int = NOW, omit: tuple[InputKind, ...] = ()
) -> GlobalVerdict:
    """A global verdict from FRESH global inputs, with ``overrides`` replacing their kinds."""
    inputs = {kind: verdict(kind, DataState.FRESH) for kind in GLOBAL_KINDS}
    for replacement in overrides:
        inputs[replacement.kind] = replacement
    given = [item for kind, item in inputs.items() if kind not in omit]
    return aggregate_global(given, [], None, now)


def symbol_verdict(
    record: ContractRecord | None = None,
    states: dict[InputKind, DataState] | None = None,
    *,
    global_verdict: GlobalVerdict | None = None,
    requirements: SymbolRequirements | None = None,
    now: int = NOW,
) -> SymbolVerdict:
    """A symbol verdict from a state per input; an unlisted kind is FRESH."""
    chosen = record if record is not None else make_record()
    wanted = (
        requirements if requirements is not None else SymbolRequirements(book=True, candles=True)
    )
    given = {**dict.fromkeys(InputKind, DataState.FRESH), **(states or {})}
    inputs = [
        verdict(kind, given[kind])
        for kind in (
            InputKind.CONNECTION,
            InputKind.MARK,
            InputKind.BOOK_TOP,
            InputKind.PRICE,
            InputKind.BOOK,
            InputKind.CANDLES,
        )
    ]
    return aggregate_symbol(chosen, Admission.SCORED, inputs, wanted, global_verdict, now)


def connection_facts(**overrides: Any) -> ConnectionFacts:
    """A LIVE link whose canary frame arrived 0.5 s before ``NOW``."""
    fields: dict[str, Any] = {
        "phase": LinkPhase.LIVE,
        "ever_live": True,
        "last_frame_mono_ns": NOW - S // 2,
        "acked_mono_ns": NOW - 60 * S,
    }
    fields.update(overrides)
    return ConnectionFacts(**fields)


def proof(**overrides: Any) -> RestProof:
    """A REST proof taken 60 s before ``NOW`` that agrees with the local state."""
    fields: dict[str, Any] = {
        "verified_at_mono_ns": NOW - 60 * S,
        "rest_update_id": 1_000,
        "top_matches": True,
    }
    fields.update(overrides)
    return RestProof(**fields)


def top_facts(**overrides: Any) -> TopFacts:
    """A real-time top that changed 1 s before ``NOW`` at update id 1000, rate 10 per second."""
    fields: dict[str, Any] = {
        "last_change_mono_ns": NOW - S,
        "tracking_since_mono_ns": NOW - 3600 * S,
        "local_update_id": 1_000,
        "throttled": False,
        "rate_per_s": 10.0,
        "session_no_trading": False,
        "proofs": (),
    }
    fields.update(overrides)
    return TopFacts(**fields)


def book_facts(**overrides: Any) -> BookFacts:
    """A SYNCED book verified 10 s before ``NOW`` with no mismatch and no resync."""
    fields: dict[str, Any] = {
        "state": BookState.SYNCED,
        "last_verified_mono_ns": NOW - 10 * S,
        "top_mismatch_streak": 0,
        "resyncs_in_window": 0,
    }
    fields.update(overrides)
    return BookFacts(**fields)


def series_facts(**overrides: Any) -> SeriesFacts:
    """A series of ``Timeframe.M15`` whose newest closed bar opens at ``bar_open_ms()``."""
    fields: dict[str, Any] = {
        "timeframe": Timeframe.M15,
        "latest_closed_open_ms": bar_open_ms(),
        "lookup": BarLookup.NOT_ASKED,
        "hole_since_mono_ns": None,
        "rest_mismatch": False,
    }
    fields.update(overrides)
    return SeriesFacts(**fields)


QUARTER_MS: Final = 900_000
FIRST_BAR_OPEN_MS: Final = 1_791_619_200_000
"""2026-10-10 08:00:00 UTC, an exact quarter of an hour."""


def bar_open_ms(offset_bars: int = 0) -> int:
    """The open time of a 15m bar ``offset_bars`` after the first one."""
    return FIRST_BAR_OPEN_MS + offset_bars * QUARTER_MS


def lag_stats(**overrides: Any) -> LagStats:
    """Healthy lag statistics: 200 samples, p50 100, p95 300, p99 400, excess 20 ms."""
    fields: dict[str, Any] = {
        "n": 200,
        "p50": 100.0,
        "p95": 300.0,
        "p99": 400.0,
        "trailing_min": 80.0,
        "excess_p50": 20.0,
    }
    fields.update(overrides)
    return LagStats(**fields)


def decimal(text: str) -> Decimal:
    """A Decimal from text (a short spelling for table rows)."""
    return Decimal(text)
