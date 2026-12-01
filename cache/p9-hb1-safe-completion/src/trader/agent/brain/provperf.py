"""M§9 provider performance (ProvPerf): how each brain does, per regime, horizon, role and symbol.

"Which brain forecasts best in which market regime, how often does it abstain or take a side, how
fast does it answer, why does it fail, and is one of them demonstrably the strongest?"
``provider_performance`` answers that as a pure READ of the journal's entries: no I/O, no clock,
no settings, no journal write (AR-P-09 ``ProvPerf`` recording; master prompt M§8 and M§9). It
changes no weight and no routing: ``routing.mode`` AUTO comes later (brain plan L9) and the B8
weights stay ``ScoreBook``'s and ``WeightBook``'s.

THE ROWS. Every row comes from ``scores.scored_join``: the join ScoreBook scores (a final
DIRECTION label of a FORECASTER prediction, the parsed DECISION call that produced it and the
cycle's original pack), its exchange-time cut (a label final after ``as_of_ms`` is left out,
mutation M54) and its refusals, raised as ScoreBook raises them. Each row is put in two views of
its learning cell (``ScoreCell``: provider, model, CLI major version, role, target version,
horizon; two accounts of one provider are one voter, C12):

* REGIME: the regime bucket v0 of the symbol in the original pack,
  ``brain_targets.regime_of(z24, vol_ratio)`` (brain plan B3);
* SYMBOL: the symbol.

Per (cell, view, bucket) a ``PerfRow`` gives:

* counts: labelled rows, RESOLVED, VOID and EXCLUDED_LATE labels; FORECAST and ABSTAIN rows; the
  plan sides NONE, LONG and SHORT of the FORECAST rows. M§9's "too conservative" and "overtrades"
  are these counts and their shares; no verdict word is given;
* ``brain_scoring.cell_score`` over the rows of the slice: the mean 3-class Brier and log loss and
  those of the pack's climatology, and the paired skill ``d = BS_clim - BS`` all-time and recent
  (n_eff with the HAC factor, lcb90 and ucb90). An ABSTAIN scores as climatology (C20);
* correct and incorrect: a RESOLVED FORECAST row whose outcome is its unique top class, or not;
  the hit rate and its Wilson interval are for display only (C10). A VOID or EXCLUDED_LATE label is
  counted and is never a miss;
* ``stated_adequacy_pct``: the mean ``confidence_pct`` of the FORECAST rows. It is the brain's
  self-rated data adequacy in percentage points: never a probability, never scored, never
  compared with a hit rate (C7, BR-REF-20261026-5).

THE STRONGEST. Per (role, target version, horizon) seen, every regime bucket gets a
``Strongest``; ``min_n_eff`` is the injected ``ensemble.weights.min_n_eff`` (default 150). Naming
reads the all-time paired skill (``skill_all``) only: whether recent performance (M§9,
``skill_recent``) takes part is an open decision that this lane does not record.

* SUPERSEDED: a cell its successor replaced (C32, ``ScoreCell.successor_of``: a new model or CLI
  major version of the same provider, role, target version and horizon whose newest cycle is
  later; a tie is ordered as ScoreBook's chains, by CLI major, then model) takes no part. The
  cells and their newest cycles are ScoreBook's own (``ScoredJoin.seen``): the labelled rows and
  every FORECAST journaled by ``as_of_ms``, so a successor replaces its predecessor from its first
  FORECAST, before its first label is final. A superseded cell never shares a row with its
  successor (one call per provider per cycle), so it could neither be compared with it nor stand
  for the provider now; it is counted in ``superseded``.
* DEPARTED: a provider the user switched off, or one core holds in a lasting stop. Departure is
  read from lasting journaled facts, never from one cycle's route set: the ``providers`` of a
  cycle start record are the routes ``runtime.forecast_routes`` picked for THAT cycle, and it
  leaves an enabled provider out for short-lived reasons (the cadence, which ramps to 3600 s and
  then 1800 s after an enable or a QUOTA while a cycle starts every 15 minutes; a QUOTA or budget
  refusal; an ERROR backoff, the ``BudgetRefusedError`` of ``_eligible_state`` while the ERROR
  row's ``until_utc_ns`` lies ahead; an account operation in progress; a canary not passed yet).
  Such a provider stays current: it leads and blocks on its evidence. Two facts are lasting:

  - the user's switch, ``brain.provider.disable`` (``BrainAdminRecord``, journaled before it
    takes effect, C5; it takes the provider out of ``settings.enabled``): the provider is
    switched off when its newest PROVIDER_DISABLE is later than its newest PROVIDER_ENABLE (a
    disable and an enable at the same instant leave it current);
  - core's stop: the latest provider-level ``ProviderStateRecord`` (account None), or the latest
    row of the account in effect (``AccountBook.current``), is DISABLED, UNAVAILABLE or
    NOT_INSTALLED. ``BrainRuntime._eligible_state`` reads ``for account in (None, account_id)``
    and, when ``state.state in {DISABLED, UNAVAILABLE, NOT_INSTALLED}``, raises
    ``RuntimeRefusedError("PROVIDER_DISABLED")``, which is no backoff; ``forecast_routes`` and
    ``_prepare`` call it before every route and every call, the canary included. So the
    provider is out of every route until a human acts and a new row is journaled (a sign-in
    journals SIGNING_IN, then CHECKING, and a passed canary OK). The user's ENABLE does not
    lift it.

  Both facts are read up to the cut, inclusive. A SIGN_IN_NEEDED row is no stop, as measured in
  ``runtime.py``: ``_eligible_state`` does not refuse it; ``_state`` discards only the canary of
  the failing call's model (canaries are kept per provider, account and model, and ``_prepare``
  gives the forecaster, final and advisor groups their own configured models), so a forecaster
  canary of another model survives and ``forecast_routes`` still routes the provider; and a
  successful call journals no row, so a provider can forecast while its latest row still says
  SIGN_IN_NEEDED. QUOTA, ERROR with ``until_utc_ns``, CHECKING and SIGNING_IN stay current too.

  The rows are ProviderBook's native histories and the account is AccountBook's, both projected
  from the same entries in journal order (rebuilt from their hash links, so the order they are
  given in is not read). ``ProviderBook`` takes only the held ``BrainJournal``, so the view calls
  the projection that ``ProviderBook.rebuild`` publishes (``providers_state._project``). Entries
  that are not one chain from the genesis hash, or that either projection refuses, are refused
  (``PROVPERF_JOURNAL_BROKEN``).

  The cut is the UTC time (``at_utc_ns``) of the start record of the newest cycle whose
  boundary is before ``as_of_ms`` (``CycleStartedRecord`` or ``CycleStartedRecordV2``; different
  start records of that cycle are refused, ``PROVPERF_CYCLE_AMBIGUOUS``): a fact journaled after
  that start counts from the next cycle. The boundary cuts the starts as it cuts the calls
  (below). At an ``as_of_ms`` after a boundary, that cycle's start is read (its providers, and
  its UTC time as the cut), although the cycle engine journals the start only at the pack's
  ``as_of_exch_ms``, at or after the boundary plus ``cycle_offset_s`` (``cycle.py``). So, at an
  ``as_of_ms`` inside that window, a fact journaled before the start counts even when it came
  after ``as_of_ms``. Journaled data only, no settings key and no time window. The current
  providers (``ProvPerf.providers``) are those named by a cycle start before ``as_of_ms`` that
  have not departed (none before the first cycle). A provider the user enables again, and core
  does not hold, is current again at once: it leads on its evidence before it forecasts again.
  Of the cells no successor replaced, a cell of a departed provider is counted in ``departed``:
  never the candidate, never a rival, never blocking. Its rows stay in ``rows``.
* THE CANDIDATE: among the current cells of that regime, the one with the largest all-time paired
  skill among those whose n_eff reaches ``min_n_eff``; only when none does, the one with the
  largest skill (content order breaks a tie). A cell with a few lucky rows never stands before a
  cell with enough rows.
* RIVALS: every other current cell whose paired sample with the candidate reaches the floor: the
  effective n of the paired Brier differences on their shared (cycle, symbol) scored rows (per
  symbol, the pairs times ``brain_scoring.hac_factor`` of their time-ordered differences, as the
  skill's n_eff) is at least ``min_n_eff``. A cell below it (no shared row: a successor that came
  after it, or a provider whose calls fail; only VOID or EXCLUDED_LATE labels; a few shared rows)
  is counted in ``uncompared``: never beaten. No time window is applied: rows are all-time.
* AHEAD: an uncompared cell still blocks naming when its shared rows say it is the better one:
  the ``brain_scoring.diebold_mariano`` statistic of its paired Brier differences against the
  candidate (the skill's HAC lag) is below -1.2816. Fewer than ``brain_scoring.MIN_SERIES`` shared
  scored rows, or no variance, give no statistic: no evidence, no block. It is counted in
  ``ahead`` as well as in ``uncompared``.

The candidate is NAMED only when its n_eff reaches ``min_n_eff``, its lcb90 against the
climatology is above 0, no uncompared cell is ahead of it, and against every rival the paired
Brier difference has its one-sided 90% lower bound above 0: ``mean - 1.2816 se > 0`` with the
Newey-West se of ``brain_scoring.diebold_mariano`` (the skill's HAC lag), that is a statistic
above 1.2816. Otherwise the bucket is INSUFFICIENT_DATA (M§9: never promote a brain on a tiny
sample; the B11 regime heatmap greys it).

THE CALLS. Per (provider, model, role), over the DECISION calls of the cycles whose boundary
(exchange time, from the cycle's start record) is before ``as_of_ms``: a cycle that starts at
``as_of_ms`` has not called yet. The cut is the boundary, not the time of a call. The call
record holds UTC times only (``at_utc_ns``, its result's ``started_utc_ns`` and
``received_utc_ns``). Exchange times exist through its cycle's original pack (``as_of_exch_ms``,
at or after the boundary plus ``cycle_offset_s``) and through the ``receipt_exch_ms`` of a parsed
answer's predictions, but the view does not cut on them: every DECISION call of a cycle whose
boundary is before ``as_of_ms`` is counted as journaled, whatever the time it was dispatched or
answered, even at an ``as_of_ms`` before its cycle's start was journaled. Per group: the calls, the
answered and the parsed ones, the latency order statistics of the answered calls (integer ms,
nearest rank: min, p50, p95, max), the failures by ``BrainReason`` (``result.reason``) and core's
check refusals by theirs. A DECISION call whose cycle has no start record is refused. PROBE calls
(the canary) are health checks, not tasks: they are left out.

Ordinary v3 DATA uses its actual Core exchange receipt instead: unknown receipt
is omitted, and an observed Late answer counts from that receipt, including its
refusal reason. Its original plan/debit/START links must agree. A v3 START is
visible from its captured exchange observation; its roster reads only that
START's actual journal prefix, so a later backdated append cannot revise it.
The boundary/UTC approximation described above remains for legacy records only.

Output order is by content (cell, view, bucket; role, target version, horizon, regime; provider,
model, role): the order of the entries changes no value.

Owner document: master prompt M§8 and M§9; ARCHITECTURE AR-P-09 (``ProvPerf`` recording); the
    brain plan of 2026-10-15, task B3 (scores, regime bucket v0), B11 (the compare page: latency
    p50/p95, the regime heatmap greyed while INSUFFICIENT_DATA), section 5.4 (``routing.mode``
    AUTO later, L9), C7, C10, C12, C20 and BR-REF-20261026-5.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import TYPE_CHECKING, Final, Literal

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import JournalBrokenError
from trader.agent.brain.pool import OrdinaryCall, PoolRefusedError, original_call_plan
from trader.agent.brain.providers_state import _project
from trader.agent.brain.scores import ScoredRow, ScorePolicy, ScoreRefusedError, scored_join
from trader_domain.brain_outputs import PlanSide
from trader_domain.brain_pack import INSUFFICIENT_DATA, EvidencePack, RegimeBucket
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV3,
    BrainAdminRecord,
    CheckStatus,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    JournalEntry,
    ProviderBookState,
)
from trader_domain.brain_scoring import (
    Z_ONE_SIDED_90,
    LossPoint,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    SkillEstimate,
    brier3,
    cell_score,
    diebold_mariano,
    hac_factor,
    hac_lag,
    is_hit,
    quantised,
    wilson_interval,
)
from trader_domain.brain_targets import LabelStatus, regime_of
from trader_domain.brain_wire import BrainReason, CallOutcome, CallPurpose

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from trader_domain.brain_catalog import ProviderId, Role
    from trader_domain.brain_records import ProviderStateRecord

_CTX: Final = Context(prec=50)
"""A paired Brier loss as a Decimal in the 50-digit context of ``brain_scoring``."""
_PERCENT: Final = 100
_P50: Final = 50
_P95: Final = 95
_SWITCHES: Final = frozenset({AdminVerb.PROVIDER_ENABLE, AdminVerb.PROVIDER_DISABLE})
"""The user's switches of a provider (``brain.provider.enable`` and ``.disable``)."""
_STOPS: Final = frozenset(
    {ProviderBookState.DISABLED, ProviderBookState.UNAVAILABLE, ProviderBookState.NOT_INSTALLED}
)
"""Core's lasting stops: the provider-book states ``BrainRuntime._eligible_state`` refuses with
PROVIDER_DISABLED before every route and every call (the module docstring, DEPARTED). Defined
here: ``trader.agent`` may not import ``trader.sys`` (AR-B-10-AGENT), where ``brain_admin`` names
the same set ``_UNUSABLE_STATES``."""

type _CellOrder = tuple[str, str, str, int, int, int]
type _GroupKey = tuple[_CellOrder, str, str]
type _Pool = tuple[Role, int, int]
type _Counted = tuple[tuple[BrainReason, int], ...]
type _Histories = Mapping[tuple[ProviderId, str | None], tuple[ProviderStateRecord, ...]]


class PerfView(StrEnum):
    """How the rows of a cell are cut: by the regime bucket v0 of the pack, or by symbol."""

    REGIME = "REGIME"
    SYMBOL = "SYMBOL"


@dataclass(frozen=True, slots=True)
class PerfRow:
    """The performance of one cell on one slice (``bucket``: a regime bucket or a symbol).

    ``stated_adequacy_pct`` is the brain's self-rated data adequacy in percentage points (the mean
    ``confidence_pct`` of its FORECAST rows): never a probability (C7, BR-REF-20261026-5).
    """

    cell: ScoreCell
    view: PerfView
    bucket: str
    labelled: int
    resolved: int
    void: int
    excluded_late: int
    forecasts: int
    abstains: int
    plan_none: int
    plan_long: int
    plan_short: int
    correct: int
    incorrect: int
    hit_low: Decimal | None
    hit_high: Decimal | None
    mean_brier: Decimal | None
    mean_brier_clim: Decimal | None
    mean_log_loss: Decimal | None
    mean_log_loss_clim: Decimal | None
    skill_all: SkillEstimate
    skill_recent: SkillEstimate
    stated_adequacy_pct: Fraction | None

    @property
    def hit_rate(self) -> Fraction | None:
        """Correct over judged (RESOLVED FORECAST rows), display only (C10)."""
        judged = self.correct + self.incorrect
        return Fraction(self.correct, judged) if judged else None

    @property
    def abstain_share(self) -> Fraction | None:
        """ABSTAIN rows over labelled rows."""
        return Fraction(self.abstains, self.labelled) if self.labelled else None

    def plan_share(self, side: PlanSide) -> Fraction | None:
        """The FORECAST rows whose plan takes ``side``, over the FORECAST rows."""
        counts = {
            PlanSide.NONE: self.plan_none,
            PlanSide.LONG: self.plan_long,
            PlanSide.SHORT: self.plan_short,
        }
        return Fraction(counts[side], self.forecasts) if self.forecasts else None


@dataclass(frozen=True, slots=True)
class Strongest:
    """The strongest cell of one regime at one (role, target version, horizon), or
    INSUFFICIENT_DATA. ``candidate`` is the current cell with the largest skill (at the floor
    first), named or not; ``rivals`` counts the other current cells whose paired sample with it
    reaches the floor and ``beaten`` those whose paired difference it clears; ``uncompared``
    counts the other current cells below that paired floor and ``ahead`` those of them whose
    shared rows say they are better (each blocks naming); ``superseded`` counts the cells a
    successor replaced (C32) and ``departed`` the cells of a provider the user switched off or
    core holds in a lasting stop at the cut (the module docstring, DEPARTED)."""

    role: Role
    target_version: int
    horizon_s: int
    regime: RegimeBucket
    leader: ScoreCell | Literal["INSUFFICIENT_DATA"]
    candidate: ScoreCell | None
    n_eff: Decimal | None
    lcb90: Decimal | None
    rivals: int
    beaten: int
    uncompared: int
    ahead: int
    superseded: int
    departed: int


@dataclass(frozen=True, slots=True)
class LatencyStats:
    """Order statistics of the answered calls' ``latency_ms`` (nearest rank, integers)."""

    n: int
    min_ms: int
    p50_ms: int
    p95_ms: int
    max_ms: int


@dataclass(frozen=True, slots=True)
class CallRow:
    """The DECISION calls of one (provider, model, role)."""

    provider: ProviderId
    model_id: str
    role: Role
    calls: int
    answered: int
    parsed: int
    latency: LatencyStats | None
    failures: _Counted
    check_refusals: _Counted


type _AuditedCall = OrdinaryCall | AiCallRecordV4


@dataclass(frozen=True, slots=True)
class ProvPerf:
    """``provider_performance`` at ``as_of_ms`` (exchange time). ``providers`` are the current
    providers: those named by a cycle start record whose boundary is before ``as_of_ms`` that
    the user has not switched off, and core does not hold in a lasting stop, by the newest of
    those starts."""

    as_of_ms: int
    min_n_eff: int
    providers: tuple[ProviderId, ...]
    rows: tuple[PerfRow, ...]
    strongest: tuple[Strongest, ...]
    calls: tuple[CallRow, ...]


@dataclass(frozen=True, slots=True)
class _Member:
    row: PerfRow
    losses: tuple[LossPoint, ...]


def _cell_order(cell: ScoreCell) -> _CellOrder:
    return (
        cell.provider.value,
        cell.role.value,
        cell.model_id,
        cell.cli_major,
        cell.target_version,
        cell.horizon_s,
    )


def _pool_of(cell: ScoreCell) -> _Pool:
    return cell.role, cell.target_version, cell.horizon_s


def _pool_order(pool: _Pool) -> tuple[str, int, int]:
    return pool[0].value, pool[1], pool[2]


def _counted(reasons: Iterable[BrainReason]) -> _Counted:
    found: dict[BrainReason, int] = {}
    for reason in reasons:
        found[reason] = found.get(reason, 0) + 1
    return tuple(sorted(found.items(), key=lambda item: item[0].value))


def _hit(row: ScoredForecast) -> bool:
    return row.probs is not None and row.outcome is not None and is_hit(row.probs, row.outcome)


def _labels(rows: Sequence[ScoredForecast], status: LabelStatus) -> int:
    return sum(1 for row in rows if row.label is status)


def _perf_row(
    cell: ScoreCell,
    view: PerfView,
    bucket: str,
    items: Sequence[ScoredRow],
    *,
    as_of_ms: int,
    policy: ScorePolicy,
) -> PerfRow:
    rows = [item.row for item in items]
    score = cell_score(
        cell,
        rows,
        as_of_ms=as_of_ms,
        cadence_s=policy.cadence_s,
        half_life_days=policy.weights.half_life_days,
    )
    forecasts = [row for row in rows if row.kind is ScoreKind.FORECAST]
    judged = [row for row in forecasts if row.label is LabelStatus.RESOLVED]
    correct = sum(1 for row in judged if _hit(row))
    interval = wilson_interval(correct, len(judged))
    levels = [row.confidence_pct for row in forecasts if row.confidence_pct is not None]
    sides = [item.prediction.plan.side for item in items if item.prediction.plan is not None]
    return PerfRow(
        cell=cell,
        view=view,
        bucket=bucket,
        labelled=len(rows),
        resolved=_labels(rows, LabelStatus.RESOLVED),
        void=_labels(rows, LabelStatus.VOID),
        excluded_late=_labels(rows, LabelStatus.EXCLUDED_LATE),
        forecasts=len(forecasts),
        abstains=sum(1 for row in rows if row.kind is ScoreKind.ABSTAIN),
        plan_none=sides.count(PlanSide.NONE),
        plan_long=sides.count(PlanSide.LONG),
        plan_short=sides.count(PlanSide.SHORT),
        correct=correct,
        incorrect=len(judged) - correct,
        hit_low=None if interval is None else interval[0],
        hit_high=None if interval is None else interval[1],
        mean_brier=score.mean_brier,
        mean_brier_clim=score.mean_brier_clim,
        mean_log_loss=score.mean_log_loss,
        mean_log_loss_clim=score.mean_log_loss_clim,
        skill_all=score.skill_all,
        skill_recent=score.skill_recent,
        stated_adequacy_pct=Fraction(sum(levels), len(levels)) if levels else None,
    )


def _losses(items: Sequence[ScoredRow]) -> tuple[LossPoint, ...]:
    """The Brier loss of every scored row (an ABSTAIN as climatology, C20), for the paired test."""
    points: list[LossPoint] = []
    for item in items:
        row = item.row
        if not row.scored or row.outcome is None:
            continue
        brier = brier3(row.effective_probs, row.outcome)
        with localcontext(_CTX):
            loss = Decimal(brier.numerator) / Decimal(brier.denominator)
        points.append(LossPoint(row.cycle_ms, row.symbol, loss))
    return tuple(points)


def _clears(best: Sequence[LossPoint], rival: Sequence[LossPoint], lag: int) -> bool:
    """True when ``rival - best`` (paired Brier) has its one-sided 90% lower bound above 0."""
    test = diebold_mariano(rival, best, lag)
    return test is not None and test.stat > Z_ONE_SIDED_90


def _ahead(best: Sequence[LossPoint], rival: Sequence[LossPoint], lag: int) -> bool:
    """True when ``rival - best`` (paired Brier) has its one-sided 90% upper bound below 0 on their
    shared rows: the rival is the better one. No statistic (fewer than two shared scored rows, or
    no variance) is no evidence."""
    test = diebold_mariano(rival, best, lag)
    return test is not None and test.stat < -Z_ONE_SIDED_90


def _at(point: LossPoint) -> tuple[int, str]:
    return point.cycle_ms, point.symbol


def _paired_n_eff(best: Sequence[LossPoint], rival: Sequence[LossPoint], lag: int) -> Decimal:
    """The effective n of the paired Brier differences ``rival - best`` on their shared (cycle,
    symbol) rows, as the skill's n_eff: per symbol, the pairs times the HAC factor of their
    time-ordered differences (0 when no scored row is shared)."""
    theirs = {_at(point): point.loss for point in rival}
    series: dict[str, list[Decimal]] = {}
    with localcontext(_CTX):
        for point in sorted(best, key=_at):
            loss = theirs.get(_at(point))
            if loss is not None:
                series.setdefault(point.symbol, []).append(loss - point.loss)
        total = sum(
            (len(series[symbol]) * hac_factor(series[symbol], lag) for symbol in sorted(series)),
            Decimal(0),
        )
    return quantised(total)


def _strongest(
    pool: _Pool,
    regime: RegimeBucket,
    members: Sequence[_Member],
    *,
    superseded: int,
    departed: int,
    min_n_eff: int,
    lag: int,
) -> Strongest:
    """``members`` are the regime's current cells: no successor replaced them and their provider
    is current. ``superseded`` and ``departed`` count the others."""
    role, target_version, horizon_s = pool
    if not members:
        return Strongest(
            role=role,
            target_version=target_version,
            horizon_s=horizon_s,
            regime=regime,
            leader=INSUFFICIENT_DATA,
            candidate=None,
            n_eff=None,
            lcb90=None,
            rivals=0,
            beaten=0,
            uncompared=0,
            ahead=0,
            superseded=superseded,
            departed=departed,
        )
    ranked = sorted(
        members,
        key=lambda member: (
            member.row.skill_all.n_eff < min_n_eff,
            -member.row.skill_all.mean,
            _cell_order(member.row.cell),
        ),
    )
    best, others = ranked[0], ranked[1:]
    rivals: list[_Member] = []
    unpaired: list[_Member] = []
    for rival in others:
        at_floor = _paired_n_eff(best.losses, rival.losses, lag) >= min_n_eff
        (rivals if at_floor else unpaired).append(rival)
    beaten = sum(1 for rival in rivals if _clears(best.losses, rival.losses, lag))
    ahead = sum(1 for rival in unpaired if _ahead(best.losses, rival.losses, lag))
    skill = best.row.skill_all
    named = (
        skill.n_eff >= min_n_eff
        and skill.lcb90 is not None
        and skill.lcb90 > 0
        and beaten == len(rivals)
        and ahead == 0
    )
    return Strongest(
        role=role,
        target_version=target_version,
        horizon_s=horizon_s,
        regime=regime,
        leader=best.row.cell if named else INSUFFICIENT_DATA,
        candidate=best.row.cell,
        n_eff=skill.n_eff,
        lcb90=skill.lcb90,
        rivals=len(rivals),
        beaten=beaten,
        uncompared=len(unpaired),
        ahead=ahead,
        superseded=superseded,
        departed=departed,
    )


def _superseded(seen: Sequence[tuple[ScoreCell, int]]) -> set[_CellOrder]:
    """The cells a successor replaced (C32), among the cells ScoreBook knows at ``as_of_ms``
    with their newest cycle (``ScoredJoin.seen``: labelled rows and FORECASTs): a new model or
    CLI major version of the same provider, role, target version and horizon whose newest cycle
    is later (a tie is ordered as ScoreBook's chains: CLI major, then model)."""
    newest = {_cell_order(cell): cycle_ms for cell, cycle_ms in seen}
    cells = [cell for cell, _ in seen]

    def age(cell: ScoreCell) -> tuple[int, int, str]:
        return newest[_cell_order(cell)], cell.cli_major, cell.model_id

    return {
        _cell_order(old)
        for old in cells
        if any(new.successor_of(old) and age(new) > age(old) for new in cells)
    }


def _switched_off(provider: ProviderId, switches: Sequence[BrainAdminRecord]) -> bool:
    """True when ``provider``'s newest PROVIDER_DISABLE is later than its newest PROVIDER_ENABLE
    (a disable and an enable at the same instant leave it current)."""

    def last(verb: AdminVerb) -> int:
        return max(
            (
                switch.at_utc_ns
                for switch in switches
                if switch.provider_id is provider and switch.verb is verb
            ),
            default=-1,
        )

    return last(AdminVerb.PROVIDER_DISABLE) > last(AdminVerb.PROVIDER_ENABLE)


def _stopped(
    histories: _Histories,
    accounts: AccountBook,
    providers: Iterable[ProviderId],
    cut_utc_ns: int,
) -> frozenset[ProviderId]:
    """The ``providers`` core holds in a lasting stop at ``cut_utc_ns``: the latest provider-level
    row (account None) up to the cut, or the latest row up to the cut of the account in effect
    then (``AccountBook.current``), is in ``_STOPS``. ``histories`` are ProviderBook's native
    rows per (provider, account) in journal order; an ENABLE switch changes no row."""

    def latest(provider: ProviderId, account: str | None) -> ProviderBookState | None:
        rows = [
            row for row in histories.get((provider, account), ()) if row.at_utc_ns <= cut_utc_ns
        ]
        return rows[-1].state if rows else None

    def held(provider: ProviderId) -> bool:
        in_effect = accounts.current(provider, cut_utc_ns)
        keys: tuple[str | None, ...] = (
            (None,) if in_effect is None else (None, in_effect.account_id)
        )
        return any(latest(provider, key) in _STOPS for key in keys)

    return frozenset(provider for provider in providers if held(provider))


def _chained(entries: Sequence[JournalEntry]) -> tuple[JournalEntry, ...]:
    """The entries in journal order: from the genesis hash, each after the entry whose
    ``record_hash`` it names as its ``prev_hash``. The order they are given in is not read, and
    the same entry given twice is one entry.

    Raises:
        ScoreRefusedError: two different entries name the same ``prev_hash``, or an entry is not
            linked to the genesis hash (``PROVPERF_JOURNAL_BROKEN``).
    """
    following: dict[str, JournalEntry] = {}
    for entry in entries:
        if following.setdefault(entry.prev_hash, entry) != entry:
            raise ScoreRefusedError("PROVPERF_JOURNAL_BROKEN")
    chained: list[JournalEntry] = []
    tip = GENESIS_HASH
    while tip in following and len(chained) < len(following):
        chained.append(following[tip])
        tip = chained[-1].record_hash
    if len(chained) != len(following):
        raise ScoreRefusedError("PROVPERF_JOURNAL_BROKEN")
    return tuple(chained)


def _roster(
    entries: tuple[JournalEntry, ...], as_of_ms: int
) -> tuple[tuple[ProviderId, ...], frozenset[ProviderId]]:
    """(current, departed) providers at the newest cycle start whose boundary is before
    ``as_of_ms``: the providers named by a start up to then, and those of them that, by that
    start's ``at_utc_ns``, the user switched off (``brain.provider.disable``, not re-enabled) or
    core holds in a lasting stop (``_stopped``). A provider a cycle start leaves out is not
    departed: a start names that cycle's routes only. None before the first cycle. ``entries``
    are in journal order (``_chained``).

    Raises:
        ScoreRefusedError: ProviderBook's or AccountBook's projection refuses the entries
            (``PROVPERF_JOURNAL_BROKEN``), or the start records of the newest cycle differ
            (``PROVPERF_CYCLE_AMBIGUOUS``).
    """
    try:
        histories = _project(entries)
        accounts = AccountBook(entries)
    except JournalBrokenError:
        raise ScoreRefusedError("PROVPERF_JOURNAL_BROKEN") from None
    starts = [
        (index, entry.record)
        for index, entry in enumerate(entries)
        if isinstance(
            entry.record, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)
        )
        and (
            entry.record.started.exchange_ms is not None
            and entry.record.started.exchange_ms <= as_of_ms
            if isinstance(entry.record, CycleStartedRecordV3)
            else entry.record.boundary_exch_ms < as_of_ms
        )
    ]
    if not starts:
        return (), frozenset()
    start_index, newest = max(starts, key=lambda item: item[1].boundary_exch_ms)
    if any(
        start != newest for _, start in starts if start.boundary_exch_ms == newest.boundary_exch_ms
    ):
        raise ScoreRefusedError("PROVPERF_CYCLE_AMBIGUOUS")
    # A timed START names its actual durable prefix. Later backdated appends
    # cannot revise the roster that was available when that cycle opened.
    source = entries[:start_index] if isinstance(newest, CycleStartedRecordV3) else entries
    if isinstance(newest, CycleStartedRecordV3):
        try:
            histories = _project(source)
            accounts = AccountBook(source)
        except JournalBrokenError:
            raise ScoreRefusedError("PROVPERF_JOURNAL_BROKEN") from None
    switches = [
        entry.record
        for entry in source
        if isinstance(entry.record, BrainAdminRecord)
        and entry.record.verb in _SWITCHES
        and entry.record.at_utc_ns <= newest.at_utc_ns
    ]
    named = {provider for _, start in starts for provider in start.providers}
    stopped = _stopped(histories, accounts, named, newest.at_utc_ns)
    departed = frozenset(
        provider for provider in named if _switched_off(provider, switches) or provider in stopped
    )
    current = tuple(sorted(named - departed, key=lambda provider: provider.value))
    return current, departed


def _groups(rows: Sequence[ScoredRow]) -> dict[_GroupKey, list[ScoredRow]]:
    groups: dict[_GroupKey, list[ScoredRow]] = {}
    for item in rows:
        regime = regime_of(item.stats.z24, item.stats.vol_ratio)
        order = _cell_order(item.cell)
        groups.setdefault((order, PerfView.REGIME.value, regime.value), []).append(item)
        groups.setdefault((order, PerfView.SYMBOL.value, item.row.symbol), []).append(item)
    return groups


def _leaders(
    members: Sequence[_Member],
    policy: ScorePolicy,
    replaced: set[_CellOrder],
    departed: frozenset[ProviderId],
) -> tuple[Strongest, ...]:
    """Every regime bucket of every (role, target version, horizon) that has a REGIME row."""
    pools = sorted({_pool_of(member.row.cell) for member in members}, key=_pool_order)
    leaders: list[Strongest] = []
    for pool in pools:
        in_pool = [member for member in members if _pool_of(member.row.cell) == pool]
        for regime in sorted(RegimeBucket, key=lambda bucket: bucket.value):
            here = [member for member in in_pool if member.row.bucket == regime.value]
            kept = [member for member in here if _cell_order(member.row.cell) not in replaced]
            current = [member for member in kept if member.row.cell.provider not in departed]
            leaders.append(
                _strongest(
                    pool,
                    regime,
                    current,
                    superseded=len(here) - len(kept),
                    departed=len(kept) - len(current),
                    min_n_eff=policy.weights.min_n_eff,
                    lag=hac_lag(pool[2], policy.cadence_s),
                )
            )
    return tuple(leaders)


def _latency(values: Sequence[int]) -> LatencyStats | None:
    if not values:
        return None
    ordered = sorted(values)

    def rank(percent: int) -> int:
        return ordered[-(-percent * len(ordered) // _PERCENT) - 1]

    return LatencyStats(
        n=len(ordered),
        min_ms=ordered[0],
        p50_ms=rank(_P50),
        p95_ms=rank(_P95),
        max_ms=ordered[-1],
    )


def _call_row(calls: Sequence[_AuditedCall]) -> CallRow:
    first = calls[0]
    ordinary = [call for call in calls if not isinstance(call, AiCallRecordV4)]
    answered = [call for call in ordinary if call.result.outcome is CallOutcome.OK]
    return CallRow(
        provider=first.dispatch.provider_id
        if isinstance(first, AiCallRecordV4)
        else first.result.provider_id,
        model_id=first.dispatch.model_id
        if isinstance(first, AiCallRecordV4)
        else first.result.model,
        role=first.dispatch.role if isinstance(first, AiCallRecordV4) else first.role,
        calls=len(calls),
        answered=len(answered),
        parsed=sum(1 for call in ordinary if call.check is CheckStatus.PARSED),
        latency=_latency([call.result.latency_ms for call in answered]),
        failures=_counted(
            call.result.reason for call in ordinary if call.result.reason is not None
        ),
        check_refusals=_counted(
            call.check_reason for call in calls if call.check_reason is not None
        ),
    )


def _boundaries(entries: Sequence[JournalEntry]) -> dict[str, int]:
    """The boundary (exchange ms) of every started cycle; a cycle id is the id of its boundary."""
    return {
        entry.record.cycle_id: entry.record.boundary_exch_ms
        for entry in entries
        if isinstance(
            entry.record, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)
        )
    }


def _audited_calls(
    calls: Sequence[OrdinaryCall],
    entries: Sequence[JournalEntry],
    by_hash: Mapping[str, tuple[int, JournalEntry]],
) -> list[_AuditedCall]:
    audited: list[_AuditedCall] = list(calls)
    seen = {call.request_id for call in calls}
    for index, entry in enumerate(entries):
        refusal = entry.record
        if not isinstance(refusal, AiCallRecordV4) or not isinstance(
            refusal.dispatch, (AiDispatchRecord, AiDispatchRecordV3)
        ):
            continue
        dispatch = by_hash.get(refusal.dispatch_record_hash)
        if (
            refusal.request_id in seen
            or dispatch is None
            or dispatch[0] >= index
            or dispatch[1].record != refusal.dispatch
        ):
            raise ScoreRefusedError("PROVPERF_CALL_BINDING_REFUSED")
        seen.add(refusal.request_id)
        audited.append(refusal)
    return audited


def _call_rows(
    calls: Sequence[OrdinaryCall], entries: Sequence[JournalEntry], as_of_ms: int
) -> tuple[CallRow, ...]:
    boundaries = _boundaries(entries)
    by_hash = {entry.record_hash: (index, entry) for index, entry in enumerate(entries)}
    positions = {
        entry.record.request_id: index
        for index, entry in enumerate(entries)
        if isinstance(entry.record, (AiCallRecord, AiCallRecordV3, AiCallRecordV4))
    }
    audited = _audited_calls(calls, entries, by_hash)
    groups: dict[tuple[str, str, str], list[_AuditedCall]] = {}
    for call in audited:
        facts = call.dispatch if isinstance(call, AiCallRecordV4) else call
        if facts.purpose is not CallPurpose.DECISION:
            continue
        boundary = boundaries.get(facts.cycle_id)
        if boundary is None:
            raise ScoreRefusedError("PROVPERF_CYCLE_UNAVAILABLE")
        if isinstance(call, AiCallRecordV3) or (
            isinstance(call, AiCallRecordV4) and isinstance(call.dispatch, AiDispatchRecordV3)
        ):
            dispatch = by_hash.get(call.dispatch_record_hash)
            if dispatch is None or not isinstance(dispatch[1].record, AiDispatchRecordV3):
                raise ScoreRefusedError("PROVPERF_CALL_BINDING_REFUSED")
            planned = by_hash.get(dispatch[1].record.planned_record_hash)
            completed = positions.get(call.request_id)
            if planned is None or completed is None or not planned[0] < dispatch[0] < completed:
                raise ScoreRefusedError("PROVPERF_CALL_BINDING_REFUSED")
            try:
                plan = original_call_plan(call, dispatch[1], planned[1])
            except PoolRefusedError:
                raise ScoreRefusedError("PROVPERF_CALL_BINDING_REFUSED") from None
            start = by_hash.get(plan.started_record_hash)
            if (
                start is None
                or not isinstance(start[1].record, CycleStartedRecordV3)
                or start[0] >= planned[0]
                or (start[1].record.cycle_id, start[1].record.pack_sha256, start[1].record.pack_ref)
                != (facts.cycle_id, facts.pack_sha256, facts.pack_ref)
            ):
                raise ScoreRefusedError("PROVPERF_CALL_BINDING_REFUSED")
        if isinstance(call, (AiCallRecordV3, AiCallRecordV4)):
            # A Core refusal is call DATA only, never an answer/latency estimate.
            # Unknown receipt never borrows the legacy cycle-boundary estimate.
            if call.received.exchange_ms is None or call.received.exchange_ms > as_of_ms:
                continue
        elif boundary >= as_of_ms:
            continue
        key = (
            (call.dispatch.provider_id.value, call.dispatch.model_id, call.dispatch.role.value)
            if isinstance(call, AiCallRecordV4)
            else (call.result.provider_id.value, call.result.model, call.role.value)
        )
        groups.setdefault(key, []).append(call)
    return tuple(_call_row(groups[key]) for key in sorted(groups))


def provider_performance(
    entries: Sequence[JournalEntry],
    *,
    load_pack: Callable[[str], EvidencePack | None],
    as_of_ms: int,
    policy: ScorePolicy,
) -> ProvPerf:
    """The provider performance of the journal's ``entries`` at ``as_of_ms`` (exchange time).

    Raises:
        ScoreRefusedError: the policy is not a ``ScorePolicy``, ScoreBook's join refuses (the
            same code), the entries are not one hash chain from the genesis hash or
            ProviderBook's or AccountBook's projection refuses them (``PROVPERF_JOURNAL_BROKEN``),
            the start records of the newest cycle before ``as_of_ms`` differ
            (``PROVPERF_CYCLE_AMBIGUOUS``), or a DECISION call's cycle has no start record
            (``PROVPERF_CYCLE_UNAVAILABLE``).
        ValueError: a domain rule refuses a row (for example a (cycle, symbol) twice in a cell).
    """
    if type(policy) is not ScorePolicy:
        raise ScoreRefusedError("SCORE_POLICY_REQUIRED")
    joined = scored_join(entries, load_pack=load_pack, as_of_ms=as_of_ms)
    chained = _chained(entries)
    providers, departed = _roster(chained, as_of_ms)
    groups = _groups(joined.rows)
    rows: list[PerfRow] = []
    members: list[_Member] = []
    for key in sorted(groups):
        items = groups[key]
        row = _perf_row(
            items[0].cell, PerfView(key[1]), key[2], items, as_of_ms=as_of_ms, policy=policy
        )
        rows.append(row)
        if row.view is PerfView.REGIME:
            members.append(_Member(row, _losses(items)))
    return ProvPerf(
        as_of_ms=as_of_ms,
        min_n_eff=policy.weights.min_n_eff,
        providers=providers,
        rows=tuple(rows),
        strongest=_leaders(members, policy, _superseded(joined.seen), departed),
        calls=_call_rows(joined.calls, chained, as_of_ms),
    )
