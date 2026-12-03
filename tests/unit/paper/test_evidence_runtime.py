"""BT21 fresh-window composition over the exact original LE4 observation DTO."""

from __future__ import annotations

from decimal import Decimal, localcontext
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.paper.evidence import (
    EvidenceClipPolicy,
    EvidenceReason,
    PaperEvidenceView,
    PaperObservationSource,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.learn_observations import (
    PaperObservation,
    PaperObservationCut,
    PaperObservationPage,
)
from trader_domain.learn_records import ExactRatio, TrainingOrigin
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import ContractVenue, InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader_domain.paper_evidence import PaperTrade

DEADLINE = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _row(example_id: str) -> PaperObservation:
    return PaperObservation(
        example_id=example_id,
        trade_id=f"trade:{example_id}",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        origin=TrainingOrigin.RULE,
        lineage_id="lineage:one",
        plan_id=None,
        plan_family_id=None,
        rule_version="rule:v1",
        cluster_id="cluster:a",
        cost_model_version="cost:001",
        trigger_event_t=1_800_000_000_000_000_000,
        net_r=Decimal(1),
        net_r_exact=ExactRatio(numerator=1, denominator=1),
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
        self.calls: list[tuple[RiskBook, int, str, int, int | None]] = []
        self.deadlines: list[int] = []

    def paper_observations_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage:
        self.calls.append((book, as_of_ns, after_id, limit, training_audit_highwater))
        self.deadlines.append(deadline_ns)
        return PaperObservationPage(
            observations=self.rows,
            next_cursor=max((row.example_id for row in self.rows), default=after_id),
            has_more=False,
            scanned_count=len(self.rows),
            as_of_ns=as_of_ns,
            training_audit_highwater=41,
        )


def _view(
    reader: PaperObservationSource,
    *,
    hac_lags: int | None = 0,
    max_pages: int = 4,
    max_rows: int = 200,
) -> PaperEvidenceView:
    return PaperEvidenceView(
        reader,
        EvidenceClipPolicy(Decimal(-3), Decimal(3), hac_lags),
        max_pages=max_pages,
        max_rows=max_rows,
    )


def _page(
    observations: tuple[PaperObservation, ...],
    *,
    next_cursor: str,
    has_more: bool,
    scanned_count: int,
    as_of_ns: int = 3_000,
    highwater: int = 41,
) -> PaperObservationPage:
    return PaperObservationPage(
        observations=observations,
        next_cursor=next_cursor,
        has_more=has_more,
        scanned_count=scanned_count,
        as_of_ns=as_of_ns,
        training_audit_highwater=highwater,
    )


class _Pages:
    def __init__(self, pages: tuple[PaperObservationPage, ...]) -> None:
        self.pages = pages
        self.calls: list[tuple[RiskBook, int, str, int, int | None]] = []
        self.deadlines: list[int] = []

    def paper_observations_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage:
        page = self.pages[len(self.calls)]
        self.calls.append((book, as_of_ns, after_id, limit, training_audit_highwater))
        self.deadlines.append(deadline_ns)
        return page


class _AdvancingPages(_Pages):
    def __init__(
        self, pages: tuple[PaperObservationPage, ...], clock: ManualClock, advance_ns: int
    ) -> None:
        super().__init__(pages)
        self.clock = clock
        self.advance_ns = advance_ns

    def paper_observations_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage:
        page = super().paper_observations_page_as_of(
            book=book,
            as_of_ns=as_of_ns,
            deadline_ns=deadline_ns,
            after_id=after_id,
            limit=limit,
            training_audit_highwater=training_audit_highwater,
        )
        self.clock.advance_ns(self.advance_ns)
        return page


def test_actual_exchange_episode_projection_and_le1_dependence_figures() -> None:
    first = _row("first")
    second = _changed(
        _row("second"),
        trigger_event_t=1_800_003_600_000_000_000,
        cluster_id="cluster:b",
        net_r=Decimal(-1),
        net_r_exact=ExactRatio(numerator=-1, denominator=1),
    )
    reader = _Reader((first, second))
    report = _view(reader).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert reader.calls == [(RiskBook.PAPER, 3_000, "", 100, None)]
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
    assert report.coverage_reason is EvidenceReason.END_OF_CUT
    assert report.coverage_scope == "TRAINING_OBSERVATION_CUT"
    assert report.scan_complete is True
    assert report.training_audit_highwater == 41
    assert report.pages == 1
    assert report.scanned_rows == 2
    assert report.next_cursor == "second"
    assert report.has_more is False
    assert report.max_pages == 4
    assert report.max_rows == 200
    assert report.from_utc_ns is None
    assert report.through_utc_ns is None


def test_native_clip_is_explicit_and_base_never_manufactures_stress_return() -> None:
    row = _changed(
        _row("large"),
        net_r=Decimal(100),
        net_r_exact=ExactRatio(numerator=100, denominator=1),
    )
    report = _view(_Reader((row,))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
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
    second = _changed(
        _row("two"),
        net_r=Decimal(3),
        net_r_exact=ExactRatio(numerator=3, denominator=1),
    )
    report = _view(_Reader((first, second))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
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
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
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
        _changed(_row("return"), net_r=None, net_r_exact=None),
        _changed(_row("future-record"), recorded_ns=4_000),
        _changed(_row("future-close"), closed_utc_ns=4_000),
    )
    report = _view(_Reader(rows)).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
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
    first = view.report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert len(first.groups) == 1
    # The actual Core reader's fresh PaperRepository recheck now filters that row.
    reader.rows = ()
    current = view.report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert reader.calls == [
        (RiskBook.PAPER, 3_000, "", 100, None),
        (RiskBook.PAPER, 3_000, "", 100, None),
    ]
    assert current.returned_rows == 0
    assert current.groups == ()
    assert current.complete_history is None


def test_missing_hac_and_unidentifiable_cluster_variance_never_become_zero() -> None:
    second = _changed(
        _row("second"),
        trigger_event_t=1_800_003_600_000_000_000,
        cluster_id="cluster:b",
        net_r=Decimal(-1),
        net_r_exact=ExactRatio(numerator=-1, denominator=1),
    )
    unknown_hac = (
        _view(_Reader((_row("first"), second)), hac_lags=None)
        .report(book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100)
        .groups[0]
    )
    assert unknown_hac.design_effect == Decimal(1)
    assert unknown_hac.hac_factor is None
    assert unknown_hac.n_eff is None
    assert unknown_hac.n_eff_reason is EvidenceReason.HAC_UNAVAILABLE
    one_cluster = (
        _view(_Reader((_row("only"),)))
        .report(book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100)
        .groups[0]
    )
    assert one_cluster.design_effect is None
    assert one_cluster.n_eff is None
    assert one_cluster.n_eff_reason is EvidenceReason.DEPENDENCE_UNAVAILABLE


def test_identical_source_duplicates_are_counted_once_and_changes_refused() -> None:
    original = _row("original")
    reader = _Reader((original, original))
    view = _view(reader)
    report = view.report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert report.returned_rows == 2
    assert report.duplicate_rows == 1
    assert report.groups[0].evidence.trade_count == 1
    reader.rows = (original, _changed(original, source_sha256="2" * 64))
    with pytest.raises(ValueError, match="changed duplicate original"):
        view.report(
            book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
        )


def test_requested_window_is_forwarded_once_without_a_false_full_census() -> None:
    reader = _Reader((_row("source:next"),))
    report = _view(reader).report(
        book=RiskBook.PAPER,
        as_of_ns=3_000,
        deadline_ns=DEADLINE,
        after_id="source:cursor",
        limit=20,
    )
    assert reader.calls == [(RiskBook.PAPER, 3_000, "source:cursor", 20, None)]
    assert report.returned_rows == 1
    assert report.complete_history is None
    assert report.coverage_reason is EvidenceReason.END_OF_CUT
    assert report.scan_complete is True


def test_other_book_and_source_window_overflow_refuse_without_pooled_evidence() -> None:
    reader = _Reader((_row("one"), _row("two")))
    view = _view(reader)
    with pytest.raises(ValueError, match="never pools another book"):
        view.report(
            book=RiskBook.LIVE, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
        )
    assert reader.calls == []
    with pytest.raises(ValueError, match=r"exceeded.*window"):
        view.report(book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=1)


def test_invalid_clip_policy_is_not_replaced_with_defaults() -> None:
    with pytest.raises(ValueError, match="clip bounds"):
        EvidenceClipPolicy(Decimal(3), Decimal(-3), None)
    with pytest.raises(ValueError, match="overlap lag"):
        EvidenceClipPolicy(Decimal(-3), Decimal(3), -1)


def test_raw_filtered_empty_page_advances_with_one_highwater_to_actual_end() -> None:
    third, fourth, fifth = _row("c"), _row("d"), _row("e")
    reader = _Pages(
        (
            _page((), next_cursor="b", has_more=True, scanned_count=2),
            _page((third, fourth), next_cursor="d", has_more=True, scanned_count=2),
            _page((fifth,), next_cursor="e", has_more=False, scanned_count=1),
        )
    )
    report = _view(reader, max_pages=3, max_rows=5).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
    )
    assert reader.calls == [
        (RiskBook.PAPER, 3_000, "", 2, None),
        (RiskBook.PAPER, 3_000, "b", 2, 41),
        (RiskBook.PAPER, 3_000, "d", 1, 41),
    ]
    assert report.groups[0].observations == (third, fourth, fifth)
    assert report.returned_rows == 3
    assert report.scanned_rows == 5
    assert report.pages == 3
    assert report.training_audit_highwater == 41
    assert report.next_cursor == "e"
    assert report.has_more is False
    assert report.scan_complete is True
    assert report.coverage_reason is EvidenceReason.END_OF_CUT
    assert report.complete_history is None
    assert report.groups[0].e_value is None


def test_raw_row_budget_counts_filtered_rows_and_shrinks_final_request() -> None:
    last = _row("c")
    reader = _Pages(
        (
            _page((), next_cursor="b", has_more=True, scanned_count=2),
            _page((last,), next_cursor="c", has_more=True, scanned_count=1),
        )
    )
    report = _view(reader, max_pages=4, max_rows=3).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
    )
    assert reader.calls == [
        (RiskBook.PAPER, 3_000, "", 2, None),
        (RiskBook.PAPER, 3_000, "b", 1, 41),
    ]
    assert report.returned_rows == 1
    assert report.scanned_rows == 3
    assert report.pages == 2
    assert report.next_cursor == "c"
    assert report.has_more is True
    assert report.scan_complete is False
    assert report.coverage_reason is EvidenceReason.ROW_LIMIT_REACHED
    assert report.complete_history is None


def test_page_budget_does_not_turn_partial_training_cut_into_history() -> None:
    reader = _Pages((_page((), next_cursor="b", has_more=True, scanned_count=2),))
    report = _view(reader, max_pages=1, max_rows=9).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
    )
    assert len(reader.calls) == 1
    assert report.scanned_rows == 2
    assert report.scan_complete is False
    assert report.has_more is True
    assert report.coverage_reason is EvidenceReason.PAGE_LIMIT_REACHED
    assert report.complete_history is None


def test_actual_end_exactly_at_both_budgets_is_complete_training_cut_only() -> None:
    reader = _Pages((_page((_row("b"),), next_cursor="b", has_more=False, scanned_count=2),))
    report = _view(reader, max_pages=1, max_rows=2).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
    )
    assert report.scanned_rows == 2
    assert report.pages == 1
    assert report.scan_complete is True
    assert report.coverage_reason is EvidenceReason.END_OF_CUT
    assert report.complete_history is None


def test_empty_terminal_cut_preserves_actual_zero_highwater_without_fake_sample() -> None:
    reader = _Pages((_page((), next_cursor="", has_more=False, scanned_count=0, highwater=0),))
    report = _view(reader).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
    )
    assert report.training_audit_highwater == 0
    assert report.pages == 1
    assert report.scanned_rows == 0
    assert report.returned_rows == 0
    assert report.groups == ()
    assert report.exclusions == ()
    assert report.scan_complete is True
    assert report.complete_history is None


@pytest.mark.parametrize(("as_of_ns", "highwater"), [(3_001, 41), (3_000, 42)])
def test_page_cannot_move_the_original_asof_or_captured_training_highwater(
    as_of_ns: int, highwater: int
) -> None:
    reader = _Pages(
        (
            _page((), next_cursor="a", has_more=True, scanned_count=1),
            _page(
                (),
                next_cursor="b",
                has_more=False,
                scanned_count=1,
                as_of_ns=as_of_ns,
                highwater=highwater,
            ),
        )
    )
    with pytest.raises(ValueError, match="cut changed"):
        _view(reader).report(
            book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
        )
    assert reader.calls == [
        (RiskBook.PAPER, 3_000, "", 2, None),
        (RiskBook.PAPER, 3_000, "a", 2, 41),
    ]


@pytest.mark.parametrize(
    "page",
    [
        _page((), next_cursor="", has_more=True, scanned_count=0),
        _page((), next_cursor="a", has_more=False, scanned_count=0),
        _page((), next_cursor="", has_more=True, scanned_count=1),
        _page((_row("z"),), next_cursor="a", has_more=False, scanned_count=1),
        _page((_row("a"), _row("b")), next_cursor="b", has_more=False, scanned_count=1),
        _page((), next_cursor="c", has_more=False, scanned_count=3),
    ],
)
def test_malformed_raw_page_refused_before_unbounded_scan(page: PaperObservationPage) -> None:
    reader = _Pages((page,))
    with pytest.raises(ValueError, match=r"raw|cursor range"):
        _view(reader).report(
            book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=2
        )
    assert len(reader.calls) == 1


@pytest.mark.parametrize(("max_pages", "max_rows"), [(0, 1), (1, 0), (-1, 2), (True, 2)])
def test_explicit_scan_budgets_are_positive_native_integers(max_pages: int, max_rows: int) -> None:
    with pytest.raises(ValueError, match="scan bounds"):
        _view(_Reader(()), max_pages=max_pages, max_rows=max_rows)


def test_core_recorded_window_is_open_then_closed_and_exclusions_keep_source_order() -> None:
    rows = (
        _changed(_row("z-before"), recorded_ns=1_999),
        _changed(_row("a-from"), recorded_ns=2_000),
        _changed(_row("m-through"), recorded_ns=2_500),
        _changed(_row("b-after"), recorded_ns=2_501),
        _changed(_row("n-inside"), recorded_ns=2_001),
    )
    report = _view(_Reader(rows)).report(
        book=RiskBook.PAPER,
        as_of_ns=3_000,
        deadline_ns=DEADLINE,
        after_id="",
        limit=100,
        from_utc_ns=2_000,
        through_utc_ns=2_500,
    )
    assert report.from_utc_ns == 2_000
    assert report.through_utc_ns == 2_500
    assert report.groups[0].observations == (rows[2], rows[4])
    # Their exchange time is deliberately unrelated to the original Core UTC window.
    assert report.groups[0].evidence.first_exchange_ms == 1_800_000_000_000
    assert tuple(exclusion.observation for exclusion in report.exclusions) == (
        rows[0],
        rows[1],
        rows[3],
    )
    assert all(
        exclusion.reason is EvidenceReason.OUTSIDE_CORE_WINDOW for exclusion in report.exclusions
    )
    assert report.returned_rows == 5
    assert report.scanned_rows == 5
    assert report.scan_complete is True
    assert report.complete_history is None


def test_unspecified_core_window_preserves_original_asof_projection() -> None:
    rows = (_changed(_row("a"), recorded_ns=1_999), _changed(_row("b"), recorded_ns=2_501))
    report = _view(_Reader(rows)).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert report.groups[0].observations == rows
    assert report.exclusions == ()
    assert report.from_utc_ns is None
    assert report.through_utc_ns is None


@pytest.mark.parametrize(
    ("from_utc_ns", "through_utc_ns"),
    [
        (2_000, 3_001),
        (2_501, 2_500),
        (-1, 2_500),
        (None, True),
    ],
)
def test_invalid_or_future_core_window_refuses_before_original_reader(
    from_utc_ns: int | None, through_utc_ns: int | None
) -> None:
    reader = _Reader(())
    with pytest.raises(ValueError, match="Core UTC window"):
        _view(reader).report(
            book=RiskBook.PAPER,
            as_of_ns=3_000,
            deadline_ns=DEADLINE,
            after_id="",
            limit=100,
            from_utc_ns=from_utc_ns,
            through_utc_ns=through_utc_ns,
        )
    assert reader.calls == []


def test_original_deadline_expiring_during_first_page_never_dispatches_second() -> None:
    clock = ManualClock(3_000)
    expired = TimeoutError("original caller deadline")

    def check() -> None:
        if clock.monotonic_ns() >= DEADLINE:
            raise expired

    reader = _AdvancingPages(
        (
            _page((), next_cursor="a", has_more=True, scanned_count=1),
            _page((_row("b"),), next_cursor="b", has_more=False, scanned_count=1),
        ),
        clock,
        DEADLINE,
    )
    with pytest.raises(TimeoutError) as error:
        _view(reader).report(
            book=RiskBook.PAPER,
            as_of_ns=3_000,
            deadline_ns=DEADLINE,
            after_id="",
            limit=2,
            deadline_check=check,
        )
    assert error.value is expired
    assert reader.calls == [(RiskBook.PAPER, 3_000, "", 2, None)]
    assert reader.deadlines == [DEADLINE]
    assert clock.monotonic_ns() == DEADLINE


def test_same_absolute_deadline_integer_reaches_every_original_page() -> None:
    clock = ManualClock(3_000)

    def check() -> None:
        if clock.monotonic_ns() >= DEADLINE:
            raise TimeoutError("original caller deadline")

    reader = _AdvancingPages(
        (
            _page((), next_cursor="a", has_more=True, scanned_count=1),
            _page((_row("b"),), next_cursor="b", has_more=False, scanned_count=1),
        ),
        clock,
        1,
    )
    report = _view(reader).report(
        book=RiskBook.PAPER,
        as_of_ns=3_000,
        deadline_ns=DEADLINE,
        after_id="",
        limit=2,
        deadline_check=check,
    )
    assert reader.deadlines == [DEADLINE, DEADLINE]
    assert report.pages == 2
    assert report.scan_complete is True
    assert clock.monotonic_ns() == 2


def test_already_expired_original_deadline_dispatches_no_page() -> None:
    reader = _Pages(())
    expired = TimeoutError("original caller deadline")

    def check() -> None:
        raise expired

    with pytest.raises(TimeoutError) as error:
        _view(reader).report(
            book=RiskBook.PAPER,
            as_of_ns=3_000,
            deadline_ns=DEADLINE,
            after_id="",
            limit=2,
            deadline_check=check,
        )
    assert error.value is expired
    assert reader.calls == []


def test_row_projection_expiry_is_not_swallowed_or_followed_by_another_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ManualClock(3_000)
    expired = TimeoutError("original caller deadline")
    view = _view(_Reader((_row("a"), _row("b"))))
    actual = view._trade
    projected: list[str] = []

    def project(row: PaperObservation) -> PaperTrade:
        value = actual(row)
        projected.append(row.example_id)
        clock.advance_ns(DEADLINE)
        return value

    def check() -> None:
        if clock.monotonic_ns() >= DEADLINE:
            raise expired

    monkeypatch.setattr(view, "_trade", project)
    with pytest.raises(TimeoutError) as error:
        view.report(
            book=RiskBook.PAPER,
            as_of_ns=3_000,
            deadline_ns=DEADLINE,
            after_id="",
            limit=100,
            deadline_check=check,
        )
    assert error.value is expired
    assert projected == ["a"]


@pytest.mark.parametrize("deadline_ns", [-1, True])
def test_invalid_original_deadline_refuses_before_source_dispatch(deadline_ns: int) -> None:
    reader = _Reader(())
    with pytest.raises(ValueError, match="original monotonic deadline"):
        _view(reader).report(
            book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=deadline_ns, after_id="", limit=2
        )
    assert reader.calls == []


def test_statistics_use_original_exact_ratio_not_legacy_display(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = _changed(
        _row("exact"),
        net_r=Decimal(100),
        net_r_exact=ExactRatio(numerator=1, denominator=7),
    )

    def no_display(_self: ExactRatio) -> Decimal:
        pytest.fail("statistics cannot consume a display return")

    monkeypatch.setattr(ExactRatio, "display", no_display)
    with localcontext() as caller_context:
        caller_context.prec = 3
        report = _view(_Reader((row,))).report(
            book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
        )
    group = report.groups[0]
    assert group.observations == (row,)
    assert group.observations[0].net_r == Decimal(100)
    assert group.evidence.episode_values == (Decimal("0.142857142857"),)
    assert group.e_value is None
    assert report.complete_history is None


def test_legacy_display_without_exact_r_never_enters_actual_statistics() -> None:
    row = _changed(_row("missing-exact"), net_r=Decimal(1), net_r_exact=None)
    report = _view(_Reader((row,))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert report.groups == ()
    assert len(report.exclusions) == 1
    assert report.exclusions[0].reason is EvidenceReason.MISSING_NET_R
    assert report.exclusions[0].observation.net_r == Decimal(1)
    assert report.complete_history is None


def test_original_exact_r_can_enter_without_a_legacy_display_value() -> None:
    row = _changed(
        _row("exact-no-display"),
        net_r=None,
        net_r_exact=ExactRatio(numerator=-2, denominator=1),
    )
    report = _view(_Reader((row,))).report(
        book=RiskBook.PAPER, as_of_ns=3_000, deadline_ns=DEADLINE, after_id="", limit=100
    )
    assert not report.exclusions
    assert report.groups[0].evidence.episode_values == (Decimal(-2),)
    assert report.groups[0].e_value is None
    assert report.complete_history is None
