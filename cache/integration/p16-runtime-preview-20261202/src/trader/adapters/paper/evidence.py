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
from typing import TYPE_CHECKING, Protocol

from trader_domain.clock import NS_PER_MS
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
    from trader_domain.learn_observations import PaperObservation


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
    The current reader filters its raw page and has no raw continuation proof;
    one returned window therefore cannot claim complete historical coverage.
    """

    def paper_observations_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        after_id: str = "",
        limit: int = 100,
    ) -> tuple[PaperObservation, ...]: ...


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
    complete_history: None = None
    coverage_reason: EvidenceReason = EvidenceReason.BOUNDED_READER_WINDOW


def _excluded(row: PaperObservation, as_of_ns: int) -> EvidenceReason | None:
    rules = (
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
        (row.net_r is None, EvidenceReason.MISSING_NET_R),
    )
    return next((reason for applies, reason in rules if applies), None)


type _GroupKey = tuple[str, TrainingOrigin, str]


class PaperEvidenceView:
    def __init__(self, reader: PaperObservationSource, clip_policy: EvidenceClipPolicy) -> None:
        self._reader, self._policy = reader, clip_policy

    def _trade(self, row: PaperObservation) -> PaperTrade:
        if row.lineage_id is None or row.net_r is None:
            raise ValueError("episode requires the actual lineage and net R")
        return PaperTrade(
            lineage_ref=row.lineage_id,
            source=row.origin.value,
            book=row.book,
            cluster_ref=row.cluster_id,
            symbol=row.key.symbol,
            trigger_exchange_ms=row.trigger_event_t // NS_PER_MS,
            net_r=winsor(row.net_r, lower=self._policy.lower_r, upper=self._policy.upper_r),
            kind=PaperOutcomeKind.PAPER_TRADE,
        )

    def _group(
        self,
        key: _GroupKey,
        rows: tuple[PaperObservation, ...],
        trades: tuple[PaperTrade, ...],
    ) -> PaperLineageReport:
        lineage, source, version = key
        evidence = build_episodes(trades, RiskBook.PAPER).lineages[0]
        deff = design_effect(evidence.episode_values, evidence.episode_clusters)
        hac = hac_factor(evidence.episode_values, lags=self._policy.hac_lags)
        # C10's unit is one episode, so each receives one unit weight. No decay
        # clock is invented or mixed with Core's UTC as-of clock.
        effective = n_eff(tuple(Decimal(1) for _ in evidence.episodes), deff=deff, hac=hac)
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

    def report(
        self, *, book: RiskBook, as_of_ns: int, after_id: str, limit: int
    ) -> PaperEvidenceReport:
        if book is not RiskBook.PAPER:
            raise ValueError("the PAPER read view never pools another book")
        if type(as_of_ns) is not int or not 0 <= as_of_ns <= INT64_MAX:
            raise ValueError("original Core UTC as-of nanoseconds required")
        if type(after_id) is not str or type(limit) is not int or limit <= 0:
            raise ValueError("explicit bounded original reader window required")
        rows = self._reader.paper_observations_as_of(
            book=book, as_of_ns=as_of_ns, after_id=after_id, limit=limit
        )
        if type(rows) is not tuple or len(rows) > limit:
            raise ValueError("source exceeded the requested original reader window")
        unique: dict[str, PaperObservation] = {}
        duplicate_count = 0
        for row in rows:
            previous = unique.get(row.example_id)
            if previous is not None:
                if previous.canonical_bytes() != row.canonical_bytes():
                    raise ValueError("changed duplicate original PAPER example")
                duplicate_count += 1
            else:
                unique[row.example_id] = row
        grouped: dict[_GroupKey, list[tuple[PaperObservation, PaperTrade]]] = {}
        exclusions: list[EvidenceExclusion] = []
        for row in unique.values():
            reason = _excluded(row, as_of_ns)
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
            key = (trade.lineage_ref, row.origin, row.cost_model_version)
            grouped.setdefault(key, []).append((row, trade))
        groups = tuple(
            self._group(key, tuple(row for row, _ in values), tuple(trade for _, trade in values))
            for key, values in sorted(grouped.items())
        )
        return PaperEvidenceReport(
            as_of_ns, after_id, limit, len(rows), duplicate_count, groups, tuple(exclusions)
        )
