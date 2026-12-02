"""BT21 fresh-window composition over the exact original LE4 observation DTO."""

from __future__ import annotations

from decimal import Decimal

import pytest

from trader.adapters.paper.evidence import EvidenceClipPolicy, EvidenceReason, PaperEvidenceView
from trader_domain.learn_observations import PaperObservation, PaperObservationCut
from trader_domain.learn_records import TrainingOrigin
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import ContractVenue, InstrumentKey, VenueId


def _row(example_id: str) -> PaperObservation:
    return PaperObservation(
        example_id=example_id,
        trade_id=f"trade:{example_id}",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        key=InstrumentKey(ContractVenue.BINANCE_USDM, "BTCUSDT"),
        origin=TrainingOrigin.RULE,
        lineage_id="lineage:one",
        plan_id=None,
        plan_family_id=None,
        rule_version="rule:v1",
        cluster_id="cluster:a",
        cost_model_version="cost:001",
        trigger_event_t=1_800_000_000_000_000_000,
        net_r=Decimal(1),
        source_event_id=f"paper:{example_id}",
        source_sha256="1" * 64,
        recorded_ns=2_000,
        closed_utc_ns=1_000,
        paper_cut=PaperObservationCut(event_id=f"paper:{example_id}", sequence=1, revision=1),
        quality=PaperResultQuality.COMPLETE,
        quality_flags=(),
        exclusions=(),
    )


def _changed(row: PaperObservation, **fields: object) -> PaperObservation:
    return PaperObservation.model_validate({**dict(row), **fields}, strict=True)


class _Reader:
    def __init__(self, rows: tuple[PaperObservation, ...]) -> None:
        self.rows = rows
        self.calls: list[tuple[RiskBook, int, str, int]] = []

    def paper_observations_as_of(
        self, *, book: RiskBook, as_of_ns: int, after_id: str = "", limit: int = 100
    ) -> tuple[PaperObservation, ...]:
        self.calls.append((book, as_of_ns, after_id, limit))
        return self.rows


def _view(reader: _Reader, *, hac_lags: int | None = 0) -> PaperEvidenceView:
    return PaperEvidenceView(reader, EvidenceClipPolicy(Decimal(-3), Decimal(3), hac_lags))


def test_actual_exchange_episode_projection_and_le1_dependence_figures() -> None:
    first = _row("first")
    second = _changed(
        _row("second"),
        trigger_event_t=1_800_003_600_000_000_000,
        cluster_id="cluster:b",
        net_r=Decimal(-1),
    )
    reader = _Reader((first, second))
    report = _view(reader).report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)
    assert reader.calls == [(RiskBook.PAPER, 3_000, "", 100)]
    assert report.returned_rows == 2
    assert report.exclusions == ()
    assert len(report.groups) == 1
    group = report.groups[0]
    assert group.observations == (first, second)
    assert group.evidence.trade_count == 2
    assert group.evidence.episode_count == 2
    assert group.evidence.first_exchange_ms == 1_800_000_000_000
    assert group.evidence.last_exchange_ms == 1_800_003_600_000
    assert group.evidence.paper_days == 0
    assert group.evidence.episode_values == (Decimal(1), Decimal(-1))
    assert group.design_effect == Decimal(1)
    assert group.hac_factor == Decimal(1)
    assert group.n_eff == Decimal(2)
    assert group.n_eff_reason is None
    assert group.e_value is None
    assert group.eprocess_reason is EvidenceReason.MISSING_STRESS_2X
    assert report.complete_history is None
    assert report.coverage_reason is EvidenceReason.BOUNDED_READER_WINDOW


def test_native_clip_is_explicit_and_base_never_manufactures_stress_return() -> None:
    row = _changed(_row("large"), net_r=Decimal(100))
    report = _view(_Reader((row,))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100
    )
    group = report.groups[0]
    assert group.observations[0].net_r == Decimal(100)
    assert group.evidence.episode_values == (Decimal(3),)
    assert group.observations[0].stress_net_r_2x is None
    assert group.observations[0].stress_source_ref is None
    assert group.e_value is None
    assert group.eprocess_reason is EvidenceReason.MISSING_STRESS_2X


def test_existing_episode_kernel_averages_same_hour_and_cluster_only_in_memory() -> None:
    first = _row("one")
    second = _changed(_row("two"), net_r=Decimal(3))
    report = _view(_Reader((first, second))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100
    )
    evidence = report.groups[0].evidence
    assert evidence.trade_count == 2
    assert evidence.episode_count == 1
    assert evidence.episode_values == (Decimal(2),)
    assert evidence.episodes[0].trade_count == 2
    assert evidence.episodes[0].hour_bucket == 500_000


def test_lineage_origin_book_and_exact_textual_model_versions_are_separate() -> None:
    first = _row("first")
    version = _changed(_row("version"), cost_model_version="cost:1")
    origin = _changed(_row("origin"), origin=TrainingOrigin.BRAIN_PLAN, plan_id="plan:one")
    lineage = _changed(_row("lineage"), lineage_id="lineage:two")
    report = _view(_Reader((first, version, origin, lineage))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100
    )
    assert len(report.groups) == 4
    assert {
        (group.lineage_ref, group.source, group.book, group.cost_model_version)
        for group in report.groups
    } == {
        ("lineage:one", TrainingOrigin.RULE, RiskBook.PAPER, "cost:001"),
        ("lineage:one", TrainingOrigin.RULE, RiskBook.PAPER, "cost:1"),
        ("lineage:one", TrainingOrigin.BRAIN_PLAN, RiskBook.PAPER, "cost:001"),
        ("lineage:two", TrainingOrigin.RULE, RiskBook.PAPER, "cost:001"),
    }
    assert all(group.evidence.trade_count == 1 for group in report.groups)


def test_missing_or_excluded_original_facts_remain_visible() -> None:
    rows = (
        _changed(_row("manual"), origin=TrainingOrigin.MANUAL),
        _changed(_row("hypothetical"), quality_flags=("HYPOTHETICAL",)),
        _changed(_row("unknown"), quality=PaperResultQuality.UNKNOWN),
        _changed(_row("incomplete"), quality=PaperResultQuality.INCOMPLETE),
        _changed(_row("flags"), quality_flags=("fees:unknown",)),
        _changed(_row("excluded"), exclusions=("source:excluded",)),
        _changed(_row("lineage"), lineage_id=None),
        _changed(_row("return"), net_r=None),
        _changed(_row("future-record"), recorded_ns=4_000),
        _changed(_row("future-close"), closed_utc_ns=4_000),
    )
    report = _view(_Reader(rows)).report(
        book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100
    )
    assert report.groups == ()
    assert tuple(row.reason for row in report.exclusions) == (
        EvidenceReason.MANUAL,
        EvidenceReason.HYPOTHETICAL,
        EvidenceReason.UNKNOWN,
        EvidenceReason.INCOMPLETE,
        EvidenceReason.QUALITY_FLAGS,
        EvidenceReason.SOURCE_EXCLUDED,
        EvidenceReason.MISSING_LINEAGE,
        EvidenceReason.MISSING_NET_R,
        EvidenceReason.FUTURE_CORE_RECORD,
        EvidenceReason.FUTURE_CORE_RECORD,
    )
    assert tuple(row.observation for row in report.exclusions) == rows


def test_fresh_reader_is_called_again_when_original_cut_becomes_ineligible() -> None:
    reader = _Reader((_row("first"),))
    view = _view(reader)
    first = view.report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)
    assert len(first.groups) == 1
    # The actual Core reader's fresh PaperRepository recheck now filters that row.
    reader.rows = ()
    current = view.report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)
    assert reader.calls == [(RiskBook.PAPER, 3_000, "", 100), (RiskBook.PAPER, 3_000, "", 100)]
    assert current.returned_rows == 0
    assert current.groups == ()
    assert current.complete_history is None


def test_missing_hac_and_unidentifiable_cluster_variance_never_become_zero() -> None:
    second = _changed(
        _row("second"),
        trigger_event_t=1_800_003_600_000_000_000,
        cluster_id="cluster:b",
        net_r=Decimal(-1),
    )
    unknown_hac = (
        _view(_Reader((_row("first"), second)), hac_lags=None)
        .report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)
        .groups[0]
    )
    assert unknown_hac.design_effect == Decimal(1)
    assert unknown_hac.hac_factor is None
    assert unknown_hac.n_eff is None
    assert unknown_hac.n_eff_reason is EvidenceReason.HAC_UNAVAILABLE
    one_cluster = (
        _view(_Reader((_row("only"),)))
        .report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)
        .groups[0]
    )
    assert one_cluster.design_effect is None
    assert one_cluster.n_eff is None
    assert one_cluster.n_eff_reason is EvidenceReason.DEPENDENCE_UNAVAILABLE


def test_identical_source_duplicates_are_counted_once_and_changes_refused() -> None:
    original = _row("original")
    reader = _Reader((original, original))
    view = _view(reader)
    report = view.report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)
    assert report.returned_rows == 2
    assert report.duplicate_rows == 1
    assert report.groups[0].evidence.trade_count == 1
    reader.rows = (original, _changed(original, source_sha256="2" * 64))
    with pytest.raises(ValueError, match="changed duplicate original"):
        view.report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=100)


def test_requested_window_is_forwarded_once_without_a_false_full_census() -> None:
    reader = _Reader((_row("after"),))
    report = _view(reader).report(
        book=RiskBook.PAPER, as_of_ns=3_000, after_id="source:cursor", limit=20
    )
    assert reader.calls == [(RiskBook.PAPER, 3_000, "source:cursor", 20)]
    assert report.returned_rows == 1
    assert report.complete_history is None
    assert report.coverage_reason is EvidenceReason.BOUNDED_READER_WINDOW


def test_other_book_and_source_window_overflow_refuse_without_pooled_evidence() -> None:
    reader = _Reader((_row("one"), _row("two")))
    view = _view(reader)
    with pytest.raises(ValueError, match="never pools another book"):
        view.report(book=RiskBook.LIVE, as_of_ns=3_000, after_id="", limit=100)
    assert reader.calls == []
    with pytest.raises(ValueError, match=r"exceeded.*window"):
        view.report(book=RiskBook.PAPER, as_of_ns=3_000, after_id="", limit=1)


def test_invalid_clip_policy_is_not_replaced_with_defaults() -> None:
    with pytest.raises(ValueError, match="clip bounds"):
        EvidenceClipPolicy(Decimal(3), Decimal(-3), None)
    with pytest.raises(ValueError, match="overlap lag"):
        EvidenceClipPolicy(Decimal(-3), Decimal(3), -1)
