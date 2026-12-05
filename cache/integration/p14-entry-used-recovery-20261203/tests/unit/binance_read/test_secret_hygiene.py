"""No secret value reaches a log, a stream, an exception text or a repr (SECURITY.md 12).

The canaries are the test API key, every signature the fake hosts received (raw and
percent-encoded) and the bytes of the test private key in hex and base64. The scenarios are the
whole read surface plus every kind of failure, including a hostile host that echoes the request
back inside its error message. The checker is shown to find a planted leak, so a pass means
something.

Limit, stated plainly: this proves the adapter and its error paths do not print the canaries in
these scenarios. It cannot prove that no future code path does.
"""

import base64
import logging
import traceback
from collections.abc import Iterable
from urllib.parse import quote, unquote

import pytest
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)

from tests.unit.binance_read.fake_exchange import Fault, Recorded, Reply, error_reply, json_reply
from tests.unit.binance_read.rig import (
    API_KEY,
    LoopbackRig,
    run_loopback,
)
from trader_domain.outcomes import ExchangeReadError

MIN_CANARY_CHARS = 8


def private_key_forms(rig: LoopbackRig) -> list[str]:
    """The test private key as raw hex, base64 (both alphabets) and PKCS#8 DER base64."""
    raw = rig.private_key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    der = rig.private_key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    forms = [raw.hex(), raw.hex().upper()]
    for blob in (raw, der):
        forms += [
            base64.b64encode(blob).decode(),
            base64.urlsafe_b64encode(blob).decode(),
            base64.b64encode(blob).decode().rstrip("="),
        ]
    return forms


def signatures_seen(*hosts: Iterable[Recorded]) -> list[str]:
    """Every signature value received, raw base64 and percent-encoded."""
    found: list[str] = []
    for requests in hosts:
        for request in requests:
            value = request.query.get("signature")
            if value:
                found += [value, quote(value, safe=""), unquote(value)]
    return found


def leaks(texts: Iterable[str], canaries: Iterable[str]) -> list[str]:
    """The canaries that appear in any of ``texts``."""
    material = "\n".join(texts)
    return sorted({c for c in canaries if len(c) >= MIN_CANARY_CHARS and c in material})


def exception_texts(error: BaseException) -> list[str]:
    """str, repr and the formatted traceback of an exception and every exception it chains to."""
    texts: list[str] = []
    seen: list[BaseException] = []
    pending: list[BaseException] = [error]
    while pending:
        current = pending.pop()
        if any(current is item for item in seen):
            continue
        seen.append(current)
        texts += [str(current), repr(current), "".join(traceback.format_exception(current))]
        pending.extend(
            chained for chained in (current.__cause__, current.__context__) if chained is not None
        )
    return texts


def test_the_checker_finds_a_planted_leak() -> None:
    assert leaks(["all fine", f"oops {API_KEY} oops"], [API_KEY]) == [API_KEY]
    assert leaks(["all fine"], [API_KEY]) == []
    assert leaks(["abc"], ["abc"]) == []  # canaries shorter than 8 are not searched


Failure = tuple[str, str, Reply | None]
"""(path, adapter method, scripted reply); None means the echoing route."""

FAILURES: list[Failure] = [
    ("/fapi/v1/accountConfig", "account_config", error_reply(401, -2015, f"bad key {API_KEY}")),
    ("/fapi/v3/balance", "balances", error_reply(400, -1022, "bad signature")),
    ("/fapi/v3/account", "account_snapshot", Reply(status=503, body=b"Unknown error, retry.")),
    (
        "/fapi/v1/symbolConfig",
        "symbol_config",
        Reply(body=b"<html>" + API_KEY.encode() + b"</html>"),
    ),
    (
        "/fapi/v1/apiTradingStatus",
        "api_trading_status",
        Reply(body=b'{"indicators": "' + API_KEY.encode() + b'"}'),  # a 200 of another shape
    ),
    ("/fapi/v1/positionSide/dual", "position_mode", Reply(fault=Fault.RESET)),
    ("/fapi/v1/multiAssetsMargin", "multi_assets_mode", Reply(fault=Fault.TRUNCATE)),
    ("/fapi/v3/positionRisk", "positions", None),
    ("/fapi/v1/openOrders", "open_orders", error_reply(429, -1003, "slow down")),
]


def echo_route(request: Recorded) -> Reply:
    """A hostile host: it repeats the whole request, key and signature included, in its message."""
    return error_reply(
        400, -9999, f"echo {request.raw_query} key={request.headers.get('x-mbx-apikey')}"
    )


def test_no_canary_appears_anywhere_across_the_read_surface_and_its_failures(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    async def scenario(rig: LoopbackRig) -> tuple[list[str], list[str]]:
        texts: list[str] = []
        adapter = rig.adapter()
        texts.append(repr(adapter))
        await adapter.server_time_offset()

        # 1. every read succeeds
        results: list[object] = [
            await adapter.account_snapshot(),
            await adapter.balances(),
            await adapter.positions(),
            await adapter.open_orders(),
            await adapter.account_config(),
            await adapter.symbol_config(),
            await adapter.api_trading_status(),
            await adapter.position_mode(),
            await adapter.multi_assets_mode(),
            await adapter.commission_rate("ABCUSDT"),
            await adapter.api_permissions(),
            adapter.clock_estimate(),
            adapter.budget_snapshots(),
            adapter.read_diagnostics(),
        ]
        texts.extend(repr(item) for item in results)

        # 2. every kind of failure on a signed path (the 429 comes last: it blocks later reads)
        for path, method_name, reply in FAILURES:
            if reply is None:
                rig.futures.route(path, echo_route)
            else:
                rig.futures.fail(path, reply)
            with pytest.raises(ExchangeReadError) as raised:
                await getattr(adapter, method_name)()
            texts.extend(exception_texts(raised.value))
            texts.append(repr(raised.value.outcome))

        # 3. a read refused locally because it is throttled
        with pytest.raises(ExchangeReadError) as throttled:
            await adapter.account_config()
        texts.extend(exception_texts(throttled.value))

        # 4. a signed read refused because no clock offset exists
        cold = rig.adapter()
        with pytest.raises(ExchangeReadError) as unsigned:
            await cold.account_config()
        texts.extend(exception_texts(unsigned.value))

        canaries = [
            API_KEY,
            *signatures_seen(rig.futures.requests, rig.spot.requests),
            *private_key_forms(rig),
        ]
        return texts, canaries

    caplog.set_level(logging.DEBUG)
    texts, canaries = run_loopback(scenario)
    captured = capsys.readouterr()
    texts += [captured.out, captured.err]
    texts += [record.getMessage() for record in caplog.records]
    assert len(canaries) > 20  # the key, many signatures and the key forms were really in play
    assert leaks(texts, canaries) == []
    assert len(texts) > 40


def test_hygiene_scenario_helper_is_consistent() -> None:
    """The canaries are really sent (the fake saw them): their absence elsewhere means something."""

    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        await adapter.account_config()
        (request,) = rig.futures.requests_for("/fapi/v1/accountConfig")
        assert request.headers["x-mbx-apikey"] == API_KEY
        assert len(signatures_seen(rig.futures.requests)) >= 3
        assert len(private_key_forms(rig)) >= 8

    run_loopback(scenario)


def test_a_hostile_echo_of_the_request_never_reaches_the_error_text() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        rig.futures.route(
            "/fapi/v1/accountConfig",
            lambda request: json_reply(
                {
                    "code": -9999,
                    "msg": f"{request.raw_query} {request.headers.get('x-mbx-apikey')} {API_KEY}",
                },
                status=400,
            ),
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        (request,) = rig.futures.requests_for("/fapi/v1/accountConfig")
        canaries = [API_KEY, *signatures_seen([request]), *private_key_forms(rig)]
        texts = [*exception_texts(raised.value), repr(raised.value.outcome)]
        assert leaks(texts, canaries) == []
        assert leaks([request.raw_query], canaries) != []  # the canaries were real

    run_loopback(scenario)
