"""The assembly of link facts from the hub's diagnostics (Phase 3, task T15).

The hub's link counters are LIVE objects that keep counting, so a snapshot must be a copy; a probe
cell counts the frames of the window as the difference of two snapshots; a per-symbol cell is only
expected on a host that a watched symbol rides (read from the links of the books, so that the
setting ``stream.coinm_host`` does not matter to the check).
"""

from typing import Final

from tests.unit.marketcheck.support import (
    NOW,
    S,
    book_health,
    input_verdict,
    link_status,
    make_diagnostics,
)
from trader.marketdata.ingest import LinkCounters
from trader.marketdata.link import HealthFlag, LinkFailure, LinkFailureKind
from trader.sys.marketcheck.facts import CellKind, ProbeCell, link_order_key
from trader.sys.marketcheck.gather import (
    NO_SNAPSHOT,
    LinkSnapshot,
    all_connection_facts,
    connection_facts,
    connection_verdicts,
    kind_counts,
    probe_cells,
    snapshot_links,
    watched_hosts,
)
from trader_domain.market_quality import (
    ConnectionVerdict,
    DataState,
    InputKind,
    LinkPhase,
)

BOTH_HOSTS: Final = frozenset({"fstream", "dstream"})


def cell_map(cells: tuple[ProbeCell, ...]) -> dict[str, tuple[int, int]]:
    return {cell.kind.value: (cell.frames, cell.window_frames) for cell in cells}


def test_a_snapshot_is_a_copy_of_the_counters_and_does_not_move_with_them() -> None:
    counters = LinkCounters(book_tops=10, depth_events=4)
    status = link_status("fstream/public", frames=30, bytes_received=900, counters=counters)
    snapshot = snapshot_links(make_diagnostics(links=(status,)))["fstream/public"]
    counters.book_tops += 500
    assert snapshot.frames == 30
    assert snapshot.bytes_received == 900
    assert snapshot.kinds[CellKind.BOOK_TOP] == 10
    assert snapshot.kinds[CellKind.DEPTH] == 4
    assert kind_counts(counters)[CellKind.BOOK_TOP] == 510


def test_the_window_frames_of_a_cell_are_the_difference_to_the_snapshot_at_its_start() -> None:
    before = LinkSnapshot(frames=100, bytes_received=1, kinds={CellKind.BOOK_TOP: 60})
    status = link_status("fstream/public", counters=LinkCounters(book_tops=260, depth_events=40))
    cells = cell_map(probe_cells(status, before, BOTH_HOSTS))
    assert cells == {"book_top": (260, 200), "depth": (40, 40)}


def test_a_link_that_did_not_exist_at_the_start_counts_everything_as_the_window() -> None:
    status = link_status("fstream/market", counters=LinkCounters(mark_frames=70, sessions=30))
    cells = cell_map(probe_cells(status, NO_SNAPSHOT, frozenset()))
    assert cells == {"mark": (70, 70), "session": (30, 30)}


def test_a_per_symbol_cell_exists_only_on_a_host_that_a_watched_symbol_rides() -> None:
    market = link_status("fstream/market", counters=LinkCounters(mark_frames=5, klines=2))
    public = link_status("fstream/public", counters=LinkCounters(book_tops=5, depth_events=2))
    assert set(cell_map(probe_cells(market, NO_SNAPSHOT, frozenset()))) == {"mark", "session"}
    assert set(cell_map(probe_cells(market, NO_SNAPSHOT, frozenset({"fstream"})))) == {
        "mark",
        "session",
        "kline",
    }
    assert set(cell_map(probe_cells(public, NO_SNAPSHOT, frozenset()))) == {"book_top"}
    assert set(cell_map(probe_cells(public, NO_SNAPSHOT, frozenset({"dstream"})))) == {"book_top"}
    assert set(cell_map(probe_cells(public, NO_SNAPSHOT, frozenset({"fstream"})))) == {
        "book_top",
        "depth",
    }


def test_the_dstream_links_have_their_canary_cells_and_per_symbol_cells_on_demand() -> None:
    public = link_status("dstream/public", canary="btcusd_perp@depth@100ms")
    market = link_status("dstream/market", canary="btcusd_perp@markPrice@1s")
    assert set(cell_map(probe_cells(public, NO_SNAPSHOT, frozenset()))) == {"depth"}
    assert set(cell_map(probe_cells(public, NO_SNAPSHOT, frozenset({"dstream"})))) == {
        "depth",
        "book_top",
    }
    assert set(cell_map(probe_cells(market, NO_SNAPSHOT, frozenset()))) == {"mark"}
    assert set(cell_map(probe_cells(market, NO_SNAPSHOT, frozenset({"dstream"})))) == {
        "mark",
        "kline",
    }


def test_the_density_and_the_canary_of_a_cell_come_from_the_route_table() -> None:
    cells = probe_cells(link_status("fstream/market"), NO_SNAPSHOT, BOTH_HOSTS)
    by_kind = {cell.kind: cell for cell in cells}
    assert by_kind[CellKind.MARK].dense
    assert by_kind[CellKind.MARK].carries_canary
    assert by_kind[CellKind.SESSION].dense
    assert not by_kind[CellKind.SESSION].carries_canary
    assert not by_kind[CellKind.KLINE].dense


def test_the_hosts_of_the_watched_symbols_are_read_from_the_links_of_their_books() -> None:
    books = (
        book_health("BTCUSDT", "fstream/public"),
        book_health("BTCUSD_PERP", "dstream/public"),
        book_health("ETHUSDT", "fstream/public", standby=True),
    )
    assert watched_hosts(make_diagnostics(books=books)) == BOTH_HOSTS
    only_fstream = (
        book_health("BTCUSDT", "fstream/public"),
        book_health("BTCUSD_PERP", "fstream/public"),
    )
    assert watched_hosts(make_diagnostics(books=only_fstream)) == frozenset({"fstream"})
    standby_only = (book_health("BTCUSD_PERP", "dstream/public", standby=True),)
    assert watched_hosts(make_diagnostics(books=standby_only)) == frozenset()
    assert watched_hosts(make_diagnostics(books=())) == frozenset()


def test_the_facts_of_a_link_carry_ages_failures_flags_and_the_window_deltas() -> None:
    failure = LinkFailure(LinkFailureKind.LIST_MISMATCH, "echo differed")
    status = link_status(
        "dstream/public",
        phase=LinkPhase.RECONNECTING,
        frames=1_000,
        bytes_received=50_000,
        sequence_gaps=1,
        reconnects_1h=2,
        last_frame_mono_ns=NOW - 3 * S,
        last_canary_mono_ns=None,
        compression=False,
        last_failure=failure,
        flags=frozenset({HealthFlag.RATE_LIMITED, HealthFlag.PLAN_REJECTED}),
        counters=LinkCounters(control_replies=6, canary_frames=900, depth_events=900),
    )
    verdict = input_verdict(InputKind.CONNECTION, DataState.DISCONNECTED)
    facts = connection_facts(
        status,
        before=LinkSnapshot(frames=400, bytes_received=20_000, kinds={}),
        verdict=verdict,
        hosts_with_symbols=BOTH_HOSTS,
        now_mono_ns=NOW,
    )
    assert (facts.link, facts.host, facts.route) == ("dstream/public", "dstream", "public")
    assert facts.phase is LinkPhase.RECONNECTING
    assert (facts.frames, facts.window_frames) == (1_000, 600)
    assert (facts.bytes_received, facts.window_bytes) == (50_000, 30_000)
    assert facts.last_frame_age_ms == 3_000
    assert facts.last_canary_age_ms is None
    assert facts.failure is LinkFailureKind.LIST_MISMATCH
    assert facts.failure_detail == "echo differed"
    assert facts.flags == (HealthFlag.PLAN_REJECTED, HealthFlag.RATE_LIMITED)
    assert (facts.control_replies, facts.canary_frames) == (6, 900)
    assert facts.verdict is verdict
    assert {cell.kind for cell in facts.cells} == {CellKind.DEPTH, CellKind.BOOK_TOP}


def test_a_counter_that_went_back_never_gives_a_negative_window() -> None:
    status = link_status("fstream/public", frames=10, bytes_received=5)
    facts = connection_facts(
        status,
        before=LinkSnapshot(frames=99, bytes_received=99, kinds={CellKind.BOOK_TOP: 99}),
        verdict=None,
        hosts_with_symbols=frozenset(),
        now_mono_ns=NOW,
    )
    assert (facts.window_frames, facts.window_bytes) == (0, 0)
    assert all(cell.window_frames == 0 for cell in facts.cells)


def test_an_age_is_never_negative_when_a_frame_is_stamped_after_now() -> None:
    status = link_status("fstream/public", last_frame_mono_ns=NOW + S)
    facts = connection_facts(
        status, before=NO_SNAPSHOT, verdict=None, hosts_with_symbols=frozenset(), now_mono_ns=NOW
    )
    assert facts.last_frame_age_ms == 0


def test_all_links_are_listed_in_report_order_and_a_new_link_has_no_earlier_snapshot() -> None:
    diagnostics = make_diagnostics(
        links=(
            link_status("fstream/public", frames=50),
            link_status("dstream/market", frames=10),
            link_status("fstream/market", frames=20),
        )
    )
    facts = all_connection_facts(
        diagnostics,
        before={"fstream/public": LinkSnapshot(frames=30, bytes_received=0, kinds={})},
        verdicts={"fstream/market": input_verdict(InputKind.CONNECTION, DataState.FRESH)},
        now_mono_ns=NOW,
    )
    assert [item.link for item in facts] == ["fstream/public", "fstream/market", "dstream/market"]
    assert link_order_key("zzz/other") > link_order_key("dstream/market")
    assert [item.window_frames for item in facts] == [20, 20, 10]
    assert [item.verdict is not None for item in facts] == [False, True, False]


def test_connection_verdicts_are_keyed_by_the_name_of_the_link() -> None:
    fresh = input_verdict(InputKind.CONNECTION, DataState.FRESH)
    found = connection_verdicts([ConnectionVerdict(connection_id="fstream/public", verdict=fresh)])
    assert found == {"fstream/public": fresh}
