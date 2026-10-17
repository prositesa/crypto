"""Review finding F5: what an adapter's reads noticed reaches the person who runs the command.

The adapter keeps three things that nothing used to read: how old the ``exchangeInfo`` listing was
(the real answer of 2026-10-09 was 9.3 hours behind the exchange clock, public-probes.md probes 7
and 8), which symbols it had to leave out, and which enumeration values it did not know (BX-DC-18).
They travel as ``ReadDiagnostics`` (optional ``DiagnosticsSource`` protocol), are gathered into the
facts, judged by ``check_ping_info`` and printed by both reports. Every case below can fail: a
stale listing that passes silently, or a note that never reaches the console, breaks one.
"""

import asyncio

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import scripted_rig
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.support import ScenarioAdapter, key_info, new_clock, sqlite_record
from tests.unit.exchange_core.support import AS_OF_NS, make_instrument
from trader.adapters.base import DiagnosticsSource, ExchangeAdapter, ReadOnlyAdapterView
from trader.adapters.base.interface import ReadDiagnostics, UnknownValue
from trader.admin.ctl import render
from trader.admin.ctl.exit_codes import EXIT_OK, exit_code_for
from trader.sys.preflight import StatusOptions, run_exchange_status, run_public_probe
from trader.sys.preflight.checks import (
    EXCHANGE_INFO_MAX_LAG_MS,
    check_ping_info,
    format_age,
    unknown_value_texts,
)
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
    return PublicFacts(server_time_ms=1, offset=None, exchange_info=info, diagnostics=notes)


def test_the_default_bound_is_four_refresh_periods_of_900_seconds() -> None:
    assert EXCHANGE_INFO_MAX_LAG_MS == 4 * 900 * 1000  # BX-CFG-17 refresh_s, engineering factor


@pytest.mark.parametrize("lag", [0, 1_000, EXCHANGE_INFO_MAX_LAG_MS])
def test_a_listing_up_to_the_bound_passes(lag: int) -> None:
    result = check_ping_info(_facts(ReadDiagnostics(info_lag_ms=lag)))
    assert result.status is CheckStatus.PASS
    assert "1 symbols, 1 in status TRADING" in result.observed


@pytest.mark.parametrize("lag", [EXCHANGE_INFO_MAX_LAG_MS + 1, NINE_HOURS_MS, 33_538_500])
def test_a_listing_older_than_the_bound_warns_and_says_how_old(lag: int) -> None:
    result = check_ping_info(_facts(ReadDiagnostics(info_lag_ms=lag)))
    assert result.status is CheckStatus.WARN
    assert format_age(lag) in result.observed
    assert "cached copy" in result.detail
    assert "1 symbols, 1 in status TRADING" in result.observed  # the old text is kept


def test_the_bound_is_a_parameter() -> None:
    notes = ReadDiagnostics(info_lag_ms=2 * MINUTE_MS)
    assert check_ping_info(_facts(notes)).status is CheckStatus.PASS
    assert check_ping_info(_facts(notes), max_lag_ms=MINUTE_MS).status is CheckStatus.WARN


def test_an_unknown_age_is_said_not_assumed_fresh() -> None:
    result = check_ping_info(_facts(ReadDiagnostics()))
    assert result.status is CheckStatus.PASS
    assert "could not be determined" in result.detail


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


def test_the_ping_report_prints_the_age_the_skipped_symbols_and_the_unknown_values() -> None:
    text = _ping_text(STALE)
    assert "READ NOTES (what this code did not understand)" in text
    assert "listing age: 9.3 hours behind the exchange clock" in text
    assert "symbols left out of the listing: 1; not tradable here: OLDUSDT" in text
    assert "unknown enumeration values: 1; read as UNKNOWN, never as success" in text
    assert "exchange_info: symbols.status=HALF_OPEN" in text
    assert "[WARN] PING.exchange_info" in text


def test_a_quiet_ping_says_none_rather_than_nothing() -> None:
    text = _ping_text(ReadDiagnostics(info_lag_ms=1_000))
    assert "READ NOTES (what this code did not understand)" in text
    assert "listing age: 1 second behind the exchange clock" in text
    assert "symbols left out of the listing: none" in text
    assert "unknown enumeration values: none" in text
    assert "[PASS] PING.exchange_info" in text


def test_a_ping_without_a_known_age_says_so() -> None:
    assert "listing age: not determined" in _ping_text(ReadDiagnostics())


def test_the_status_report_prints_the_unknown_values_and_no_listing_facts() -> None:
    notes = ReadDiagnostics(
        unknown_values=(UnknownValue("positions", "positionRisk.positionSide", "NET"),)
    )
    text = _status_text(NotingAdapter(notes))
    assert "READ NOTES (what this code did not understand)" in text
    assert "positions: positionRisk.positionSide=NET" in text
    assert "listing age" not in text  # the status run reads no listing
    assert "symbols left out" not in text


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


def test_a_stale_real_listing_warns_in_the_ping_and_the_exit_code_stays_zero() -> None:
    """The reviewed case: serverTime of the listing nine hours behind, and PASS without a hint."""

    async def scenario() -> tuple[str, int]:
        rig = scripted_rig(server_offset_ms=0)
        host_ms = rig.clock.now_utc_ns() // NS_PER_MS
        broken = fixtures.without_filter(
            fixtures.symbol_entry("OLDUSDT", status="SETTLING"), "MIN_NOTIONAL"
        )
        odd = fixtures.symbol_entry("NEWUSDT", status="HALF_OPEN")
        body = fixtures.exchange_info_body(
            fixtures.symbol_entry("ABCUSDT"), broken, odd, serverTime=host_ms - NINE_HOURS_MS
        )
        rig.transport.on("/fapi/v1/exchangeInfo", response(body))
        run = await run_public_probe(ReadOnlyAdapterView(rig.adapter(signed=False)), rig.clock)
        return "\n".join(render.ping_report_lines(run)), exit_code_for(run.report)

    text, code = asyncio.run(scenario())
    assert code == EXIT_OK  # a WARN is not a failure
    assert "[WARN]    PING.exchange_info" in text
    assert "listing age: 9.0 hours behind the exchange clock" in text
    assert "symbols left out of the listing: 1; not tradable here: OLDUSDT" in text
    assert "exchange_info: symbols.status=HALF_OPEN" in text


def test_a_fresh_real_listing_passes_without_a_warning() -> None:
    async def scenario() -> str:
        rig = scripted_rig(server_offset_ms=0)
        host_ms = rig.clock.now_utc_ns() // NS_PER_MS
        rig.transport.on(
            "/fapi/v1/exchangeInfo", response(fixtures.exchange_info_body(serverTime=host_ms))
        )
        run = await run_public_probe(ReadOnlyAdapterView(rig.adapter(signed=False)), rig.clock)
        return "\n".join(render.ping_report_lines(run))

    text = asyncio.run(scenario())
    assert "[PASS]    PING.exchange_info" in text
    assert "[WARN]    PING.exchange_info" not in text
    assert "unknown enumeration values: none" in text
