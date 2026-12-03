"""The stream checks (Phase 3, task T15): route probes, the control channel and the feeds.

The rule that the probes exist for (LIVE 2026-10-10, plan decision D17): the exchange ACKNOWLEDGES
any subscription, so an acknowledgement proves nothing; a stream on the wrong route is
acknowledged and silent. A dense cell that stays silent on a LIVE link is a FAIL, a sparse one is
UNKNOWN, and neither is ever a PASS.
"""

import re
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.marketcheck.support import (
    LINKS,
    healthy_facts,
    input_verdict,
    replace_cell,
    replace_link,
)
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader.sys.marketcheck.checks_streams import (
    CHECK_STREAM_CONTROL,
    check_feed,
    check_route,
    check_stream_control,
    feed_checks,
    route_check_id,
    route_checks,
)
from trader.sys.marketcheck.facts import CellKind, MarketFacts
from trader.sys.preflight.model import CHECK_ID_PATTERN, CheckResult, CheckStatus
from trader_domain.market_quality import DataState, InputKind, LinkPhase

PASS: Final = CheckStatus.PASS
WARN: Final = CheckStatus.WARN
FAIL: Final = CheckStatus.FAIL
UNKNOWN: Final = CheckStatus.UNKNOWN


def route_result(facts: MarketFacts, link: str, kind: str) -> CheckResult:
    """The route check of one cell of one link."""
    connection = next(item for item in facts.connections if item.link == link)
    cell = next(item for item in connection.cells if item.kind.value == kind)
    return check_route(facts, connection, cell)


# --- MD.route.* -----------------------------------------------------------------------------------


def test_a_healthy_run_answers_every_probe_with_one_check_per_cell() -> None:
    results = route_checks(healthy_facts())
    assert len(results) == 9
    assert {item.status for item in results} == {PASS}
    ids = [item.check_id for item in results]
    assert len(set(ids)) == 9
    assert "MD.route.fstream.public.book_top" in ids
    assert "MD.route.dstream.market.kline" in ids
    assert all(re.fullmatch(CHECK_ID_PATTERN, check_id) for check_id in ids)


def test_a_dense_cell_that_only_ever_got_an_acknowledgement_is_a_failure_not_a_pass() -> None:
    facts = replace_cell(healthy_facts(), "fstream/market", "session", frames=0, window_frames=0)
    facts = replace_link(facts, "fstream/market", control_replies=7)
    result = route_result(facts, "fstream/market", "session")
    assert result.status is FAIL
    assert "silent" in result.detail
    assert "7 control replies, which prove nothing" in result.detail


def test_a_sparse_cell_that_is_silent_is_unknown_never_pass_and_never_fail() -> None:
    facts = replace_cell(healthy_facts(), "fstream/market", "kline", frames=0, window_frames=0)
    result = route_result(facts, "fstream/market", "kline")
    assert result.status is UNKNOWN
    assert "silence proves nothing" in result.detail


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("session", FAIL), ("mark", FAIL), ("kline", UNKNOWN), ("depth", UNKNOWN)],
)
def test_frames_that_came_before_the_window_do_not_answer_the_probe(
    kind: str, expected: CheckStatus
) -> None:
    facts = replace_cell(healthy_facts(), "fstream/market", kind, frames=900, window_frames=0)
    facts = replace_cell(facts, "fstream/public", kind, frames=900, window_frames=0)
    link = "fstream/public" if kind == "depth" else "fstream/market"
    result = route_result(facts, link, kind)
    assert result.status is expected
    assert "none in it" in result.detail


def test_the_first_frame_deadline_is_a_boundary_of_the_window() -> None:
    silent = replace_cell(healthy_facts(), "fstream/market", "session", frames=0, window_frames=0)
    at_deadline = replace(silent, observed_s=10.0)
    below = replace(silent, observed_s=9.99)
    assert route_result(at_deadline, "fstream/market", "session").status is FAIL
    short = route_result(below, "fstream/market", "session")
    assert short.status is UNKNOWN
    assert "first-frame deadline of 10000 ms" in short.detail


def test_a_link_that_is_not_live_cannot_be_probed() -> None:
    facts = replace_link(healthy_facts(), "fstream/market", phase=LinkPhase.RECONNECTING)
    facts = replace_cell(facts, "fstream/market", "mark", frames=0, window_frames=0)
    result = route_result(facts, "fstream/market", "mark")
    assert result.status is UNKNOWN
    assert "RECONNECTING" in result.detail


def test_a_probe_that_saw_frames_in_the_window_passes_whatever_the_nature_of_the_cell() -> None:
    facts = replace_cell(healthy_facts(), "dstream/public", "book_top", frames=3, window_frames=3)
    assert route_result(facts, "dstream/public", "book_top").status is PASS


def test_the_probe_check_id_names_host_route_and_kind_and_nothing_else() -> None:
    facts = healthy_facts()
    cell = facts.connections[0].cells[0]
    assert route_check_id(cell) == f"MD.route.{cell.host}.{cell.route}.{cell.kind.value}"
    assert {kind.value for kind in CellKind} == {"book_top", "depth", "mark", "kline", "session"}


def test_the_title_says_whether_a_cell_is_dense_and_whether_it_carries_the_canary() -> None:
    facts = healthy_facts()
    result = route_result(facts, "fstream/public", "book_top")
    assert "dense, the canary of the link" in result.title
    assert "sparse" in route_result(facts, "fstream/public", "depth").title


# --- MD.stream.control ----------------------------------------------------------------------------


def test_every_link_live_means_the_listing_echoed_what_was_asked_for() -> None:
    result = check_stream_control(healthy_facts())
    assert result.check_id == CHECK_STREAM_CONTROL == "MD.stream.control"
    assert result.status is PASS
    assert "fstream/public LIVE" in result.observed


@pytest.mark.parametrize(
    "kind",
    [
        LinkFailureKind.ERROR_REPLY,
        LinkFailureKind.CONTROL_MISMATCH,
        LinkFailureKind.LIST_MISMATCH,
        LinkFailureKind.NO_REPLY,
        LinkFailureKind.SEND_FAILED,
    ],
)
def test_a_link_that_ended_on_a_control_fault_and_is_not_live_is_a_failure(
    kind: LinkFailureKind,
) -> None:
    facts = replace_link(
        healthy_facts(),
        "dstream/public",
        phase=LinkPhase.RECONNECTING,
        failure=kind,
        failure_detail="scripted",
    )
    result = check_stream_control(facts)
    assert result.status is FAIL
    assert kind.value in result.detail


def test_a_control_fault_that_was_repaired_is_a_warning() -> None:
    facts = replace_link(
        healthy_facts(),
        "dstream/public",
        failure=LinkFailureKind.LIST_MISMATCH,
        failure_detail="echo differed",
    )
    result = check_stream_control(facts)
    assert result.status is WARN
    assert "recovered" in result.detail


def test_a_link_that_has_not_been_listed_yet_is_unknown() -> None:
    facts = replace_link(healthy_facts(), "fstream/public", phase=LinkPhase.SUBSCRIBING)
    result = check_stream_control(facts)
    assert result.status is UNKNOWN
    assert "has not echoed" in result.detail


def test_a_rejected_plan_is_a_failure_even_when_the_link_is_live() -> None:
    facts = replace_link(healthy_facts(), "fstream/public", flags=(HealthFlag.PLAN_REJECTED,))
    assert check_stream_control(facts).status is FAIL


def test_a_failure_that_is_not_a_control_fault_is_not_one() -> None:
    facts = replace_link(
        healthy_facts(), "fstream/public", failure=LinkFailureKind.NETWORK, failure_detail="reset"
    )
    assert check_stream_control(facts).status is PASS


def test_no_connection_at_all_is_unknown() -> None:
    result = check_stream_control(healthy_facts(connections=()))
    assert result.status is UNKNOWN
    assert result.observed == "no connection exists"


# --- MD.feed.* ------------------------------------------------------------------------------------


def test_a_healthy_feed_passes_and_the_observed_text_has_the_numbers() -> None:
    result = check_feed(healthy_facts(), "fstream/public")
    assert result.check_id == "MD.feed.fstream-public"
    assert result.status is PASS
    assert "200.0/s" in result.observed
    assert "0 frame gaps" in result.observed
    assert "deflate on" in result.observed


def test_every_always_on_link_has_a_feed_check_and_so_has_every_other_link_that_exists() -> None:
    ids = [item.check_id for item in feed_checks(healthy_facts())]
    assert ids[:2] == ["MD.feed.fstream-public", "MD.feed.fstream-market"]
    assert set(ids) == {f"MD.feed.{name.replace('/', '-')}" for name in LINKS}
    only_two = healthy_facts(connections=healthy_facts().connections[:2])
    assert [item.check_id for item in feed_checks(only_two)] == ids[:2]


def test_a_link_that_does_not_exist_is_unknown_not_missing_from_the_report() -> None:
    facts = healthy_facts(connections=healthy_facts().connections[1:])
    result = check_feed(facts, "fstream/public")
    assert result.status is UNKNOWN
    assert "no connection fstream/public" in result.detail


def test_a_frame_lost_between_the_transport_and_the_hub_is_a_failure() -> None:
    result = check_feed(
        replace_link(healthy_facts(), "fstream/public", sequence_gaps=2), "fstream/public"
    )
    assert result.status is FAIL
    assert "2 frames were lost" in result.detail


def test_an_unplanned_reconnect_is_a_warning() -> None:
    result = check_feed(
        replace_link(healthy_facts(), "fstream/market", reconnects_1h=1), "fstream/market"
    )
    assert result.status is WARN
    assert "1 unplanned reconnects" in result.detail


def test_compression_that_was_not_negotiated_is_a_warning_on_a_live_link() -> None:
    result = check_feed(
        replace_link(healthy_facts(), "fstream/market", compression=False), "fstream/market"
    )
    assert result.status is WARN
    assert "permessage-deflate" in result.detail


def test_compression_is_not_judged_on_a_link_that_is_not_live() -> None:
    facts = replace_link(
        healthy_facts(),
        "fstream/market",
        phase=LinkPhase.RECONNECTING,
        compression=False,
        verdict=input_verdict(InputKind.CONNECTION, DataState.DISCONNECTED),
    )
    result = check_feed(facts, "fstream/market")
    assert result.status is FAIL
    assert "permessage-deflate" not in result.detail


def test_a_silent_canary_makes_the_feed_a_failure() -> None:
    dead = input_verdict(InputKind.CONNECTION, DataState.DISCONNECTED)
    result = check_feed(
        replace_link(healthy_facts(), "fstream/public", verdict=dead), "fstream/public"
    )
    assert result.status is FAIL
    assert "DISCONNECTED" in result.detail


def test_a_link_that_never_proved_a_canary_frame_is_unknown() -> None:
    unproven = input_verdict(InputKind.CONNECTION, DataState.UNKNOWN)
    result = check_feed(
        replace_link(healthy_facts(), "dstream/market", verdict=unproven), "dstream/market"
    )
    assert result.status is UNKNOWN


def test_a_link_without_a_hub_verdict_is_unknown() -> None:
    result = check_feed(
        replace_link(healthy_facts(), "dstream/market", verdict=None), "dstream/market"
    )
    assert result.status is UNKNOWN
    assert "published no verdict" in result.detail


def test_a_blocking_health_flag_is_a_failure() -> None:
    flagged = replace_link(
        healthy_facts(),
        "fstream/public",
        phase=LinkPhase.RECONNECTING,
        flags=(HealthFlag.RATE_LIMITED,),
    )
    result = check_feed(flagged, "fstream/public")
    assert result.status is FAIL
    assert "RATE_LIMITED" in result.detail


def test_the_feed_observed_text_is_ascii_and_short() -> None:
    result = check_feed(healthy_facts(), "fstream/public")
    assert result.observed.isascii()
    assert len(result.observed) < 600
