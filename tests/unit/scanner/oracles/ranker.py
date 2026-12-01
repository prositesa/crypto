"""Fraction reference oracle: OP7 ranking (attention_score, rank, select_hot, brain_candidates).

Ported from the lane P0-5 draft .cache/p10-design/oracles/ranker.py (plan OP7 "Ranking", 4.1 hot
membership, L7, L10), typed, written from the rules and not from the product. Stdlib only, exact
Fractions, sorted iteration, ties broken by the symbol string. Nothing here reads a clock: every
function takes now_ms. Field names bench, balance, target, goal, objective and pnl are REFUSED as
inputs (SP-9).

Readings of the draft, kept: R1 score = sum(w c over PRESENT) / sum(w over ALL), a missing
component adds 0 and is flagged; R2 rank by score descending, then symbol; R3 pins always hot,
never shed, even when not eligible; R4 enter on an alarm or ``rank_enter`` held for
``enter_after_ms``, leave after ``leave_after_ms`` beyond ``rank_leave`` with no plan or position,
an ineligible member leaves at once; R5 eviction of the worst evictable member (largest rank, then
symbol) only for an alarm or a strictly better rank; R6 the crypto reserve and the family maxima;
R7 churn in any 1000 ms, pins first; R8 the deficit round-robin with renormalised weights and a
deficit that resets when the family has no candidate.

Readings changed or added for OP7 (the product follows them; each is in the hand-off):
  R3b a symbol whose family is unknown never enters as a non-pin (qualified: skipped INELIGIBLE),
      and a non-pinned member without a family leaves (INELIGIBLE); the draft defaulted to crypto.
  R4b the TradFi session is judged after the entrant qualified (SESSION_CLOSED is recorded only for
      a qualified entrant); removal reasons are INELIGIBLE, SESSION_CLOSED, OUT_OF_TOP, EVICTED.
  R4c ``out_since`` is kept for members only: a member that left starts afresh if it comes back.
  R8b BTC state "UNKNOWN" vetoes both sides of every non-BTC row (fail closed); BTC-ness is the
      base asset.
  R5b (review round 2, 2026-10-23) a member whose alarm is on is never a victim (pins and engaged
      symbols already are not): two alarms on a full set used to evict each other at every
      evaluation, each getting about one second of hot streams.
  R8c an optional ``per_day`` cap on picks per UTC day; skip reasons are returned.
  R8d a family's deficit resets only when it has no admissible candidate at the start of the cycle
      (a family blocked by this pack's sector cap keeps what it is owed); each round adds every
      active family's share, then serves the families by deficit, largest first (ties in FAMILIES
      order). The draft served in FAMILIES order and reset a blocked family, which starved a family
      sharing its sector with crypto (found by the OP7 property SP-2).
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Final

COMPONENTS: Final = (
    "EV", "RR", "LIQUIDITY", "VOLATILITY", "REGIME", "EXEC_QUALITY", "SETUP_HISTORY", "FUNDING",
    "OI", "VOLUME", "CORRELATION", "EXPOSURE", "INVALIDATION",
)  # fmt: skip
FORBIDDEN: Final = frozenset({"bench", "balance", "target", "goal", "objective", "pnl"})
FAMILIES: Final = ("CRYPTO", "TRADFI")
DAY_MS: Final = 86_400_000
UNRANKED: Final = 10**18


def fr(value: object) -> Fraction:
    """An exact number; a float or a bool is refused."""
    if isinstance(value, bool | float):
        raise TypeError(f"refused non-exact number {value!r}")
    if isinstance(value, int | Fraction | str):
        return Fraction(value)
    raise TypeError(type(value).__name__)


def _refuse_forbidden(names: Iterable[str]) -> None:
    for name in names:
        low = name.lower()
        if any(word in low for word in FORBIDDEN):
            raise ValueError(f"forbidden input field {name!r} (SP-9)")


# --- attention_score and rank ------------------------------------------------------------------


@dataclass(frozen=True)
class Score:
    """An oracle score and the components that were missing."""

    value: Fraction
    missing: tuple[str, ...]


def attention_score(components: Mapping[str, object], weights: Mapping[str, object]) -> Score:
    """R1: sum(w c over present) / sum(w over all)."""
    _refuse_forbidden(components)
    _refuse_forbidden(weights)
    for key in components:
        if key not in COMPONENTS:
            raise ValueError(f"unknown component {key!r}")
    exact = {key: fr(weights[key]) for key in COMPONENTS}
    if any(value < 0 for value in exact.values()) or sum(exact.values()) <= 0:
        raise ValueError("weights must be >= 0 with a positive total")
    total = Fraction(0)
    missing: list[str] = []
    for key in COMPONENTS:
        value = components.get(key)
        if value is None:
            missing.append(key)
            continue
        component = fr(value)
        if not 0 <= component <= 1:
            raise ValueError(f"component {key} outside [0, 1]: {component}")
        total += exact[key] * component
    return Score(total / sum(exact.values()), tuple(missing))


def rank(scores: Mapping[str, Fraction]) -> list[str]:
    """R2: score descending, then symbol ascending."""
    return [symbol for symbol, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))]


# --- select_hot (stepped) ----------------------------------------------------------------------


@dataclass(frozen=True)
class HotConfig:
    """The plan 4.1 numbers."""

    max_symbols: int = 40
    rank_enter: int = 30
    rank_leave: int = 60
    enter_after_ms: int = 3_000
    leave_after_ms: int = 120_000
    max_adds_per_s: int = 4
    alarm_enter: bool = True
    crypto_min: int = 14
    tradfi_max: int = 6


@dataclass
class HotState:
    """The oracle's mutable hot set."""

    hot: set[str] = field(default_factory=set)
    top_since: dict[str, int] = field(default_factory=dict)
    out_since: dict[str, int] = field(default_factory=dict)
    adds: list[int] = field(default_factory=list)


@dataclass
class StepResult:
    """One evaluation: additions (with reason) in order, removals (with reason), skips."""

    added: list[tuple[str, str]] = field(default_factory=list)
    removed: list[tuple[str, str]] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class HotWorld:
    """The inputs of one evaluation."""

    ranking: list[str]
    family: Mapping[str, str]
    eligible: frozenset[str]
    pins: frozenset[str]
    alarms: frozenset[str] = frozenset()
    engaged: frozenset[str] = frozenset()
    tradfi_open: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if any(family not in FAMILIES for family in self.family.values()):
            raise ValueError("unsupported scan family")


def _timers(
    st: HotState, cfg: HotConfig, now_ms: int, rank_of: Callable[[str], int], world: HotWorld
) -> None:
    for symbol in set(st.top_since) | set(world.ranking):
        if rank_of(symbol) <= cfg.rank_enter:
            st.top_since.setdefault(symbol, now_ms)
        else:
            st.top_since.pop(symbol, None)
    for symbol in list(st.out_since):
        if symbol not in st.hot:
            del st.out_since[symbol]
    for symbol in st.hot:
        if rank_of(symbol) > cfg.rank_leave:
            st.out_since.setdefault(symbol, now_ms)
        else:
            st.out_since.pop(symbol, None)


def _removal(st: HotState, cfg: HotConfig, now_ms: int, world: HotWorld, symbol: str) -> str | None:
    fam = world.family.get(symbol)
    if symbol not in world.eligible or fam is None:
        return "INELIGIBLE"
    if fam == "TRADFI" and symbol not in world.tradfi_open:
        return "SESSION_CLOSED"
    if symbol in st.out_since and now_ms - st.out_since[symbol] >= cfg.leave_after_ms:
        return "OUT_OF_TOP"
    return None


def _entrants(
    st: HotState,
    cfg: HotConfig,
    now_ms: int,
    world: HotWorld,
    rank_of: Callable[[str], int],
    out: StepResult,
) -> list[tuple[str, bool]]:
    cand: list[tuple[int, int, str]] = []
    for symbol in world.ranking + sorted(world.alarms - set(world.ranking)):
        if symbol in st.hot or symbol in world.pins or symbol not in world.eligible:
            continue
        is_alarm = cfg.alarm_enter and symbol in world.alarms
        since = st.top_since.get(symbol)
        if not (is_alarm or (since is not None and now_ms - since >= cfg.enter_after_ms)):
            continue
        fam = world.family.get(symbol)
        if fam is None:
            out.skipped[symbol] = "INELIGIBLE"
        elif fam == "TRADFI" and symbol not in world.tradfi_open:
            out.skipped[symbol] = "SESSION_CLOSED"
        else:
            cand.append((0 if is_alarm else 1, rank_of(symbol), symbol))
    pins = [(pin, True) for pin in sorted(pin for pin in world.pins if pin not in st.hot)]
    return pins + [(symbol, False) for _, _, symbol in sorted(cand)]


def _victim(
    st: HotState, cfg: HotConfig, world: HotWorld, rank_of: Callable[[str], int], fam: str | None
) -> str | None:
    protected = world.pins | world.engaged | (world.alarms if cfg.alarm_enter else frozenset())
    crypto = sum(1 for member in st.hot if world.family.get(member) == "CRYPTO")
    for candidate in sorted(
        (x for x in st.hot if x not in protected), key=lambda x: (-rank_of(x), x)
    ):
        if world.family.get(candidate) == "CRYPTO" and fam != "CRYPTO" and crypto <= cfg.crypto_min:
            continue
        return candidate
    return None


def _admit(
    st: HotState,
    cfg: HotConfig,
    now_ms: int,
    world: HotWorld,
    rank_of: Callable[[str], int],
    entry: tuple[str, bool],
    out: StepResult,
) -> None:
    symbol, is_pin = entry
    if len(st.adds) >= cfg.max_adds_per_s:
        out.skipped[symbol] = "CHURN"
        return
    fam = world.family.get(symbol)
    is_alarm = cfg.alarm_enter and symbol in world.alarms
    caps = {"TRADFI": cfg.tradfi_max}
    cap = caps.get(fam) if fam is not None else None
    count = sum(1 for member in st.hot if world.family.get(member) == fam)
    if not is_pin and cap is not None and count >= cap:
        out.skipped[symbol] = "FAMILY_MAX"
        return
    if not is_pin and len(st.hot) >= cfg.max_symbols:
        victim = _victim(st, cfg, world, rank_of, fam)
        if victim is None or not (is_alarm or rank_of(symbol) < rank_of(victim)):
            out.skipped[symbol] = "FULL"
            return
        st.hot.discard(victim)
        st.out_since.pop(victim, None)
        out.removed.append((victim, "EVICTED"))
    st.hot.add(symbol)
    st.adds.append(now_ms)
    out.added.append((symbol, "PIN" if is_pin else ("ALARM" if is_alarm else "TOP_RANK")))


def select_hot_step(st: HotState, cfg: HotConfig, now_ms: int, world: HotWorld) -> StepResult:
    """One evaluation at now_ms; ``st`` is updated in place."""
    pos = {symbol: index + 1 for index, symbol in enumerate(world.ranking)}

    def rank_of(symbol: str) -> int:
        return pos.get(symbol, UNRANKED)

    _timers(st, cfg, now_ms, rank_of, world)
    out = StepResult()
    protected = world.pins | world.engaged
    for symbol in sorted(st.hot - protected):
        reason = _removal(st, cfg, now_ms, world, symbol)
        if reason is not None:
            out.removed.append((symbol, reason))
    for symbol, _ in out.removed:
        st.hot.discard(symbol)
        st.out_since.pop(symbol, None)
    st.adds = [moment for moment in st.adds if now_ms - moment < 1000]
    for entry in _entrants(st, cfg, now_ms, world, rank_of, out):
        _admit(st, cfg, now_ms, world, rank_of, entry, out)
    return out


# --- brain_candidates (deficit round-robin) ----------------------------------------------------

DEFAULT_WEIGHTS: Final = {
    "CRYPTO": Fraction(6, 10),
    "TRADFI": Fraction(25, 100),
}


@dataclass(frozen=True)
class Row:
    """One oracle candidate row."""

    symbol: str
    side: str
    score: Fraction
    family: str
    sector: str
    base: str

    def __post_init__(self) -> None:
        if self.family not in FAMILIES:
            raise ValueError("unsupported scan family")


@dataclass
class CandState:
    """The oracle's deficits, last sends and day count."""

    deficit: dict[str, Fraction] = field(
        default_factory=lambda: dict.fromkeys(FAMILIES, Fraction(0))
    )
    last_sent: dict[str, tuple[int, str]] = field(default_factory=dict)
    day: int = -1
    sent_today: int = 0


@dataclass(frozen=True)
class CandParams:
    """The oracle's candidate parameters."""

    per_cycle: int = 3
    per_day: int | None = None
    sector_cap: int = 2
    dedupe_ms: int = 3_600_000
    btc_state: str = "NORMAL"
    tradfi_open: bool = True
    zero_balance_families: frozenset[str] = frozenset()


VETOED_SIDES: Final = {"UNKNOWN": {"LONG", "SHORT"}, "SHOCK_DOWN": {"LONG"}, "SHOCK_UP": {"SHORT"}}


def _admissible_reason(st: CandState, params: CandParams, now_ms: int, row: Row) -> str | None:
    prev = st.last_sent.get(row.symbol)
    reasons = (
        (row.family == "TRADFI" and not params.tradfi_open, "SESSION_CLOSED"),
        (row.family in params.zero_balance_families, "MARGIN_ASSET_EMPTY"),
        (row.base != "BTC" and row.side in VETOED_SIDES.get(params.btc_state, set()), "BTC_VETO"),
        (
            prev is not None and now_ms - prev[0] < params.dedupe_ms and prev[1] == row.side,
            "DEDUPE",
        ),
    )
    return next((reason for applies, reason in reasons if applies), None)


def _queues(
    st: CandState,
    params: CandParams,
    now_ms: int,
    rows: list[Row],
    skipped: list[tuple[str, str, str]],
) -> dict[str, list[Row]]:
    queues: dict[str, list[Row]] = {fam: [] for fam in FAMILIES}
    best: set[str] = set()
    for row in sorted(rows, key=lambda x: (-x.score, x.symbol, x.side)):
        if row.symbol in best:
            continue
        reason = _admissible_reason(st, params, now_ms, row)
        if reason is not None:
            skipped.append((row.symbol, row.side, reason))
            continue
        best.add(row.symbol)
        queues[row.family].append(row)
    return queues


def brain_candidates(
    st: CandState,
    now_ms: int,
    rows: list[Row],
    params: CandParams,
    weights: Mapping[str, Fraction] | None = None,
) -> tuple[list[Row], list[tuple[str, str, str]]]:
    """The picks in pick order and the skips (symbol, side, reason); ``st`` is updated."""
    exact = dict(weights or DEFAULT_WEIGHTS)
    day = now_ms // DAY_MS
    if day != st.day:
        st.day, st.sent_today = day, 0
    budget = params.per_cycle
    if params.per_day is not None:
        budget = max(0, min(budget, params.per_day - st.sent_today))
    skipped: list[tuple[str, str, str]] = []
    queues = _queues(st, params, now_ms, rows, skipped)
    picked: list[Row] = []
    sectors: dict[str, int] = {}
    st.deficit.update({fam: Fraction(0) for fam in FAMILIES if not queues[fam]})

    def head(fam: str) -> Row | None:
        queue = queues[fam]
        while queue and sectors.get(queue[0].sector, 0) >= params.sector_cap:
            gone = queue.pop(0)
            skipped.append((gone.symbol, gone.side, "SECTOR_CAP"))
        return queue[0] if queue else None

    while len(picked) < budget:
        active = [fam for fam in FAMILIES if head(fam) is not None]
        wsum = sum(exact[fam] for fam in active)
        if not active or wsum == 0:
            break
        for fam in active:
            st.deficit[fam] += exact[fam] / wsum
        for fam in sorted(active, key=lambda f: (-st.deficit[f], FAMILIES.index(f))):
            while st.deficit[fam] >= 1 and len(picked) < budget and head(fam) is not None:
                row = queues[fam].pop(0)
                sectors[row.sector] = sectors.get(row.sector, 0) + 1
                picked.append(row)
                st.last_sent[row.symbol] = (now_ms, row.side)
                st.deficit[fam] -= 1
    for fam in FAMILIES:
        skipped.extend((row.symbol, row.side, "QUOTA") for row in queues[fam])
    st.sent_today += len(picked)
    return picked, skipped
