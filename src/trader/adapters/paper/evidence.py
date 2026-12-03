"""BT21's bounded, fresh read view over original LE4 PAPER observations.

The Core PaperObservationReader rechecks the exact current PaperRepository cut
on every call. This consumer imports only its L0 DTO, never a Store/Core reader
or writer. Episodes are temporary projections through the original kernel;
LE1 owns clipping and all dependence arithmetic. BASE R is never a 2x-STRESS
return, an e-process input or real-money authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Literal, Protocol

from trader_domain.clock import NS_PER_MS
from trader_domain.lab_report_numeric import statistical_values
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_records import TrainingOrigin
from trader_domain.learn_stats import design_effect, hac_factor, n_eff, native_decimal, winsor
from trader_domain.paper_evidence import (
    MAX_ABS_NET_R,
    LineageEvidence,
    PaperOutcomeKind,
    PaperTrade,
    build_episodes,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from trader_domain.learn_observations import PaperObservation, PaperObservationPage


class EvidenceReason(StrEnum):
    MANUAL = "MANUAL"
    HYPOTHETICAL = "HYPOTHETICAL"
    UNKNOWN = "UNKNOWN"
    INCOMPLETE = "INCOMPLETE"
    QUALITY_FLAGS = "QUALITY_FLAGS"
    SOURCE_EXCLUDED = "SOURCE_EXCLUDED"
    MISSING_LINEAGE = "MISSING_LINEAGE"
    MISSING_NET_R = "MISSING_NET_R"
    FUTURE_CORE_RECORD = "FUTURE_CORE_RECORD"
    INVALID_EPISODE_INPUT = "INVALID_EPISODE_INPUT"
    DEPENDENCE_UNAVAILABLE = "DEPENDENCE_UNAVAILABLE"
    HAC_UNAVAILABLE = "HAC_UNAVAILABLE"
    MISSING_STRESS_2X = "MISSING_STRESS_2X"
    BOUNDED_READER_WINDOW = "BOUNDED_READER_WINDOW"
    END_OF_CUT = "END_OF_CUT"
    PAGE_LIMIT_REACHED = "PAGE_LIMIT_REACHED"
    ROW_LIMIT_REACHED = "ROW_LIMIT_REACHED"
    OUTSIDE_CORE_WINDOW = "OUTSIDE_CORE_WINDOW"


@dataclass(frozen=True, slots=True)
class EvidenceClipPolicy:
    """Actual LE1 clip bounds and overlap lag fact; no guessed defaults."""

    lower_r: Decimal
    upper_r: Decimal
    hac_lags: int | None

    def __post_init__(self) -> None:
        lower, upper = native_decimal(self.lower_r), native_decimal(self.upper_r)
        if not -MAX_ABS_NET_R <= lower < upper <= MAX_ABS_NET_R:
            raise ValueError("explicit clip bounds must fit the original episode kernel")
        if self.hac_lags is not None and (type(self.hac_lags) is not int or self.hac_lags < 0):
            raise ValueError("actual nonnegative overlap lag or explicit unknown required")


class PaperObservationSource(Protocol):
    """Bind the genuine fresh reader, including its current PAPER cut recheck.

    A pooled stored quality snapshot does not satisfy this source contract.
    Raw cursor/highwater metadata belongs to the original reader. Exhausting
    that training-table cut is not a broader PAPER-history attestation.
    The SAME absolute deadline_ns must bound original SQLite SQL, row decoding
    and current PAPER-cut rechecks through the original connection's clock and
    snapshot/read_budget context. An outer callback alone does not bound I/O.
    """

    def paper_observations_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage: ...


@dataclass(frozen=True, slots=True)
class EvidenceExclusion:
    observation: PaperObservation
    reason: EvidenceReason
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class PaperLineageReport:
    lineage_ref: str
    source: TrainingOrigin
    book: RiskBook
    cost_model_version: str
    observations: tuple[PaperObservation, ...]
    evidence: LineageEvidence
    design_effect: Decimal | None
    hac_factor: Decimal | None
    n_eff: Decimal | None
    n_eff_reason: EvidenceReason | None
    e_value: None
    eprocess_reason: EvidenceReason


@dataclass(frozen=True, slots=True)
class PaperEvidenceReport:
    as_of_ns: int
    after_id: str
    limit: int
    returned_rows: int
    duplicate_rows: int
    groups: tuple[PaperLineageReport, ...]
    exclusions: tuple[EvidenceExclusion, ...]
    training_audit_highwater: int | None
    pages: int
    scanned_rows: int
    next_cursor: str
    has_more: bool
    max_pages: int
    max_rows: int
    scan_complete: bool
    from_utc_ns: int | None
    through_utc_ns: int | None
    coverage_scope: Literal["TRAINING_OBSERVATION_CUT"] = "TRAINING_OBSERVATION_CUT"
    complete_history: None = None
    coverage_reason: EvidenceReason = EvidenceReason.BOUNDED_READER_WINDOW


def _excluded(
    row: PaperObservation,
    as_of_ns: int,
    from_utc_ns: int | None,
    through_utc_ns: int | None,
) -> EvidenceReason | None:
    rules = (
        (
            (from_utc_ns is not None and row.recorded_ns <= from_utc_ns)
            or (through_utc_ns is not None and row.recorded_ns > through_utc_ns),
            EvidenceReason.OUTSIDE_CORE_WINDOW,
        ),
        (row.origin is TrainingOrigin.MANUAL, EvidenceReason.MANUAL),
        (
            "HYPOTHETICAL" in row.quality_flags or "HYPOTHETICAL" in row.exclusions,
            EvidenceReason.HYPOTHETICAL,
        ),
        (row.quality is PaperResultQuality.UNKNOWN, EvidenceReason.UNKNOWN),
        (row.quality is PaperResultQuality.INCOMPLETE, EvidenceReason.INCOMPLETE),
        (bool(row.exclusions), EvidenceReason.SOURCE_EXCLUDED),
        (bool(row.quality_flags), EvidenceReason.QUALITY_FLAGS),
        (
            row.recorded_ns > as_of_ns or row.closed_utc_ns > as_of_ns,
            EvidenceReason.FUTURE_CORE_RECORD,
        ),
        (row.lineage_id is None, EvidenceReason.MISSING_LINEAGE),
        (row.net_r_exact is None, EvidenceReason.MISSING_NET_R),
    )
    return next((reason for applies, reason in rules if applies), None)


type _GroupKey = tuple[str, TrainingOrigin, str]


@dataclass(frozen=True, slots=True)
class _Scan:
    observations: tuple[PaperObservation, ...]
    training_audit_highwater: int | None
    pages: int
    scanned_rows: int
    next_cursor: str
    has_more: bool
    complete: bool
    reason: EvidenceReason


def _checkpoint(check: Callable[[], None] | None) -> None:
    if check is not None:
        check()


def _checked[T](items: Iterable[T], check: Callable[[], None] | None) -> Iterator[T]:
    for item in items:
        _checkpoint(check)
        yield item
        _checkpoint(check)


def _check_page(
    page: PaperObservationPage,
    cursor: str,
    as_of_ns: int,
    highwater: int | None,
    limit: int,
    check: Callable[[], None] | None,
) -> None:
    if page.as_of_ns != as_of_ns or (
        highwater is not None and page.training_audit_highwater != highwater
    ):
        raise ValueError("original training observation cut changed during scan")
    if page.scanned_count > limit or len(page.observations) > page.scanned_count:
        raise ValueError("source exceeded the requested original raw reader window")
    if page.scanned_count == 0:
        if page.has_more or page.next_cursor != cursor:
            raise ValueError("empty original raw page cannot claim cursor progress")
    elif page.next_cursor <= cursor:
        raise ValueError("original raw cursor must advance after scanned rows")
    for row in _checked(page.observations, check):
        if not cursor < row.example_id <= page.next_cursor:
            raise ValueError("observation lies outside its original raw cursor range")


def _check_core_window(from_utc_ns: int | None, through_utc_ns: int | None, as_of_ns: int) -> None:
    for bound in (from_utc_ns, through_utc_ns):
        if bound is not None and (type(bound) is not int or not 0 <= bound <= INT64_MAX):
            raise ValueError("original Core UTC window bounds required")
    if (through_utc_ns is not None and through_utc_ns > as_of_ns) or (
        from_utc_ns is not None and through_utc_ns is not None and from_utc_ns > through_utc_ns
    ):
        raise ValueError("original Core UTC window exceeds its actual as-of cut")


class PaperEvidenceView:
    def __init__(
        self,
        reader: PaperObservationSource,
        clip_policy: EvidenceClipPolicy,
        *,
        max_pages: int,
        max_rows: int,
    ) -> None:
        if any(type(value) is not int or value <= 0 for value in (max_pages, max_rows)):
            raise ValueError("explicit positive raw-page and raw-row scan bounds required")
        self._reader, self._policy = reader, clip_policy
        self._max_pages, self._max_rows = max_pages, max_rows

    def _scan(
        self,
        *,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str,
        limit: int,
        check: Callable[[], None] | None,
    ) -> _Scan:
        cursor = after_id
        highwater: int | None = None
        pages, scanned = 0, 0
        observations: list[PaperObservation] = []
        while True:
            _checkpoint(check)
            page_limit = min(limit, self._max_rows - scanned)
            page = self._reader.paper_observations_page_as_of(
                book=RiskBook.PAPER,
                as_of_ns=as_of_ns,
                deadline_ns=deadline_ns,
                after_id=cursor,
                limit=page_limit,
                training_audit_highwater=highwater,
            )
            _checkpoint(check)
            _check_page(page, cursor, as_of_ns, highwater, page_limit, check)
            highwater = page.training_audit_highwater
            pages += 1
            scanned += page.scanned_count
            observations.extend(_checked(page.observations, check))
            complete = not page.has_more
            if complete:
                reason = EvidenceReason.END_OF_CUT
            elif scanned >= self._max_rows:
                reason = EvidenceReason.ROW_LIMIT_REACHED
            elif pages >= self._max_pages:
                reason = EvidenceReason.PAGE_LIMIT_REACHED
            else:
                cursor = page.next_cursor
                continue
            return _Scan(
                tuple(observations),
                highwater,
                pages,
                scanned,
                page.next_cursor,
                page.has_more,
                complete,
                reason,
            )

    def _trade(self, row: PaperObservation) -> PaperTrade:
        if row.lineage_id is None or row.net_r_exact is None:
            raise ValueError("episode requires the actual lineage and net R")
        value = statistical_values((row.net_r_exact,), max_values=1)[0]
        return PaperTrade(
            lineage_ref=row.lineage_id,
            source=row.origin.value,
            book=row.book,
            cluster_ref=row.cluster_id,
            symbol=row.key.symbol,
            trigger_exchange_ms=row.trigger_event_t // NS_PER_MS,
            net_r=winsor(value, lower=self._policy.lower_r, upper=self._policy.upper_r),
            kind=PaperOutcomeKind.PAPER_TRADE,
        )

    def _group(
        self,
        key: _GroupKey,
        rows: tuple[PaperObservation, ...],
        trades: tuple[PaperTrade, ...],
        check: Callable[[], None] | None,
    ) -> PaperLineageReport:
        lineage, source, version = key
        _checkpoint(check)
        evidence = build_episodes(trades, RiskBook.PAPER).lineages[0]
        _checkpoint(check)
        deff = design_effect(evidence.episode_values, evidence.episode_clusters)
        _checkpoint(check)
        hac = hac_factor(evidence.episode_values, lags=self._policy.hac_lags)
        _checkpoint(check)
        # C10's unit is one episode, so each receives one unit weight. No decay
        # clock is invented or mixed with Core's UTC as-of clock.
        weights = tuple(Decimal(1) for _ in _checked(evidence.episodes, check))
        effective = n_eff(weights, deff=deff, hac=hac)
        _checkpoint(check)
        reason = None
        if deff is None:
            reason = EvidenceReason.DEPENDENCE_UNAVAILABLE
        elif hac is None:
            reason = EvidenceReason.HAC_UNAVAILABLE
        return PaperLineageReport(
            lineage,
            source,
            RiskBook.PAPER,
            version,
            rows,
            evidence,
            deff,
            hac,
            effective,
            reason,
            None,
            EvidenceReason.MISSING_STRESS_2X,
        )

    def report(  # noqa: PLR0913 - preserve original query/window and explicit caller lifetime
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str,
        limit: int,
        from_utc_ns: int | None = None,
        through_utc_ns: int | None = None,
        deadline_check: Callable[[], None] | None = None,
    ) -> PaperEvidenceReport:
        if book is not RiskBook.PAPER:
            raise ValueError("the PAPER read view never pools another book")
        if type(as_of_ns) is not int or not 0 <= as_of_ns <= INT64_MAX:
            raise ValueError("original Core UTC as-of nanoseconds required")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original monotonic deadline nanoseconds required")
        if type(after_id) is not str or type(limit) is not int or limit <= 0:
            raise ValueError("explicit bounded original reader window required")
        _check_core_window(from_utc_ns, through_utc_ns, as_of_ns)
        _checkpoint(deadline_check)
        scan = self._scan(
            as_of_ns=as_of_ns,
            deadline_ns=deadline_ns,
            after_id=after_id,
            limit=limit,
            check=deadline_check,
        )
        rows = scan.observations
        unique: dict[str, PaperObservation] = {}
        duplicate_count = 0
        for row in _checked(rows, deadline_check):
            previous = unique.get(row.example_id)
            if previous is not None:
                previous_bytes = previous.canonical_bytes()
                _checkpoint(deadline_check)
                row_bytes = row.canonical_bytes()
                _checkpoint(deadline_check)
                if previous_bytes != row_bytes:
                    raise ValueError("changed duplicate original PAPER example")
                duplicate_count += 1
            else:
                unique[row.example_id] = row
        grouped: dict[_GroupKey, list[tuple[PaperObservation, PaperTrade]]] = {}
        exclusions: list[EvidenceExclusion] = []
        for row in _checked(unique.values(), deadline_check):
            reason = _excluded(row, as_of_ns, from_utc_ns, through_utc_ns)
            if reason is not None:
                exclusions.append(EvidenceExclusion(row, reason))
                continue
            try:
                trade = self._trade(row)
            except ValueError as error:
                exclusions.append(
                    EvidenceExclusion(row, EvidenceReason.INVALID_EPISODE_INPUT, str(error))
                )
                continue
            _checkpoint(deadline_check)
            key = (trade.lineage_ref, row.origin, row.cost_model_version)
            grouped.setdefault(key, []).append((row, trade))
        groups = tuple(
            self._group(
                key,
                tuple(row for row, _ in _checked(values, deadline_check)),
                tuple(trade for _, trade in _checked(values, deadline_check)),
                deadline_check,
            )
            for key, values in _checked(sorted(grouped.items()), deadline_check)
        )
        _checkpoint(deadline_check)
        return PaperEvidenceReport(
            as_of_ns,
            after_id,
            limit,
            len(rows),
            duplicate_count,
            groups,
            tuple(exclusions),
            scan.training_audit_highwater,
            scan.pages,
            scan.scanned_rows,
            scan.next_cursor,
            scan.has_more,
            self._max_pages,
            self._max_rows,
            scan.complete,
            from_utc_ns,
            through_utc_ns,
            coverage_reason=scan.reason,
        )
