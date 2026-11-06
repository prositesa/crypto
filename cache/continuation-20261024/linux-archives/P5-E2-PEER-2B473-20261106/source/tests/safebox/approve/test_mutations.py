"""The SI8 mutations as in-test tripwires (task SI8, "Mutations").

Owner document: .cache/si-design/PLAN.md task SI8: the Origin check removed; frame-ancestors
missing; approval on GET; the cookie without HttpOnly; the source allow-list skipped; the device
check done in sbweb instead of sbox; the phrase rendered before pairing; stack_size removed with a
threaded server; the handshake moved back into accept; idle eviction removed; the 10 s idle
timeout removed (PC2-05). MV AMENDMENT 5 moves MV-M01 (a plaintext secret in a POST body) and
MV-M06 (type=password or spellcheck on a sealed-secret input) here.

Each test runs one scenario on the real module, then on an executed in-memory copy of the real
source with ONE anchored replacement (support.py ``mutant``): the scenario passes on the real
module and fails with an AssertionError on the mutant. A missing anchor raises LookupError, so a
renamed line can never make a mutant look killed.
"""

import socket
import threading
import types
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.safebox.approve.support import (
    GOOD,
    INSIDE,
    OUTSIDE,
    PHRASE,
    PORTAL_ORIGIN,
    PRE,
    FakeSbox,
    Reply,
    Tls,
    args_body,
    connection,
    device_post,
    fetch,
    killed,
    lease_connector,
    make_tls,
    mutant,
    post_headers,
    sbox_chain,
    seconds,
    send,
    serving,
    set_cookies,
)
from tests.safebox.consent.support import book
from trader_safebox.approve import web
from trader_safebox.consent.live import ROOT_WRAPPER
from trader_safebox.gate import web as gate_web

DEVICE = f"{web.DEVICE_COOKIE}={GOOD}"


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Tls:
    return make_tls(tmp_path_factory.mktemp("tls"))


def test_a_missing_anchor_is_not_a_killed_mutant() -> None:
    with pytest.raises(LookupError):
        mutant(web, "this line is not in the module", "")


def test_the_origin_check_removed(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        sbox = FakeSbox()
        with serving(sbox, tls, module=module) as served:
            reply = device_post(served, tls, "halt", {}, Origin=PORTAL_ORIGIN)
        assert reply.status == 403
        assert sbox.calls == []

    killed(
        scenario,
        web,
        '        if request.headers.get("origin") != self._config.origin:\n'
        '            return _refused(403, "ORIGIN")\n',
        "",
    )


def test_frame_ancestors_missing(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        with serving(FakeSbox(), tls, module=module) as served:
            reply = fetch(served.port, tls, "GET", "/pair")
        (policy,) = reply.header("Content-Security-Policy")
        assert "frame-ancestors 'none'" in policy

    killed(scenario, web, "base-uri 'none'; frame-ancestors 'none'\"", "base-uri 'none'\"")


def test_approval_on_get(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        sbox = FakeSbox()
        args = {"approval_id": "apv_1", "content": {"a": 1}, "fingerprint": "1a2b3c4d"}
        with serving(sbox, tls, module=module) as served:
            reply = device_post(served, tls, "sb.approve", args, method="GET")
        assert reply.status == 405
        assert "sb.approve" not in sbox.verbs()

    killed(
        scenario,
        web,
        "            if request.method != STATE_METHOD:\n"
        '                return _refused(405, "METHOD")\n',
        "",
    )


def test_the_cookie_without_httponly(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        sbox = FakeSbox()
        with serving(sbox, tls, module=module) as served:
            started = fetch(served.port, tls, "POST", "/pair/start", headers=post_headers(),
                            body=args_body({}))  # fmt: skip
            jar = f"{web.PRE_COOKIE}={PRE}"
            csrf = str(started.json()["csrf"])
            headers = post_headers(cookie=jar, csrf=csrf)
            finish = fetch(served.port, tls, "POST", "/pair/finish", headers=headers,
                           body=args_body({}))  # fmt: skip
        for reply, name in ((started, web.PRE_COOKIE), (finish, web.DEVICE_COOKIE)):
            attributes = [part.strip() for part in set_cookies(reply)[name].split(";")]
            assert {"HttpOnly", "Secure", "SameSite=Strict", "Path=/"} <= set(attributes)

    killed(
        scenario,
        web,
        "; Path=/; Secure; HttpOnly; SameSite=Strict",
        "; Path=/; Secure; SameSite=Strict",
    )


def test_the_source_allow_list_skipped(tls: Tls) -> None:
    def status(attempt: Callable[[], Reply]) -> int:
        try:
            return attempt().status
        except OSError:  # closed at accept, before TLS
            return 0

    def scenario(module: types.ModuleType) -> None:
        sbox = FakeSbox()
        with serving(sbox, tls, module=module) as served:
            stop = status(lambda: device_post(served, tls, "halt", {}, source=OUTSIDE))
            start = status(lambda: fetch(served.port, tls, "POST", "/pair/start",
                                         headers=post_headers(), body=args_body({}),
                                         source=OUTSIDE))  # fmt: skip
        assert stop != 200
        assert start != 200
        assert sbox.calls == []

    # the one allow-list both checks ask (at accept and per request)
    killed(
        scenario, web, "        return peer_ip in self._config.sources\n", "        return True\n"
    )


def test_the_device_check_done_in_sbweb_instead_of_sbox(tls: Tls) -> None:
    stranger = "unknown-device-cookie-0123456789ab"

    def scenario(module: types.ModuleType) -> None:
        sbox = FakeSbox()
        with serving(sbox, tls, module=module) as served:
            refused = device_post(served, tls, "halt", {}, cookie=stranger)
            accepted = device_post(served, tls, "halt", {}, cookie=GOOD)
        assert refused.json() == {"refused": "DEVICE"}  # sbox's own answer
        assert accepted.json() == {"done": "halt"}
        assert sbox.calls == [
            ("halt", {"args": {}, "cookie": stranger}),
            ("halt", {"args": {}, "cookie": GOOD}),
        ]

    killed(
        scenario,
        web,
        '        answer = await self._sbox.ask(verb, {"args": args, "cookie": cookie})\n',
        # sbweb keeps its own copy of the paired devices and forwards no cookie
        '        answer = (await self._sbox.ask(verb, {"args": args, "cookie": ""}))'
        ' if cookie in {"' + GOOD + '"} else {"refused": "DEVICE"}\n',
    )


def test_the_phrase_rendered_before_pairing(tmp_path: Path, tls: Tls) -> None:
    runs = iter(range(2))

    def scenario(gate: types.ModuleType) -> None:
        with book(tmp_path / f"run{next(runs)}") as b, sbox_chain(b, gate=gate) as chain:
            b.consent.set_phrase(PHRASE, actor=ROOT_WRAPPER)
            with serving(web.SboxLink(lease_connector(chain.handler)), tls) as served:
                forged = f"{web.DEVICE_COOKIE}=never-paired-cookie-0123456789"
                for path in ("/", "/pair"):
                    reply = fetch(served.port, tls, "GET", path, headers={"Cookie": forged})
                    assert PHRASE not in reply.text, path

    for run in range(2):
        (tmp_path / f"run{run}").mkdir()
    killed(
        scenario,
        gate_web,
        '        if not devices.known(payload.get("cookie"), clock.now_utc_ns()):\n',
        '        if args.get("section") != "header" and not devices.known(\n'
        '            payload.get("cookie"), clock.now_utc_ns()\n'
        "        ):\n",
    )


def test_stack_size_removed_with_a_threaded_server(tmp_path: Path) -> None:
    def scenario(module: types.ModuleType) -> None:
        threading.stack_size(0)
        try:
            module.prepare_process()
            assert threading.stack_size() == 1024 * 1024
        finally:
            threading.stack_size(0)

    killed(scenario, web, "    threading.stack_size(STACK_BYTES)\n", "    return\n")

    def entry(module: types.ModuleType) -> None:
        """main sets the 1 MiB stack before anything else (here a missing certificate stops it
        right after, before any thread or loop starts)."""
        threading.stack_size(0)
        try:
            with pytest.raises(FileNotFoundError):
                module.main(["--cert", str(tmp_path / "no.crt"), "--key", str(tmp_path / "no.key")])
            assert threading.stack_size() == 1024 * 1024
        finally:
            threading.stack_size(0)

    killed(entry, web, "    prepare_process()\n", "")


def test_the_handshake_moved_back_into_accept(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        with serving(FakeSbox(), tls, module=module) as served:
            silent = [socket.create_connection((INSIDE, served.port), timeout=5) for _ in range(4)]
            try:
                began = seconds()
                conn = connection(served.port, tls, timeout=3)
                try:
                    status = send(conn, "GET", "/pair").status
                except OSError:
                    status = 0
                finally:
                    conn.close()
                assert status == 200
                assert seconds() - began < 2.0
            finally:
                for sock in silent:
                    sock.close()

    killed(
        scenario,
        web,
        "            await writer.start_tls(\n"
        "                self._context,\n"
        "                ssl_handshake_timeout=self._handshake_s,\n"
        "                ssl_shutdown_timeout=SHUTDOWN_S,\n"
        "            )\n",
        # an accept path that completes each TLS handshake before the next connection's
        "            serial = type(self).__dict__.get('_serial') or asyncio.Lock()\n"
        "            type(self)._serial = serial\n"
        "            async with serial:\n"
        "                await writer.start_tls(\n"
        "                    self._context,\n"
        "                    ssl_handshake_timeout=self._handshake_s,\n"
        "                    ssl_shutdown_timeout=SHUTDOWN_S,\n"
        "                )\n",
    )


def test_idle_eviction_removed(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        with serving(FakeSbox(), tls, module=module, max_connections=3) as served:
            idle = [connection(served.port, tls) for _ in range(3)]
            try:
                for conn in idle:
                    assert send(conn, "GET", "/static/app.css").status == 200
                try:
                    status = fetch(served.port, tls, "GET", "/pair").status
                except OSError:
                    status = 0
                assert status == 200
            finally:
                for conn in idle:
                    conn.close()

    killed(
        scenario,
        web,
        "            idle = [c for c in self._conns if not c.busy]\n",
        "            idle: list[_Conn] = []\n",
    )


def test_the_idle_timeout_removed(tls: Tls) -> None:
    def scenario(module: types.ModuleType) -> None:
        with serving(FakeSbox(), tls, module=module, idle_s=0.5) as served:
            conn = connection(served.port, tls)
            try:
                assert send(conn, "GET", "/static/app.css").status == 200
                threading.Event().wait(1.5)
                assert served.open_connections() == 0
            finally:
                conn.close()

    killed(
        scenario,
        web,
        "            async with asyncio.timeout(self._idle_s):\n",
        "            async with asyncio.timeout(None):\n",
    )


def test_a_plaintext_secret_in_a_post_body(tls: Tls) -> None:
    """MV-M01: sbweb forwards key.submit only as a sealed envelope or a public key id."""

    def scenario(module: types.ModuleType) -> None:
        sbox = FakeSbox()
        plain = {"v": "OKX", "api_key_id": "SYNTHETIC_OKX_ID", "secret": "x", "passphrase": "y"}
        with serving(sbox, tls, module=module) as served:
            reply = device_post(served, tls, "key.submit", plain)
        assert reply.status == 400
        assert sbox.calls == []

    killed(
        scenario,
        web,
        '        if verb == "key.submit" and key_submit_refusal(args) is not None:\n'
        '            return _refused(400, "SEALED")\n',
        "",
    )


def test_a_sealed_secret_input_typed_password_or_spell_checked(tls: Tls) -> None:
    """MV-M06: never type=password; never spell-checked."""

    def scenario(module: types.ModuleType) -> None:
        with serving(FakeSbox(), tls, module=module) as served:
            text = fetch(served.port, tls, "GET", "/", headers={"Cookie": DEVICE}).text
        assert 'name="secret" type="text"' in text
        assert 'type="password"' not in text
        assert 'spellcheck="true"' not in text
        assert 'spellcheck="false"' in text

    killed(scenario, web, """input name="{_e(name)}" type="text" '""",
           """input name="{_e(name)}" type="password" '""")  # fmt: skip
    killed(scenario, web, 'spellcheck="false"', 'spellcheck="true"')
