"""Contract tests: every outcome class of research/binance.md 7.2, through the whole read path.

The expected class of each case is written here from the document and never derived from the code
under test (AR-D-06). The answers are scripted at the transport seam, so each case is exact and
fast; ``test_loopback_faults.py`` repeats the transport faults over real sockets.

Reads have no order to be uncertain about, so the question per class is: does the adapter return
data only for ACCEPTED, raise ``ExchangeReadError`` with the right class for everything else, keep
the budget honest, and take the documented side effect (back-off, ban, clock samples dropped)?
"""

import asyncio
import json

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import ScriptedRig, scripted_rig
from tests.unit.binance_read.scripted import fault, response
from trader.adapters.base.transport import FaultPhase, FaultReason, HttpResponse, TransportFault
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.endpoints import HostKind
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

ACCOUNT_CONFIG = "/fapi/v1/accountConfig"
BALANCE = "/fapi/v3/balance"
TIME = "/fapi/v1/time"
MIN_TEXT_CHARS = 6
SERVICE_UNAVAILABLE = "Service Unavailable."
HOSTILE_NUMBER_BODY = b'{"code": -1003, "msg": "x", "n": 1e9999999999999999999999}'
"""A number ``Decimal`` cannot hold: ``decimal.InvalidOperation`` when it is decoded (SAFE-02)."""
HOSTILE_HEADER = "X-MBX-USED-WEIGHT-" + "9" * 5_000 + "M"
"""A rate-limit header whose number has 5000 digits: ``int()`` raises ``ValueError`` (SAFE-02)."""
UNKNOWN_ERROR = "Unknown error, please check your request or try again later."


def err(status: int, code: int, message: str = "LEAKCHECK-7731") -> HttpResponse:
    """A Binance-shaped error answer."""
    return response(fixtures.error_body(code, message), status=status)


# (id, answer, expected class, source in binance.md)
HTTP_CASES: list[tuple[str, HttpResponse, OutcomeClass, str]] = [
    # REJECTED: 4XX with a code of the listed families (7.2; derived from "4XX = sender side")
    ("400-1100", err(400, -1100), OutcomeClass.REJECTED, "-1100..-1130"),
    ("400-1121", err(400, -1121, "Invalid symbol."), OutcomeClass.REJECTED, "-1100..-1130"),
    (
        "captured-400-1121",
        response(fixtures.CAPTURED_ERROR_BODY, status=400),
        OutcomeClass.REJECTED,
        "probe 9: the real bytes",
    ),
    ("400-1130", err(400, -1130), OutcomeClass.REJECTED, "-1100..-1130"),
    ("400-1121-no-msg", response({"code": -1121}, status=400), OutcomeClass.REJECTED, "code only"),
    (
        "401--2015-no-msg",
        response({"code": -2015}, status=401),
        OutcomeClass.AUTH_OR_CLOCK,
        "code only",
    ),
    (
        "429-code-only",
        response({"code": -1003}, status=429),
        OutcomeClass.RATE_LIMITED,
        "code only",
    ),
    ("400-2010", err(400, -2010), OutcomeClass.REJECTED, "-2010"),
    ("400-2024", err(400, -2024), OutcomeClass.REJECTED, "-2024..-2028"),
    ("400-4003", err(400, -4003), OutcomeClass.REJECTED, "-4003..-4061"),
    ("400-4164", err(400, -4164), OutcomeClass.REJECTED, "-4164"),
    ("400-4400", err(400, -4400), OutcomeClass.REJECTED, "-4400"),
    # RETRYABLE_FAILURE: 503 "Service Unavailable.", -1008, -1001 (BX-ERR-03, BX-ERR-04, BX-ERR-05)
    (
        "503-unavailable-json",
        response({"msg": SERVICE_UNAVAILABLE}, status=503),
        OutcomeClass.RETRYABLE_FAILURE,
        "BX-ERR-03",
    ),
    (
        "503-unavailable-plain",
        response(SERVICE_UNAVAILABLE.encode(), status=503),
        OutcomeClass.RETRYABLE_FAILURE,
        "BX-ERR-03",
    ),
    ("500--1001", err(500, -1001, "Internal error."), OutcomeClass.RETRYABLE_FAILURE, "BX-ERR-05"),
    (
        "400--1008",
        err(400, -1008, "Request throttled."),
        OutcomeClass.RETRYABLE_FAILURE,
        "BX-ERR-04",
    ),
    (
        "503--1008",
        err(503, -1008, "Request throttled."),
        OutcomeClass.RETRYABLE_FAILURE,
        "BX-ERR-04",
    ),
    # RATE_LIMITED: 429, 418, -1003, -1015
    ("429", err(429, -1003, "Too many requests."), OutcomeClass.RATE_LIMITED, "BX-RL-03"),
    ("429-no-body", response(b"", status=429), OutcomeClass.RATE_LIMITED, "BX-RL-03"),
    ("418", err(418, -1003, "banned"), OutcomeClass.RATE_LIMITED, "BX-RL-03"),
    ("400--1003", err(400, -1003), OutcomeClass.RATE_LIMITED, "-1003"),
    ("400--1015", err(400, -1015), OutcomeClass.RATE_LIMITED, "-1015"),
    # AUTH_OR_CLOCK: -1002, -1021, -1022, -2014, -2015, -5028 (BX-SEC-07, BX-TIME-02)
    ("401--1002", err(401, -1002), OutcomeClass.AUTH_OR_CLOCK, "BX-SEC-07"),
    ("400--1021", err(400, -1021), OutcomeClass.AUTH_OR_CLOCK, "BX-TIME-02"),
    ("400--1022", err(400, -1022), OutcomeClass.AUTH_OR_CLOCK, "BX-SEC-07"),
    ("401--2014", err(401, -2014), OutcomeClass.AUTH_OR_CLOCK, "BX-SEC-07"),
    ("401--2015", err(401, -2015), OutcomeClass.AUTH_OR_CLOCK, "BX-SEC-07"),
    ("400--5028", err(400, -5028), OutcomeClass.AUTH_OR_CLOCK, "BX-TIME-02"),
    # STATE_CONFLICT: documented codes; a read must read the state another way (EX-43)
    ("400--2011", err(400, -2011), OutcomeClass.STATE_CONFLICT, "BX-ERR-08"),
    ("400--2013", err(400, -2013), OutcomeClass.STATE_CONFLICT, "BX-ERR-07"),
    ("400--4116", err(400, -4116), OutcomeClass.STATE_CONFLICT, "7.2"),
    ("400--4046", err(400, -4046), OutcomeClass.STATE_CONFLICT, "7.2 (inside -4003..-4061)"),
    ("400--4059", err(400, -4059), OutcomeClass.STATE_CONFLICT, "7.2 (inside -4003..-4061)"),
    ("400--5027", err(400, -5027), OutcomeClass.STATE_CONFLICT, "7.2"),
    # INDETERMINATE: everything the table does not name, and the unknown-status members
    (
        "503-unknown",
        response({"msg": UNKNOWN_ERROR}, status=503),
        OutcomeClass.INDETERMINATE,
        "BX-ERR-02",
    ),
    (
        "503-unknown-with-code",
        err(503, -1000, UNKNOWN_ERROR),
        OutcomeClass.INDETERMINATE,
        "BX-ERR-02, code -1000 unlisted",
    ),
    (
        "503-unknown-plain",
        response(UNKNOWN_ERROR.encode(), status=503),
        OutcomeClass.INDETERMINATE,
        "BX-ERR-02",
    ),
    (
        "503-other-text",
        response(b"Bad things", status=503),
        OutcomeClass.INDETERMINATE,
        "7.2 other 5XX",
    ),
    ("500--1006", err(500, -1006), OutcomeClass.INDETERMINATE, "BX-ERR-06"),
    ("503--1007", err(503, -1007), OutcomeClass.INDETERMINATE, "BX-ERR-06"),
    ("408", response(b"", status=408), OutcomeClass.INDETERMINATE, "BX-ERR-01 / 7.2"),
    ("500-plain", response(b"oops", status=500), OutcomeClass.INDETERMINATE, "7.2 other 5XX"),
    (
        "502",
        response(b"<html>bad gateway</html>", status=502),
        OutcomeClass.INDETERMINATE,
        "7.2 other 5XX",
    ),
    ("504", response(b"", status=504), OutcomeClass.INDETERMINATE, "7.2 other 5XX"),
    (
        "403-waf",
        response(b"<html>WAF</html>", status=403),
        OutcomeClass.INDETERMINATE,
        "BX-ERR-01 (unlisted)",
    ),
    (
        "302",
        response(b"", status=302, headers=(("Location", "https://example.invalid/"),)),
        OutcomeClass.INDETERMINATE,
        "redirects are not followed",
    ),
    ("400-unknown-code", err(400, -9999), OutcomeClass.INDETERMINATE, "unlisted code"),
    ("404-no-body", response(b"", status=404), OutcomeClass.INDETERMINATE, "unlisted status"),
    (
        "200-error-body-rejected-family",
        err(200, -1121),
        OutcomeClass.INDETERMINATE,
        "listed code without 4XX",
    ),
    (
        "200-error-body-auth",
        err(200, -2015),
        OutcomeClass.AUTH_OR_CLOCK,
        "a code outranks the status",
    ),
    (
        "200-not-json",
        response(b"<html>hello</html>", status=200),
        OutcomeClass.INDETERMINATE,
        "no JSON",
    ),
    ("200-empty", response(b"", status=200), OutcomeClass.INDETERMINATE, "no JSON"),
    (
        "200-nan",
        response(b'{"feeTier": NaN}', status=200),
        OutcomeClass.INDETERMINATE,
        "NaN is not JSON",
    ),
]


async def primed(rig: ScriptedRig) -> BinanceAdapter:
    """An adapter with a usable clock offset (the scripted exchange clock answers /time)."""
    adapter = rig.adapter()
    await adapter.server_time_offset()
    rig.transport.requests.clear()
    return adapter


def read_error(rig: ScriptedRig, answer: HttpResponse | TransportFault) -> ExchangeReadError:
    """Run ``account_config`` against ``answer`` and return the error it raises."""

    async def scenario() -> ExchangeReadError:
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, answer)
        try:
            await adapter.account_config()
        except ExchangeReadError as error:
            return error
        raise AssertionError("the read returned data")

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    ("answer", "expected"),
    [(case[1], case[2]) for case in HTTP_CASES],
    ids=[case[0] for case in HTTP_CASES],
)
def test_every_http_answer_has_the_documented_class(
    answer: HttpResponse, expected: OutcomeClass
) -> None:
    error = read_error(scripted_rig(), answer)
    assert error.outcome.outcome_class is expected
    assert not error.outcome.data_trustworthy


def _texts_of(answer: HttpResponse) -> list[str]:
    """The body text of an answer and, if it is a JSON error, its ``msg``."""
    texts = [answer.body.decode("utf-8", errors="replace")]
    try:
        parsed = json.loads(answer.body)
    except ValueError:
        return texts
    if isinstance(parsed, dict) and isinstance(parsed.get("msg"), str):
        texts.append(parsed["msg"])
    return texts


@pytest.mark.parametrize(
    "answer", [case[1] for case in HTTP_CASES], ids=[case[0] for case in HTTP_CASES]
)
def test_the_error_text_never_holds_the_answer_body_or_message(answer: HttpResponse) -> None:
    """The exchange's text is untrusted (GL D-29) and may hold anything: it is never kept."""
    error = read_error(scripted_rig(), answer)
    shown = f"{error!s} | {error!r} | {error.outcome!r}"
    for text in _texts_of(answer):
        if len(text) >= MIN_TEXT_CHARS:
            assert text not in shown


def test_only_http_200_without_an_error_code_returns_data() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        config = await adapter.account_config()
        assert config.fee_tier == 0

    asyncio.run(scenario())


def test_a_code_200_body_is_success_but_not_account_data() -> None:
    """Binance writes ``{"code":200,"msg":"success"}`` for some calls (BX-CXL-02): no data."""
    error = read_error(scripted_rig(), response({"code": 200, "msg": "success"}))
    assert error.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert error.outcome.rule.startswith("parse:")


# --- transport faults (EX-41) -------------------------------------------------------------------


FAULT_CASES: list[tuple[FaultPhase, FaultReason, OutcomeClass]] = [
    (FaultPhase.CONNECT, FaultReason.CONNECTION_REFUSED, OutcomeClass.RETRYABLE_FAILURE),
    (FaultPhase.CONNECT, FaultReason.NAME_RESOLUTION_FAILED, OutcomeClass.RETRYABLE_FAILURE),
    (FaultPhase.CONNECT, FaultReason.DEADLINE_EXPIRED, OutcomeClass.RETRYABLE_FAILURE),
    (FaultPhase.CONNECT, FaultReason.TLS_HANDSHAKE_FAILED, OutcomeClass.RETRYABLE_FAILURE),
    (FaultPhase.WRITE, FaultReason.CONNECTION_RESET, OutcomeClass.INDETERMINATE),
    (FaultPhase.WRITE, FaultReason.DEADLINE_EXPIRED, OutcomeClass.INDETERMINATE),
    (FaultPhase.READ, FaultReason.PEER_CLOSED, OutcomeClass.INDETERMINATE),
    (FaultPhase.READ, FaultReason.DEADLINE_EXPIRED, OutcomeClass.INDETERMINATE),
    (FaultPhase.READ, FaultReason.MALFORMED_RESPONSE, OutcomeClass.INDETERMINATE),
    (FaultPhase.READ, FaultReason.RESPONSE_TOO_LARGE, OutcomeClass.INDETERMINATE),
]


@pytest.mark.parametrize(("phase", "reason", "expected"), FAULT_CASES)
def test_a_transport_fault_is_classed_by_the_phase_it_reached(
    phase: FaultPhase, reason: FaultReason, expected: OutcomeClass
) -> None:
    error = read_error(scripted_rig(), fault(phase, reason))
    assert error.outcome.outcome_class is expected
    assert error.outcome.rule.endswith(reason.value)
    assert error.outcome.http_status is None


@pytest.mark.parametrize(
    ("phase", "refunded"),
    [(FaultPhase.CONNECT, True), (FaultPhase.WRITE, False), (FaultPhase.READ, False)],
)
def test_only_a_connect_fault_gives_the_weight_back(phase: FaultPhase, refunded: bool) -> None:
    async def scenario() -> int:
        rig = scripted_rig()
        adapter = await primed(rig)
        before = adapter.budget_snapshots()[HostKind.FUTURES].own_in_window
        rig.transport.on(ACCOUNT_CONFIG, fault(phase))
        with pytest.raises(ExchangeReadError):
            await adapter.account_config()
        return adapter.budget_snapshots()[HostKind.FUTURES].own_in_window - before

    charged = asyncio.run(scenario())
    assert charged == (0 if refunded else 5)


# --- side effects of a class --------------------------------------------------------------------


def test_a_429_blocks_the_next_read_locally_for_the_retry_after() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, err(429, -1003))
        rig.transport.requests.clear()
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.error_body(-1003), status=429, headers=(("Retry-After", "7"),)),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as second:
            await adapter.account_config()
        assert second.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert second.value.outcome.rule == "local:throttle_active"
        assert len(rig.transport.requests) == sent  # nothing was sent
        rig.clock.advance_ns(8 * 1_000_000_000)
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        assert (await adapter.account_config()).fee_tier == 0

    asyncio.run(scenario())


def test_a_429_without_retry_after_blocks_for_one_weight_window() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, response(b"", status=429))
        with pytest.raises(ExchangeReadError):
            await adapter.account_config()
        rig.clock.advance_ns(59 * 1_000_000_000)
        with pytest.raises(ExchangeReadError) as blocked:
            await adapter.account_config()
        assert blocked.value.outcome.rule == "local:throttle_active"
        rig.clock.advance_ns(2 * 1_000_000_000)
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        await adapter.account_config()

    asyncio.run(scenario())


def test_a_418_bans_every_host_and_stops_every_read() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.error_body(-1003), status=418, headers=(("Retry-After", "300"),)),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.stop_all_requests
        sent = len(rig.transport.requests)
        for call in (adapter.server_time_ms, adapter.balances, adapter.api_permissions):
            with pytest.raises(ExchangeReadError) as blocked:
                await call()
            assert blocked.value.outcome.rule == "local:ban_active"
        assert len(rig.transport.requests) == sent
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].banned_until_mono_ns is not None
        assert snapshots[HostKind.SPOT].banned_until_mono_ns is not None  # an IP ban covers both

    asyncio.run(scenario())


def test_a_403_is_indeterminate_but_backs_off_like_a_429() -> None:
    """BX-ERR-01: 403 is the WAF limit. No class is documented; reading on would make it worse."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, response(b"", status=403))
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        with pytest.raises(ExchangeReadError) as second:
            await adapter.account_config()
        assert second.value.outcome.rule == "local:throttle_active"

    asyncio.run(scenario())


@pytest.mark.parametrize("code", [-1021, -5028])
def test_a_clock_refusal_drops_the_clock_samples_so_nothing_is_signed_again(code: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        assert adapter.clock_estimate().usable_for_signing
        rig.transport.on(ACCOUNT_CONFIG, err(400, code))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        assert raised.value.outcome.clock_resync_required
        assert not adapter.clock_estimate().usable_for_signing
        sent = len(rig.transport.requests)
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        with pytest.raises(ExchangeReadError) as refused:
            await adapter.account_config()
        assert refused.value.outcome.rule == "local:signing_refused"
        assert len(rig.transport.requests) == sent
        await adapter.server_time_offset()  # resync, then it works again
        assert (await adapter.account_config()).fee_tier == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("code", [-1002, -1022, -2014, -2015])
def test_a_key_refusal_does_not_touch_the_clock_samples(code: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, err(401, code))
        with pytest.raises(ExchangeReadError):
            await adapter.account_config()
        assert adapter.clock_estimate().usable_for_signing

    asyncio.run(scenario())


def test_an_indeterminate_read_is_sent_once_and_never_repeated_by_the_adapter() -> None:
    """EX-42 allows retries for writes under rules; a read is re-asked by its owner, once each."""
    attempts: list[int] = []

    def counting(_: object) -> HttpResponse:
        attempts.append(1)
        return err(503, -1000, UNKNOWN_ERROR)

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(ACCOUNT_CONFIG, counting)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        assert raised.value.outcome.read_retry_allowed

    asyncio.run(scenario())
    assert len(attempts) == 1


def test_reads_after_close_are_refused_and_send_nothing() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        await adapter.close()
        assert rig.transport.closed
        sent = len(rig.transport.requests)
        for call in (adapter.server_time_ms, adapter.balances, adapter.server_time_offset):
            with pytest.raises(ExchangeReadError) as raised:
                await call()
            assert raised.value.outcome.rule == "local:adapter_closed"
        with pytest.raises(ExchangeReadError):
            await adapter.connect()
        assert len(rig.transport.requests) == sent
        await adapter.close()  # idempotent

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "body",
    [
        b"<html>hello</html>",
        b"",
        b'{"feeTier": NaN}',
        b"\xff\xfe",
        b'{"a": 1,}',
        HOSTILE_NUMBER_BODY,  # decimal.InvalidOperation, an ArithmeticError (SAFE-02)
        b'{"a": ' + b"9" * 5_000 + b"}",  # ValueError from the int conversion limit
    ],
)
def test_an_http_200_without_json_is_named_as_such_and_never_reaches_a_parser(body: bytes) -> None:
    error = read_error(scripted_rig(), response(body, status=200))
    assert error.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert error.outcome.rule == "parse:json"
    assert error.outcome.http_status == 200


@pytest.mark.parametrize(
    "value",
    ["Wed, 21 Oct 2026 07:28:00 GMT", "7 seconds", "-5", "1.5", "", "1234567890123", "abc"],
)
def test_a_retry_after_that_is_not_plain_seconds_falls_back_to_the_default_back_off(
    value: str,
) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.error_body(-1003), status=429, headers=(("Retry-After", value),)),
        )
        with pytest.raises(ExchangeReadError):
            await adapter.account_config()
        rig.clock.advance_ns(59 * 1_000_000_000)
        with pytest.raises(ExchangeReadError) as blocked:
            await adapter.account_config()
        assert blocked.value.outcome.rule == "local:throttle_active"
        rig.clock.advance_ns(2 * 1_000_000_000)
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        await adapter.account_config()

    asyncio.run(scenario())


def test_a_retry_after_with_padding_spaces_is_still_plain_seconds() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.error_body(-1003), status=429, headers=(("Retry-After", " 5 "),)),
        )
        with pytest.raises(ExchangeReadError):
            await adapter.account_config()
        rig.clock.advance_ns(6 * 1_000_000_000)
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        await adapter.account_config()

    asyncio.run(scenario())


# --- a hostile body or header must not hide a throttle or a ban (SAFE-02) -------------------------

NS_PER_S = 1_000_000_000
RETRY_AFTER_600 = (("Retry-After", "600"),)


async def assert_blocked_locally(adapter: BinanceAdapter, rig: ScriptedRig, rule: str) -> None:
    """The next read is refused by the budget and nothing reaches the transport."""
    sent = len(rig.transport.requests)
    with pytest.raises(ExchangeReadError) as blocked:
        await adapter.account_config()
    assert blocked.value.outcome.rule == rule
    assert len(rig.transport.requests) == sent


def test_a_418_with_an_unrepresentable_number_in_the_body_still_bans_every_host() -> None:
    """The reviewed case: 3 of 3 requests reached the server and ``banned_until`` stayed None."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG, response(HOSTILE_NUMBER_BODY, status=418, headers=RETRY_AFTER_600)
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert first.value.outcome.stop_all_requests
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].banned_until_mono_ns is not None
        assert snapshots[HostKind.SPOT].banned_until_mono_ns is not None
        await assert_blocked_locally(adapter, rig, "local:ban_active")
        rig.clock.advance_ns(601 * NS_PER_S)  # the Retry-After was honoured, not the default
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        assert (await adapter.account_config()).fee_tier == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("status", [429, 403])
def test_a_throttle_status_with_an_unrepresentable_number_still_blocks_the_next_read(
    status: int,
) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG, response(HOSTILE_NUMBER_BODY, status=status, headers=RETRY_AFTER_600)
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        expected = OutcomeClass.RATE_LIMITED if status == 429 else OutcomeClass.INDETERMINATE
        assert first.value.outcome.outcome_class is expected
        await assert_blocked_locally(adapter, rig, "local:throttle_active")

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("status", "rule"), [(418, "local:ban_active"), (429, "local:throttle_active")]
)
def test_a_hostile_rate_limit_header_does_not_hide_a_429_or_a_418(status: int, rule: str) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(
                fixtures.error_body(-1003),
                status=status,
                headers=((HOSTILE_HEADER, "5"), *RETRY_AFTER_600),
            ),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        await assert_blocked_locally(adapter, rig, rule)

    asyncio.run(scenario())


def test_an_accepted_answer_with_a_hostile_rate_limit_header_is_still_data() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.account_config_body(), headers=((HOSTILE_HEADER, "5"),)),
        )
        assert (await adapter.account_config()).fee_tier == 0
        assert adapter.budget_snapshots()[HostKind.FUTURES].missing_weight_headers >= 1

    asyncio.run(scenario())


class _ReaderBugError(Exception):
    """Stands for any exception a header or body reader might raise on a hostile input."""


def _failing_header_reader(_: object) -> object:
    raise _ReaderBugError("LEAKCHECK-5512 part of the answer")


@pytest.mark.parametrize(
    ("status", "expected", "rule"),
    [
        (200, OutcomeClass.INDETERMINATE, "parse:unreadable_answer"),
        (500, OutcomeClass.INDETERMINATE, "parse:unreadable_answer"),
        (429, OutcomeClass.RATE_LIMITED, "http:429"),
        (418, OutcomeClass.RATE_LIMITED, "http:418"),
    ],
)
def test_any_exception_from_reading_the_answer_becomes_an_exchange_read_error(
    monkeypatch: pytest.MonkeyPatch, status: int, expected: OutcomeClass, rule: str
) -> None:
    """The safety net: the Protocol promises ``ExchangeReadError`` and nothing else."""

    async def scenario() -> ExchangeReadError:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.account_config_body(), status=status, headers=RETRY_AFTER_600),
        )
        monkeypatch.setattr(
            "trader.adapters.binance.client.extract_rate_limit_headers", _failing_header_reader
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        if status == 418:
            assert snapshot.banned_until_mono_ns is not None  # told before anything was read
        elif status == 429:
            assert snapshot.throttled_until_mono_ns is not None
        return raised.value

    error = asyncio.run(scenario())
    assert error.outcome.outcome_class is expected
    assert error.outcome.rule == rule
    assert error.outcome.http_status == status
    assert "LEAKCHECK-5512" not in f"{error!s} {error!r} {error.outcome!r}"
