"""Shared wire rules (framing, encoding, size cap, origin policy) and the TLS policy."""

import ssl
import sys
from pathlib import Path

import pytest

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    HttpRequest,
    RequestRefusedError,
    Secret,
    TransportFault,
    TransportSettings,
)
from trader.adapters.base.transport.tls import build_tls_context
from trader.adapters.base.transport.wire import (
    check_body_length,
    check_response_head,
    prepare_request,
    wire_headers,
)

CAP = 1_000
D = "GET https://h/x params=[]"


def head(status: int, *headers: tuple[str, str], cap: int = CAP) -> int | None:
    return check_response_head(status, headers, cap, D)


def refused(status: int, *headers: tuple[str, str], cap: int = CAP) -> FaultReason:
    with pytest.raises(TransportFault) as caught:
        head(status, *headers, cap=cap)
    assert caught.value.phase is FaultPhase.READ
    assert caught.value.fault_class is FaultClass.PROTOCOL
    return caught.value.reason


# --- response head ---------------------------------------------------------------------------


def test_a_content_length_is_returned() -> None:
    assert head(200, ("Content-Length", "12")) == 12
    assert head(200, ("content-length", " 0 ")) == 0
    assert head(200, ("Content-Length", str(CAP))) == CAP


def test_chunked_has_no_declared_length() -> None:
    assert head(200, ("Transfer-Encoding", "chunked")) is None
    assert head(200, ("transfer-encoding", "Chunked")) is None


def test_identical_repeated_content_lengths_are_one_length() -> None:
    assert head(200, ("Content-Length", "5"), ("Content-Length", "5")) == 5


@pytest.mark.parametrize("status", [100, 101, 199, 204, 304])
def test_statuses_without_a_body_need_no_framing(status: int) -> None:
    assert head(status) is None


@pytest.mark.parametrize(
    "headers",
    [
        (),
        (("Content-Length", "5"), ("Content-Length", "6")),
        (("Content-Length", "-1"),),
        (("Content-Length", "+5"),),
        (("Content-Length", "5, 5"),),
        (("Content-Length", "1.0"),),
        (("Content-Length", ""),),
        (("Content-Length", "٣"),),
        (("Content-Length", "5"), ("Transfer-Encoding", "chunked")),
        (("Transfer-Encoding", "gzip, chunked"),),
        (("Transfer-Encoding", "identity"),),
        (("Transfer-Encoding", "chunked"), ("Transfer-Encoding", "chunked")),
    ],
)
def test_missing_or_conflicting_framing_is_malformed(headers: tuple[tuple[str, str], ...]) -> None:
    assert refused(200, *headers) is FaultReason.MALFORMED_RESPONSE


@pytest.mark.parametrize("encoding", ["gzip", "deflate", "br", "zstd", "GZIP", "identity, gzip"])
def test_a_content_encoding_other_than_identity_is_refused(encoding: str) -> None:
    reason = refused(200, ("Content-Length", "5"), ("Content-Encoding", encoding))
    assert reason is FaultReason.UNSUPPORTED_CONTENT_ENCODING


def test_identity_encoding_is_fine() -> None:
    assert head(200, ("Content-Length", "5"), ("Content-Encoding", "identity")) == 5


def test_a_head_with_too_many_or_too_large_headers_is_malformed() -> None:
    framing = ("Content-Length", "1")
    ok = [*((f"X-{index}", "v") for index in range(99)), framing]
    assert head(200, *ok) == 1
    too_many = [*((f"X-{index}", "v") for index in range(100)), framing]
    assert refused(200, *too_many) is FaultReason.MALFORMED_RESPONSE
    bulky = [*((f"X-{index}", "v" * 4_000) for index in range(17)), framing]
    assert refused(200, *bulky) is FaultReason.MALFORMED_RESPONSE


def test_a_declared_length_above_the_cap_is_too_large() -> None:
    assert refused(200, ("Content-Length", str(CAP + 1))) is FaultReason.RESPONSE_TOO_LARGE


def test_the_body_must_match_the_declared_length() -> None:
    check_body_length(5, 5, D)
    check_body_length(None, 123, D)
    with pytest.raises(TransportFault) as caught:
        check_body_length(5, 4, D)
    assert (caught.value.phase, caught.value.fault_class) == (FaultPhase.READ, FaultClass.RESET)
    assert caught.value.reason is FaultReason.PEER_CLOSED


# --- request preparation ---------------------------------------------------------------------


def settings(*origins: str, plaintext: bool = False, cap: int = CAP) -> TransportSettings:
    return TransportSettings(
        allowed_origins=frozenset(origins),
        max_response_bytes=cap,
        max_concurrent_requests=2,
        allow_plaintext_loopback=plaintext,
    )


def test_a_prepared_request_has_the_fixed_headers_then_the_callers() -> None:
    request = HttpRequest(
        origin="https://fapi.binance.com",
        path="/fapi/v1/time",
        query=(("a", "1"),),
        headers=(("X-MBX-APIKEY", Secret("k" * 40)),),
    )
    prepared = prepare_request(request, settings("https://fapi.binance.com"))
    assert (prepared.scheme, prepared.host, prepared.port) == ("https", "fapi.binance.com", 443)
    assert prepared.target == "/fapi/v1/time?a=1"
    assert prepared.url == "https://fapi.binance.com:443/fapi/v1/time?a=1"
    assert prepared.headers == (
        ("User-Agent", "trader-desktop"),
        ("Accept", "application/json"),
        ("Accept-Encoding", "identity"),
        ("Connection", "close"),
        ("X-MBX-APIKEY", "k" * 40),
    )
    assert prepared.description == "GET https://fapi.binance.com/fapi/v1/time params=[a]"
    assert "k" * 40 not in repr(prepared)


def test_the_cap_is_the_smaller_of_settings_and_request() -> None:
    origin = "https://fapi.binance.com"
    base = HttpRequest(origin=origin, path="/x")
    tighter = HttpRequest(origin=origin, path="/x", max_response_bytes=10)
    looser = HttpRequest(origin=origin, path="/x", max_response_bytes=10_000)
    assert prepare_request(base, settings(origin)).max_response_bytes == CAP
    assert prepare_request(tighter, settings(origin)).max_response_bytes == 10
    assert prepare_request(looser, settings(origin)).max_response_bytes == CAP


def test_an_origin_that_is_not_allowed_is_refused() -> None:
    request = HttpRequest(origin="https://api.binance.com", path="/x")
    with pytest.raises(RequestRefusedError, match="allowed"):
        prepare_request(request, settings("https://fapi.binance.com"))


def test_origins_match_exactly_not_by_prefix_or_suffix() -> None:
    allowed = settings("https://fapi.binance.com")
    for origin in (
        "https://fapi.binance.com.evil.example",
        "https://evilfapi.binance.com",
        "https://fapi.binance.com:8443",
        "http://127.0.0.1",
    ):
        with pytest.raises(RequestRefusedError):
            prepare_request(HttpRequest(origin=origin, path="/x"), allowed)


def test_plaintext_loopback_prepares_only_when_the_test_switch_is_on() -> None:
    origin = "http://127.0.0.1:9"
    prepared = prepare_request(
        HttpRequest(origin=origin, path="/x"), settings(origin, plaintext=True)
    )
    assert (prepared.scheme, prepared.host, prepared.port) == ("http", "127.0.0.1", 9)


def test_wire_headers_are_a_pure_function_of_request_and_user_agent() -> None:
    request = HttpRequest(origin="https://h.example", path="/x")
    assert wire_headers(request, "ua/1")[0] == ("User-Agent", "ua/1")


# --- TLS policy ------------------------------------------------------------------------------


def test_the_context_verifies_certificates_and_names_and_needs_tls_1_2() -> None:
    context = build_tls_context(None)
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert context.verify_flags & ssl.VERIFY_X509_STRICT


@pytest.mark.skipif(sys.platform != "win32", reason="the product trusts the Windows stores")
def test_the_default_context_holds_the_same_roots_as_the_stdlib_default_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
        monkeypatch.delenv(name, raising=False)
    ours = {bytes(cert) for cert in build_tls_context(None).get_ca_certs(binary_form=True)}
    stdlib = {bytes(cert) for cert in ssl.create_default_context().get_ca_certs(binary_form=True)}
    assert len(ours) > 10
    assert ours == stdlib


def test_tls_session_secrets_are_never_written_to_a_key_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "keys.log"))
    assert build_tls_context(None).keylog_filename is None
    _, _, ca_file = make_ca(tmp_path, "keylog")
    assert build_tls_context(ca_file).keylog_filename is None


def test_a_trust_anchor_file_replaces_the_system_store(tmp_path: Path) -> None:
    _, _, ca_file = make_ca(tmp_path, "unit")
    context = build_tls_context(ca_file)
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert len(context.get_ca_certs()) == 1


def test_a_missing_or_empty_trust_anchor_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RequestRefusedError, match="trust anchor"):
        build_tls_context(tmp_path / "absent.pem")
    empty = tmp_path / "empty.pem"
    empty.write_bytes(b"")
    with pytest.raises(RequestRefusedError, match="trust anchor"):
        build_tls_context(empty)
    junk = tmp_path / "junk.pem"
    junk.write_text("not a certificate", encoding="utf-8")
    with pytest.raises(RequestRefusedError, match="trust anchor"):
        build_tls_context(junk)


def test_the_helper_certificates_really_chain_to_their_authority(tmp_path: Path) -> None:
    """Guards the contract suite: its 'good' certificate verifies, so its failures mean it."""
    ca = make_ca(tmp_path, "chain")
    material = make_server_certificate(tmp_path, "chain", ca, loopback_names())
    client = build_tls_context(material.ca_file)
    server = material.server_context()
    client_bio_in, client_bio_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    server_bio_in, server_bio_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    client_obj = client.wrap_bio(client_bio_in, client_bio_out, server_hostname="127.0.0.1")
    server_obj = server.wrap_bio(server_bio_in, server_bio_out, server_side=True)
    done = {"client": False, "server": False}
    for _ in range(10):
        for name, obj, bio_in, peer_out in (
            ("client", client_obj, client_bio_in, server_bio_out),
            ("server", server_obj, server_bio_in, client_bio_out),
        ):
            if done[name]:
                continue
            pending = peer_out.read()
            if pending:
                bio_in.write(pending)
            try:
                obj.do_handshake()
                done[name] = True
            except ssl.SSLWantReadError:
                continue
        if all(done.values()):
            break
    assert all(done.values())
