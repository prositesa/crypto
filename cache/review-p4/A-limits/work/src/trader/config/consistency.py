"""Cross-key rules: combinations of valid values that cannot hold together.

Owner document: GLOSSARY.md 2.7 and UD-03 (optional session filter), MARKET_INTELLIGENCE.md
    section 11 (the ``data.*`` thresholds of the data-quality model).
Filled in: Phase 1 (AR-P-01, Step 1b); Phase 3 (AR-P-03, task T9) added the rules between the
    ``data.*`` keys; task T11 added the rules of the ``stream.*`` keys; task T12 added the rules of
    the ``book.*`` keys; the Phase 3 close-out (task T19) added the rule between
    ``book.verify_max_age_s`` and the REST proof cadence; the hardening fix of 2026-10-15 (finding
    H6-F1) added the rule that the pace of the history bootstrap leaves the reserve of the hub's
    urgent reads free. The Linux port (task L5, 2026-10-15) removed the Step 1b rule between
    ``sec.isolation.level`` and ``runtime.harness.*`` (empty at L1, set at L2 and L3): on the router
    the AI tools always run under their own Linux account, so both keys are always set and each is
    checked by its own value rule (``trader.config.keys``). Phase 4 (AR-P-04, task R1, 2026-10-15)
    added the ten rules between the user-owned hard limits (``LIMIT_ORDERINGS`` and rule 8, the
    margin budget). Later phases add the rules between keys they introduce.

Every rule is evaluated only when all the keys it reads are present, so a registry that lacks a
key (a test registry, or a later phase not yet merged) does not trip an unrelated rule.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Final

from trader.config import keys
from trader.config.errors import ConfigIssue, IssueKind
from trader_domain.market_ports import (
    DEPTH_SNAPSHOT_WEIGHTS,
    SHARED_POOL_WEIGHT_PER_MINUTE,
    urgent_weight_reserve,
)
from trader_domain.market_quality import (
    MARK_AGE_MIN_FOR_3S_PUSH_MS,
    POLICY_KEYS,
    SLOW_PUSH_MIN_SILENCE_MS,
    VERDICT_PERIOD_MS,
    policy_contradictions,
)

# The key of the mark price push speed (Phase 3, task T11). A registry without the key does not
# trip the rule below.
MARKPRICE_SPEED_KEY: Final = "stream.markprice_speed_s"
SLOW_PUSH_SPEED: Final = "3"
BACKOFF_INITIAL_KEY: Final = "stream.reconnect.backoff_initial_ms"
BACKOFF_MAX_KEY: Final = "stream.reconnect.backoff_max_ms"
SILENCE_ABORT_KEY: Final = "stream.silence_abort_s"
SNAPSHOT_LIMIT_KEY: Final = "book.snapshot_limit"
MIN_LEVELS_KEY: Final = "book.min_levels"
MAX_SYMBOLS_KEY: Final = "book.max_symbols"
WATCH_SYMBOLS_KEY: Final = "book.watch_symbols"
BOOK_VERIFY_KEY: Final = "book.verify_max_age_s"
MIN_LEVELS_FACTOR: Final = 2
"""Phase 3 chunk A hand-off H2-F5: a snapshot must hold at least this many times ``book.min_levels``
levels per side. With exactly ``book.min_levels`` the first level removed inside the range makes the
book THIN (LIVE replay), with fewer the book can never join."""
MS_PER_S: Final = 1000


def check_consistency(values: Mapping[str, object]) -> list[ConfigIssue]:
    """Return one issue per violated cross-key rule; an empty list means consistent."""
    issues: list[ConfigIssue] = []
    issues += _session_filter(values)
    issues += _market_data_thresholds(values)
    issues += _slow_mark_push(values)
    issues += _stream_timings(values)
    issues += _book_keys(values)
    issues += _history_pace(values)
    issues += _hard_limits(values)
    return issues


# --- the hard limits of the risk engine (Phase 4, task R1) ----------------------------------------
@dataclass(frozen=True, slots=True)
class LimitOrdering:
    """One ordering rule of the hard limits: ``smaller`` must not exceed ``larger``.

    ``rule`` is the number of the rule in task R1 of the Phase 4 plan (1 to 10); a chain such as
    "probe <= initial <= max_risk_per_trade" is two orderings of the same rule. A violation gives
    one CONTRADICTION that names ``smaller``.
    """

    rule: int
    smaller: str
    larger: str


_PER_TRADE: Final = keys.RISK_MAX_RISK_PER_TRADE_FRACTION.name
_GROSS: Final = keys.RISK_MAX_GROSS_EXPOSURE_FRACTION.name
LIMIT_ORDERINGS: Final[tuple[LimitOrdering, ...]] = (
    LimitOrdering(1, keys.RISK_PROBE_RISK_FRACTION.name, keys.RISK_INITIAL_RISK_FRACTION.name),
    LimitOrdering(1, keys.RISK_INITIAL_RISK_FRACTION.name, _PER_TRADE),
    LimitOrdering(2, _PER_TRADE, keys.RISK_MAX_CLUSTER_RISK_FRACTION.name),
    LimitOrdering(
        2, keys.RISK_MAX_CLUSTER_RISK_FRACTION.name, keys.RISK_MAX_OPEN_RISK_FRACTION.name
    ),
    LimitOrdering(3, _PER_TRADE, keys.RISK_DAILY_LOSS_FRACTION.name),
    LimitOrdering(3, keys.RISK_DAILY_LOSS_FRACTION.name, keys.RISK_MAX_DRAWDOWN_FRACTION.name),
    *(LimitOrdering(4, _PER_TRADE, key.name) for key in keys.FAMILY_MAX_RISK_KEYS),
    LimitOrdering(5, _PER_TRADE, keys.RISK_MAX_POSITION_STRESS_FRACTION.name),
    LimitOrdering(
        5, keys.RISK_MAX_POSITION_STRESS_FRACTION.name, keys.RISK_MAX_STRESS_LOSS_FRACTION.name
    ),
    LimitOrdering(6, _PER_TRADE, keys.RISK_MAX_PORTFOLIO_CVAR_FRACTION.name),
    LimitOrdering(7, keys.RISK_MAX_POSITION_NOTIONAL_FRACTION.name, _GROSS),
    LimitOrdering(7, keys.RISK_MAX_NET_EXPOSURE_FRACTION.name, _GROSS),
    *(
        LimitOrdering(9, key.name, keys.RISK_MAX_LEVERAGE.name)
        for key in keys.FAMILY_MAX_LEVERAGE_KEYS
    ),
    LimitOrdering(
        10, keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS.name, keys.EXEC_RISK_MAX_VERDICT_AGE_MS.name
    ),
)
"""Rules 1 to 7, 9 and 10 of task R1. Rule 8 is a product and has its own function."""
MARGIN_RULE: Final = 8


def _exact(value: object) -> Fraction | None:
    """A registered number as an exact fraction: an int (never a bool) or a finite Decimal."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Decimal) and value.is_finite():
        return Fraction(float(value))
    return None


def _hard_limits(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The cross-key rules of the user-owned hard limits (Phase 4 plan, task R1).

    Each rule runs only when all the keys it reads are present (a test registry, or a set the user
    builds key by key, does not trip an unrelated rule). The comparisons are exact (fractions of
    the decimal values): a limit is never rounded into consistency.
    """
    issues: list[ConfigIssue] = []
    for ordering in LIMIT_ORDERINGS:
        smaller = _exact(values.get(ordering.smaller))
        larger = _exact(values.get(ordering.larger))
        if smaller is not None and larger is not None and smaller > larger:
            issues.append(
                ConfigIssue(
                    IssueKind.CONTRADICTION,
                    ordering.smaller,
                    f"rule {ordering.rule} of the hard limits: {ordering.smaller} must not exceed "
                    f"{ordering.larger}",
                )
            )
    issues += _margin_rule(values)
    return issues


def _margin_rule(values: Mapping[str, object]) -> list[ConfigIssue]:
    """Rule 8: the gross exposure fits the margin budget at the leverage cap.

    ``max_gross_exposure_fraction`` <= ``max_leverage`` x ``max_margin_fraction``: a larger gross
    cap could never be used, because the margin it needs would exceed the budget.
    """
    gross = _exact(values.get(_GROSS))
    leverage = _exact(values.get(keys.RISK_MAX_LEVERAGE.name))
    margin = _exact(values.get(keys.RISK_MAX_MARGIN_FRACTION.name))
    if gross is None or leverage is None or margin is None or gross <= leverage * margin:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            _GROSS,
            f"rule {MARGIN_RULE} of the hard limits: {_GROSS} must not exceed "
            f"{keys.RISK_MAX_LEVERAGE.name} times {keys.RISK_MAX_MARGIN_FRACTION.name}",
        )
    ]


def _session_filter(values: Mapping[str, object]) -> list[ConfigIssue]:
    enabled = values.get(keys.TRIGGER_SESSION_FILTER_ENABLED.name)
    windows = values.get(keys.TRIGGER_SESSION_FILTER_WINDOWS.name)
    if enabled is True and windows == ():
        return [
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.TRIGGER_SESSION_FILTER_ENABLED.name,
                "the session filter is on but no window is configured (UD-03: OFF by default)",
            )
        ]
    return []


def _market_data_thresholds(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The orderings between the ``data.*`` thresholds (one definition, in ``market_quality``)."""
    numbers = {
        POLICY_KEYS[name]: value
        for name, value in values.items()
        if name in POLICY_KEYS and isinstance(value, int | float) and not isinstance(value, bool)
    }
    return [
        ConfigIssue(IssueKind.CONTRADICTION, found.key, found.message)
        for found in policy_contradictions(numbers)
    ]


def _slow_mark_push(values: Mapping[str, object]) -> list[ConfigIssue]:
    """A 3 s mark price push needs a mark age of 7000 and a connection silence limit of 3500.

    ``data.max_age_ms.mark`` is documented as 7000 for the 3 s push (MI-Q01, decision D9; the
    default 4000 is for the 1 s push). The canary of the COIN-M mark connection pushes every 3 s at
    that speed (LIVE: maximum gap 3.29 s), so ``data.conn_silence_ms`` below 3500 would read the
    link as dead all the time (wire finding W1 of the chunk A review). Each rule is evaluated only
    when its keys exist: until the stream settings register the speed key nothing fires.
    """
    speed = values.get(MARKPRICE_SPEED_KEY)
    if speed is None or str(getattr(speed, "value", speed)) != SLOW_PUSH_SPEED:
        return []
    issues: list[ConfigIssue] = []
    age = values.get(keys.DATA_MAX_AGE_MARK_MS.name)
    if isinstance(age, int) and age < MARK_AGE_MIN_FOR_3S_PUSH_MS:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.DATA_MAX_AGE_MARK_MS.name,
                "a mark price push every 3 s needs data.max_age_ms.mark of at least "
                f"{MARK_AGE_MIN_FOR_3S_PUSH_MS} (MI-Q01); the default 4000 is for the 1 s push",
            )
        )
    silence = values.get(keys.DATA_CONN_SILENCE_MS.name)
    if isinstance(silence, int) and silence < SLOW_PUSH_MIN_SILENCE_MS:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.DATA_CONN_SILENCE_MS.name,
                "a mark price push every 3 s needs data.conn_silence_ms of at least "
                f"{SLOW_PUSH_MIN_SILENCE_MS}: its canary is silent up to 3.3 s between frames",
            )
        )
    return issues


def _stream_timings(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The orderings between the ``stream.*`` timings and ``data.conn_silence_ms`` (task T11).

    A connection is aborted after ``stream.silence_abort_s`` of canary silence and the verdict calls
    it DISCONNECTED after ``data.conn_silence_ms``; the abort must come later, or the link would be
    torn down before the verdicts could say why. The first wait after a failure cannot be longer
    than the longest ordinary wait. Each rule is evaluated only when its keys exist.
    """
    issues: list[ConfigIssue] = []
    abort = values.get(SILENCE_ABORT_KEY)
    silence = values.get(keys.DATA_CONN_SILENCE_MS.name)
    if (
        isinstance(abort, int)
        and isinstance(silence, int)
        and not isinstance(abort, bool)
        and not isinstance(silence, bool)
        and abort * MS_PER_S <= silence
    ):
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                SILENCE_ABORT_KEY,
                "stream.silence_abort_s must be longer than data.conn_silence_ms: a link is "
                "aborted only after the verdicts have called it disconnected",
            )
        )
    initial = values.get(BACKOFF_INITIAL_KEY)
    longest = values.get(BACKOFF_MAX_KEY)
    if (
        isinstance(initial, int)
        and isinstance(longest, int)
        and not isinstance(initial, bool)
        and not isinstance(longest, bool)
        and initial > longest
    ):
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                BACKOFF_INITIAL_KEY,
                "stream.reconnect.backoff_initial_ms must not exceed "
                "stream.reconnect.backoff_max_ms",
            )
        )
    return issues


def _as_int(value: object) -> int | None:
    """``value`` as an int when it is one (a bool is not), else None; an enum member counts by its
    text (the snapshot limit is an enum key whose members are the texts of numbers)."""
    raw = getattr(value, "value", value)
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str) and raw.isascii() and raw.isdigit():
        return int(raw)
    return None


def _book_proof_cadence(values: Mapping[str, object]) -> list[ConfigIssue]:
    """``book.verify_max_age_s`` against ``data.verify_interval_s`` and the round trip limit."""
    lifetime = _as_int(values.get(BOOK_VERIFY_KEY))
    interval = _as_int(values.get(keys.DATA_VERIFY_INTERVAL_S.name))
    round_trip_ms = _as_int(values.get(keys.DATA_REST_RTT_FAIL_MS.name))
    if lifetime is None or interval is None or round_trip_ms is None:
        return []
    worst_age_ms = interval * MS_PER_S + round_trip_ms + VERDICT_PERIOD_MS
    if worst_age_ms < lifetime * MS_PER_S:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            BOOK_VERIFY_KEY,
            "book.verify_max_age_s must be longer than data.verify_interval_s plus "
            "data.rest_rtt_fail_ms and one verdict period: a quiet book is verified only by the "
            "REST proof, and would be UNKNOWN between two proofs",
        )
    ]


def _history_pace(values: Mapping[str, object]) -> list[ConfigIssue]:
    """``intel.history.weight_per_min`` leaves the reserve of the hub's urgent reads free.

    The share of the pool this process may use (``rate.ip_weight_fraction`` of 2400, 1200 at the
    default) minus the reserve (every book snapshot at once, ``book.max_symbols`` of
    ``book.snapshot_limit`` levels, and the other urgent reads of a minute: 590 at the defaults)
    must hold the pace of the history bootstrap (600 at the default). Hardening finding H6-F1: the
    registry allowed a pace up to the whole pool, and the book snapshots were the reads refused.
    """
    pace = _as_int(values.get(keys.INTEL_HISTORY_WEIGHT_PER_MIN.name))
    books = _as_int(values.get(MAX_SYMBOLS_KEY))
    limit = _as_int(values.get(SNAPSHOT_LIMIT_KEY))
    fraction = values.get(keys.RATE_IP_WEIGHT_FRACTION.name)
    if pace is None or books is None or limit is None or limit not in DEPTH_SNAPSHOT_WEIGHTS:
        return []
    if not isinstance(fraction, float | int) or isinstance(fraction, bool):
        return []
    if not math.isfinite(fraction):
        return []
    share = int(Decimal(SHARED_POOL_WEIGHT_PER_MINUTE) * Decimal(str(fraction)))
    room = share - urgent_weight_reserve(books, limit)
    if pace <= room:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            keys.INTEL_HISTORY_WEIGHT_PER_MIN.name,
            f"intel.history.weight_per_min must be at most {room}: the share of the weight pool "
            "(rate.ip_weight_fraction of 2400) less the reserve of the hub's urgent reads "
            "(book.max_symbols snapshots of book.snapshot_limit levels and 90 more)",
        )
    ]


def _book_keys(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The rules between the ``book.*`` keys (task T12).

    * ``book.snapshot_limit`` is at least twice ``book.min_levels`` (hand-off H2-F5).
    * ``book.watch_symbols`` names at most ``book.max_symbols`` symbols.
    * ``book.verify_max_age_s`` is longer than the time between two REST proofs: a quiet book is
      verified only by the proof of ``data.verify_interval_s`` (which arrives after a round trip,
      at worst ``data.rest_rtt_fail_ms``, and is read once per verdict period), so a shorter
      lifetime turns every quiet book UNKNOWN between two proofs although nothing is wrong (T9
      close-out audit: the key said "keep it longer" and nothing enforced it).

    Each rule is evaluated only when all the keys it reads are present.
    """
    issues: list[ConfigIssue] = []
    limit = _as_int(values.get(SNAPSHOT_LIMIT_KEY))
    levels = _as_int(values.get(MIN_LEVELS_KEY))
    if limit is not None and levels is not None and limit < MIN_LEVELS_FACTOR * levels:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                SNAPSHOT_LIMIT_KEY,
                f"book.snapshot_limit must be at least {MIN_LEVELS_FACTOR} times book.min_levels: "
                "a shallower snapshot can never join, or turns THIN at the first removed level",
            )
        )
    issues += _book_proof_cadence(values)
    watch = values.get(WATCH_SYMBOLS_KEY)
    most = _as_int(values.get(MAX_SYMBOLS_KEY))
    if isinstance(watch, str) and most is not None:
        named = [item for item in (part.strip() for part in watch.split(",")) if item]
        if len(set(named)) > most:
            issues.append(
                ConfigIssue(
                    IssueKind.CONTRADICTION,
                    WATCH_SYMBOLS_KEY,
                    "book.watch_symbols names more symbols than book.max_symbols allows",
                )
            )
    return issues
