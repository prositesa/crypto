"""Quota-free baseline journal borrower on the existing cycle and service lifetime."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader_domain.brain_baseline_state import (
    BaselinePolicyV1,
    DirectionTargetPayloadV1,
)
from trader_domain.brain_baselines import (
    BaselineSourceV1,
    PublishedMomentumFitV1,
    climatology_forecast,
    features_of,
    momentum_forecast,
)
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    GENESIS_HASH,
    BaselineCohortRecord,
    BaselineFeatureWitnessV1,
    BaselineModelRecord,
    BaselineOutcomeRecord,
    BaselineSubjectV1,
    ExchangeTimingV1,
    JournalEntry,
)
from trader_domain.brain_targets import (
    CLIMATOLOGY_HORIZONS_S,
    SECOND_MS,
    reference_open_ms,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import Clock
from trader_domain.contract_family import SessionGroup


class BaselineRefusedError(ValueError):
    """A missing original fact remains HOLD; it is never filled from current settings."""


@dataclass(frozen=True, slots=True)
class CapturedBaselinePack:
    build: PackBuild
    as_of_exch_ms: int
    captured: ExchangeTimingV1
    witnesses: Mapping[str, BaselineFeatureWitnessV1]
    session_groups: Mapping[str, SessionGroup]


class BaselineSource(Protocol):
    def capture(
        self,
        symbols: tuple[str, ...],
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        observe: Callable[[], ExchangeTimingV1],
        exchange_ms: Callable[[], int],
    ) -> CapturedBaselinePack: ...


type _SubjectKey = tuple[str, str, int]
type _Scope = tuple[str, int]


class BaselineBook:
    """Maintained original cohorts/results; no provider, budget, timer or second journal."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: Callable[[str], EvidencePack | None],
        observe: Callable[[], ExchangeTimingV1],
        source: BaselineSource | None = None,
    ) -> None:
        self.journal, self.clock = journal, clock
        self._load, self._observe, self._source = load_pack, observe, source
        self._count = 0
        self._tip = GENESIS_HASH
        self._prefixes = {GENESIS_HASH}
        self._cohorts: dict[int, JournalEntry] = {}
        self._subjects: dict[_SubjectKey, tuple[BaselineCohortRecord, BaselineSubjectV1]] = {}
        self._outcomes: dict[_SubjectKey, JournalEntry] = {}
        self._models: dict[_Scope, list[JournalEntry]] = {}
        self._refresh()

    @property
    def capture_count(self) -> int:
        self._refresh()
        return len(self._cohorts)

    def _refresh(self) -> None:
        if self.journal.tip == self._tip:
            return
        entries = self.journal.replay()
        if len(entries) < self._count or (
            self._count and entries[self._count - 1].record_hash != self._tip
        ):
            raise BaselineRefusedError("BASELINE_ORIGINAL_PREFIX_REQUIRED")
        for entry in entries[self._count :]:
            self._fold(entry)
            self._prefixes.add(entry.record_hash)
        self._count, self._tip = len(entries), entries[-1].record_hash if entries else GENESIS_HASH

    def _fold(self, entry: JournalEntry) -> None:
        row = entry.record
        if isinstance(row, BaselineCohortRecord):
            self._fold_cohort(entry, row)
        elif isinstance(row, BaselineOutcomeRecord):
            self._fold_outcome(entry, row)
        elif isinstance(row, BaselineModelRecord):
            if row.fit.source.prefix_sha256 not in self._prefixes:
                raise BaselineRefusedError("BASELINE_MODEL_ORIGINAL_PREFIX_REQUIRED")
            self._models.setdefault((row.fit.symbol, row.fit.horizon_s), []).append(entry)

    def _fold_cohort(self, entry: JournalEntry, row: BaselineCohortRecord) -> None:
        if row.source_tip_hash not in self._prefixes:
            raise BaselineRefusedError("BASELINE_ORIGINAL_PREFIX_REQUIRED")
        if row.boundary_exch_ms in self._cohorts:
            raise BaselineRefusedError("BASELINE_COHORT_CONFLICT")
        self._cohorts[row.boundary_exch_ms] = entry
        for subject in row.subjects:
            key = entry.record_hash, subject.symbol, subject.horizon_s
            self._subjects[key] = row, subject

    def _fold_outcome(self, entry: JournalEntry, row: BaselineOutcomeRecord) -> None:
        key = row.cohort_record_hash, row.symbol, row.horizon_s
        held = self._subjects.get(key)
        if held is None or held[1].target is None or key in self._outcomes:
            raise BaselineRefusedError("BASELINE_ORIGINAL_TARGET_REQUIRED")
        target = held[1].target.to_target()
        ref = reference_open_ms(target.receipt_ms)
        end = ref + target.horizon_s * SECOND_MS
        if (row.label.ref_open_ms, row.label.end_ms, row.label.ready_ms) != (
            ref,
            end,
            end + held[0].policy.embargo_s * SECOND_MS,
        ):
            raise BaselineRefusedError("BASELINE_ORIGINAL_LABEL_GEOMETRY_REQUIRED")
        if row.evidence.page.end_ms != end - 1:
            raise BaselineRefusedError("BASELINE_ORIGINAL_PAGE_REQUIRED")
        self._outcomes[key] = entry

    def _pack(self, cohort: BaselineCohortRecord) -> EvidencePack:
        pack = self._load(cohort.pack_sha256)
        if pack is None or (pack.pack_ref, pack.content_sha256()) != (
            cohort.pack_ref,
            cohort.pack_sha256,
        ):
            raise BaselineRefusedError("BASELINE_ORIGINAL_PACK_REQUIRED")
        return pack

    def _model(self, symbol: str, horizon: int, cut: int) -> PublishedMomentumFitV1 | None:
        eligible: list[BaselineModelRecord] = []
        for entry in self._models.get((symbol, horizon), ()):
            row = entry.record
            if (
                isinstance(row, BaselineModelRecord)
                and row.published.exchange_ms is not None
                and row.published.exchange_ms <= cut
                and row.fit.input_cut_exch_ms <= cut
            ):
                eligible.append(row)
        if not eligible:
            return None
        row = max(
            enumerate(eligible), key=lambda item: (item[1].published.exchange_ms or 0, item[0])
        )[1]
        return PublishedMomentumFitV1(fit=row.fit, published_exch_ms=row.published.exchange_ms)

    def capture(
        self,
        boundary_exch_ms: int,
        symbols: tuple[str, ...],
        policy: BaselinePolicyV1,
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        exchange_ms: Callable[[], int],
    ) -> CapturedBaselinePack:
        """Capture synchronously before AI route/quota admission; never await here."""
        self._refresh()
        existing = self._cohorts.get(boundary_exch_ms)
        if existing is not None:
            row = existing.record
            if not isinstance(row, BaselineCohortRecord):
                raise BaselineRefusedError("BASELINE_COHORT_REQUIRED")
            old_pack = self._pack(row)
            return CapturedBaselinePack(
                PackBuild(old_pack, ()),
                old_pack.as_of_exch_ms,
                row.captured,
                {
                    s.symbol: s.feature_witness
                    for s in row.subjects
                    if s.feature_witness is not None
                },
                {s.symbol: s.session_group for s in row.subjects},
            )
        prefix = self.journal.tip
        if self._source is None:
            timing = self._observe()
            cut = timing.exchange_ms if timing.exchange_ms is not None else exchange_ms()
            capture = CapturedBaselinePack(build_pack(cut, symbols), cut, timing, {}, {})
        else:
            capture = self._source.capture(
                symbols, build_pack=build_pack, observe=self._observe, exchange_ms=exchange_ms
            )
        pack = capture.build.pack
        if pack is None:
            return capture
        if pack.as_of_exch_ms != capture.as_of_exch_ms:
            raise BaselineRefusedError("BASELINE_ORIGINAL_PACK_CUT_REQUIRED")
        subjects: list[BaselineSubjectV1] = []
        for facts in sorted(pack.symbols, key=lambda f: f.symbol):
            features = features_of(pack, facts.symbol)
            witness = capture.witnesses.get(facts.symbol)
            source = BaselineSourceV1(
                prefix_sha256=prefix,
                source_sha256=canonical_sha256(witness.model_dump(mode="python"))
                if witness is not None
                else canonical_sha256(
                    {"pack": pack.content_sha256(), "symbol": facts.symbol, "source": "UNKNOWN"}
                ),
                available_exch_ms=capture.captured.exchange_ms if witness is not None else None,
            )
            for horizon in policy.horizons_s:
                target = None
                subjects.append(
                    BaselineSubjectV1(
                        symbol=facts.symbol,
                        horizon_s=horizon,
                        session_group=capture.session_groups.get(facts.symbol, SessionGroup.NONE),
                        feature_witness=witness,
                        target=target,
                        climatology=climatology_forecast(
                            features, source=source, horizon_s=horizon
                        ),
                        momentum=momentum_forecast(
                            features,
                            source=source,
                            horizon_s=horizon,
                            model=self._model(facts.symbol, horizon, pack.as_of_exch_ms),
                        ),
                    )
                )
        produced = self._observe()
        final_subjects: list[BaselineSubjectV1] = []
        for subject in subjects:
            features = features_of(pack, subject.symbol)
            target = None
            if (
                subject.feature_witness is not None
                and features is not None
                and produced.exchange_ms is not None
                and produced.exchange_ms >= pack.as_of_exch_ms
            ):
                theta = (
                    features.stats.theta_1h
                    if subject.horizon_s == CLIMATOLOGY_HORIZONS_S[0]
                    else features.stats.theta_4h
                )
                target = DirectionTargetPayloadV1(
                    as_of_ms=pack.as_of_exch_ms,
                    receipt_ms=produced.exchange_ms,
                    recorded_ms=produced.exchange_ms,
                    horizon_s=subject.horizon_s,
                    theta=theta,
                )
            final_subjects.append(
                BaselineSubjectV1.model_validate(
                    {**subject.model_dump(mode="python"), "target": target}, strict=True
                )
            )
        if final_subjects:
            self.journal.append(
                BaselineCohortRecord(
                    at_utc_ns=self.clock.now_utc_ns(),
                    boundary_exch_ms=boundary_exch_ms,
                    pack_sha256=pack.content_sha256(),
                    pack_ref=pack.pack_ref,
                    source_tip_hash=prefix,
                    policy=policy,
                    captured=capture.captured,
                    produced=produced,
                    subjects=tuple(final_subjects),
                )
            )
            self._refresh()
        return capture
