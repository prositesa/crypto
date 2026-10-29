"""Review finding F5: what an adapter's reads noticed reaches the person who runs the command.

The adapter keeps four things that nothing used to read: the stamp inside the ``exchangeInfo``
listing (a fixed value: 9.3 hours behind on 2026-10-09, public-probes.md probes 7 and 8, and 17.5
hours on 2026-10-10), which symbols it had to leave out, which ``bookTicker`` rows it had to leave
out, and which enumeration values it did not know (BX-DC-18). They travel as ``ReadDiagnostics``
(optional ``DiagnosticsSource`` protocol), are gathered into the facts, named by ``check_ping_info``
and printed by both reports. The stamp is printed as an OBSERVATION and judges nothing: the listing
is judged against the live book (``test_listing_check.py``). Every case below can fail: a note that
never reaches the console, or a stamp that decides a verdict again, breaks one.
"""

import asyncio

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import scripted_rig
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.support import ScenarioAdapter, key_info, new_clock, sqlite_record
from tests.unit.exchange_core.support import AS_OF_NS, make_book, make_instrument
from trader.adapters.base import DiagnosticsSource, ExchangeAdapter, ReadOnlyAdapterView
from trader.adapters.base.interface import ReadDiagnostics, UnknownValue
from trader.admin.ctl import render
from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.sys.preflight import StatusOptions, run_exchange_status, run_public_probe
from trader.sys.preflight.checks import check_ping_info, format_age, unknown_value_texts
from trader.sys.preflight.facts import PublicFacts
from trader.sys.preflight.gather import gather_exchange_facts, gather_public_facts
from trader.sys.preflight.model import CheckStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import ExchangeInfo
from trader_domain.key_model import ExchangeKeyModel

HOUR_MS = 3_600_000
MINUTE_MS = 60_000
NINE_HOURS_MS = 9 * HOUR_MS
CANARY = "CANARY-5512-NOT-FOR-THE-REPORT"
STALE = ReadDiagnostics(
    info_lag_ms=NINE_HOURS_MS + 18 * MINUTE_MS,
    skipped_symbols=("OLDUSDT",),
    unknown_values=(UnknownValue("exchange_info", "symbols.status", "HALF_OPEN"),),
)


class NotingAdapter(ScenarioAdapter):
    """The synthetic adapter with notes: the optional ``DiagnosticsSource``."""

    def __init__(self, notes: ReadDiagnostics) -> None:
        super().__init__(new_clock())
        self.notes = notes

    def diagnostics(self) -> ReadDiagnostics:
        return self.notes


class BrokenNotesAdapter(ScenarioAdapter):
    """Its notes cannot be read (a bug): the report must still come out."""

    def __init__(self) -> None:
        super().__init__(new_clock())

    def diagnostics(self) -> ReadDiagnostics:
        raise RuntimeError(CANARY)


def _public_facts(adapter: ExchangeAdapter) -> PublicFacts:
    return asyncio.run(gather_public_facts(adapter))


# --- the types ------------------------------------------------------------------------------------


def test_diagnostics_are_empty_by_default_and_cannot_be_changed() -> None:
    nothing = ReadDiagnostics()
    assert (nothing.info_lag_ms, nothing.skipped_symbols, nothing.unknown_values) == (None, (), ())
    assert nothing.skipped_book_rows == ()
    with pytest.raises(AttributeError):
        nothing.info_lag_ms = 1  # type: ignore[misc]
    with pytest.raises(AttributeError):
        UnknownValue("a", "b", "c").value = "d"  # type: ignore[misc]


def test_only_an_adapter_with_the_method_is_a_diagnostics_source() -> None:
    assert isinstance(NotingAdapter(STALE), DiagnosticsSource)
    assert not isinstance(ScenarioAdapter(new_clock()), DiagnosticsSource)
    assert isinstance(NotingAdapter(STALE), ExchangeAdapter)
    assert isinstance(ScenarioAdapter(new_clock()), ExchangeAdapter)  # the base protocol is intact


# --- the read-only view ---------------------------------------------------------------------------


def test_the_read_only_view_passes_the_notes_through() -> None:
    view = ReadOnlyAdapterView(NotingAdapter(STALE))
    assert isinstance(view, DiagnosticsSource)
    assert view.diagnostics() == STALE


def test_the_view_of_an_adapter_without_notes_has_none() -> None:
    view = ReadOnlyAdapterView(ScenarioAdapter(new_clock()))
    assert isinstance(view, DiagnosticsSource)
    assert view.diagnostics() == ReadDiagnostics()


# --- gathering ------------------------------------------------------------------------------------


def test_the_public_facts_carry_what_the_adapter_noticed() -> None:
    assert _public_facts(NotingAdapter(STALE)).diagnostics == STALE


def test_the_status_facts_carry_what_the_adapter_noticed() -> None:
    notes = ReadDiagnostics(unknown_values=(UnknownValue("positions", "positionSide", "NET"),))
    facts = asyncio.run(gather_exchange_facts(NotingAdapter(notes), StatusOptions()))
    assert facts.diagnostics == notes


def test_notes_pass_through_the_view_the_commands_use() -> None:
    facts = _public_facts(ReadOnlyAdapterView(NotingAdapter(STALE)))
    assert facts.diagnostics == STALE


def test_an_adapter_without_notes_gives_empty_notes_and_no_failure() -> None:
    facts = _public_facts(ScenarioAdapter(new_clock()))
    assert facts.diagnostics == ReadDiagnostics()
    assert facts.failure("diagnostics") is None


def test_notes_that_cannot_be_read_are_a_failure_with_the_type_name_only() -> None:
    facts = _public_facts(BrokenNotesAdapter())
    failure = facts.failure("diagnostics")
    assert failure is not None
    assert failure.attempted
    assert "RuntimeError" in failure.summary
    assert CANARY not in failure.summary
    assert facts.diagnostics == ReadDiagnostics()
    assert facts.exchange_info is not None  # the reads themselves were not harmed


# --- format_age -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("milliseconds", "text"),
    [
        (-5_000, "0 seconds"),
        (0, "0 seconds"),
        (1_000, "1 second"),
        (59_999, "59 seconds"),
        (MINUTE_MS, "1 minute"),
        (HOUR_MS - 1, "59 minutes"),
        (HOUR_MS, "1.0 hours"),
        (NINE_HOURS_MS, "9.0 hours"),
        (33_538_500, "9.3 hours"),  # probes 7 and 8: exchangeInfo.serverTime behind /time
    ],
)
def test_format_age(milliseconds: int, text: str) -> None:
    assert format_age(milliseconds) == text


# --- the check ------------------------------------------------------------------------------------


def _facts(notes: ReadDiagnostics, *, symbols: bool = True) -> PublicFacts:
    info = ExchangeInfo(symbols=(make_instrument(),) if symbols else (), as_of_utc_ns=AS_OF_NS)
    return PublicFacts(
        server_time_ms=1,
        offset=None,
        exchange_info=info,
        book_tickers=make_book("BTCUSDT"),
        diagnostics=notes,
    )


@pytest.mark.parametrize(
    "lag", [None, 0, 1_000, NINE_HOURS_MS, 33_538_500, 17 * HOUR_MS + 30 * MINUTE_MS]
)
def test_the_age_of_the_stamp_decides_nothing(lag: int | None) -> None:
    """The stamp is fixed whatever the clock does; it was the cause of a false WARN for ever."""
    result = check_ping_info(_facts(ReadDiagnostics(info_lag_ms=lag)))
    assert result.status is CheckStatus.PASS
    assert "1 symbols, 1 in status TRADING" in result.observed
    assert "cached copy" not in result.detail


def test_skipped_symbols_and_unknown_values_are_named_without_changing_the_status() -> None:
    notes = ReadDiagnostics(
        info_lag_ms=0,
        skipped_symbols=("OLDUSDT", "ODDUSDT"),
        unknown_values=(UnknownValue("exchange_info", "symbols.status", "HALF_OPEN"),),
    )
    result = check_ping_info(_facts(notes))
    assert result.status is CheckStatus.PASS
    assert "2 symbols could not be parsed" in result.detail
    assert "OLDUSDT, ODDUSDT" in result.detail
    assert "exchange_info: symbols.status=HALF_OPEN" in result.detail
    assert "BX-DC-18" in result.detail


def test_an_empty_listing_is_a_failure_whatever_its_age() -> None:
    result = check_ping_info(_facts(ReadDiagnostics(info_lag_ms=NINE_HOURS_MS), symbols=False))
    assert result.status is CheckStatus.FAIL


def test_a_missing_listing_is_unknown_whatever_the_notes_say() -> None:
    facts = PublicFacts(server_time_ms=1, offset=None, exchange_info=None, diagnostics=STALE)
    assert check_ping_info(facts).status is CheckStatus.UNKNOWN


def test_unknown_value_texts_name_operation_field_and_value() -> None:
    assert unknown_value_texts(STALE) == ["exchange_info: symbols.status=HALF_OPEN"]
    assert unknown_value_texts(ReadDiagnostics()) == []


# --- the reports ----------------------------------------------------------------------------------


def _flat(text: str) -> str:
    """The text with every run of white space (line breaks included) as one space."""
    return " ".join(text.split())


def _ping_text(notes: ReadDiagnostics) -> str:
    adapter = NotingAdapter(notes)
    run = asyncio.run(run_public_probe(adapter, adapter.clock))
    return _flat("\n".join(render.ping_report_lines(run)))


def _status_text(adapter: ScenarioAdapter) -> str:
    run = asyncio.run(
        run_exchange_status(
            adapter,
            adapter.clock,
            StatusOptions(),
            sqlite_record,
            ExchangeKeyModel.SEPARATE_READ_TRADE,
        )
    )
    return _flat("\n".join(render.status_report_lines(run, key_info("ZZ" + "k" * 62))))


def test_the_ping_report_prints_the_stamp_the_skipped_symbols_and_the_unknown_values() -> None:
    text = _ping_text(STALE)
    assert "READ NOTES (what this code did not understand)" in text
    assert "listing stamp (exchangeInfo.serverTime): 9.3 hours behind the exchange clock" in text
    assert "an observation only, not a freshness proof" in text
    assert "symbols left out of the listing: 1; not tradable here: OLDUSDT" in text
    assert "unknown enumeration values: 1; read as UNKNOWN, never as success" in text
    assert "exchange_info: symbols.status=HALF_OPEN" in text
    # The stamp is old, the listing and the live book agree: PASS, as on 2026-10-10.
    assert "[PASS] PING.exchange_info" in text
    assert "[WARN] PING.exchange_info" not in text
    assert "cached copy" not in text


def test_a_quiet_ping_says_none_rather_than_nothing() -> None:
    text = _ping_text(ReadDiagnostics(info_lag_ms=1_000))
    assert "READ NOTES (what this code did not understand)" in text
    assert "listing stamp (exchangeInfo.serverTime): 1 second behind the exchange clock" in text
    assert "symbols left out of the listing: none" in text
    assert "rows left out of the live book: none" in text
    assert "unknown enumeration values: none" in text
    assert "[PASS] PING.exchange_info" in text


def test_a_stamp_ahead_of_the_exchange_clock_is_said_to_be_ahead() -> None:
    text = _ping_text(ReadDiagnostics(info_lag_ms=-2 * MINUTE_MS))
    assert "listing stamp (exchangeInfo.serverTime): 2 minutes ahead of the exchange clock" in text


def test_a_ping_without_a_known_stamp_age_says_so() -> None:
    text = _ping_text(ReadDiagnostics())
    assert "listing stamp (exchangeInfo.serverTime): not determined" in text
    assert "listing age" not in text


def test_the_old_wording_of_the_listing_age_is_gone() -> None:
    text = _ping_text(STALE)
    assert "listing age" not in text
    assert "behind the exchange clock" in text  # the observation keeps its number


def test_the_ping_report_prints_the_rows_left_out_of_the_live_book() -> None:
    notes = ReadDiagnostics(
        skipped_book_rows=("BADUSDT (bookTicker.bid_price:missing)", "row 9 (x)")
    )
    text = _ping_text(notes)
    assert (
        "rows left out of the live book: 2; not used: BADUSDT (bookTicker.bid_price:missing)"
        in text
    )
    assert "row 9 (x)" in text


def test_the_ping_report_shows_the_size_of_the_live_book() -> None:
    text = _ping_text(ReadDiagnostics())
    assert "LIVE BOOK (best bid and ask of every symbol, public)" in text
    assert "1 symbols with a live book row" in text


def test_the_status_report_prints_the_unknown_values_and_the_listing_facts() -> None:
    notes = ReadDiagnostics(
        info_lag_ms=17 * HOUR_MS + 30 * MINUTE_MS,
        unknown_values=(UnknownValue("positions", "positionRisk.positionSide", "NET"),),
    )
    text = _status_text(NotingAdapter(notes))
    assert "READ NOTES (what this code did not understand)" in text
    assert "positions: positionRisk.positionSide=NET" in text
    # The status run reads the listing and the live book now (the same cross-check as the ping).
    assert "listing stamp (exchangeInfo.serverTime): 17.5 hours behind the exchange clock" in text
    assert "symbols left out of the listing: none" in text
    assert "LIVE BOOK" in text
    assert "[PASS] BX-FLT-01.listing_live" in text


def test_a_clean_status_run_says_none() -> None:
    text = _status_text(ScenarioAdapter(new_clock()))
    assert "unknown enumeration values: none" in text


def test_notes_that_could_not_be_read_are_shown_as_not_read() -> None:
    text = _status_text(BrokenNotesAdapter())
    assert (
        "READ NOTES (what this code did not understand) not read: unexpected RuntimeError" in text
    )
    assert CANARY not in text


def test_exchange_text_in_the_notes_cannot_drive_the_terminal() -> None:
    hostile = ReadDiagnostics(
        skipped_symbols=("BAD\x1b[31m币USDT",),
        unknown_values=(UnknownValue("exchange_info", "symbols.status", "X\x07é"),),
    )
    text = _ping_text(hostile)
    assert "\x1b" not in text
    assert "\x07" not in text
    assert text.isascii()
    assert "\\u5e01" in text


def test_more_than_ten_unknown_values_are_cut_with_a_count() -> None:
    many = ReadDiagnostics(
        unknown_values=tuple(UnknownValue("orders", "type", f"T{index}") for index in range(13))
    )
    text = _status_text(NotingAdapter(many))
    assert "unknown enumeration values: 13" in text
    assert "and 3 more" in text


# --- the real adapter, end to end through the commands' read-only view ---------------------------

INFO = "/fapi/v1/exchangeInfo"
BOOK = "/fapi/v1/ticker/bookTicker"


def _scripted_ping(
    info_body: dict[str, object], book: object, *, book_status: int = 200
) -> tuple[str, int]:
    """The ping report and exit code over scripted answers of the REAL adapter."""

    async def scenario() -> tuple[str, int]:
        rig = scripted_rig(server_offset_ms=0)
        rig.transport.on(INFO, response(info_body))
        rig.transport.on(BOOK, response(book, status=book_status))
        run = await run_public_probe(ReadOnlyAdapterView(rig.adapter(signed=False)), rig.clock)
        return "\n".join(render.ping_report_lines(run)), exit_code_for(run.report)

    return asyncio.run(scenario())


def _host_ms() -> int:
    return scripted_rig().clock.now_utc_ns() // NS_PER_MS


def test_a_stale_stamp_with_a_consistent_listing_passes_in_the_ping_and_says_what_it_saw() -> None:
    """The case that used to be a WARN: serverTime nine hours behind, the content current."""
    broken = fixtures.without_filter(
        fixtures.symbol_entry("OLDUSDT", status="SETTLING"), "MIN_NOTIONAL"
    )
    odd = fixtures.symbol_entry("NEWUSDT", status="HALF_OPEN")
    info = fixtures.exchange_info_body(
        fixtures.symbol_entry("ABCUSDT"), broken, odd, serverTime=_host_ms() - NINE_HOURS_MS
    )
    text, code = _scripted_ping(info, fixtures.book_ticker_body("ABCUSDT", "ABCUSDT_260925"))
    assert code == EXIT_OK
    assert "[PASS]    PING.exchange_info" in text
    assert "[WARN]" not in text
    assert "listing stamp (exchangeInfo.serverTime): 9.0 hours behind the exchange clock" in text
    assert "symbols left out of the listing: 1; not tradable here: OLDUSDT" in text
    assert "exchange_info: symbols.status=HALF_OPEN" in text
    assert "1 expired delivery contract still in the book: ABCUSDT_260925" in " ".join(text.split())


def test_a_listing_that_lacks_a_live_symbol_warns_in_the_ping_and_the_exit_code_is_zero() -> None:
    info = fixtures.exchange_info_body(fixtures.symbol_entry("ABCUSDT"), serverTime=_host_ms())
    text, code = _scripted_ping(info, fixtures.book_ticker_body("ABCUSDT", "XYZUSDT"))
    assert code == EXIT_OK  # a WARN is not a failure
    assert "[WARN]    PING.exchange_info" in text
    flat = " ".join(text.split())
    assert "not in the listing and not an expired delivery contract: XYZUSDT" in flat


def test_a_live_book_that_cannot_be_read_makes_the_ping_unknown() -> None:
    info = fixtures.exchange_info_body(serverTime=_host_ms())
    text, code = _scripted_ping(info, b"", book_status=503)
    assert code == EXIT_UNVERIFIED
    assert "[UNKNOWN] PING.exchange_info" in text
    assert "no live book read" in text


def test_a_fresh_real_listing_with_its_book_passes_without_a_warning() -> None:
    info = fixtures.exchange_info_body(serverTime=_host_ms())
    text, code = _scripted_ping(info, fixtures.book_ticker_body())
    assert code == EXIT_OK
    assert "[PASS]    PING.exchange_info" in text
    assert "[WARN]    PING.exchange_info" not in text
    assert "unknown enumeration values: none" in text
    assert "2 symbols with a live book row" in text
