"""``GET /fapi/v1/apiTradingStatus`` (BX-ACC-10, BX-DC-13): parser, request, weight and outcomes.

The bodies are SYNTHETIC (``fixtures.trading_status_body``) except ``DOCUMENTED_EXAMPLE``, which is
the example printed on the official page of the endpoint (re-read 2026-10-10; the URL is in the
comment of its row in ``trader.adapters.binance.endpoints``). It is the documentation's sample, not
an answer of a real account: no agent has a key, and the page shows only a locked account.

The read follows the pattern of every signed read, so the tests here prove what is specific to it:
the path and the query on the wire, the weight with and without a symbol, the verdict fields
(``isLocked`` and ``plannedRecoverTime`` are required and exact), the model it returns, and that
every outcome class of binance.md 7.2 reaches the caller as the class that table names.
"""

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import (
    API_KEY,
    SCRIPTED_ORIGIN,
    LoopbackRig,
    ScriptedRig,
    run_loopback,
    scripted_rig,
)
from tests.unit.binance_read.scripted import fault, header_names, query_of, response
from tests.unit.binance_read.test_outcome_classes import FAULT_CASES, HTTP_CASES
from trader.adapters.base.transport import FaultPhase, HttpMethod, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.endpoints import API_TRADING_STATUS, READ_ENDPOINTS, HostKind
from trader.adapters.binance.parse_account import parse_api_trading_status
from trader.adapters.binance.parsing import ParseContext, ParseFailure, decode_json
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import ACCOUNT_SCOPE
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

PATH = "/fapi/v1/apiTradingStatus"
AS_OF_NS = fixtures.SYNTHETIC_TIME_MS * NS_PER_MS
HOUR_MS = 3_600_000
READ_HALF_MS = 10
"""The scripted transport takes this long to send a request and this long to answer it."""
CANARY = "CANARY-7f3a9c1e5b2d4086"
DOCUMENTED_EXAMPLE: dict[str, Any] = {
    "indicators": {
        "BTCUSDT": [
            {
                "isLocked": True,
                "plannedRecoverTime": 1545741270000,
                "indicator": "UFR",
                "value": 0.05,
                "triggerValue": 0.995,
            }
        ],
        "ETHUSDT": [
            {
                "isLocked": True,
                "plannedRecoverTime": 1545741270000,
                "indicator": "UFR",
                "value": 0.05,
                "triggerValue": 0.995,
            }
        ],
        "ACCOUNT": [
            {
                "indicator": "TMV",
                "value": 10,
                "triggerValue": 1,
                "plannedRecoverTime": 1644919865000,
                "isLocked": True,
            }
        ],
    },
    "updateTime": 1644913304748,
}
"""The sample on the official page (a locked account), as JSON numbers."""


def parse(body: object) -> Any:
    """Parse ``body`` the way the adapter does: encoded as JSON, decoded with Decimal numbers."""
    return parse_api_trading_status(
        decode_json(fixtures.encode(body)), ParseContext(as_of_utc_ns=AS_OF_NS)
    )


async def primed(rig: ScriptedRig, **overrides: Any) -> BinanceAdapter:
    """An adapter with a usable clock offset and an empty request log."""
    adapter = rig.adapter(**overrides)
    await adapter.server_time_offset()
    rig.transport.requests.clear()
    return adapter


def own_weight(adapter: BinanceAdapter) -> int:
    """The weight the adapter has charged to the futures pool in the current window."""
    return adapter.budget_snapshots()[HostKind.FUTURES].own_in_window


# --- the endpoint row ----------------------------------------------------------------------------


def test_the_row_is_a_signed_futures_get_with_the_documented_weights() -> None:
    assert API_TRADING_STATUS.path == PATH
    assert API_TRADING_STATUS.signed
    assert API_TRADING_STATUS.host is HostKind.FUTURES
    assert API_TRADING_STATUS.weight(symbol_given=True) == 1
    assert API_TRADING_STATUS.weight(symbol_given=False) == 10
    assert API_TRADING_STATUS.weight_header_reliable
    assert READ_ENDPOINTS["api_trading_status"] is API_TRADING_STATUS
    assert fixtures.DOCUMENTED_WEIGHTS[PATH] == (1, 10)  # typed again in the fixtures


# --- the parser ----------------------------------------------------------------------------------


def test_the_documented_example_parses_with_every_field_in_its_place() -> None:
    status = parse(DOCUMENTED_EXAMPLE)
    assert [(e.scope, e.indicator) for e in status.indicators] == [
        ("BTCUSDT", "UFR"),
        ("ETHUSDT", "UFR"),
        (ACCOUNT_SCOPE, "TMV"),
    ]
    first, _, account = status.indicators
    assert first.is_locked is True
    assert first.planned_recover_time_ms == 1545741270000
    assert first.value == Decimal("0.05")
    assert first.trigger_value == Decimal("0.995")
    assert type(first.value) is Decimal
    assert account.value == Decimal(10)
    assert account.planned_recover_time_ms == 1644919865000
    assert status.update_time_ms == 1644913304748
    assert status.as_of_utc_ns == AS_OF_NS


def test_a_locked_entry_blocks_trading_even_when_its_recovery_time_is_long_past() -> None:
    status = parse(DOCUMENTED_EXAMPLE)  # recovery times in 2018 and 2022, read in 2026
    assert [e.scope for e in status.blocking()] == ["BTCUSDT", "ETHUSDT", ACCOUNT_SCOPE]


def test_an_empty_indicators_object_is_a_valid_answer_that_blocks_nothing() -> None:
    bodies: tuple[dict[str, Any], ...] = ({"indicators": {}}, {"indicators": {}, "updateTime": 0})
    for body in bodies:
        status = parse(body)
        assert status.indicators == ()
        assert status.blocking() == ()
    assert parse({"indicators": {}}).update_time_ms is None
    assert parse({"indicators": {}, "updateTime": 0}).update_time_ms == 0


def test_a_scope_with_no_entry_adds_nothing() -> None:
    assert parse({"indicators": {"BTCUSDT": [], "ACCOUNT": []}}).indicators == ()


def test_the_default_synthetic_account_has_two_quiet_entries() -> None:
    status = parse(fixtures.trading_status_body())
    assert [(e.scope, e.is_locked, e.planned_recover_time_ms) for e in status.indicators] == [
        ("ABCUSDT", False, None),
        (ACCOUNT_SCOPE, False, None),
    ]
    assert status.blocking() == ()


@pytest.mark.parametrize("none", [0, None])
def test_zero_and_null_both_mean_no_recovery_is_planned(none: object) -> None:
    body = fixtures.trading_status_body(
        {"BTCUSDT": [fixtures.trading_indicator(plannedRecoverTime=none)]}
    )
    assert parse(body).indicators[0].planned_recover_time_ms is None


def test_a_recovery_time_ahead_or_behind_the_read_is_kept_as_it_is() -> None:
    future = fixtures.SYNTHETIC_TIME_MS + HOUR_MS
    past = fixtures.SYNTHETIC_TIME_MS - HOUR_MS
    body = fixtures.trading_status_body(
        {
            "BTCUSDT": [
                fixtures.trading_indicator("UFR", plannedRecoverTime=future),
                fixtures.trading_indicator("IFER", plannedRecoverTime=past),
            ]
        }
    )
    ahead, behind = parse(body).indicators
    assert (ahead.planned_recover_time_ms, behind.planned_recover_time_ms) == (future, past)
    assert [e.indicator for e in parse(body).blocking()] == ["UFR"]  # unlocked: only the future one


def test_the_value_and_the_trigger_are_optional_information() -> None:
    entry = fixtures.trading_indicator()
    del entry["value"]
    entry["triggerValue"] = None
    parsed = parse(fixtures.trading_status_body({"BTCUSDT": [entry]})).indicators[0]
    assert parsed.value is None
    assert parsed.trigger_value is None


def test_fields_this_code_does_not_know_are_tolerated() -> None:
    entry = fixtures.trading_indicator(brandNew={"a": 1})
    body = fixtures.trading_status_body({"BTCUSDT": [entry]}, alsoNew=[1, 2])
    assert len(parse(body).indicators) == 1


def test_an_indicator_name_this_code_never_saw_is_judged_by_the_same_two_fields() -> None:
    locked = fixtures.trading_indicator("SOMETHING_NEW", isLocked=True)
    status = parse(fixtures.trading_status_body({"BTCUSDT": [locked]}))
    assert [e.indicator for e in status.blocking()] == ["SOMETHING_NEW"]


def test_a_number_that_did_not_come_through_the_decoder_as_a_float_is_refused() -> None:
    body = fixtures.trading_status_body({"BTCUSDT": [fixtures.trading_indicator()]})
    with pytest.raises(ParseFailure):  # 0.05 is a Python float here, not the Decimal of decode_json
        parse_api_trading_status(body, ParseContext(as_of_utc_ns=AS_OF_NS))


def _entry(**overrides: Any) -> dict[str, Any]:
    return fixtures.trading_indicator(**overrides)


def _body_of(entry: Any, scope: str = "BTCUSDT") -> dict[str, Any]:
    return {"indicators": {scope: [entry]}}


def _without(key: str) -> dict[str, Any]:
    entry = _entry()
    del entry[key]
    return entry


MALFORMED: list[tuple[str, Any]] = [
    # the answer itself
    ("a list", []),
    ("text", "locked"),
    ("null", None),
    ("a number", 5),
    ("an empty object", {}),
    ("no indicators key", {"updateTime": 1}),
    ("indicators null", {"indicators": None}),
    ("indicators a list", {"indicators": []}),
    ("indicators text", {"indicators": "BTCUSDT"}),
    ("a negative update time", {"indicators": {}, "updateTime": -1}),
    ("update time text", {"indicators": {}, "updateTime": "now"}),
    # the scopes
    ("a scope with an object", {"indicators": {"BTCUSDT": {}}}),
    ("a scope with null", {"indicators": {"BTCUSDT": None}}),
    ("a scope with text", {"indicators": {"BTCUSDT": "UFR"}}),
    ("a lower-case symbol", _body_of(_entry(), scope="btcusdt")),
    ("a symbol with a space", _body_of(_entry(), scope="BTC USDT")),
    ("an empty symbol", _body_of(_entry(), scope="")),
    # the entries
    ("an entry that is a number", _body_of(1)),
    ("an entry that is null", _body_of(None)),
    ("an entry that is a list", _body_of([])),
    ("no isLocked", _body_of(_without("isLocked"))),
    ("isLocked null", _body_of(_entry(isLocked=None))),
    ("isLocked as text false", _body_of(_entry(isLocked="false"))),
    ("isLocked as text true", _body_of(_entry(isLocked="true"))),
    ("isLocked as 0", _body_of(_entry(isLocked=0))),
    ("isLocked as 1", _body_of(_entry(isLocked=1))),
    ("no plannedRecoverTime", _body_of(_without("plannedRecoverTime"))),
    ("a negative recovery time", _body_of(_entry(plannedRecoverTime=-1))),
    ("a recovery time as text", _body_of(_entry(plannedRecoverTime="1545741270000"))),
    ("a recovery time with a fraction", _body_of(_entry(plannedRecoverTime=1545741270000.5))),
    ("a recovery time that is true", _body_of(_entry(plannedRecoverTime=True))),
    ("a recovery time that is a list", _body_of(_entry(plannedRecoverTime=[]))),
    ("no indicator name", _body_of(_without("indicator"))),
    ("an empty indicator name", _body_of(_entry(indicator=""))),
    ("a null indicator name", _body_of(_entry(indicator=None))),
    ("a numeric indicator name", _body_of(_entry(indicator=5))),
    ("an indicator name with a newline", _body_of(_entry(indicator="UFR" + chr(10) + "x"))),
    ("a value that is an object", _body_of(_entry(value={}))),
    ("a value that is text", _body_of(_entry(value="lots"))),
    ("a trigger that is a list", _body_of(_entry(triggerValue=[1]))),
]


@pytest.mark.parametrize(
    "raw", [case[1] for case in MALFORMED], ids=[case[0] for case in MALFORMED]
)
def test_a_shape_this_code_does_not_understand_is_a_parse_failure_never_a_status(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        parse(raw)


def test_one_bad_entry_among_good_ones_fails_the_whole_read() -> None:
    """The verdict must not be taken from the entries that happened to parse."""
    body = {
        "indicators": {
            "BTCUSDT": [_entry(), _entry(isLocked="yes")],
            "ACCOUNT": [_entry(indicator="TMV")],
        }
    }
    with pytest.raises(ParseFailure):
        parse(body)


def test_a_parse_failure_names_a_place_and_never_a_value_or_a_key_of_the_answer() -> None:
    hostile_scope = "CANARY" + "X" * 20
    body = {"indicators": {hostile_scope: [_entry(isLocked=CANARY)]}}
    with pytest.raises(ParseFailure) as raised:
        parse(body)
    text = f"{raised.value} {raised.value.location} {raised.value.reason}"
    assert CANARY not in text
    assert hostile_scope not in text
    assert "indicators[0][0]" in text


# --- the request ---------------------------------------------------------------------------------


def test_the_read_is_one_signed_get_to_the_right_path_without_a_symbol() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        status = await adapter.api_trading_status()
        assert len(status.indicators) == 2
        (request,) = rig.transport.requests
        assert isinstance(request, HttpRequest)
        assert (request.origin, request.path) == (SCRIPTED_ORIGIN, PATH)
        assert request.method is HttpMethod.GET
        assert "body" not in HttpRequest.model_fields  # the seam cannot carry one at all
        assert [name for name, _ in request.query] == ["recvWindow", "timestamp", "signature"]
        assert "x-mbx-apikey" in header_names(request)
        assert query_of(request)["recvWindow"] == "5000"

    asyncio.run(scenario())


def test_a_symbol_goes_first_in_the_signed_query() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        await adapter.api_trading_status("BTCUSDT")
        request = rig.transport.requests[-1]
        assert [name for name, _ in request.query] == [
            "symbol",
            "recvWindow",
            "timestamp",
            "signature",
        ]
        assert query_of(request)["symbol"] == "BTCUSDT"

    asyncio.run(scenario())


def test_the_timestamp_is_the_corrected_exchange_time_not_the_host_clock() -> None:
    """BX-DC-10: the exchange clock is 250 ms ahead of this host, so the request says so."""

    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=250)
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        host_ms = rig.clock.now_utc_ns() // NS_PER_MS
        await adapter.api_trading_status()
        sent_ms = int(query_of(rig.transport.requests[-1])["timestamp"])
        assert abs(sent_ms - (host_ms + 250)) <= 15

    asyncio.run(scenario())


def test_the_configured_recv_window_is_the_one_that_is_signed() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig, recv_window_ms=7_777)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        await adapter.api_trading_status()
        assert query_of(rig.transport.requests[-1])["recvWindow"] == "7777"

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "symbol", ["abcusdt", "ABC USDT", "AB&CUSDT=1", "", "A" * 65, "AB" + chr(0) + "CD", "AB\nCD"]
)
def test_a_bad_symbol_is_refused_before_anything_is_sent(symbol: str) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        with pytest.raises(ValueError, match="valid exchange symbol"):
            await adapter.api_trading_status(symbol)
        assert rig.transport.requests == []

    asyncio.run(scenario())


def test_without_a_signing_key_or_an_offset_nothing_is_sent() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        public = rig.adapter(signed=False)
        with pytest.raises(ExchangeReadError) as no_key:
            await public.api_trading_status()
        assert no_key.value.outcome.rule == "local:no_signing_key"
        unprimed = rig.adapter()  # a key, but no clock round yet
        with pytest.raises(ExchangeReadError) as no_offset:
            await unprimed.api_trading_status()
        assert no_offset.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert no_offset.value.outcome.rule == "local:signing_refused"
        assert [r.path for r in rig.transport.requests if r.path == PATH] == []

    asyncio.run(scenario())


# --- the weight ----------------------------------------------------------------------------------


def test_the_read_costs_ten_without_a_symbol_and_one_with_one() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        before = own_weight(adapter)
        await adapter.api_trading_status()
        assert own_weight(adapter) - before == 10
        await adapter.api_trading_status("ABCUSDT")
        assert own_weight(adapter) - before == 11

    asyncio.run(scenario())


def test_a_read_that_does_not_fit_the_budget_is_refused_locally_and_sends_nothing() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        # the cap of the non-PROTECT lanes is 12 x 0.5 = 6, below the 10 of this read
        adapter = await primed(rig, ip_weight_limit_per_minute=12, ip_weight_fraction=0.5)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.api_trading_status()
        assert raised.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert raised.value.outcome.rule == "local:weight_cap"
        assert rig.transport.requests == []
        await adapter.api_trading_status("ABCUSDT")  # one weight fits
        assert len(rig.transport.requests) == 1

    asyncio.run(scenario())


# --- the answer ----------------------------------------------------------------------------------


def test_the_adapter_returns_the_model_read_at_the_corrected_host_moment() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(DOCUMENTED_EXAMPLE))
        before = rig.clock.now_utc_ns()
        status = await adapter.api_trading_status()
        after = rig.clock.now_utc_ns()
        # The scripted request takes 20 ms of clock. The moment is the COMPLETION of the read, not
        # its start (review K01): the lower bound is the end, within the 1 ms resolution of the
        # exchange's clock reading that the offset estimate carries.
        assert after - before == 2 * READ_HALF_MS * NS_PER_MS
        assert after - NS_PER_MS <= status.as_of_utc_ns <= after + NS_PER_MS
        assert len(status.blocking()) == 3

    asyncio.run(scenario())


def test_a_recovery_that_fell_inside_the_read_has_passed_at_its_completion() -> None:
    """Review K01: ``recover > now`` is judged at the moment the read completed.

    A planned recovery between the start and the end of the read has passed; judged at the start of
    the read it would still block.
    """

    async def scenario() -> None:
        rig = scripted_rig(uplink_ms=READ_HALF_MS, downlink_ms=READ_HALF_MS)
        adapter = await primed(rig)
        started_ms = rig.clock.now_utc_ns() // NS_PER_MS
        inside = started_ms + READ_HALF_MS  # 10 ms into a 20 ms read
        entry = fixtures.trading_indicator("UFR", plannedRecoverTime=inside)
        rig.transport.on(PATH, response(fixtures.trading_status_body({"ABCUSDT": [entry]})))
        status = await adapter.api_trading_status()
        assert status.as_of_ms > inside
        assert status.blocking() == ()
        # one that lies after the completion (of a second read, 20 ms later) still blocks
        later = fixtures.trading_indicator("UFR", plannedRecoverTime=status.as_of_ms + 1_000)
        rig.transport.on(PATH, response(fixtures.trading_status_body({"ABCUSDT": [later]})))
        assert len((await adapter.api_trading_status()).blocking()) == 1

    asyncio.run(scenario())


def test_an_answer_of_another_shape_raises_an_indeterminate_read_error_never_a_status() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response({"indicators": [], "note": CANARY}))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.api_trading_status()
        assert raised.value.operation == "api_trading_status"
        outcome = raised.value.outcome
        assert outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert outcome.rule.startswith("parse:indicators")
        assert CANARY not in f"{raised.value!s} {raised.value!r} {outcome!r}"

    asyncio.run(scenario())


def test_the_diagnostics_of_this_read_are_empty_and_a_failed_read_leaves_them_alone() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        await adapter.api_trading_status()
        assert adapter.read_diagnostics()["api_trading_status"] == ()
        rig.transport.on(PATH, response(b"", status=500))
        with pytest.raises(ExchangeReadError):
            await adapter.api_trading_status()
        assert adapter.read_diagnostics()["api_trading_status"] == ()

    asyncio.run(scenario())


# --- every outcome class of binance.md 7.2, for this read ----------------------------------------


def read_error(answer: HttpResponse | Any) -> ExchangeReadError:
    """Run ``api_trading_status`` against ``answer`` and return the error it raises."""

    async def scenario() -> ExchangeReadError:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, answer)
        try:
            await adapter.api_trading_status()
        except ExchangeReadError as error:
            return error
        raise AssertionError("the read returned data")

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    ("answer", "expected"),
    [(case[1], case[2]) for case in HTTP_CASES],
    ids=[case[0] for case in HTTP_CASES],
)
def test_every_http_answer_has_the_documented_class_for_this_read_too(
    answer: HttpResponse, expected: OutcomeClass
) -> None:
    error = read_error(answer)
    assert error.outcome.outcome_class is expected
    assert not error.outcome.data_trustworthy
    assert error.operation == "api_trading_status"


@pytest.mark.parametrize(("phase", "reason", "expected"), FAULT_CASES)
def test_a_transport_fault_is_classed_by_the_phase_it_reached_for_this_read_too(
    phase: FaultPhase, reason: Any, expected: OutcomeClass
) -> None:
    error = read_error(fault(phase, reason))
    assert error.outcome.outcome_class is expected


@pytest.mark.parametrize(
    ("phase", "refunded"),
    [(FaultPhase.CONNECT, True), (FaultPhase.WRITE, False), (FaultPhase.READ, False)],
)
def test_only_a_connect_fault_gives_the_ten_weight_back(phase: FaultPhase, refunded: bool) -> None:
    async def scenario() -> int:
        rig = scripted_rig()
        adapter = await primed(rig)
        before = own_weight(adapter)
        rig.transport.on(PATH, fault(phase))
        with pytest.raises(ExchangeReadError):
            await adapter.api_trading_status()
        return own_weight(adapter) - before

    assert asyncio.run(scenario()) == (0 if refunded else 10)


def test_a_rate_limit_answer_is_rate_limited_and_blocks_the_next_read_locally() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            PATH,
            response(fixtures.error_body(-1003), status=429, headers=(("Retry-After", "30"),)),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.api_trading_status()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert first.value.outcome.retry_after_s == 30
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as second:
            await adapter.api_trading_status()
        assert second.value.outcome.rule == "local:throttle_active"
        assert len(rig.transport.requests) == sent

    asyncio.run(scenario())


def test_a_418_bans_the_ip_for_every_host() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            PATH,
            response(fixtures.error_body(-1003), status=418, headers=(("Retry-After", "300"),)),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.api_trading_status()
        assert first.value.outcome.stop_all_requests
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].banned_until_mono_ns is not None
        assert snapshots[HostKind.SPOT].banned_until_mono_ns is not None

    asyncio.run(scenario())


@pytest.mark.parametrize("code", [-1002, -1022, -2014, -2015])
def test_a_key_refusal_is_auth_or_clock_and_keeps_the_clock_samples(code: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.error_body(code), status=401))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.api_trading_status()
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.exchange_code == code
        assert adapter.clock_estimate().usable_for_signing

    asyncio.run(scenario())


@pytest.mark.parametrize("code", [-1021, -5028])
def test_a_clock_refusal_is_auth_or_clock_and_nothing_is_signed_with_that_offset_again(
    code: int,
) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.error_body(code), status=400))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.api_trading_status()
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.clock_resync_required
        assert not adapter.clock_estimate().usable_for_signing
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as refused:
            await adapter.api_trading_status()
        assert refused.value.outcome.rule == "local:signing_refused"
        assert len(rig.transport.requests) == sent

    asyncio.run(scenario())


def test_a_rejected_symbol_is_a_rejected_read() -> None:
    error = read_error(response(fixtures.error_body(-1121, "Invalid symbol."), status=400))
    assert error.outcome.outcome_class is OutcomeClass.REJECTED


def test_a_task_cancelled_while_the_read_is_in_flight_is_cancelled_not_swallowed() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(PATH, response(fixtures.trading_status_body()))
        rig.transport.hold = asyncio.Event()
        task = asyncio.ensure_future(adapter.api_trading_status())
        rig.transport.arrived.clear()
        await rig.transport.arrived.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        rig.transport.hold = None
        assert (await adapter.api_trading_status()).blocking() == ()  # still usable

    asyncio.run(scenario())


# --- over real sockets: the fake host verifies the signature -------------------------------------


def test_over_a_socket_the_signature_verifies_and_only_a_get_is_sent() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond(PATH, DOCUMENTED_EXAMPLE, signed=True)
        adapter = rig.adapter()
        await adapter.server_time_offset()
        status = await adapter.api_trading_status()
        assert len(status.indicators) == 3
        (request,) = rig.futures.requests_for(PATH)
        assert request.method == "GET"
        assert request.headers["x-mbx-apikey"] == API_KEY
        assert list(request.query) == ["recvWindow", "timestamp", "signature"]
        # the fake answered 200 only because the signature verified with the PUBLIC key
        assert rig.futures.methods_seen() == {"GET"}
        assert rig.spot.requests == []

    run_loopback(scenario)


def test_over_a_socket_the_fake_counts_the_same_weight_as_the_table() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()  # warm-up + 3 x time
        base = rig.futures.used_weight
        await adapter.api_trading_status()
        await adapter.api_trading_status("ABCUSDT")
        assert rig.futures.used_weight - base == 10 + 1
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.observed_used == rig.futures.used_weight
        assert snapshot.own_in_window == rig.futures.used_weight
        assert snapshot.missing_weight_headers == 0
        (with_symbol,) = [r for r in rig.futures.requests_for(PATH) if "symbol" in r.query]
        assert with_symbol.query["symbol"] == "ABCUSDT"

    run_loopback(scenario)


def test_over_a_socket_a_locked_account_is_read_as_blocking() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        locked = fixtures.trading_indicator(
            "UFR",
            isLocked=True,
            plannedRecoverTime=rig.futures.server_time_ms() + HOUR_MS,
        )
        rig.futures.respond(PATH, fixtures.trading_status_body({"ABCUSDT": [locked]}), signed=True)
        adapter = rig.adapter()
        await adapter.server_time_offset()
        status = await adapter.api_trading_status()
        (entry,) = status.blocking()
        assert (entry.scope, entry.indicator, entry.is_locked) == ("ABCUSDT", "UFR", True)
        assert entry.recovery_pending(status.as_of_ms)

    run_loopback(scenario)
