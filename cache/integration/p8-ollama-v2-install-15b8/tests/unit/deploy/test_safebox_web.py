"""Linux TLS/policy contracts; no test here claims native Root/1012 or production address."""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import asyncio
import errno
import hashlib
import json
import os
import select
import socket
import ssl
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import safebox_web as owner
from tests.safebox.approve.support import GOOD, FakeSbox, make_tls, seconds
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

from trader_safebox.approve import web

if TYPE_CHECKING:
    from collections.abc import Iterator

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
LENGTH = str(len(owner.HEALTH_BODY)).encode("ascii")
VALID_REPLY = b"HTTP/1.1 200 OK\r\nContent-Length: " + LENGTH + b"\r\n\r\n" + owner.HEALTH_BODY


def test_missing_tls_never_reaches_a_child_or_accepts_source_census_as_health() -> None:
    with pytest.raises(owner.WebHeld, match=r"^SBOX_WEB_TLS_UNAVAILABLE$"):
        owner.validate_setup(None)
    with pytest.raises(owner.WebHeld, match=r"^SBOX_WEB_TLS_UNAVAILABLE$"):
        owner.WebOwner.start(
            cast("owner.Kernel", object()), Path("/unused"), deadline_ns=1, tls=None
        )


def test_fixed_tls_paths_are_private_inputs_and_not_build_material() -> None:
    inputs = owner.TlsFiles()
    assert (inputs.cert, inputs.key, inputs.ca) == tuple(
        Path("/data/sb/trust/sbweb-tls") / name for name in ("cert.pem", "key.pem", "ca.pem")
    )


def test_external_tls_ancestry_never_follows_a_directory_link(tmp_path: Path) -> None:
    target = tmp_path / "actual"
    target.mkdir()
    (target / "cert.pem").write_bytes(b"synthetic public certificate DATA")
    linked = tmp_path / "linked"
    linked.symlink_to(target, target_is_directory=True)
    # A real no-follow open is observed; no Root ownership or TLS success is claimed.
    with pytest.raises(OSError, match=r"\[Errno (20|40)\]") as caught:
        owner._held(linked / "cert.pem")
    assert caught.value.errno in {errno.ELOOP, errno.ENOTDIR}


@pytest.mark.parametrize(
    "path",
    [
        "/other/python",
        "/opt/sbox-bootstrap/venv/bin/python",
        "/data/sb/releases/../venv/bin/python",
    ],
)
def test_only_the_selected_physical_slot_interpreter_shape_is_admitted(path: str) -> None:
    with pytest.raises(owner.WebHeld, match=r"^SBOX_WEB_INTERPRETER$"):
        owner._interpreter(Path(path))


def request(
    peer: str,
    *,
    path: str = owner.HEALTH_PATH,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> web.HttpRequest:
    return web.HttpRequest(method, path, {}, {"host": web.PAGE_HOST, **(headers or {})}, body, peer)


def test_self_source_has_only_a_read_only_tls_response_and_never_a_human_route() -> None:
    backend = FakeSbox()
    page = owner._health_page()(backend, web.Config())
    assert frozenset({"10.77.0.2", "192.168.0.100"}) == web.SOURCES
    assert all(page.allows(source) for source in web.SOURCES)
    assert page.allows(owner.ADDRESS[0])
    assert not page.allows("172.31.0.4")
    response = asyncio.run(page.handle(request(owner.ADDRESS[0])))
    assert response.status == 200
    assert response.body == owner.HEALTH_BODY
    assert not response.headers
    for invalid in (
        request(owner.ADDRESS[0], path="/pair"),
        request(owner.ADDRESS[0], path="/act/golive", method="POST"),
        request(owner.ADDRESS[0], headers={"cookie": "any"}),
        request(owner.ADDRESS[0], headers={"origin": web.PAGE_ORIGIN}),
        request(owner.ADDRESS[0], body=b"not-empty"),
        request(
            owner.ADDRESS[0],
            path="/act/halt",
            method="POST",
            headers={
                "cookie": f"{web.DEVICE_COOKIE}={GOOD}",
                "origin": web.PAGE_ORIGIN,
                "content-type": "application/json",
                web.CSRF_HEADER: page.csrf("device", GOOD),
            },
            body=json.dumps({"args": {}}).encode("ascii"),
        ),
    ):
        assert asyncio.run(page.handle(invalid)).status == 403
    assert asyncio.run(page.handle(request("192.168.0.100"))).status == 404
    assert not backend.calls


@pytest.mark.parametrize(
    "raw",
    [
        b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n",
        VALID_REPLY.replace(b"\r\n\r\n", b"\r\nSet-Cookie: forbidden\r\n\r\n"),
        VALID_REPLY.replace(b"\r\n\r\n", b"\r\nContent-Length: " + LENGTH + b"\r\n\r\n"),
        VALID_REPLY.replace(b"\r\n\r\n", b"\r\nTransfer-Encoding: chunked\r\n\r\n"),
        VALID_REPLY.replace(b"200 OK", b"503 Unavailable"),
    ],
)
def test_probe_refuses_cookie_chunking_ambiguity_and_nonserving_reply(raw: bytes) -> None:
    with pytest.raises(owner.WebHeld, match=r"^SBOX_WEB_TLS_RESPONSE$"):
        owner._response(raw)


@contextmanager
def local_server(directory: Path) -> Iterator[tuple[int, ssl.SSLContext, str]]:
    """Existing real sbweb TLS server; loopback is explicit component test DATA only."""
    tls = make_tls(directory)
    tls.client.set_alpn_protocols(["http/1.1"])
    digest = hashlib.sha256(
        ssl.PEM_cert_to_DER_cert(tls.cert.read_text(encoding="ascii"))
    ).hexdigest()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(32)
    port = listener.getsockname()[1]
    loop = asyncio.new_event_loop()
    server = web.SbwebServer(owner._health_page()(FakeSbox(), web.Config()), tls.server)
    started = threading.Event()
    errors: list[BaseException] = []

    def run() -> None:
        try:
            loop.run_until_complete(server.start(listener))
        except BaseException as error:  # noqa: BLE001 -- Report the exact owned fixture startup failure before retiring its thread.
            errors.append(error)
        finally:
            started.set()
        if not errors:
            loop.run_forever()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        assert started.wait(WAIT)
        assert not errors
        yield port, tls.client, digest
    finally:
        try:
            if thread.is_alive():
                future = asyncio.run_coroutine_threadsafe(server.close(), loop)
                future.result(WAIT)
        finally:
            loop.call_soon_threadsafe(loop.stop)
            thread.join(WAIT)
            assert not thread.is_alive()
            loop.close()
            listener.close()


def finish(probe: owner._Probe) -> str:
    until = seconds() + WAIT
    while True:
        result = probe.step()
        if result is not None:
            return result
        remaining = until - seconds()
        assert remaining > 0
        select.select(
            [] if probe.waiting_write else [probe.sock],
            [probe.sock] if probe.waiting_write else [],
            [],
            remaining,
        )


def test_original_tls_server_and_real_probe_require_ca_and_exact_leaf(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # This observes TLS only. Actual production address/UID/capability proof stays native.
    monkeypatch.setattr(owner, "ADDRESS", ("127.0.0.1", 844))
    with local_server(tmp_path) as (port, context, digest):
        monkeypatch.setattr(owner, "ADDRESS", ("127.0.0.1", port))
        probe = owner._Probe(context, digest)
        try:
            assert finish(probe) in {"TLSv1.2", "TLSv1.3"}
        finally:
            probe.close()
        altered = owner._Probe(context, "0" * 64)
        try:
            with pytest.raises(owner.WebHeld, match=r"^SBOX_WEB_TLS_CERTIFICATE$"):
                finish(altered)
        finally:
            altered.close()
        foreign = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
        foreign.set_alpn_protocols(["http/1.1"])
        untrusted = owner._Probe(foreign, digest)
        try:
            with pytest.raises(ssl.SSLCertVerificationError):
                finish(untrusted)
        finally:
            untrusted.close()


def test_original_client_context_requires_certificate_and_hostname_verification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tls = make_tls(tmp_path)

    def open_synthetic_public(path: Path, *, private: bool = False) -> int:
        # Unit custody DATA only; the subject is the actual SSL context, never native ownership.
        assert not private
        return os.open(path, os.O_RDONLY)

    monkeypatch.setattr(owner, "_held", open_synthetic_public)
    context, digest = owner._client(owner.TlsFiles(tls.cert, tls.key, tls.cert))
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname
    assert (
        digest
        == hashlib.sha256(
            ssl.PEM_cert_to_DER_cert(tls.cert.read_text(encoding="ascii"))
        ).hexdigest()
    )


def test_setup_proves_real_tls_compatibility_without_claiming_a_native_listener(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tls = make_tls(tmp_path)
    tls.client.set_alpn_protocols(["http/1.1"])
    monkeypatch.setattr(owner, "ADDRESS", ("127.0.0.1", 844))
    digest = hashlib.sha256(
        ssl.PEM_cert_to_DER_cert(tls.cert.read_text(encoding="ascii"))
    ).hexdigest()
    owner._setup_handshake(tls.client, tls.server, digest)
    with pytest.raises(owner.WebHeld, match=r"^SBOX_WEB_TLS_CERTIFICATE$"):
        owner._setup_handshake(tls.client, tls.server, "0" * 64)
    foreign = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    foreign.set_alpn_protocols(["http/1.1"])
    with pytest.raises(ssl.SSLCertVerificationError):
        owner._setup_handshake(foreign, tls.server, digest)


def test_native_address_snapshot_observes_real_linux_loopback_only_as_component_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(owner, "ADDRESS", ("127.0.0.1", 844))
    owner._assigned_address()


def test_cleanup_attempts_every_descriptor_and_preserves_the_first_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = owner.WebHeld("synthetic first operation failure")
    attempted = []

    def failed_close(descriptor: int) -> None:
        attempted.append(descriptor)
        raise OSError("synthetic cleanup failure")

    def operation() -> None:
        try:
            raise original
        finally:
            owner._close_fds((7, 8))

    with monkeypatch.context() as patcher:
        patcher.setattr(os, "close", failed_close)
        with pytest.raises(owner.WebHeld) as caught:
            operation()
    assert caught.value is original
    assert attempted == [7, 8]
    assert isinstance(original.__cause__, BaseExceptionGroup)
    assert len(original.__cause__.exceptions) == 2
