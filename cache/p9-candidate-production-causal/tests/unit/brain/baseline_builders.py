"""Four closed CODEC-only samples; no source lineage, publication or native authority."""

from itertools import product

from tests.unit.brain import pack_builders
from trader_domain.brain_baseline_state import (
    BaselineLabelEvidenceV1,
    BaselinePageV1,
    BaselinePolicyV1,
    BaselineScoreV1,
    DirectionLabelPayloadV1,
)
from trader_domain.brain_baselines import (
    BaselineId,
    BaselineSign,
    BaselineSourceV1,
    BaselineUnavailable,
    BaselineUnavailableReason,
    MomentumBucketV1,
    MomentumFitV1,
)
from trader_domain.brain_pack import ClassCounts
from trader_domain.brain_records import (
    GENESIS_HASH,
    BaselineCohortRecord,
    BaselineModelRecord,
    BaselineOutcomeRecord,
    BaselineScoreRecord,
    BaselineSubjectV1,
    ExchangeTimingV1,
    JournalRecord,
    RecordKind,
)
from trader_domain.brain_scoring import forecast_metrics
from trader_domain.brain_targets import DAY_MS, LabelStatus, VoidReason, reference_open_ms
from trader_domain.clock import NS_PER_MS, ClockOffsetPolicy, ClockOffsetSnapshot, OffsetSample
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue, SessionGroup
from trader_domain.venues import VenueId


def baseline_records(*, at: int) -> dict[RecordKind, JournalRecord]:
    """Scalar codec DATA only. These samples do not claim a physical cross-record join."""
    pack = pack_builders.evidence_pack()
    policy = BaselinePolicyV1(
        cadence_s=900,
        horizons_s=(3600, 14400),
        embargo_s=120,
        void_after_s=604800,
        max_record_lag_s=360,
        half_life_days=30,
    )
    subject = BaselineSubjectV1(
        symbol="BTCUSDT",
        horizon_s=3600,
        session_group=SessionGroup.NONE,
        feature_witness=None,
        target=None,
        climatology=BaselineUnavailable(
            baseline=BaselineId.CLIMATOLOGY,
            reason=BaselineUnavailableReason.SOURCE_AVAILABILITY_UNKNOWN,
        ),
        momentum=BaselineUnavailable(
            baseline=BaselineId.NAIVE_MOMENTUM,
            reason=BaselineUnavailableReason.SOURCE_AVAILABILITY_UNKNOWN,
        ),
    )
    cohort = BaselineCohortRecord(
        at_utc_ns=at,
        boundary_exch_ms=pack.as_of_exch_ms,
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        source_tip_hash=GENESIS_HASH,
        policy=policy,
        captured=ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE"),
        produced=ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE"),
        subjects=(subject,),
    )
    ref = reference_open_ms(pack.as_of_exch_ms)
    end = ref + 3600000
    ready = end + 120000
    # A declared large-offset unit point, not a production clock or no-trade override.
    offset = ready * NS_PER_MS - at
    sample = OffsetSample(offset, 0, 0, at, 0, ready)
    point = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(), samples=(sample,), invalidated=False
    ).project(host_utc_ns=at, monotonic_ns=0)
    available = ExchangeTimingV1.from_owned(OwnedExchangeObservation(VenueId.BINANCE, point))
    evidence = BaselineLabelEvidenceV1(
        page=BaselinePageV1(
            venue=ContractVenue.USD_M,
            symbol="BTCUSDT",
            interval="1m",
            bars=(),
            forming_dropped=False,
            requested_limit=60,
            end_ms=end - 1,
            fetched_utc_ns=at,
        ),
        completion_mono_ns=0,
        continuous=True,
        schedule=None,
        schedule_observed_mono_ns=None,
    )
    outcome = BaselineOutcomeRecord(
        at_utc_ns=at,
        cohort_record_hash=GENESIS_HASH,
        symbol="BTCUSDT",
        horizon_s=3600,
        label=DirectionLabelPayloadV1(
            status=LabelStatus.VOID,
            void_reason=VoidReason.UNRESOLVED,
            outcome=None,
            log_return=None,
            p_ref=None,
            p_end=None,
            ref_open_ms=ref,
            end_ms=end,
            ready_ms=ready,
        ),
        evidence=evidence,
        available=available,
        source_sha256=evidence.sha256(),
    )
    states = tuple(product(BaselineSign, repeat=2))
    buckets = tuple(
        MomentumBucketV1(
            z1_sign=z1, z24_sign=z24, counts=ClassCounts(up=1, flat=0, down=0) if i == 0 else None
        )
        for i, (z1, z24) in enumerate(states)
    )
    fit = MomentumFitV1(
        symbol="BTCUSDT",
        horizon_s=3600,
        input_cut_exch_ms=ready,
        window_start_exch_ms=max(0, ready - 30 * DAY_MS),
        source=BaselineSourceV1(
            prefix_sha256=GENESIS_HASH, source_sha256="a" * 64, available_exch_ms=ready
        ),
        cohort_sha256="b" * 64,
        n_rows=1,
        buckets=buckets,
    )
    model = BaselineModelRecord(at_utc_ns=at, fit=fit, fit_sha256=fit.sha256(), published=available)
    score = BaselineScoreV1(
        baseline=BaselineId.CLIMATOLOGY,
        recipe_id="CLIMATOLOGY_V1",
        cadence_s=900,
        half_life_days=30,
        n_total=1,
        n_available=0,
        n_unavailable=1,
        n_pending=1,
        n_resolved=0,
        n_void=0,
        n_late=0,
        n_scored=0,
        metrics=forecast_metrics(
            (), horizon_s=3600, as_of_ms=ready, cadence_s=900, half_life_days=30
        ),
    )
    scored = BaselineScoreRecord(
        at_utc_ns=at,
        baseline=BaselineId.CLIMATOLOGY,
        symbol="BTCUSDT",
        horizon_s=3600,
        source_tip_hash=GENESIS_HASH,
        input_sha256="c" * 64,
        as_of_ms=ready,
        published=available,
        score=score,
        score_sha256=score.sha256(),
    )
    return {row.kind: row for row in (cohort, outcome, model, scored)}
