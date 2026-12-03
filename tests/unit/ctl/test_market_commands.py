"""``market universe`` and ``market check`` as a user runs them (Phase 3, task T16).

The hub is the real one over fakes (``market_support.ScenarioMarketWiring``): captured listings,
a fake stream transport, virtual time that a pump moves while the command waits. What is pinned
here is the contract of the commands: the plan line comes before the first request, the exit code
follows the report, a usage error sends nothing and echoes nothing, a failure is a message and a
code (never a traceback), and nothing but ASCII reaches the console.
"""

import re
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.ctl.leak_support import canary
from tests.unit.ctl.market_support import (
    ScenarioMarketWiring,
    make_wiring,
    run_market_ctl,
)
from tests.unit.ctl.support import clean_wiring, run_ctl
from tests.unit.domain.market_support import FETCHED_UTC_NS
from tests.unit.marketcheck.support import healthy_facts, input_verdict, scored_verdict
from tests.unit.marketdata.support import full_universe
from trader.admin.ctl import app, market
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
    EXIT_USAGE,
)
from trader.admin.ctl.market_plan import check_plan, universe_plan
from trader.sys.marketcheck.facts import MarketFacts
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTop, DataSource
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import DataState, InputKind

CHECK = ["market", "check", "--seconds", "20", "--symbols", "BTCUSDT,BTCUSD_PERP"]
THROTTLE = MarketRestError(MarketRestFault.THROTTLED, "too many requests", http_status=429)
BAN = MarketRestError(MarketRestFault.BANNED, "ip banned", http_status=418)
DOWN = MarketRestError(MarketRestFault.UNREACHABLE, "connection refused")


def lines_of(text: str) -> list[str]:
    return text.splitlines()


# --- the words of the command line ----------------------------------------------------------------


def test_the_usage_lists_both_market_commands_next_to_the_others() -> None:
    text = "\n".join(app.usage_lines())
    assert "market universe [--family perp|quarterly|tradfi|coinm]" in text
    assert "market check [--seconds N] [--symbols S1,S2 | --families F1,F2] [--all]" in text
    assert "exchange ping" in text
    assert "exchange status" not in text  # Retired with the Core vault (P6R-08).
    assert "exit codes: 0 all checks passed" in text


@pytest.mark.parametrize(
    "argv",
    [
        ["market"],
        ["market", "frobnicate"],
        ["market", "universe", "extra"],
        ["market", "universe", "--family", "bogus"],
        ["market", "check", "--seconds", "0"],
        ["market", "check", "--seconds", "9999"],
        ["market", "check", "--symbols", "BTC USDT"],
        ["market", "check", "--symbols", "BTCUSDT", "--families", "perp"],
        ["market", "check", "--bogus"],
        ["market", "watch", "--interval-s", "0"],
        ["market", "book"],
    ],
)
def test_a_bad_market_line_prints_the_usage_and_sends_nothing(argv: list[str]) -> None:
    wiring = make_wiring()
    result = run_market_ctl(argv, wiring)
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert "market universe" in result.stderr
    assert wiring.events == []
    assert wiring.rig.rest.calls == []


def test_the_usage_never_echoes_what_was_typed() -> None:
    typed = canary("TYPED")
    wiring = make_wiring()
    for argv in (
        ["market", typed],
        ["market", "check", "--symbols", f"{typed} X"],
        ["market", "check", "--seconds", typed],
        ["market", "universe", typed],
    ):
        result = run_market_ctl(argv, wiring)
        assert result.code == EXIT_USAGE
        assert typed not in result.everything
    assert wiring.events == []


def test_the_exchange_dispatcher_does_not_run_the_market_group() -> None:
    wiring = clean_wiring()
    result = run_ctl(["market", "universe"], wiring)
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert wiring.events == []
    assert wiring.adapter.calls == []


def test_the_market_dispatcher_runs_nothing_but_the_market_group() -> None:
    wiring = make_wiring()
    for argv in ([], ["exchange", "ping"], ["key", "list"], ["secret", "list"]):
        result = run_market_ctl(argv, wiring)
        assert result.code == EXIT_USAGE
        assert result.stdout == ""
    assert wiring.events == []


# --- the plan line comes first --------------------------------------------------------------------


def test_the_universe_says_what_it_will_ask_before_the_first_request() -> None:
    wiring = make_wiring(candles=False)
    result = run_market_ctl(["market", "universe"], wiring)
    printed = "\n".join(universe_plan().lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert wiring.events == ["runtime", "closed"]
    assert len(wiring.rig.rest.calls) == 5  # what the sentence said


def test_the_check_says_what_it_will_ask_before_the_first_request() -> None:
    wiring = make_wiring()
    result = run_market_ctl(CHECK, wiring)
    plan = check_plan(wiring.market_settings(), seconds=20, symbols=("BTCUSDT", "BTCUSD_PERP"))
    printed = "\n".join(plan.lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert " ".join(plan.lines()) == plan.sentence()
    assert wiring.events[:3] == ["market_settings", "runtime", "closed"]


def test_the_plan_line_is_printed_even_when_the_run_cannot_start() -> None:
    wiring = make_wiring(candles=False)
    wiring.runtime_error = RuntimeError(canary("DETAIL"))
    result = run_market_ctl(["market", "universe"], wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stdout == "\n".join(universe_plan().lines()) + "\n"


# --- market universe ------------------------------------------------------------------------------


def test_the_universe_lists_the_four_families_and_passes_on_the_captured_listings() -> None:
    wiring = make_wiring(candles=False)
    result = run_market_ctl(["market", "universe"], wiring)
    assert result.code == EXIT_OK
    assert result.stderr == ""
    for heading in (
        "MARKET UNIVERSE ",
        "FAMILY ",
        "MARGIN ASSETS of the TRADING contracts",
        "QUARTERLY CONTRACTS",
        "COIN-M CONTRACTS (3)",
        "CHECKS",
        "RESULT",
    ):
        assert heading in result.stdout
    for check_id in (
        "MD.listing.parse",
        "MD.listing.families",
        "MD.listing.cross",
        "MD.listing.cross.coinm",
    ):
        assert f"[PASS]    {check_id}" in result.stdout
    assert "exit code 0" in result.stdout
    assert "BTCUSDT_261225" in result.stdout
    assert "delivers 2026-12-25" in result.stdout


def test_the_universe_reads_five_things_and_leaves_the_hub_stopped() -> None:
    wiring = make_wiring(candles=False)
    run_market_ctl(["market", "universe"], wiring)
    names = sorted(call.name for call in wiring.rig.rest.calls)
    assert names == ["book_tickers", "book_tickers", "listing", "listing", "time"]
    assert not wiring.rig.hub.running
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.rig.events == []  # no connection was ever tried


@pytest.mark.parametrize(
    ("word", "groups", "sections"),
    [
        ("coinm", ["COIN-M"], ["COIN-M CONTRACTS (3)", "QUARTERLY CONTRACTS"]),
        ("tradfi", ["TradFi"], []),
        ("quarterly", ["quarterly"], ["QUARTERLY CONTRACTS"]),
        ("perp", ["USDT/USDC perpetual"], []),
    ],
)
def test_the_universe_can_show_one_family(
    word: str, groups: list[str], sections: list[str]
) -> None:
    result = run_market_ctl(["market", "universe", "--family", word], make_wiring(candles=False))
    assert result.code == EXIT_OK
    head = result.stdout.split("\nCHECKS", 1)[0]
    table = head.split("FAMILY ", 1)[1].split("MARGIN ASSETS", 1)[0].splitlines()[1:-2]
    assert [row.split("  ")[1].strip() for row in table] == groups
    for heading in ("COIN-M CONTRACTS", "QUARTERLY CONTRACTS"):
        assert (heading in head) == any(item.startswith(heading) for item in sections), heading


def _full_universe_wiring() -> ScenarioMarketWiring:
    wiring = make_wiring(candles=False)
    usdm, coinm = full_universe()
    wiring.rig.rest.listings = {ContractVenue.USD_M: usdm, ContractVenue.COIN_M: coinm}
    wiring.rig.rest.extra_tops[ContractVenue.USD_M].append(
        BookTop(
            symbol="BTCUSDT_260925",
            bid=Decimal(1),
            bid_qty=Decimal(1),
            ask=Decimal(2),
            ask_qty=Decimal(1),
            update_id=7,
            event_ms=FETCHED_UTC_NS // 1_000_000,
            tx_ms=FETCHED_UTC_NS // 1_000_000,
            source=DataSource.REST,
        )
    )
    return wiring


def test_the_universe_of_954_contracts_counts_the_families_and_prints_only_ascii() -> None:
    wiring = _full_universe_wiring()
    result = run_market_ctl(["market", "universe"], wiring)
    assert result.stdout.isascii()
    assert result.stderr == ""
    text = result.stdout
    assert re.search(r"USDT/USDC perpetual\s+703\s+568\s+PENDING_TRADING 1, SETTLING 134", text)
    assert re.search(r"TradFi\s+217\s+217", text)
    assert re.search(r"total\s+954\s+819", text)
    assert "USDT/USDC perpetual: USDT 525, USDC 38, U 2, USD1 2, BTC 1" in text
    assert "types: CURRENT_QUARTER 5, NEXT_QUARTER 5, PERPETUAL 20" in text
    # the five Chinese-named symbols, with backslash escapes
    assert "5 symbols have a name outside ASCII" in text
    assert "\\u5e01\\u5b89\\u4eba\\u751f" in text
    assert "expired delivery rows in bookTicker: BTCUSDT_260925 (ignored)" in text


def test_the_universe_with_a_down_network_is_not_verified_and_says_which_read_failed() -> None:
    wiring = make_wiring(candles=False)
    wiring.rig.rest.broken = {"listing": DOWN, "time": DOWN, "book_tickers": DOWN}
    result = run_market_ctl(["market", "universe"], wiring)
    assert result.code == EXIT_UNVERIFIED
    assert "USD_M listing not read: UNREACHABLE" in result.stdout
    assert "COIN_M bookTicker not read: UNREACHABLE" in result.stdout
    assert "exchange time not read" in result.stdout
    assert "[UNKNOWN] MD.listing.parse" in result.stdout
    assert "[PASS]" not in result.stdout.split("CHECKS", 1)[1]
    assert "WAIT BEFORE RUNNING AGAIN" not in result.stdout


@pytest.mark.parametrize(
    ("error", "word", "status"),
    [(THROTTLE, "limited", "HTTP 429"), (BAN, "banned", "HTTP 418")],
)
def test_the_universe_stops_at_a_429_or_a_418_and_says_how_long_to_wait(
    error: MarketRestError, word: str, status: str
) -> None:
    wiring = make_wiring(candles=False)
    wiring.rig.rest.failures = {"listing": [error]}
    result = run_market_ctl(["market", "universe"], wiring)
    assert result.code == EXIT_UNVERIFIED
    assert [call.name for call in wiring.rig.rest.calls] == ["listing"]  # nothing more was sent
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
    assert f"The exchange {word} this IP address ({status})" in result.stdout
    assert "does not remember the wait between runs" in result.stdout


# --- market check ---------------------------------------------------------------------------------


def test_the_check_prints_every_block_and_every_check() -> None:
    wiring = make_wiring()
    result = run_market_ctl(CHECK, wiring)
    assert result.stderr == ""
    lines = lines_of(result.stdout)
    assert any(line.startswith("MARKET CHECK 2026-10-10 ") for line in lines)
    for label in (
        "CLOCK ",
        "LATENCY ",
        "GLOBAL ",
        "WATCH ",
        "FEEDS ",
        "REST ",
        "STATES ",
        "FAMILY ",
    ):
        assert any(line.startswith(label) for line in lines), label
    assert any(line.startswith("  SYMBOL ") for line in lines)
    assert "CHECKS" in lines
    assert lines.count("RESULT") == 1
    assert "MD.hub.ready" in result.stdout
    assert "MI-Q03.book.0" in result.stdout
    assert "MD.breadth" in result.stdout
    assert "NOT VERIFIED BY THIS RUN" in result.stdout
    assert "MD.weekend" in result.stdout  # 2026-10-10 is a Saturday
    assert all(len(line) <= 100 for line in lines), max(lines, key=len)


def test_the_check_watches_what_it_was_told_and_lists_those_symbols_first() -> None:
    wiring = make_wiring()
    result = run_market_ctl(CHECK, wiring)
    assert "WATCH   2 symbols: BTCUSDT, BTCUSD_PERP" in result.stdout
    table = result.stdout.split("  SYMBOL ", 1)[1].splitlines()[1:3]
    assert table[0].split()[0] == "BTCUSDT"
    assert table[1].split()[0] == "BTCUSD_PERP"
    assert "reference" in table[0]


def test_a_symbol_the_hub_refuses_is_named_with_its_reason() -> None:
    wiring = make_wiring()
    result = run_market_ctl(
        ["market", "check", "--seconds", "20", "--symbols", "BTCUSDT,NOSUCHUSDT,OMGUSDT"], wiring
    )
    assert "refused, not listed: NOSUCHUSDT" in result.stdout
    assert "refused, not TRADING: OMGUSDT" in result.stdout


def test_a_silent_dense_stream_fails_the_check_and_a_quiet_sparse_one_leaves_it_unverified() -> (
    None
):
    silent = run_market_ctl(CHECK, make_wiring())
    assert silent.code == EXIT_CHECK_FAILED
    assert "[FAIL]    MD.route.fstream.market.session" in silent.stdout
    assert "FAILED: 1 of 37 checks failed" in silent.stdout
    flowing = run_market_ctl(CHECK, make_wiring(sessions=True))
    assert flowing.code == EXIT_UNVERIFIED  # sparse streams that stayed silent prove nothing
    assert "[FAIL]" not in flowing.stdout
    assert "[UNKNOWN] MD.route.fstream.public.depth" in flowing.stdout
    assert "NOT VERIFIED: nothing failed, but" in flowing.stdout


def test_the_check_starts_the_hub_and_stops_it_and_leaves_nothing_behind() -> None:
    wiring = make_wiring()
    run_market_ctl(CHECK, wiring)
    hub = wiring.rig.hub
    assert not hub.running
    assert hub.live_tasks == 0
    assert hub.leaked_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"


def test_a_429_during_the_check_prints_the_wait_notice() -> None:
    wiring = make_wiring()
    wiring.rig.rest.failures = {"book_tickers": [THROTTLE]}
    result = run_market_ctl(CHECK, wiring)
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
    assert "The exchange limited this IP address (HTTP 429)" in result.stdout


def test_the_check_output_is_ascii_even_when_a_chinese_named_symbol_is_in_the_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    facts = chinese_facts()
    install(monkeypatch, facts, report_of(CheckStatus.PASS))
    result = run_market_ctl(["market", "check", "--symbols", "BTCUSDT"], make_wiring())
    assert result.stdout.isascii()
    assert "\\u5e01\\u5b89\\u4eba\\u751f" in result.stdout  # 币安人生USDT, escaped
    assert result.stdout.count("\\u5e01") >= 1


# --- the exit code follows the report -------------------------------------------------------------


def report_of(*statuses: CheckStatus) -> PreflightReport:
    checks = tuple(
        CheckResult(
            check_id=f"T.check{index}",
            title="a check",
            status=status,
            observed="seen",
            required="wanted",
            detail="" if status is CheckStatus.PASS else "the reason",
        )
        for index, status in enumerate(statuses)
    )
    return PreflightReport(subject="test", created_utc_ns=FETCHED_UTC_NS, checks=checks)


def chinese_facts() -> MarketFacts:
    """The healthy facts with the Chinese-named symbols STALE (so they are listed) and watched."""
    names = ["币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT"]
    stale = input_verdict(InputKind.MARK, DataState.STALE)
    changed = {name: scored_verdict(name, [stale]) for name in names}
    facts = healthy_facts()
    verdicts = tuple(changed.get(item.symbol, item) for item in facts.verdicts)
    watch = replace(facts.watch, watched=(*facts.watch.watched, names[0]))
    return replace(facts, verdicts=verdicts, watch=watch)


def install(monkeypatch: pytest.MonkeyPatch, facts: MarketFacts, report: PreflightReport) -> None:
    async def collect(runtime: object, plan: object, seconds: object) -> MarketFacts:
        del runtime, plan, seconds
        return facts

    monkeypatch.setattr(market, "collect_market_facts", collect)
    monkeypatch.setattr(market, "evaluate_market_check", lambda _facts: report)


@pytest.mark.parametrize(
    ("statuses", "code"),
    [
        ((CheckStatus.PASS,), EXIT_OK),
        ((CheckStatus.PASS, CheckStatus.WARN), EXIT_OK),
        ((CheckStatus.WARN,), EXIT_OK),
        ((CheckStatus.FAIL,), EXIT_CHECK_FAILED),
        ((CheckStatus.PASS, CheckStatus.FAIL, CheckStatus.WARN), EXIT_CHECK_FAILED),
        ((CheckStatus.UNKNOWN,), EXIT_UNVERIFIED),
        ((CheckStatus.PASS, CheckStatus.UNKNOWN), EXIT_UNVERIFIED),
        ((CheckStatus.UNKNOWN, CheckStatus.FAIL), EXIT_CHECK_FAILED),
    ],
)
def test_the_exit_code_of_the_check_follows_the_worst_status(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[CheckStatus, ...], code: int
) -> None:
    install(monkeypatch, healthy_facts(), report_of(*statuses))
    result = run_market_ctl(["market", "check"], make_wiring())
    assert result.code == code
    assert f"exit code {code}" in result.stdout


def test_a_warn_passes_but_the_result_names_it_and_unknown_never_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, healthy_facts(), report_of(CheckStatus.PASS, CheckStatus.WARN))
    warned = run_market_ctl(["market", "check"], make_wiring())
    assert "PASSED with WARN: 2 of 2 checks passed" in warned.stdout
    assert "WARN (it passes; read its reason under CHECKS): T.check1." in warned.stdout
    install(monkeypatch, healthy_facts(), report_of(CheckStatus.PASS, CheckStatus.UNKNOWN))
    unknown = run_market_ctl(["market", "check"], make_wiring())
    flat = " ".join(unknown.stdout.split())
    assert "NOT VERIFIED: nothing failed, but 1 of 2 checks could not be verified" in flat
    assert "UNKNOWN is never a pass." in flat
    assert "PASSED" not in unknown.stdout


# --- the command could not run --------------------------------------------------------------------


@pytest.mark.parametrize("argv", [CHECK, ["market", "universe"]])
def test_a_run_that_cannot_start_exits_four_and_shows_only_the_type_of_the_error(
    argv: list[str],
) -> None:
    secret = canary("DETAIL")
    wiring = make_wiring()
    wiring.runtime_error = RuntimeError(f"the transport cannot be built {secret}")
    result = run_market_ctl(argv, wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stderr == "error: unexpected RuntimeError; no detail is shown\n"
    assert secret not in result.everything
    assert "RESULT" not in result.stdout


def test_ctrl_c_is_a_message_and_a_code_not_a_traceback() -> None:
    wiring = make_wiring()
    wiring.runtime_error = KeyboardInterrupt()
    result = run_market_ctl(CHECK, wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stderr == "error: interrupted; nothing was changed\n"


def test_bad_configuration_found_before_the_plan_is_printed_exits_four() -> None:
    wiring = make_wiring()
    wiring.settings_error = ValueError(canary("CONFIG"))
    result = run_market_ctl(CHECK, wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stdout == ""
    assert result.stderr == "error: unexpected ValueError; no detail is shown\n"
    assert wiring.events == ["market_settings"]  # runtime was never entered


def test_an_error_inside_the_run_closes_the_hub_and_the_transports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BoomError(Exception):
        pass

    async def explode(runtime: object, plan: object, seconds: object) -> MarketFacts:
        del runtime, plan, seconds
        raise BoomError

    monkeypatch.setattr(market, "collect_market_facts", explode)
    wiring = make_wiring()
    result = run_market_ctl(CHECK, wiring)
    assert result.code == EXIT_NOT_RUN
    assert "unexpected BoomError" in result.stderr
    assert wiring.events[-1] == "closed"
    assert not wiring.rig.hub.running


def test_the_result_never_says_it_traded_or_used_a_key() -> None:
    result = run_market_ctl(["market", "universe"], make_wiring(candles=False))
    assert "No key. No order." in result.stdout
    assert "placed no order" in result.stdout or "placed no order" in result.stdout.replace(
        "\n", " "
    )
