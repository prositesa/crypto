"""The text of the ``market`` commands: pure rendering of finished facts and reports.

Everything is ASCII (the console of this PC is cp1256 and five symbols are Chinese), no line is
wider than 100 columns, a table stops at 25 rows and says how many more there are, and a fact that
was not read says "not read" instead of a number.
"""

from dataclasses import replace

import pytest

from tests.unit.marketcheck.support import (
    WATCHED,
    book_batch,
    healthy_facts,
    input_verdict,
    listing_of,
    make_health,
    scored_verdict,
    top_of,
)
from tests.unit.marketdata.support import estimate
from trader.adapters.binance.budget import BAN_MAXIMUM_S
from trader.admin.ctl import market_render as render
from trader.admin.ctl.market import universe_report
from trader.admin.ctl.render import LINE_WIDTH, MAX_ROWS, TIME_FORMAT
from trader.sys.marketcheck.facts import MarketFacts, RestRead
from trader.sys.marketcheck.report import evaluate_market_check
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader_domain.clock import NS_PER_S, OffsetEstimate, utc_datetime_from_ns
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import BookTopBatch
from trader_domain.market_ports import MarketRestFault
from trader_domain.market_quality import DataState, InputKind, SymbolVerdict

CONTINUATION = " " * 6
"""A line that continues the note of the row above it starts with this."""
CHINESE = ("币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT")


def check_text(facts: MarketFacts | None = None, *, show_all: bool = False) -> list[str]:
    facts = healthy_facts() if facts is None else facts
    return render.check_report_lines(facts, evaluate_market_check(facts), show_all=show_all)


def with_states(facts: MarketFacts, state: DataState, names: list[str]) -> MarketFacts:
    """``facts`` with the named scored symbols in ``state`` (a stale mark price)."""
    stale = input_verdict(InputKind.MARK, state, evidence=(("age_ms", 4_100),))
    changed = {name: scored_verdict(name, [stale]) for name in names}
    return replace(facts, verdicts=tuple(changed.get(v.symbol, v) for v in facts.verdicts))


def scored_names(facts: MarketFacts) -> list[str]:
    return [item.symbol for item in facts.scored]


def report_of(*statuses: CheckStatus) -> PreflightReport:
    return PreflightReport(
        subject="test",
        created_utc_ns=healthy_facts().created_utc_ns,
        checks=tuple(
            CheckResult(
                check_id=f"T.c{index}",
                title="t",
                status=status,
                observed="o",
                required="r",
                detail="" if status is CheckStatus.PASS else "why",
            )
            for index, status in enumerate(statuses)
        ),
    )


# --- shape ----------------------------------------------------------------------------------------


def test_the_report_of_a_healthy_run_is_ascii_and_fits_the_line_width() -> None:
    lines = check_text()
    assert lines
    assert all(line.isascii() for line in lines)
    assert all(len(line) <= LINE_WIDTH for line in lines), max(lines, key=len)
    assert lines[0].startswith("MARKET CHECK 2026-10-12 ")
    assert "window 60 s  public data, no key, read only" in lines[0]


def test_the_blocks_come_in_the_order_a_person_reads_them() -> None:
    lines = check_text()
    starts = ["CLOCK", "LATENCY", "GLOBAL", "WATCH", "FEEDS", "REST", "STATES", "FAMILY"]
    positions = [
        next(index for index, line in enumerate(lines) if line.startswith(label))
        for label in starts
    ]
    assert positions == sorted(positions)
    assert lines.index("CHECKS") > positions[-1]
    assert lines.index("RESULT") > lines.index("CHECKS")


def test_the_clock_block_shows_the_offset_and_the_round_trips_of_both_hosts() -> None:
    text = "\n".join(render.clock_block(healthy_facts()))
    assert "CLOCK   offset -129 ms +/-146 ms  OK" in text
    assert "REST rtt fapi 292 ms  dapi 185 ms" in text or "REST rtt" in text
    assert "292" in text
    assert "185" in text


def test_the_feed_block_has_one_row_per_link_with_the_rate_of_the_window() -> None:
    facts = healthy_facts()
    rows = render.feeds_block(facts)
    for name in ("fstream/public", "fstream/market", "dstream/public", "dstream/market"):
        assert sum(1 for row in rows if name in row) == 1
    first = next(row for row in rows if "fstream/public" in row)
    assert "LIVE" in first
    assert "200.0" in first  # 12,000 frames in 60 s
    assert "!bookTicker" in first


def test_a_link_that_is_not_healthy_gets_a_sentence() -> None:
    facts = healthy_facts()
    connections = tuple(
        replace(item, reconnects_1h=2, sequence_gaps=1, compression=False)
        if item.link == "fstream/public"
        else item
        for item in facts.connections
    )
    block = render.feeds_block(replace(facts, connections=connections))
    text = " ".join(" ".join(block).split())
    assert "2 reconnects in the last hour" in text
    assert "1 frames lost between the seam and the hub" in text
    assert "deflate not negotiated" in text


def test_the_states_and_family_blocks_count_the_scored_symbols_and_the_excluded_ones() -> None:
    facts = healthy_facts()
    states = " ".join(render.states_block(facts))
    assert f"FRESH {len(facts.scored)}" in states
    assert "QUIET 0" in states
    assert "EXCLUDED 1" in states  # OMGUSDT is SETTLING
    family = render.family_block(facts)
    assert family[0].startswith("FAMILY")
    assert [row.split()[0] for row in family[1:]] == ["USDT/USDC", "quarterly", "TradFi", "COIN-M"]
    perp = next(row for row in family if "USDT/USDC perpetual" in row)
    assert perp.split()[-4:] == ["26", "26", "0", "0"] or perp.split()[-3] == perp.split()[-4]


# --- the symbol table -----------------------------------------------------------------------------


def test_the_watched_symbols_are_always_listed_first_in_watch_order() -> None:
    rows = render.symbol_rows(healthy_facts(), show_all=False)
    assert [item.symbol for item in rows] == list(WATCHED)


def test_a_symbol_that_is_not_fresh_is_listed_worst_first() -> None:
    facts = healthy_facts()
    facts = with_states(facts, DataState.LAGGING, ["ALLUSDT"])
    facts = with_states(facts, DataState.GAP, ["BTCDOMUSDT"])
    rows = render.symbol_rows(facts, show_all=False)
    assert [item.symbol for item in rows[len(WATCHED) :]] == ["BTCDOMUSDT", "ALLUSDT"]


def test_excluded_symbols_are_never_listed_even_with_all() -> None:
    facts = healthy_facts()
    listed = {item.symbol for item in render.symbol_rows(facts, show_all=True)}
    assert "OMGUSDT" not in listed
    assert listed == set(scored_names(facts))


def test_the_table_stops_at_25_rows_and_says_how_many_more() -> None:
    facts = healthy_facts()
    others = [name for name in scored_names(facts) if name not in WATCHED]
    facts = with_states(facts, DataState.STALE, others)
    table = render.symbols_block(facts, show_all=False)
    rows = [line for line in table[1:-1] if not line.startswith(CONTINUATION)]
    assert len(rows) == MAX_ROWS
    assert table[-1] == f"  ... and {len(scored_names(facts)) - MAX_ROWS} more"
    assert table[0].lstrip().startswith("SYMBOL")


def test_all_lifts_the_limit_of_the_table() -> None:
    facts = healthy_facts()
    table = render.symbols_block(facts, show_all=True)
    rows = [line for line in table[1:] if not line.startswith(CONTINUATION)]
    assert len(rows) == len(scored_names(facts))
    assert not table[-1].startswith("  ... and")
    assert len(scored_names(facts)) > MAX_ROWS


def test_a_row_shows_the_ages_the_deviation_the_book_and_the_reason() -> None:
    facts = healthy_facts()
    price = input_verdict(InputKind.PRICE, DataState.LAGGING, evidence=(("deviation_cbps", 5_230),))
    mark = input_verdict(InputKind.MARK, DataState.STALE, evidence=(("age_ms", 4_100),))
    verdict = scored_verdict("BTCUSD_PERP", [price, mark])
    facts = replace(
        facts, verdicts=tuple(verdict if v.symbol == "BTCUSD_PERP" else v for v in facts.verdicts)
    )
    block = render.symbols_block(facts, show_all=False)
    row = next(r for r in block if "BTCUSD_PERP" in r)
    cells = row.split()
    assert cells[:3] == ["BTCUSD_PERP", "CM", "STALE"]
    assert "4.10" in row  # the age of the mark price
    assert "52.3" in cells  # 5,230 hundredths of a basis point
    assert "synced" in cells
    assert "reference" in " ".join(block)


def test_a_row_with_nothing_to_show_has_a_dash_not_a_zero() -> None:
    verdict = scored_verdict("ETHUSDT", [input_verdict(InputKind.MARK, DataState.FRESH)])
    stripped = replace(verdict, inputs=())
    facts = replace(healthy_facts(), verdicts=(stripped,))
    row = next(r for r in render.symbols_block(facts, show_all=True) if "ETHUSDT" in r)
    assert row.split()[3:6] == ["-", "-", "-"]


def test_the_chinese_names_are_escaped_and_the_table_still_fits() -> None:
    facts = with_states(healthy_facts(), DataState.STALE, list(CHINESE))
    lines = check_text(facts)
    assert all(line.isascii() for line in lines)
    assert all(len(line) <= LINE_WIDTH for line in lines)
    text = "\n".join(lines)
    assert "\\u5e01\\u5b89\\u4eba\\u751fUSDT" in text
    assert "\\u9f99\\u867eUSDT" in text


# --- unread facts ---------------------------------------------------------------------------------


def test_what_was_not_read_says_not_read() -> None:
    facts = healthy_facts()
    facts = replace(
        facts,
        clock=None,
        health=make_health(lag=None, loop_lag=None, rest_pool=None),
    )
    text = "\n".join(check_text(facts))
    assert "offset not read" in text
    assert "lag not read" in text
    assert "loop lag not read" in text
    assert "weight not read" in text


def test_a_clock_without_a_usable_sample_says_why() -> None:
    unusable = OffsetEstimate(
        state=estimate(0).state,
        reasons=estimate(0).reasons,
        offset_ns=None,
        uncertainty_ns=None,
        rtt_ns=None,
        sample_age_ns=None,
        samples_usable=0,
        samples_held=0,
    )
    text = "\n".join(render.clock_block(replace(healthy_facts(), clock=unusable)))
    assert "offset not usable (no sample)" in text


def test_no_link_is_said_in_words() -> None:
    text = "\n".join(render.feeds_block(replace(healthy_facts(), connections=())))
    assert "no WebSocket link exists" in text


def test_the_global_block_names_the_gate_and_the_reasons() -> None:
    text = "\n".join(render.global_block(healthy_facts()))
    assert text.startswith("GLOBAL")
    assert "OK  entry gate OPEN" in text


def hostile_report() -> PreflightReport:
    """A report whose text carries what a console must never receive: non-ASCII, control codes."""
    return PreflightReport(
        subject="test",
        created_utc_ns=healthy_facts().created_utc_ns,
        checks=(
            CheckResult(
                check_id="T.hostile",
                title="symbol 币安 under test",
                status=CheckStatus.WARN,
                observed="币安人生USDT \x1b[31mred\x1b[0m",
                required="龙虾USDT",
                detail="牛来 \x07",
            ),
        ),
    )


def test_the_last_step_makes_any_text_of_a_check_safe_for_the_console() -> None:
    lines = render.check_report_lines(healthy_facts(), hostile_report(), show_all=False)
    assert all(line.isascii() and line.isprintable() for line in lines)
    text = "\n".join(lines)
    assert "\\u5e01\\u5b89\\u4eba\\u751fUSDT" in text
    assert "\x1b" not in text
    assert "?[31mred?[0m" in text


def test_the_universe_report_makes_any_text_of_a_check_safe_too() -> None:
    lines = render.universe_report_lines(
        healthy_facts(),
        hostile_report(),
        families=frozenset(),
        failures=[("USD_M listing", "币")],
    )
    assert all(line.isascii() and line.isprintable() for line in lines)
    assert "\\u5e01" in "\n".join(lines)


# --- the wait notice ------------------------------------------------------------------------------


def test_no_notice_when_the_exchange_did_not_limit_anything() -> None:
    assert render.hold_off_lines(healthy_facts()) == []


@pytest.mark.parametrize(
    ("fields", "word", "status", "seconds"),
    [
        ({"pool_throttled": True}, "limited", "HTTP 429", "60"),
        ({"pool_banned": True}, "banned", "HTTP 418", "120"),
        ({"book": f"{MarketRestFault.THROTTLED.value}: slow"}, "limited", "HTTP 429", "60"),
        ({"book": f"{MarketRestFault.BANNED.value}: banned"}, "banned", "HTTP 418", "120"),
        ({"skipped": True}, "limited or banned", "HTTP 429 or 418", "120"),
    ],
)
def test_the_notice_says_what_happened_and_for_how_long_not_to_run_again(
    fields: dict[str, object], word: str, status: str, seconds: str
) -> None:
    facts = healthy_facts()
    pool = facts.health.rest_pool
    assert pool is not None
    changed = replace(
        pool,
        throttled=bool(fields.get("pool_throttled")),
        banned=bool(fields.get("pool_banned")),
    )
    facts = replace(facts, health=replace(facts.health, rest_pool=changed))
    if "book" in fields:
        facts = replace(facts, usdm_book=RestRead(failure=str(fields["book"])))
    if fields.get("skipped"):
        facts = replace(facts, coinm_book=RestRead(failure="not attempted", attempted=False))
    text = " ".join("\n".join(render.hold_off_lines(facts)).split())
    assert "WAIT BEFORE RUNNING AGAIN" in text
    assert f"The exchange {word} this IP address ({status})" in text
    assert f"(a wait of {seconds} s)" in text
    assert f"{seconds} s is only a minimum" in text  # no Retry-After came in these cases
    assert "does not remember the wait between runs" in text


def limited_facts(
    read: RestRead[BookTopBatch], *, ban_remaining_s: int | None = None
) -> MarketFacts:
    facts = healthy_facts()
    pool = facts.health.rest_pool
    assert pool is not None
    changed = replace(pool, banned=ban_remaining_s is not None, ban_remaining_s=ban_remaining_s)
    return replace(facts, usdm_book=read, health=replace(facts.health, rest_pool=changed))


def test_the_notice_names_the_wait_the_exchange_asked_for_and_the_moment_it_ends() -> None:
    """Hardening finding H6-F2: a 418 with Retry-After 777 printed 'at least 120 s'."""
    read = RestRead[BookTopBatch](
        failure=f"{MarketRestFault.BANNED.value}: banned",
        retry_after_ns=777 * NS_PER_S,
        asked_wait_s=777,
    )
    facts = limited_facts(read)
    text = " ".join("\n".join(render.hold_off_lines(facts)).split())
    until = utc_datetime_from_ns(facts.created_utc_ns + 777 * NS_PER_S).strftime(TIME_FORMAT)
    assert f"again before {until} (a wait of 777 s)" in text
    assert "The exchange asked for a wait of 777 s (its Retry-After)." in text
    assert "only a minimum" not in text


def test_the_notice_prints_the_longest_wait_it_knows_of() -> None:
    """A ban the pool still holds (a 418 seen by a read of the hub) outlasts the minimum."""
    no_header = RestRead[BookTopBatch](failure=f"{MarketRestFault.BANNED.value}: banned")
    text = " ".join(
        "\n".join(render.hold_off_lines(limited_facts(no_header, ban_remaining_s=500))).split()
    )
    assert "(a wait of 500 s)" in text
    assert "still refuses every request for that long" in text
    asked_less = RestRead[BookTopBatch](
        failure=f"{MarketRestFault.BANNED.value}: banned", asked_wait_s=200
    )
    facts = limited_facts(asked_less, ban_remaining_s=900)
    text = " ".join("\n".join(render.hold_off_lines(facts)).split())
    assert "(a wait of 900 s)" in text  # the pool holds longer than this read was asked to wait
    assert "The exchange asked for a wait of 200 s (its Retry-After)." in text
    capped = RestRead[BookTopBatch](
        failure=f"{MarketRestFault.BANNED.value}: banned", asked_wait_s=BAN_MAXIMUM_S + 1
    )
    text = " ".join("\n".join(render.hold_off_lines(limited_facts(capped))).split())
    assert f"(a wait of {BAN_MAXIMUM_S} s)" in text


def test_a_read_that_failed_for_another_reason_is_not_a_wait_notice() -> None:
    facts = replace(
        healthy_facts(), usdm_book=RestRead(failure=f"{MarketRestFault.TIMEOUT.value}: slow")
    )
    assert render.hold_off_lines(facts) == []


# --- the result -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("statuses", "head", "code"),
    [
        ((CheckStatus.PASS, CheckStatus.PASS), "PASSED: 2 of 2 checks passed (2 PASS).", 0),
        (
            (CheckStatus.PASS, CheckStatus.WARN),
            "PASSED with WARN: 2 of 2 checks passed (1 PASS, 1 WARN).",
            0,
        ),
        (
            (CheckStatus.PASS, CheckStatus.UNKNOWN),
            (
                "NOT VERIFIED: nothing failed, but 1 of 2 checks could not be verified "
                "(1 PASS, 1 UNKNOWN). UNKNOWN is never a pass."
            ),
            3,
        ),
        (
            (CheckStatus.UNKNOWN, CheckStatus.FAIL, CheckStatus.WARN),
            "FAILED: 1 of 3 checks failed (0 PASS, 1 WARN, 1 FAIL, 1 UNKNOWN).",
            1,
        ),
    ],
)
def test_the_result_says_the_same_thing_the_exit_code_does(
    statuses: tuple[CheckStatus, ...], head: str, code: int
) -> None:
    text = " ".join(" ".join(render.verdict_block(report_of(*statuses))).split())
    assert head in text
    assert f"exit code {code}" in text
    assert "It used no key, placed no order and changed nothing" in text


def test_the_result_counts_the_notes_that_are_not_part_of_it() -> None:
    facts = healthy_facts()
    text = " ".join(" ".join(render.verdict_block(evaluate_market_check(facts))).split())
    assert "items are listed under NOT VERIFIED" in text


# --- the universe ---------------------------------------------------------------------------------


def universe_facts() -> MarketFacts:
    return healthy_facts()


def test_the_universe_report_of_the_captured_listings_is_ascii_and_fits() -> None:
    facts = universe_facts()
    lines = render.universe_report_lines(facts, universe_report(facts), families=frozenset())
    assert all(line.isascii() for line in lines)
    assert all(len(line) <= LINE_WIDTH for line in lines), max(lines, key=len)
    text = "\n".join(lines)
    assert "5 symbols have a name outside ASCII" in text
    assert "\\u9f99\\u867eUSDT" in text


def test_a_family_filter_leaves_the_other_families_out_of_the_tables() -> None:
    facts = universe_facts()
    report = universe_report(facts)
    only = render.universe_report_lines(
        facts, report, families=frozenset({ContractFamily.QUARTERLY_DELIVERY})
    )
    head = "\n".join(only).split("\nCHECKS", 1)[0]
    assert "BTCUSDT_261225" in head
    assert "COIN-M CONTRACTS" not in head
    assert "TradFi" not in head


def test_a_listing_that_was_not_read_is_said_with_its_reason() -> None:
    facts = replace(
        healthy_facts(),
        usdm_listing=None,
        usdm_book=RestRead(failure="UNREACHABLE: connection refused"),
        exchange_ms=None,
    )
    notes = render.notes_block(facts, [("USD_M listing", "UNREACHABLE: connection refused")])
    text = " ".join(notes)
    assert "USD_M listing not read: UNREACHABLE: connection refused" in text
    assert "expired delivery rows cannot be told apart from unknown ones" in text


def test_expired_delivery_rows_in_the_book_are_noted_and_ignored() -> None:
    usdm = listing_of("fapi")
    expired = top_of(usdm.records[0], 9, 1_791_000_000_000)
    expired = replace(expired, symbol="BTCUSDT_260925")
    batch = book_batch(usdm, extra=[expired])
    facts = replace(healthy_facts(), usdm_book=RestRead(value=batch))
    notes = " ".join(render.notes_block(facts))
    assert "expired delivery rows in bookTicker: BTCUSDT_260925 (ignored)" in notes
    assert ContractVenue.USD_M.value in notes


def test_a_symbol_row_object_is_a_symbol_verdict() -> None:
    row = render.symbol_rows(healthy_facts(), show_all=False)[0]
    assert isinstance(row, SymbolVerdict)
