"""BT21c: the pure L0 kernel that turns PAPER trades into evidence episodes per lineage.

The unit of evidence is the EPISODE of the learning plan (decision C10, P12 plan section 4.5):

* key: (lineage, source, P4 correlation cluster, 1-hour UTC bucket of the trigger time);
* value: the mean net R of the trades in it.

``build_episodes(trades, book)`` groups frozen ``PaperTrade`` records by that key and returns, per
lineage, the ordered episodes, the trade and episode counts, the first and the last exchange
milliseconds and the whole paper days between them.

Rules (BT21 PaperEvidence, IP13-04):

* Books are never pooled. A trade whose book is not the requested book is REFUSED with an error;
  it is not filtered out, so a caller that mixes books learns it instead of getting a smaller
  sample.
* HYPOTHETICAL rows (shadow outcomes, ShadowLedger) are never counted as paper trades (M13-06).
  They are counted in ``excluded_hypothetical`` and contribute to no episode, count or day.
* No clock is read (M13-08). The hour bucket and the paper days come from the exchange-clock
  milliseconds of the trades only; there is no ``now`` parameter. Paper days use the same
  convention as ``paper_readiness``: ``(last - first) // EXCHANGE_DAY_MS``.
* Net R is the caller's input and is expected to be CLIPPED R already (the clipping rule belongs
  to the LE1 kernel and the composition slice, not to this module). It is bounded by
  ``MAX_ABS_NET_R`` so an unclipped or corrupt value is refused rather than averaged.
* The episode value is the Decimal mean of its trades' net R: the sum and the division are exact
  rationals, rounded ONCE to ``EPISODE_QUANTUM`` (1E-12, exponent -12 always) with
  ``EPISODE_ROUNDING`` (ROUND_HALF_EVEN), the output quantum and rounding of LE1.
* The result does not depend on the input order.
* R and counts only: no USD and no equity field.

Debt (stated, not hidden): the result has NO ``n_eff`` field and no e-process input. n_eff
(Kish / DEFF / HAC) and the e-process come from the LE1 ``learn_stats`` kernel, which is not on
this base. To feed its ``design_effect(values, clusters)`` each lineage carries
``episode_values`` and ``episode_clusters``: the episode means and their correlation-cluster ids
in matching order.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.exchange_models import Symbol
from trader_domain.paper_readiness import EXCHANGE_DAY_MS, MAX_EXCHANGE_MS
from trader_domain.risk_intent import RiskBook

EPISODE_BUCKET_MS: Final = 3_600_000
"""The 1-hour UTC bucket of the episode key (C10), on the exchange clock."""
EPISODE_QUANTUM: Final = Decimal("1E-12")
"""Every episode mean has exactly this exponent (``EPISODE_EXPONENT``)."""
EPISODE_ROUNDING: Final = ROUND_HALF_EVEN
EPISODE_EXPONENT: Final = -12
MAX_ABS_NET_R: Final = Decimal(1_000_000)
"""Bound of one trade's (clipped) net R; a larger magnitude is refused."""
MAX_REF_LENGTH: Final = 200
MAX_TRADES: Final = 10_000_000

_SYMBOL: Final = TypeAdapter(Symbol)
_CONTEXT: Final = Context(prec=34, rounding=EPISODE_ROUNDING)
_HALF: Final = Fraction(1, 2)


class PaperOutcomeKind(StrEnum):
    """What a paper row is: a simulated paper fill or a shadow (never traded) outcome."""

    PAPER_TRADE = "PAPER_TRADE"
    HYPOTHETICAL = "HYPOTHETICAL"


def _ref(value: object, name: str) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_REF_LENGTH
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        raise ValueError(f"{name} must be a non-empty printable text without spaces")


def _exchange_ms(value: object, name: str) -> None:
    if type(value) is not int or not 0 <= value <= MAX_EXCHANGE_MS:
        raise ValueError(
            f"{name} must be an int of exchange milliseconds from 0 to {MAX_EXCHANGE_MS}"
        )


@dataclass(frozen=True, slots=True)
class PaperTrade:
    """One paper row as the evidence kernel consumes it."""

    lineage_ref: str
    source: str
    book: RiskBook
    cluster_ref: str
    """The P4 R7 correlation cluster of the symbol (the same underlying is one cluster)."""
    symbol: str
    trigger_exchange_ms: int
    """The exchange-clock milliseconds of the trigger; the hour bucket comes from it."""
    net_r: Decimal
    """Net R of the trade, already clipped by the caller."""
    kind: PaperOutcomeKind

    def __post_init__(self) -> None:
        _ref(self.lineage_ref, "lineage_ref")
        _ref(self.source, "source")
        _ref(self.cluster_ref, "cluster_ref")
        if type(self.book) is not RiskBook:
            raise ValueError("book must be a RiskBook")
        if type(self.kind) is not PaperOutcomeKind:
            raise ValueError("kind must be a PaperOutcomeKind")
        if type(self.symbol) is not str:
            raise ValueError("symbol must be text")
        try:
            _SYMBOL.validate_python(self.symbol, strict=True)
        except ValidationError as error:
            raise ValueError("symbol is not a valid exchange symbol") from error
        _exchange_ms(self.trigger_exchange_ms, "trigger_exchange_ms")
        if type(self.net_r) is not Decimal or not self.net_r.is_finite():
            raise ValueError("net_r must be a finite Decimal")
        if abs(self.net_r) > MAX_ABS_NET_R:
            raise ValueError(f"net_r magnitude must be at most {MAX_ABS_NET_R}")


@dataclass(frozen=True, slots=True)
class PaperEpisode:
    """One C10 episode: its key, its trade count and its mean net R."""

    lineage_ref: str
    source: str
    cluster_ref: str
    hour_bucket: int
    """``trigger_exchange_ms // EPISODE_BUCKET_MS`` (hour 0 starts at 1970-01-01 00:00 UTC)."""
    trade_count: int
    mean_net_r: Decimal


@dataclass(frozen=True, slots=True)
class LineageEvidence:
    """The paper evidence of one lineage in one book."""

    lineage_ref: str
    episodes: tuple[PaperEpisode, ...]
    trade_count: int
    episode_count: int
    first_exchange_ms: int
    last_exchange_ms: int
    paper_days: int
    """Whole days between the first and the last counted trade, on the exchange clock."""
    episode_values: tuple[Decimal, ...]
    """The episode means, the ``values`` argument of LE1 ``design_effect``."""
    episode_clusters: tuple[str, ...]
    """The cluster id of each episode in the same order, the ``clusters`` argument."""


@dataclass(frozen=True, slots=True)
class PaperEvidence:
    """The evidence of one book: per-lineage results ordered by lineage ref."""

    book: RiskBook
    lineages: tuple[LineageEvidence, ...]
    excluded_hypothetical: int


def episode_hour_bucket(trigger_exchange_ms: int) -> int:
    """The 1-hour UTC bucket of an exchange-clock millisecond value."""
    _exchange_ms(trigger_exchange_ms, "trigger_exchange_ms")
    return trigger_exchange_ms // EPISODE_BUCKET_MS


def paper_days_between(first_exchange_ms: int, last_exchange_ms: int) -> int:
    """Whole exchange days from first to last (the ``paper_readiness`` convention)."""
    _exchange_ms(first_exchange_ms, "first_exchange_ms")
    _exchange_ms(last_exchange_ms, "last_exchange_ms")
    if last_exchange_ms < first_exchange_ms:
        raise ValueError("the last exchange ms is before the first")
    return (last_exchange_ms - first_exchange_ms) // EXCHANGE_DAY_MS


def _mean(values: list[Decimal]) -> Decimal:
    """Exact rational mean, rounded ONCE half-even to ``EPISODE_QUANTUM``."""
    exact = sum((Fraction(value) for value in values), Fraction(0)) / len(values)
    scaled = exact / Fraction(EPISODE_QUANTUM)
    floor = scaled.numerator // scaled.denominator
    rest = scaled - floor
    # The rest in [0, 1) is replaced by a representative with the same rounding class (zero,
    # below half, exactly half, above half), so the Decimal rounding below is exact.
    if rest == 0:
        tag = Decimal(0)
    elif rest < _HALF:
        tag = Decimal("0.25")
    elif rest == _HALF:
        tag = Decimal("0.5")
    else:
        tag = Decimal("0.75")
    units = (Decimal(floor) + tag).quantize(Decimal(1), rounding=EPISODE_ROUNDING, context=_CONTEXT)
    if units == 0:
        units = Decimal(0)  # no negative zero
    return units.scaleb(EPISODE_EXPONENT, _CONTEXT)


_Key = tuple[str, int, str, str]


def build_episodes(trades: Iterable[PaperTrade], book: RiskBook) -> PaperEvidence:
    """Group the trades of ONE book into C10 episodes per lineage; see the module docstring."""
    if type(book) is not RiskBook:
        raise ValueError("book must be a RiskBook")
    rows = tuple(trades)
    if len(rows) > MAX_TRADES:
        raise ValueError(f"at most {MAX_TRADES} trades")
    excluded = 0
    groups: dict[_Key, list[Decimal]] = {}
    spans: dict[str, tuple[int, int, int]] = {}
    for row in rows:
        if type(row) is not PaperTrade:
            raise ValueError("every trade must be a PaperTrade")
        if row.book is not book:
            raise ValueError(f"books are never pooled: a {row.book} trade in a {book} request")
        if row.kind is PaperOutcomeKind.HYPOTHETICAL:
            excluded += 1
            continue
        key = (
            row.lineage_ref,
            episode_hour_bucket(row.trigger_exchange_ms),
            row.source,
            row.cluster_ref,
        )
        groups.setdefault(key, []).append(row.net_r)
        ms = row.trigger_exchange_ms
        first, last, count = spans.get(row.lineage_ref, (ms, ms, 0))
        spans[row.lineage_ref] = (min(first, ms), max(last, ms), count + 1)
    lineages: list[LineageEvidence] = []
    for lineage in sorted(spans):
        episodes = tuple(
            PaperEpisode(
                lineage_ref=lineage,
                source=source,
                cluster_ref=cluster,
                hour_bucket=hour,
                trade_count=len(values),
                mean_net_r=_mean(values),
            )
            for (owner, hour, source, cluster), values in sorted(groups.items())
            if owner == lineage
        )
        first, last, count = spans[lineage]
        lineages.append(
            LineageEvidence(
                lineage_ref=lineage,
                episodes=episodes,
                trade_count=count,
                episode_count=len(episodes),
                first_exchange_ms=first,
                last_exchange_ms=last,
                paper_days=paper_days_between(first, last),
                episode_values=tuple(episode.mean_net_r for episode in episodes),
                episode_clusters=tuple(episode.cluster_ref for episode in episodes),
            )
        )
    return PaperEvidence(book=book, lineages=tuple(lineages), excluded_hypothetical=excluded)
