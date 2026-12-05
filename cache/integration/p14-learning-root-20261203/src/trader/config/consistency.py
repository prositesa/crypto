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
    margin budget). The fix of the chunk A review (2026-10-18, finding F1) moved rules 1 to 9 to
    L0 (``trader_domain.risk_limits``), where every limit set obeys them; this module applies that
    one definition and keeps rule 10. Kraken task KR1 (.cache/kr-design/PLAN.md; P4 AMENDMENT 10)
    added the settlement ordering (``risk.limits.settlement.two_leg_max_basis`` at most
    ``risk.limits.settlement.max_usdt_usd_basis``, the L0 definition of
    ``trader_domain.settlement``) and the two refusals against the safe box's ceilings
    (``ceiling_issues``): the Kraken taker-fee cap at most the guard's fee ceiling ``f_v(KRAKEN) x
    10000`` and the basis limit at most the guard's basis ceiling ``b``, checked by the loader
    (``build_settings``) and again at start-up against a changed view
    (``require_within_ceilings``). Later phases add the rules between keys they introduce.

THE GAP (task KR1): the guard's ``CeilingView`` holds ``f_v`` per venue but no basis ceiling in
this tree (the safe box's ``USDT_USD_BASIS_B`` constant arrives with task KR15), so the basis
refusal takes the ceiling as its own argument (``basis_ceiling``), which no caller can fill yet; the
fee refusal reads ``CeilingView.f_v``. A view without a Kraken fee ceiling checks nothing (the
guard then approves no Kraken order at all).

Every rule is evaluated only when all the keys it reads are present, so a registry that lacks a
key (a test registry, or a later phase not yet merged) does not trip an unrelated rule.
"""

import math
from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction
from typing import Final

from trader.config import keys
from trader.config.errors import ConfigError, ConfigIssue, IssueKind
from trader.config.learn_policy_keys import rollback_frequency_issues
from trader_domain.guard_wire import CeilingView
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
from trader_domain.risk_limits import (
    HARD_LIMIT_ORDERINGS,
    LimitOrdering,
    limit_contradictions,
    ordering_contradictions,
)
from trader_domain.settlement import (
    MAX_BASIS_KEY,
    TWO_LEG_MAX_BASIS_KEY,
    basis_ordering_broken,
)
from trader_domain.venue_status import Words
from trader_domain.venues import VenueId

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
    issues += _settlement(values)
    issues += _execution_windows(values)
    issues += rollback_frequency_issues(values)
    return issues


# --- the settlement limits and the safe box's ceilings (Kraken task KR1) -----------------------
FEE_CAP_KEY: Final = keys.VENUE_KRAKEN_FEE_MAX_TAKER_BPS.name
BPS_PER_UNIT: Final = Decimal(10_000)
FEE_CEILING_NEEDS_YOU: Final = Words(
    "حد رسوم كراكن أعلى من سقف الرسوم في الصندوق الآمن",
    "Kraken fee cap above the safe box's fee ceiling",
)
"""The NEEDS_YOU line of a fee cap above the guard's fee ceiling (Kraken plan task KR1); never
KC26's consumer-schedule message."""
FEE_CEILING_FIX: Final = Words(
    "اخفض حد رسوم كراكن venue.kraken.fee_max_taker_bps إلى سقف الرسوم في الصندوق الآمن أو أقل",
    "lower venue.kraken.fee_max_taker_bps to the safe box's fee ceiling or below",
)
"""His fix line for it."""
BASIS_CEILING_NEEDS_YOU: Final = Words(
    "حد فرق سعر USDT مقابل USD أعلى من سقف الصندوق الآمن",
    "USD/USDT basis limit above the safe box's basis ceiling",
)
"""The NEEDS_YOU line of a basis limit above the guard's basis ceiling: core's EXTREME latch is
never looser than the guard's."""
BASIS_CEILING_FIX: Final = Words(
    "اخفض risk.limits.settlement.max_usdt_usd_basis إلى سقف الصندوق الآمن أو أقل",
    "lower risk.limits.settlement.max_usdt_usd_basis to the safe box's basis ceiling or below",
)
"""His fix line for it."""


def _settlement(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The two-leg basis limit at most the EXTREME basis limit (the L0 definition), judged only
    when both keys hold numbers."""
    if not basis_ordering_broken(values):
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            TWO_LEG_MAX_BASIS_KEY,
            f"{TWO_LEG_MAX_BASIS_KEY} must not exceed {MAX_BASIS_KEY}",
        )
    ]


def _decimal(value: object) -> Decimal | None:
    return value if isinstance(value, Decimal) and value.is_finite() else None


def ceiling_issues(
    values: Mapping[str, object], view: CeilingView | None, *, basis_ceiling: Decimal | None
) -> list[ConfigIssue]:
    """The refusals of ``values`` against the safe box's ceilings (Kraken task KR1, module
    docstring): the Kraken taker-fee cap above ``view.f_v[KRAKEN] x 10000`` (bps), and the basis
    limit above ``basis_ceiling``. Each is one CONTRADICTION that names its key and carries its
    NEEDS_YOU line and fix line, never a value. A rule whose key or ceiling is absent is not
    judged (a view without a Kraken fee ceiling, no basis ceiling: the gap of the module
    docstring).
    """
    issues: list[ConfigIssue] = []
    fee_cap = _decimal(values.get(FEE_CAP_KEY))
    ceiling = None if view is None else _decimal(view.f_v.get(VenueId.KRAKEN))
    if (
        fee_cap is not None
        and ceiling is not None
        and Fraction(fee_cap) > Fraction(ceiling) * Fraction(BPS_PER_UNIT)
    ):
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                FEE_CAP_KEY,
                f"{FEE_CEILING_NEEDS_YOU.en}: {FEE_CEILING_FIX.en}",
            )
        )
    basis = _decimal(values.get(MAX_BASIS_KEY))
    bound = _decimal(basis_ceiling)
    if basis is not None and bound is not None and basis > bound:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                MAX_BASIS_KEY,
                f"{BASIS_CEILING_NEEDS_YOU.en}: {BASIS_CEILING_FIX.en}",
            )
        )
    return issues


def require_within_ceilings(
    values: Mapping[str, object], view: CeilingView | None, *, basis_ceiling: Decimal | None
) -> None:
    """The start-up check against a CHANGED view of the ceilings (Kraken task KR1): the same
    rules as the loader's (``ceiling_issues``), so an order of edits can never leave the fee cap
    above the guard's fee ceiling, nor core's basis latch looser than the guard's.

    Raises:
        ConfigError: one CONTRADICTION per broken rule.
    """
    issues = ceiling_issues(values, view, basis_ceiling=basis_ceiling)
    if issues:
        raise ConfigError(issues)


# --- the hard limits of the risk engine (Phase 4, task R1) ----------------------------------------
VERDICT_AGE_ORDERING: Final = LimitOrdering(
    10, keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS.name, keys.EXEC_RISK_MAX_VERDICT_AGE_MS.name
)
"""Rule 10 of task R1: it reads keys outside ``risk.limits.*``, so it lives here alone."""
LIMIT_ORDERINGS: Final[tuple[LimitOrdering, ...]] = (*HARD_LIMIT_ORDERINGS, VERDICT_AGE_ORDERING)
"""Rules 1 to 7, 9 and 10 of task R1. Rules 1 to 9 are defined once, in L0
(``trader_domain.risk_limits``, the definition every limit set obeys); rule 8 is a product and is
judged by ``limit_contradictions`` there."""


def _hard_limits(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The cross-key rules of the user-owned hard limits (Phase 4 plan, task R1).

    Rules 1 to 9 are the L0 definition (``limit_contradictions``: one source for the registry and
    every limit set, review finding F1 of 2026-10-18); rule 10 is this module's. Each rule runs
    only when all the keys it reads are present (a test registry, or a set the user builds key by
    key, does not trip an unrelated rule). The comparisons are exact (fractions of the decimal
    values): a limit is never rounded into consistency. Each violation gives one CONTRADICTION
    that names the key.
    """
    found = (
        *limit_contradictions(values),
        *ordering_contradictions(values, (VERDICT_AGE_ORDERING,)),
    )
    return [ConfigIssue(IssueKind.CONTRADICTION, item.key, item.message) for item in found]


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


def _execution_windows(values: Mapping[str, object]) -> list[ConfigIssue]:
    """P5 section 13: bound writes by reads, and settlement by protection verification."""
    issues: list[ConfigIssue] = []
    settle = values.get(keys.EXEC_SETTLE_WINDOW_MS.name)
    protect = values.get(keys.PROTECT_VERIFY_DEADLINE_MS.name)
    if type(settle) is int and type(protect) is int and settle > protect:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.EXEC_SETTLE_WINDOW_MS.name,
                "exec.settle_window_ms must not exceed protect.verify_deadline_ms",
            )
        )
    write = values.get(keys.EXEC_RECV_WINDOW_WRITE_MS.name)
    read = values.get(keys.EXEC_RECV_WINDOW_MS.name)
    if type(write) is int and type(read) is int and write > read:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.EXEC_RECV_WINDOW_WRITE_MS.name,
                "exec.recv_window_write_ms must not exceed exec.recv_window_ms",
            )
        )
    return issues
