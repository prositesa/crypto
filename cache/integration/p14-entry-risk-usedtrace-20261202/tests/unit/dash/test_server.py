# ruff: noqa: S104 -- Wildcard address DATA is refused in negative tests; actual binds are loopback.
"""Actual HTTPS listener/certificate/HTTP paths, with ordinary native role DATA only."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import ssl
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_budget import P
from tests.unit.dash import test_http_reads as reads
from trader_dash import server
from trader_domain.portal_security import PortalRequestPolicy

if TYPE_CHECKING:
    from collections.abc import Mapping

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual native Linux TLS and FDs")


def tls_pair(
    tmp_path: Path, patch: pytest.MonkeyPatch
) -> tuple[Path, ssl.SSLContext, ssl.SSLContext]:
    uid = os.geteuid()
    patch.setattr(server, "_PORTAL_UID", uid)
    patch.setattr(server, "_DEPLOY_UID", uid)
    directory = tmp_path / "tls"
    directory.mkdir(mode=0o700)
    material = make_server_certificate(
        tmp_path, "portal", make_ca(tmp_path, "portal"), loopback_names()
    )
    for source, name in ((material.cert_file, "cert.pem"), (material.key_file, "key.pem")):
        target = directory / name
        target.write_bytes(source.read_bytes())
        target.chmod(0o600)
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cafile=material.ca_file)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.options |= ssl.OP_NO_COMPRESSION
    context.load_cert_chain(str(directory / "cert.pem"), str(directory / "key.pem"))
    return directory, client, context


async def request(
    port: int,
    context: ssl.SSLContext,
    path: str,
    *,
    method: str = "GET",
    body: bytes = b"",
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    reader, writer = await asyncio.open_connection(
        "127.0.0.1", port, ssl=context, server_hostname="127.0.0.1"
    )
    try:
        fields = {"Host": f"127.0.0.1:{port}", "Connection": "close", **(headers or {})}
        if body:
            fields["Content-Length"] = str(len(body))
        raw = f"{method} {path} HTTP/1.1\r\n" + "".join(
            f"{key}: {value}\r\n" for key, value in fields.items()
        )
        writer.write(raw.encode("ascii") + b"\r\n" + body)
        await writer.drain()
        head = await reader.readuntil(b"\r\n\r\n")
        lines = head.decode("ascii").split("\r\n")
        result_headers = dict(line.split(": ", 1) for line in lines[1:] if line)
        content = await reader.readexactly(int(result_headers.get("content-length", "0")))
        return int(lines[0].split()[1]), result_headers, content
    finally:
        writer.close()
        await writer.wait_closed()


async def _forwarded_refusal(
    value: reads.HTTPData, port: int, context: ssl.SSLContext, cookie: str
) -> None:
    value.security._policy = PortalRequestPolicy(f"127.0.0.1:{port}", ("192.168.0.100",))
    status, _, _ = await request(
        port,
        context,
        reads.PATH,
        headers={"Cookie": cookie, "X-Forwarded-For": "192.168.0.100"},
    )
    assert status == 403
    value.security._policy = PortalRequestPolicy(f"127.0.0.1:{port}", ("127.0.0.1",))
    status, _, _ = await request(port, context, reads.PATH, headers={"Cookie": cookie})
    assert status == 200


def test_real_verified_tls_pairing_private_read_host_and_plaintext_boundaries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _directory, client_context, server_context = tls_pair(tmp_path, monkeypatch)

    async def scenario() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.bind(("127.0.0.1", 0))
            listener.listen(128)
            listener.setblocking(False)  # noqa: FBT003 -- Native socket API parameter is positional-only.
            port = listener.getsockname()[1]
            # The actual OS-selected loopback port is fixture DATA; production settings are8443.
            settings = server.ServerSettings("127.0.0.1", 8443, value.native.path)
            value.security._policy = PortalRequestPolicy(f"127.0.0.1:{port}", ("127.0.0.1",))
            listener_owner = server.build_server(
                settings, value.application, tls_context=server_context
            )
            assert listener_owner.config.ssl is not None
            assert listener_owner.config.ssl.minimum_version == ssl.TLSVersion.TLSv1_2
            assert listener_owner.config.proxy_headers is False
            assert listener_owner.config.access_log is False
            running = asyncio.create_task(listener_owner.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(_WAIT):
                    status, headers, body = await request(port, client_context, "/healthz")
                    assert status == 200
                    assert body == b""
                    assert headers["cache-control"] == "no-store"
                    status, _, _ = await request(
                        port, client_context, "/healthz", headers={"Host": "foreign.invalid"}
                    )
                    assert status == 400
                    status, _, _ = await request(
                        port,
                        client_context,
                        reads.PATH,
                        headers={"X-Forwarded-For": "192.168.0.100"},
                    )
                    assert status == 403
                    issued = value.custody.issue_pairing()
                    status, headers, body = await request(
                        port,
                        client_context,
                        "/api/v1/devices/pair",
                        method="POST",
                        body=json.dumps({"code": issued.code}).encode("utf-8"),
                        headers={
                            "Origin": f"https://127.0.0.1:{port}",
                            "Content-Type": "application/json",
                        },
                    )
                    assert status == 200
                    assert headers["set-cookie"].endswith(
                        "; HttpOnly; Secure; SameSite=Strict; Path=/"
                    )
                    cookie = headers["set-cookie"].split(";", 1)[0]
                    assert set(json.loads(body)) == {"csrf"}
                    status, _, body = await request(
                        port, client_context, reads.PATH, headers={"Cookie": cookie}
                    )
                    assert status == 200
                    assert json.loads(body)["provider_id"] == P.value
                    await _forwarded_refusal(value, port, client_context, cookie)
                    clear_reader, clear_writer = await asyncio.open_connection("127.0.0.1", port)
                    clear_writer.write(b"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                    await clear_writer.drain()
                    assert await clear_reader.read() == b""
                    clear_writer.close()
                    await clear_writer.wait_closed()
            finally:
                listener_owner.should_exit = True
                async with asyncio.timeout(_WAIT):
                    await running
                listener.close()

    asyncio.run(scenario())


def test_public_bootstrap_replacement_refuses_before_listener(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "_DEPLOY_UID", os.geteuid())
    bootstrap = tmp_path / "bootstrap.toml"
    bootstrap.write_text("public bootstrap data", encoding="ascii")
    bootstrap.chmod(0o600)
    with (  # noqa: PT012 -- The replacement races the retained original public FD.
        pytest.raises(server.PortalServerHeldError),
        server._protected_file(bootstrap, private=False),
    ):
        bootstrap.rename(tmp_path / "old-bootstrap.toml")
        bootstrap.write_text("different bootstrap data", encoding="ascii")
        bootstrap.chmod(0o600)


def test_server_requires_explicit_server_tls_context() -> None:
    settings = server.ServerSettings("127.0.0.1", 8443, Path("/run/trader-core/core.sock"))
    with pytest.raises(TypeError):
        server.build_server(settings, object())  # type: ignore[call-arg, arg-type]
    for invalid in (None, ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
        with pytest.raises(server.PortalServerHeldError):
            server.build_server(settings, object(), tls_context=invalid)  # type: ignore[arg-type]


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "8.8.8.8", "localhost", "192.168.0.1"])
def test_default_server_refuses_undeclared_bind_hosts(host: str) -> None:
    with pytest.raises(server.PortalServerHeldError):
        server.ServerSettings(host, 8443, Path("/run/trader-core/core.sock"))


def test_default_main_refuses_wrong_native_role_before_reading_bootstrap(tmp_path: Path) -> None:
    assert os.geteuid() != 1002
    assert server.main(("--bootstrap", str(tmp_path / "missing-bootstrap.toml"))) == 78


def test_actual_public_bootstrap_selects_only_its_configured_local_endpoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(server, "_DEPLOY_UID", os.geteuid())
    path = tmp_path / "bootstrap.toml"
    path.write_text(
        '[dashboard]\nhost="172.31.0.2"\nport=8443\n[paths]\nrun_dir="/run/trader-core"\n[ipc]\nkind="unix_socket"\n',
        encoding="utf-8",
    )
    path.chmod(0o640)
    selected = server.read_settings(path)
    assert selected.core_path == Path("/run/trader-core/core.sock")
    assert selected.request_policy().host == "172.31.0.2:8443"
    nested = path.read_text(encoding="utf-8") + 'socket_path="/run/trader-core/child/core.sock"\n'
    path.write_text(nested, encoding="utf-8")
    assert server.read_settings(path).core_path == Path("/run/trader-core/child/core.sock")
    path.write_text(nested.replace("/run/trader-core/child", "/run/foreign"), encoding="utf-8")
    with pytest.raises(server.PortalServerHeldError):
        server.read_settings(path)
    path.write_text(nested, encoding="utf-8")
    path.write_text(
        path.read_text(encoding="utf-8").replace("172.31.0.2", "0.0.0.0"), encoding="utf-8"
    )
    with pytest.raises(server.PortalServerHeldError):
        server.read_settings(path)
