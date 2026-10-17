"""The facts of the market check (Phase 3, task T15): impossible values are refused."""

import pytest

from tests.unit.marketcheck.support import (
    LINKS,
    cells_of,
    healthy_facts,
    link_facts,
    listing_of,
)
from trader.sys.marketcheck.facts import (
    ALWAYS_ON_LINKS,
    EXPECTED_CELLS,
    CellKind,
    ProbeCell,
    RestRead,
    WatchFacts,
    link_names,
)
from trader_domain.contract_family import ContractVenue


def cell(frames: int, window_frames: int) -> ProbeCell:
    """A dense canary cell of ``fstream/public`` with these counts."""
    return ProbeCell(
        host="fstream",
        route="public",
        kind=CellKind.BOOK_TOP,
        dense=True,
        carries_canary=True,
        frames=frames,
        window_frames=window_frames,
    )


# --- ProbeCell ------------------------------------------------------------------------------------


def test_a_cell_names_its_check_suffix_from_host_route_and_kind() -> None:
    assert cell(5, 3).check_suffix == "fstream.public.book_top"


@pytest.mark.parametrize(("frames", "window"), [(-1, 0), (0, -1), (3, 4)])
def test_a_cell_refuses_counts_no_link_could_have(frames: int, window: int) -> None:
    with pytest.raises(ValueError, match="window_frames"):
        cell(frames, window)


def test_a_cell_may_have_all_its_frames_in_the_window() -> None:
    assert cell(4, 4).window_frames == 4


# --- the route table ------------------------------------------------------------------------------


def test_the_route_table_has_nine_distinct_cells_with_one_canary_per_link() -> None:
    keys = [(spec.host, spec.route, spec.kind) for spec in EXPECTED_CELLS]
    assert len(set(keys)) == len(keys) == 9
    for link in LINKS:
        host, route = link.split("/")
        canaries = [
            spec
            for spec in EXPECTED_CELLS
            if spec.host == host and spec.route == route and spec.carries_canary
        ]
        assert len(canaries) == 1, link
        assert canaries[0].dense


def test_the_per_symbol_cells_are_never_dense() -> None:
    assert all(not spec.dense for spec in EXPECTED_CELLS if spec.per_symbol)
    assert all(spec.dense for spec in EXPECTED_CELLS if spec.carries_canary)


def test_the_public_route_carries_book_streams_and_the_market_route_the_others() -> None:
    public = {spec.kind for spec in EXPECTED_CELLS if spec.route == "public"}
    market = {spec.kind for spec in EXPECTED_CELLS if spec.route == "market"}
    assert public == {CellKind.BOOK_TOP, CellKind.DEPTH}
    assert market == {CellKind.MARK, CellKind.KLINE, CellKind.SESSION}


def test_cells_of_a_support_link_follow_the_table() -> None:
    assert len(cells_of("fstream/market")) == 3
    assert len(cells_of("fstream/market", per_symbol=False)) == 2


# --- ConnectionFacts, RestRead, WatchFacts --------------------------------------------------------


def test_a_link_must_be_named_host_slash_route() -> None:
    with pytest.raises(ValueError, match="host/route"):
        link_facts("fstream/public", link="fstream-public")


def test_a_read_has_a_value_or_a_failure_sentence_never_both_and_never_neither() -> None:
    assert RestRead(value=0).value == 0
    assert RestRead[int](failure="TIMEOUT: x").value is None
    with pytest.raises(ValueError, match="not both"):
        RestRead(value=1, failure="x")
    with pytest.raises(ValueError, match="not neither"):
        RestRead[int]()


def test_a_read_that_was_not_sent_says_so() -> None:
    skipped = RestRead[int](failure="not attempted", attempted=False)
    assert skipped.attempted is False


def test_the_refused_symbols_of_a_watch_set_are_all_three_kinds_in_order() -> None:
    watch = WatchFacts(
        requested=("A", "B", "C"),
        watched=(),
        unknown=("A",),
        not_trading=("B",),
        over_limit=("C",),
    )
    assert watch.refused == ("A", "B", "C")
    assert WatchFacts(requested=(), watched=("A",)).refused == ()


# --- MarketFacts ----------------------------------------------------------------------------------


@pytest.mark.parametrize("seconds", [-1.0, float("nan"), float("inf")])
def test_the_window_is_a_finite_number_of_seconds_of_zero_or_more(seconds: float) -> None:
    with pytest.raises(ValueError, match="observed_s"):
        healthy_facts(observed_s=seconds)
    assert healthy_facts(observed_s=0.0).observed_s == 0.0


def test_the_host_moment_must_be_positive() -> None:
    with pytest.raises(ValueError, match="created_utc_ns"):
        healthy_facts(created_utc_ns=0)


def test_a_link_cannot_be_given_twice() -> None:
    connections = healthy_facts().connections
    with pytest.raises(ValueError, match="given twice"):
        healthy_facts(connections=(*connections, connections[0]))


def test_the_facts_know_the_listing_and_the_book_of_each_host() -> None:
    facts = healthy_facts()
    assert facts.listing_of(ContractVenue.USD_M) is facts.usdm_listing
    assert facts.listing_of(ContractVenue.COIN_M) is facts.coinm_listing
    assert facts.book_of(ContractVenue.USD_M) is facts.usdm_book
    assert facts.book_of(ContractVenue.COIN_M) is facts.coinm_book
    assert facts.usdm_listing == listing_of("fapi")


def test_scored_verdicts_leave_out_the_excluded_ones() -> None:
    facts = healthy_facts()
    assert len(facts.verdicts) == len(facts.scored) + 1
    assert all(not item.excluded for item in facts.scored)


def test_a_link_is_found_by_its_name() -> None:
    facts = healthy_facts()
    found = facts.connection("dstream/market")
    assert found is not None
    assert found.link == "dstream/market"
    assert facts.connection("nowhere/public") is None


def test_the_links_the_checks_cover_are_the_always_on_ones_then_the_others_in_report_order() -> (
    None
):
    connections = healthy_facts().connections
    assert link_names(connections) == (*ALWAYS_ON_LINKS, "dstream/public", "dstream/market")
    assert link_names(connections[:2]) == ALWAYS_ON_LINKS
    assert link_names(()) == ALWAYS_ON_LINKS
