"""The ctl against the REAL ``BinanceAdapter`` and the REAL transport, on a loopback fake exchange.

Nothing in these tests is mocked below the command line: a generated Ed25519 key signs the reads,
the transport sends them over a socket, and the fake exchange verifies the signature, the key
header and the timestamp window the way the real one does, and records every request. The bodies
are SYNTHETIC (``fake_exchange``). The tests run on both transport implementations.

What they prove: the commands read what they should, in both order stores; no request but GET is
ever sent; a refused signature stops the run after the first signed request; the clock offset
corrects the timestamp; and nothing secret reaches stdout, stderr or the logs.
"""

import logging
import sqlite3

import pytest

from tests.unit.ctl.fake_exchange import (
    FUTURES,
    SIGNATURE_PARAM,
    SPOT,
    algo_order_row,
    clean_bodies,
    open_position_row,
)
from tests.unit.ctl.support import LABEL
from tests.unit.ctl.world import World, world
from tests.unit.vault.support import leaked_fragments
from trader.adapters.base.transport import TransportKind
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
)

STATUS = ("exchange", "status", "--symbols", "BTCUSDT,ETHUSDT")
KINDS = [TransportKind.HTTPX2, TransportKind.STDLIB]
SIGNED_ORDER = [
    "/fapi/v1/accountConfig",
    "/fapi/v3/balance",
    "/fapi/v3/account",
    "/fapi/v3/positionRisk",
    "/fapi/v1/openOrders",
    "/fapi/v1/openAlgoOrders",
    "/fapi/v1/symbolConfig",
    "/sapi/v1/account/apiRestrictions",
]
DEFAULT_CLOCK_PROBES = 8
TEN_MINUTES_NS = 600 * 1_000_000_000


def _signatures(w: World) -> list[str]:
    return [value for r in w.exchange.requests for key, value in r.query if key == SIGNATURE_PARAM]


def _assert_all_reads_were_signed_correctly(w: World) -> None:
    signed = w.exchange.signed_requests()
    assert signed, "no signed request reached the exchange"
    for record in signed:
        assert record.signature_ok, record.path
        assert record.timestamp_ok, record.path
        assert record.query[-1][0] == SIGNATURE_PARAM, record.path
        assert [name for name, _ in record.query[-3:-1]] == ["recvWindow", "timestamp"]


# --- the whole status run ------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_status_reads_everything_signs_correctly_and_passes(kind: TransportKind) -> None:
    with world(kind=kind) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_OK, result.stdout + result.stderr
        assert result.stderr == ""
        assert "PASSED: 11 of 11 checks passed" in result.stdout
        assert w.exchange.methods() == {"GET"}
        assert w.exchange.paths().count("/fapi/v1/time") == DEFAULT_CLOCK_PROBES
        assert [p for p in w.exchange.paths() if p != "/fapi/v1/time"] == SIGNED_ORDER
        _assert_all_reads_were_signed_correctly(w)
        assert w.exchange.paths(SPOT) == ["/sapi/v1/account/apiRestrictions"]
        assert "/sapi/v1/account/apiRestrictions" not in w.exchange.paths(FUTURES)
        assert not w.exchange.requests[0].has_key_header
        assert w.exchange.requests[0].path == "/fapi/v1/time"
        assert f"SQLite {sqlite3.sqlite_version}" in result.stdout


def test_both_order_stores_are_read_and_a_working_algo_order_alone_fails() -> None:
    bodies = {"/fapi/v1/openAlgoOrders": [algo_order_row("ETHUSDT")]}
    with world(bodies=bodies) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "/fapi/v1/openOrders" in w.exchange.paths()
        assert "/fapi/v1/openAlgoOrders" in w.exchange.paths()
        assert "normal store 0   algo store 1" in result.stdout
        assert "[FAIL]" in result.stdout
        assert "BX-DC-13.foreign_state" in result.stdout


def test_an_open_position_fails_and_is_listed() -> None:
    with world(bodies={"/fapi/v3/positionRisk": [open_position_row("BTCUSDT")]}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "BTCUSDT       LONG  size 0.01" in result.stdout


def test_hedge_mode_and_a_withdrawal_permission_each_fail() -> None:
    config = dict(clean_bodies(1)["/fapi/v1/accountConfig"])  # type: ignore[call-overload]
    config["dualSidePosition"] = True
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    restrictions["enableWithdrawals"] = True
    with world(
        bodies={
            "/fapi/v1/accountConfig": config,
            "/sapi/v1/account/apiRestrictions": restrictions,
        }
    ) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "[FAIL]    BX-DC-13.position_mode" in result.stdout
        assert "[FAIL]    BX-DC-14.no_withdrawal_or_transfer" in result.stdout


def test_a_flag_missing_from_the_restrictions_answer_is_unknown_not_off() -> None:
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    del restrictions["permitsUniversalTransfer"]
    with world(bodies={"/sapi/v1/account/apiRestrictions": restrictions}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert "[UNKNOWN] BX-DC-14.no_withdrawal_or_transfer" in result.stdout


# --- a refusal -----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_a_refused_signature_stops_after_the_first_signed_request(kind: TransportKind) -> None:
    refusal = (401, {"code": -2015, "msg": "Invalid API-key, IP, or permissions for action."})
    with world(kind=kind, refuse_signed=refusal) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert [r.path for r in w.exchange.signed_requests()] == ["/fapi/v1/accountConfig"]
        assert "BX-PROBE-14 [NOT_ACCEPTED]" in result.stdout
        assert "code -2015" in result.stdout
        assert "not attempted: stopped after account_config" in result.stdout
        assert w.exchange.paths(SPOT) == []
        assert "Invalid API-key" not in result.stdout


def test_an_ip_ban_is_not_repeated() -> None:
    ban = (418, {"code": -1003, "msg": "Way too many requests; IP banned."})
    with world(refuse_signed=ban) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert len(w.exchange.signed_requests()) == 1
        assert "HTTP 418" in result.stdout


def test_an_answer_that_does_not_parse_is_unknown_never_empty() -> None:
    with world(bodies={"/fapi/v3/positionRisk": {"unexpected": "shape"}}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert "OPEN POSITIONS\n  not read:" in result.stdout
        assert "none" not in result.stdout.split("OPEN POSITIONS")[1].split("WORKING ORDERS")[0]


# --- the clock -----------------------------------------------------------------------------------


def test_a_server_clock_ten_minutes_ahead_fails_the_clock_check_but_signing_stays_correct() -> None:
    with world(server_offset_ns=TEN_MINUTES_NS) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "[FAIL]    DP-HC05" in result.stdout
        assert "OFFSET_ALARM" in result.stdout
        assert "offset +600" in result.stdout
        _assert_all_reads_were_signed_correctly(w)
        failed = [line for line in result.stdout.splitlines() if "[FAIL]" in line]
        assert len(failed) == 1


# --- ping ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_ping_sends_ten_unsigned_gets_to_the_futures_host_only(kind: TransportKind) -> None:
    with world(kind=kind) as w:
        result = w.run("exchange", "ping")
        assert result.code == EXIT_OK, result.stdout + result.stderr
        assert w.exchange.paths() == ["/fapi/v1/time"] * (1 + DEFAULT_CLOCK_PROBES) + [
            "/fapi/v1/exchangeInfo"
        ]
        assert not any(r.has_key_header for r in w.exchange.requests)
        assert not any(name == SIGNATURE_PARAM for r in w.exchange.requests for name, _ in r.query)
        assert w.exchange.paths(SPOT) == []
        assert w.exchange.methods() == {"GET"}
        assert "PASSED: 3 of 3 checks passed" in result.stdout


def test_ping_needs_no_key_at_all() -> None:
    with world(generate_key=False) as w:
        result = w.run("exchange", "ping")
        assert result.code == EXIT_OK, result.stdout + result.stderr


def test_ping_can_lower_the_number_of_clock_probes() -> None:
    with world() as w:
        result = w.run("exchange", "ping", "--clock-samples", "2")
        assert result.code == EXIT_OK, result.stdout + result.stderr
        assert w.exchange.paths().count("/fapi/v1/time") == 1 + 2
        assert w.exchange.paths().count("/fapi/v1/exchangeInfo") == 1


# --- a key that is not ready: nothing is sent ----------------------------------------------------


def test_without_an_api_key_id_nothing_is_sent_and_the_fix_is_named() -> None:
    with world(set_api_key_id=False) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert f"key set-id {LABEL}" in result.stderr
        assert w.exchange.requests == []


def test_without_a_key_pair_nothing_is_sent_and_the_fix_is_named() -> None:
    with world(generate_key=False) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert f"key generate {LABEL}" in result.stderr
        assert w.exchange.requests == []


def test_a_damaged_private_key_is_refused_before_anything_is_sent() -> None:
    with world() as w:
        from trader.admin.vault.keypairs import private_entry  # noqa: PLC0415
        from trader.admin.vault.secret import Secret  # noqa: PLC0415

        w.vault.store(private_entry(LABEL), Secret(b"not a key at all"))
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert "error:" in result.stderr
        assert w.exchange.requests == []


# --- nothing secret leaves the program -----------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_no_secret_reaches_stdout_stderr_or_the_logs(
    kind: TransportKind, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with world(kind=kind) as w:
        ok = w.run(*STATUS)
        refused = w.run("exchange", "status", "--symbols", "BTCUSDT")
        w.exchange.refuse_signed = (401, {"code": -2015, "msg": "echo " + w.api_key_id})
        failed = w.run(*STATUS)
        private = w.vault.fetch(f"key_{LABEL}_private")
        with private:
            private_bytes = private.reveal()
        needles: list[bytes | str] = [w.api_key_id, private_bytes, *_signatures(w)]
        output = "\n".join(
            [ok.stdout, ok.stderr, refused.stdout, refused.stderr, failed.stdout, failed.stderr]
            + [record.getMessage() for record in caplog.records]
            + [str(record.args) for record in caplog.records]
        )
        assert leaked_fragments(output, needles) == []
        assert w.api_key_id not in output
        assert _signatures(w), "the test saw no signature, so it proved nothing"
