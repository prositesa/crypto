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
  ``MAX_ABS_NET_R`` so an unclipped or corrupt value is refused rather than averaged, and by the
  ``exchange_models`` number bounds (at most ``DECIMAL_MAX_DIGITS`` digits and an adjusted
  exponent within ``+/-DECIMAL_MAX_EXPONENT``, zero included, the ``exchange_models.to_decimal``
  check), so the exact rational the mean builds (``Fraction(net_r)``, whose denominator is
  ``10**-exponent``) stays small: ``1E-999999999`` is refused, never averaged.
* Zero is bounded too, deliberately. A zero net R of a fine exponent (``0E-31``) is refused, as
  the domain-wide ``exchange_models.to_decimal`` refuses it (its adjusted-exponent check has no
  zero exemption); ``0E-12`` (the episode quantum) and ``0E-30`` are accepted. This departs on
  purpose from ``fill_calibration._decimal``, which exempts zero from its exponent bound: the
  evidence kernel keeps the one domain number contract for every net R, zero included.
* At most ``MAX_TRADES`` rows are read: the limit is enforced while the iterable is consumed
  (at most ``MAX_TRADES + 1`` rows are pulled), never after materialising it.
* The episode value is the Decimal mean of its trades' net R: the sum and the division are exact
  rationals, rounded ONCE to ``EPISODE_QUANTUM`` (1E-12, exponent -12 always) with
  ``EPISODE_ROUNDING`` (ROUND_HALF_EVEN), the output quantum and rounding of LE1.
* The result does not depend on the input order.
* R and counts only: no USD and no equity field.

The records carry their own invariants. ``PaperEpisode`` holds 1 to ``MAX_TRADES`` trades, an
hour bucket on the exchange clock and a mean of exponent -12. ``LineageEvidence`` holds a
non-empty tuple of its own episodes, each key once and in key order; its counts are those of the
episodes; its exchange span starts in the first and ends in the last episode hour
(``first_exchange_ms // EPISODE_BUCKET_MS == min(hour_bucket)``, the same for the last and the
max); ``paper_days == paper_days_between(first, last)``; ``episode_values`` and
``episode_clusters`` are tuples that follow the episodes ITEM BY ITEM in exact representation:
each value is exactly a ``Decimal`` with the sign, digits and exponent (``as_tuple``) of its
episode mean, and each cluster is exactly a ``str`` equal to its episode cluster. An equal number
is not the same representation (lesson 58): a float ``2.0``, a ``Decimal(2)`` of exponent 0 and a
str subclass compare equal and are refused. ``PaperEvidence`` holds exactly a ``RiskBook``, a
tuple of exact ``LineageEvidence`` in strictly increasing ``lineage_ref`` order (``build_episodes``
sorts them, so each lineage appears once) and an ``excluded_hypothetical`` int from 0 to
``MAX_TRADES`` (never a bool). Its own check reads each lineage's ref only; every other lineage
invariant is that lineage's own constructor's, so the check stays linear in the lineages. A record
that breaks one cannot be constructed, and a consumer can check a record forged after its
constructor with ``LineageEvidence.__post_init__`` and ``PaperEvidence.__post_init__`` (the
PaperGate re-runs both: the evidence and the lineage it judges).

Debt (stated, not hidden): the result has NO ``n_eff`` field and no e-process input. n_eff
(Kish / DEFF / HAC) and the e-process come from the LE1 ``learn_stats`` kernel, which is not on
this base. To feed its ``design_effect(values, clusters)`` each lineage carries
``episode_values`` and ``episode_clusters``: the episode means and their correlation-cluster ids
in matching order.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, Symbol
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
MAX_HOUR_BUCKET: Final = MAX_EXCHANGE_MS // EPISODE_BUCKET_MS
"""The hour bucket of the largest exchange millisecond value."""

_SYMBOL: Final = TypeAdapter(Symbol)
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


def _check_net_r(value: object) -> None:
    """A finite Decimal inside the ``exchange_models`` number bounds and ``MAX_ABS_NET_R``.

    The adjusted-exponent bound applies to zero as well, as in ``exchange_models.to_decimal``:
    a zero of a fine exponent such as ``0E-31`` is refused. This is a deliberate difference from
    ``fill_calibration._decimal``, which exempts zero from that bound (module docstring).
    """
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("net_r must be a finite Decimal")
    # The adjusted exponent first: it is O(1), and it refuses 1E-999999999 before anything
    # (here or in _mean) builds its digits or its exact rational.
    if abs(value.adjusted()) > DECIMAL_MAX_EXPONENT:
        raise ValueError(f"net_r must have an adjusted exponent within +/-{DECIMAL_MAX_EXPONENT}")
    if len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS:
        raise ValueError(f"net_r must have at most {DECIMAL_MAX_DIGITS} digits")
    # copy_abs is exact; abs() would round in the caller's ambient decimal context.
    if value.copy_abs() > MAX_ABS_NET_R:
        raise ValueError(f"net_r magnitude must be at most {MAX_ABS_NET_R}")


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
        _check_net_r(self.net_r)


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

    def __post_init__(self) -> None:
        _ref(self.lineage_ref, "lineage_ref")
        _ref(self.source, "source")
        _ref(self.cluster_ref, "cluster_ref")
        if type(self.hour_bucket) is not int or not 0 <= self.hour_bucket <= MAX_HOUR_BUCKET:
            raise ValueError(f"hour_bucket must be an int from 0 to {MAX_HOUR_BUCKET}")
        if type(self.trade_count) is not int or not 1 <= self.trade_count <= MAX_TRADES:
            raise ValueError(f"an episode holds from 1 to {MAX_TRADES} trades")
        mean = self.mean_net_r
        if (
            type(mean) is not Decimal
            or not mean.is_finite()
            or mean.as_tuple().exponent != EPISODE_EXPONENT
            or mean.copy_abs() > MAX_ABS_NET_R
        ):
            raise ValueError("mean_net_r must be a Decimal of exponent -12 within MAX_ABS_NET_R")


def _check_episodes(lineage_ref: str, episodes: object) -> tuple[PaperEpisode, ...]:
    """A non-empty tuple of the lineage's own valid episodes, each key once, in key order.

    The empty check is the first fence of an empty lineage; ``_check_span`` holds the second."""
    if type(episodes) is not tuple or not episodes:
        raise ValueError("a lineage holds a non-empty tuple of its episodes")
    for episode in episodes:
        if type(episode) is not PaperEpisode:
            raise ValueError("every episode must be a PaperEpisode")
        # Checked again: an episode changed after its own constructor is refused here too.
        PaperEpisode.__post_init__(episode)
        if episode.lineage_ref != lineage_ref:
            raise ValueError("an episode of another lineage is in this lineage")
    keys = [(episode.hour_bucket, episode.source, episode.cluster_ref) for episode in episodes]
    if any(earlier >= later for earlier, later in pairwise(keys)):
        raise ValueError("the episodes are ordered by hour, source and cluster, each key once")
    return episodes


def _check_span(
    first_exchange_ms: int, last_exchange_ms: int, paper_days: object, hours: list[int]
) -> None:
    """The exchange span starts in the first and ends in the last episode hour, and
    ``paper_days`` are its whole exchange days.

    ``hours`` is not empty: ``_check_episodes`` refuses an empty lineage first. ``min`` and
    ``max`` are the second fence: an empty list that reached them is refused with their own
    ValueError, so through ``LineageEvidence`` a mutant without the first fence is told apart by
    the refusal text only (tests/unit/domain/test_paper_evidence.py)."""
    days = paper_days_between(first_exchange_ms, last_exchange_ms)
    if first_exchange_ms // EPISODE_BUCKET_MS != min(hours):
        raise ValueError("the exchange span must start in the first episode hour")
    if last_exchange_ms // EPISODE_BUCKET_MS != max(hours):
        raise ValueError("the exchange span must end in the last episode hour")
    if type(paper_days) is not int or paper_days != days:
        raise ValueError("paper_days must be the whole exchange days of the span")


@dataclass(frozen=True, slots=True)
class LineageEvidence:
    """The paper evidence of one lineage in one book (its invariants: the module docstring)."""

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

    def __post_init__(self) -> None:
        _ref(self.lineage_ref, "lineage_ref")
        episodes = _check_episodes(self.lineage_ref, self.episodes)
        trades = sum(episode.trade_count for episode in episodes)
        if type(self.trade_count) is not int or self.trade_count != trades:
            raise ValueError("trade_count must be the sum of the episode trade counts")
        if type(self.episode_count) is not int or self.episode_count != len(episodes):
            raise ValueError("episode_count must be the number of episodes")
        hours = [episode.hour_bucket for episode in episodes]
        _check_span(self.first_exchange_ms, self.last_exchange_ms, self.paper_days, hours)
        values, clusters = self.episode_values, self.episode_clusters
        if type(values) is not tuple or len(values) != len(episodes):
            raise ValueError("episode_values must be the episode means in episode order")
        # strict=False is safe: the lengths are equal (checked just above).
        for value, episode in zip(values, episodes, strict=False):
            # Lesson 58: an equal number is not the same representation (2.0, Decimal(2)).
            if type(value) is not Decimal or value.as_tuple() != episode.mean_net_r.as_tuple():
                raise ValueError("episode_values must be the episode means in episode order")
        if type(clusters) is not tuple or len(clusters) != len(episodes):
            raise ValueError("episode_clusters must be the episode clusters in episode order")
        for cluster, episode in zip(clusters, episodes, strict=False):
            if type(cluster) is not str or cluster != episode.cluster_ref:
                raise ValueError("episode_clusters must be the episode clusters in episode order")


@dataclass(frozen=True, slots=True)
class PaperEvidence:
    """The evidence of one book: per-lineage results ordered by lineage ref (its invariants: the
    module docstring)."""

    book: RiskBook
    lineages: tuple[LineageEvidence, ...]
    excluded_hypothetical: int

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook:
            raise ValueError("book must be a RiskBook")
        lineages = self.lineages
        if type(lineages) is not tuple or any(
            type(lineage) is not LineageEvidence for lineage in lineages
        ):
            raise ValueError("lineages must be a tuple of LineageEvidence")
        for lineage in lineages:
            # Before the order check: a ref forged after its constructor is refused, not compared.
            _ref(lineage.lineage_ref, "evidence lineage_ref")
        refs = [lineage.lineage_ref for lineage in lineages]
        if any(earlier >= later for earlier, later in pairwise(refs)):
            raise ValueError("lineages are ordered by lineage_ref, each lineage once")
        excluded = self.excluded_hypothetical
        if type(excluded) is not int or not 0 <= excluded <= MAX_TRADES:
            raise ValueError(f"excluded_hypothetical must be an int from 0 to {MAX_TRADES}")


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
    """Exact rational mean, rounded ONCE half-even to ``EPISODE_QUANTUM``.

    The rounding is done on integers from the exact Fraction, so the result never depends on
    the caller's ambient decimal context (its precision or rounding mode).
    """
    exact = sum((Fraction(value) for value in values), Fraction(0)) / len(values)
    scaled = exact / Fraction(EPISODE_QUANTUM)
    floor = scaled.numerator // scaled.denominator
    rest = scaled - floor
    round_up = rest > _HALF or (rest == _HALF and floor % 2 == 1)  # half-even
    units = floor + 1 if round_up else floor
    # Built from its integer digits: exact, no context, and never a negative zero.
    digits = tuple(int(digit) for digit in str(abs(units)))
    return Decimal((0 if units >= 0 else 1, digits, EPISODE_EXPONENT))


_Key = tuple[int, str, str]
"""An episode key inside one lineage: (hour bucket, source, cluster)."""


def build_episodes(trades: Iterable[PaperTrade], book: RiskBook) -> PaperEvidence:
    """Group the trades of ONE book into C10 episodes per lineage; see the module docstring."""
    if type(book) is not RiskBook:
        raise ValueError("book must be a RiskBook")
    excluded = 0
    groups: dict[str, dict[_Key, list[Decimal]]] = {}
    spans: dict[str, tuple[int, int, int]] = {}
    # The limit is enforced while the iterable is consumed: the row after the MAX_TRADES-th is
    # refused as soon as it is pulled, and nothing is materialised before the check.
    for index, row in enumerate(trades):
        if index >= MAX_TRADES:
            raise ValueError(f"at most {MAX_TRADES} trades")
        if type(row) is not PaperTrade:
            raise ValueError("every trade must be a PaperTrade")
        if row.book is not book:
            raise ValueError(f"books are never pooled: a {row.book} trade in a {book} request")
        if row.kind is PaperOutcomeKind.HYPOTHETICAL:
            excluded += 1
            continue
        key = (episode_hour_bucket(row.trigger_exchange_ms), row.source, row.cluster_ref)
        groups.setdefault(row.lineage_ref, {}).setdefault(key, []).append(row.net_r)
        ms = row.trigger_exchange_ms
        first, last, count = spans.get(row.lineage_ref, (ms, ms, 0))
        spans[row.lineage_ref] = (min(first, ms), max(last, ms), count + 1)
    lineages: list[LineageEvidence] = []
    # One pass: every lineage sorts only its own groups, each group exactly once.
    for lineage in sorted(groups):
        episodes = tuple(
            PaperEpisode(
                lineage_ref=lineage,
                source=source,
                cluster_ref=cluster,
                hour_bucket=hour,
                trade_count=len(values),
                mean_net_r=_mean(values),
            )
            for (hour, source, cluster), values in sorted(groups[lineage].items())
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
