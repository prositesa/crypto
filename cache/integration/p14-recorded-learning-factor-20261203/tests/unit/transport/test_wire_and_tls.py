"""Shared wire rules (framing, encoding, size cap, origin policy) and the TLS policy."""

import ssl
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.contract.transport.tls_material import (
    hashed_ca_directory,
    loopback_names,
    make_ca,
    make_server_certificate,
)
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    HttpRequest,
    RequestRefusedError,
    Secret,
    TransportFault,
    TransportSettings,
    tls,
)
from trader.adapters.base.transport.tls import SYSTEM_CA_BUNDLE, build_tls_context
from trader.adapters.base.transport.wire import (
    ResponseHead,
    ascii_reason,
    check_body_length,
    check_response_head,
    is_ignored_interim,
    prepare_request,
    unfold_header_value,
    wire_headers,
)

CAP = 1_000
D = "GET https://h/x params=[]"
FRAMED = ("Content-Length", "1")


def head(
    status: int,
    *headers: tuple[str, str],
    cap: int = CAP,
    version: str = "HTTP/1.1",
    reason: str = "OK",
) -> int | None:
    return check_response_head(ResponseHead(version, status, reason, headers), cap, D)


def refused(
    status: int,
    *headers: tuple[str, str],
    cap: int = CAP,
    version: str = "HTTP/1.1",
    reason: str = "OK",
) -> FaultReason:
    with pytest.raises(TransportFault) as caught:
        head(status, *headers, cap=cap, version=version, reason=reason)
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


@pytest.mark.parametrize("status", [204, 304])
def test_statuses_without_a_body_need_no_framing(status: int) -> None:
    assert head(status) is None


@pytest.mark.parametrize("status", [100, 101, 102, 103, 199])
def test_an_interim_status_is_never_a_final_answer(status: int) -> None:
    # Interim responses are read past before this check (is_ignored_interim), and h11 refuses a 101
    # that no Upgrade asked for, so one that reaches here is a peer answering with it.
    assert refused(status, FRAMED) is FaultReason.MALFORMED_RESPONSE
    assert refused(status) is FaultReason.MALFORMED_RESPONSE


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


# --- SAFE-06: what both implementations must refuse the same way -----------------------------


@pytest.mark.parametrize("version", ["HTTP/1.0", "HTTP/1.1"])
def test_the_two_versions_the_seam_speaks_are_accepted(version: str) -> None:
    assert head(200, FRAMED, version=version) == 1


@pytest.mark.parametrize(
    "version",
    ["HTTP/2.0", "HTTP/2", "HTTP/1.2", "HTTP/0.9", "HTTP/3.0", "http/1.1", "HTTP/1.1 ", "", "ICY"],
)
def test_any_other_protocol_version_is_malformed(version: str) -> None:
    assert refused(200, FRAMED, version=version) is FaultReason.MALFORMED_RESPONSE


@pytest.mark.parametrize("status", [200, 299, 301, 404, 418, 429, 500, 599])
def test_a_final_status_in_range_is_accepted(status: int) -> None:
    assert head(status, FRAMED) == 1


@pytest.mark.parametrize("status", [-1, 0, 99, 600, 999, 1_000])
def test_a_status_outside_the_range_is_malformed_not_an_unexpected_error(status: int) -> None:
    # Before the fix 999 passed the head check and failed later in the response model, which
    # surfaced as the generic UNEXPECTED_ERROR.
    assert refused(status, FRAMED) is FaultReason.MALFORMED_RESPONSE


def test_a_content_length_of_up_to_twenty_digits_is_read_and_judged_against_the_cap() -> None:
    assert head(200, ("Content-Length", "9" * 3)) == 999
    for digits in (4, 19, 20):
        value = "9" * digits
        assert refused(200, ("Content-Length", value)) is FaultReason.RESPONSE_TOO_LARGE


@pytest.mark.parametrize("digits", [21, 25, 4_300, 4_301, 5_000, 100_000])
def test_a_content_length_of_more_than_twenty_digits_is_malformed_before_int_sees_it(
    digits: int,
) -> None:
    # int() refuses a string of more than 4300 digits with a ValueError that used to reach the
    # caller as UNEXPECTED_ERROR on the stdlib path; h11 refuses above 20 digits.
    assert refused(200, ("Content-Length", "1" * digits)) is FaultReason.MALFORMED_RESPONSE
    assert refused(200, ("Content-Length", "0" * digits + "2")) is FaultReason.MALFORMED_RESPONSE


def test_leading_zeros_within_the_digit_limit_are_a_valid_length() -> None:
    assert head(200, ("Content-Length", "0" * 19 + "2")) == 2
    assert head(200, ("Content-Length", "0" * 20)) == 0
    assert refused(200, ("Content-Length", "0" * 20 + "2")) is FaultReason.MALFORMED_RESPONSE


# A header value may hold visible characters, spaces, tabs and obs-text, nothing else.
BAD_VALUES = [
    "a\x00b",
    "a\x01b",
    "a\x08b",
    "a\x0bb",
    "a\x0cb",
    "a\x1fb",
    "a\x7fb",
    "a\rb",
    "a\nb",
    "a\r\nX-Injected: 1",
    "\x00",
]


@pytest.mark.parametrize("value", BAD_VALUES)
def test_a_control_character_in_a_header_value_is_malformed(value: str) -> None:
    assert refused(200, FRAMED, ("X-A", value)) is FaultReason.MALFORMED_RESPONSE


@pytest.mark.parametrize(
    "value", ["", "a b", "a\tb", " a ", "caf\xe9", "\x80\xff", "~!\"#$%&'()*+"]
)
def test_visible_characters_spaces_tabs_and_obs_text_in_a_value_are_accepted(value: str) -> None:
    assert head(200, FRAMED, ("X-A", value)) == 1


NOT_TOKENS = [
    "", " ", "X A", "X(A", "X)A", "X@A", "X:A", "X/A", "X[A", "X,A", 'X"A', "X\x00A", "X\x01A",
    "X\tA", "X\nA", "X\r", "X-\xe9A", "X-€A", "X-A ",
]  # fmt: skip


@pytest.mark.parametrize("name", NOT_TOKENS)
def test_a_header_name_that_is_not_a_token_is_malformed(name: str) -> None:
    assert refused(200, FRAMED, (name, "v")) is FaultReason.MALFORMED_RESPONSE


def test_every_character_of_the_token_set_is_a_valid_name_character() -> None:
    token_characters = (
        "!#$%&'*+-.^_`|~0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    )
    assert head(200, FRAMED, (token_characters, "v")) == 1
    for character in token_characters:
        assert head(200, FRAMED, (f"X{character}Y", "v")) == 1


@pytest.mark.parametrize("reason", ["O\x00K", "O\x01K", "O\rK", "O\nK", "O\x7fK"])
def test_a_control_character_in_the_reason_phrase_is_malformed(reason: str) -> None:
    assert refused(200, FRAMED, reason=reason) is FaultReason.MALFORMED_RESPONSE


@pytest.mark.parametrize("reason", ["", "OK", "I'm a teapot", "Not\tFound", "Service Unavailable."])
def test_an_ordinary_reason_phrase_is_accepted(reason: str) -> None:
    assert head(200, FRAMED, reason=reason) == 1


def test_a_hostile_value_is_refused_even_when_the_framing_is_fine_and_the_length_is_zero() -> None:
    assert refused(200, ("Content-Length", "0"), ("X-A", "a\x00")) is FaultReason.MALFORMED_RESPONSE
    assert refused(204, ("X-A", "a\x00")) is FaultReason.MALFORMED_RESPONSE
    assert refused(304, ("X\x00A", "a")) is FaultReason.MALFORMED_RESPONSE


# --- what the stdlib path does so that it delivers what httpx2 delivers ---------------------


@pytest.mark.parametrize(
    ("folded", "unfolded"),
    [
        ("a\r\n b", "a b"),
        ("a\n b", "a b"),
        ("a\r\n \t  b", "a b"),
        ("a\r\n b\r\n c", "a b c"),
        ("a b", "a b"),
        ("a\tb", "a\tb"),
        ("", ""),
        ("a  b", "a  b"),
    ],
)
def test_an_obsolete_line_fold_becomes_one_space(folded: str, unfolded: str) -> None:
    assert unfold_header_value(folded) == unfolded


def test_a_line_break_that_is_not_a_fold_is_left_for_the_head_check_to_refuse() -> None:
    value = unfold_header_value("a\r\nX-Injected: 1")
    assert "\n" in value
    assert refused(200, FRAMED, ("X-A", value)) is FaultReason.MALFORMED_RESPONSE


@pytest.mark.parametrize(
    ("reason", "kept"),
    [("OK", "OK"), ("caf\xe9", "caf"), ("€", ""), ("a\xffb", "ab"), ("", ""), ("O\x00K", "O\x00K")],
)
def test_the_reason_phrase_keeps_only_ascii_as_httpx2_does(reason: str, kept: str) -> None:
    assert ascii_reason(reason) == kept


@pytest.mark.parametrize("status", [100, 102, 103, 150, 199])
def test_interim_responses_are_read_past(status: int) -> None:
    assert is_ignored_interim(status) is True


@pytest.mark.parametrize("status", [99, 101, 200, 204, 301, 404, 599, 600, 0])
def test_a_final_status_and_101_are_not_read_past(status: int) -> None:
    assert is_ignored_interim(status) is False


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


def roots(context: ssl.SSLContext) -> set[bytes]:
    """The DER of every CA certificate a context trusts."""
    return {bytes(cert) for cert in context.get_ca_certs(binary_form=True)}


def der_of(ca: tuple[object, object, Path]) -> bytes:
    """The DER of the CA certificate that ``make_ca`` wrote."""
    return ssl.PEM_cert_to_DER_cert(ca[2].read_text(encoding="utf-8"))


HANDSHAKE_ROUNDS = 10


def handshake(client: ssl.SSLContext, server: ssl.SSLContext) -> None:
    """A TLS handshake for 127.0.0.1 over memory BIOs; raises what the client raises (a
    certificate the client does not trust is ``ssl.SSLCertVerificationError``)."""
    client_bio_in, client_bio_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    server_bio_in, server_bio_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    client_obj = client.wrap_bio(client_bio_in, client_bio_out, server_hostname="127.0.0.1")
    server_obj = server.wrap_bio(server_bio_in, server_bio_out, server_side=True)
    done = {"client": False, "server": False}
    for _ in range(HANDSHAKE_ROUNDS):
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
            return
    raise AssertionError("the handshake did not finish")


def test_the_context_verifies_certificates_and_names_and_needs_tls_1_2() -> None:
    context = build_tls_context(None)
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert context.verify_flags & ssl.VERIFY_X509_STRICT


# Trust on Linux (user decision of 2026-10-15): the Debian CA bundle, one file, nothing else.


def test_the_default_context_trusts_exactly_the_debian_ca_bundle() -> None:
    assert Path("/etc/ssl/certs/ca-certificates.crt") == SYSTEM_CA_BUNDLE
    bundle = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    bundle.load_verify_locations(cafile=str(SYSTEM_CA_BUNDLE))
    ours = roots(build_tls_context(None))
    assert len(ours) > 10
    assert ours == roots(bundle)


def test_a_missing_ca_bundle_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RequestRefusedError, match="system CA bundle cannot be loaded"):
        build_tls_context(None, ca_bundle=tmp_path / "absent.crt")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param("empty", "system CA bundle cannot be loaded", id="empty-file"),
        pytest.param("junk", "system CA bundle cannot be loaded", id="not-pem"),
        pytest.param("leaf", "system CA bundle holds no CA certificate", id="no-ca-certificate"),
    ],
)
def test_a_ca_bundle_that_holds_no_ca_certificate_is_refused(
    tmp_path: Path, content: str, message: str
) -> None:
    bundle = tmp_path / "bundle.crt"
    if content == "leaf":  # a certificate, but a server's, not a CA's: nothing could verify
        material = make_server_certificate(
            tmp_path, "leaf", make_ca(tmp_path, "leaf"), loopback_names()
        )
        bundle.write_bytes(material.cert_file.read_bytes())
    else:
        bundle.write_text("" if content == "empty" else "not a certificate", encoding="utf-8")
    with pytest.raises(RequestRefusedError, match=message):
        build_tls_context(None, ca_bundle=bundle)


def test_a_valid_ca_bundle_is_trusted_and_nothing_else_is(tmp_path: Path) -> None:
    ca = make_ca(tmp_path, "bundle")
    trusted = make_server_certificate(tmp_path, "bundle", ca, loopback_names())
    stranger = make_server_certificate(
        tmp_path, "stranger", make_ca(tmp_path, "stranger"), loopback_names()
    )
    context = build_tls_context(None, ca_bundle=ca[2])
    assert roots(context) == {der_of(ca)}
    handshake(context, trusted.server_context())
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(context, stranger.server_context())


@pytest.mark.parametrize("variable", ["SSL_CERT_FILE", "SSL_CERT_DIR"])
def test_ssl_cert_file_and_ssl_cert_dir_pointed_at_a_bogus_ca_add_no_trust(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, variable: str
) -> None:
    bogus = make_ca(tmp_path, "bogus")
    server = make_server_certificate(tmp_path, "bogus", bogus, loopback_names()).server_context()
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
        monkeypatch.delenv(name, raising=False)
    if variable == "SSL_CERT_FILE":
        monkeypatch.setenv(variable, str(bogus[2]))
    else:  # a directory in the layout OpenSSL reads: the CA under its subject-hash name
        monkeypatch.setenv(variable, str(hashed_ca_directory(tmp_path / "hashed", bogus[2])))
    # The variable works: OpenSSL's default paths (what load_default_certs and
    # create_default_context use) trust the bogus CA through it ...
    defaults = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    defaults.set_default_verify_paths()
    handshake(defaults, server)
    # ... and the product's context does not.
    ours = build_tls_context(None)
    assert der_of(bogus) not in roots(ours)
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(ours, server)


def test_openssl_default_paths_and_the_stdlib_default_context_are_never_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("the trust must come from one file, never from the default paths")

    monkeypatch.setattr(ssl, "create_default_context", forbidden)
    monkeypatch.setattr(ssl.SSLContext, "load_default_certs", forbidden)
    monkeypatch.setattr(ssl.SSLContext, "set_default_verify_paths", forbidden)
    _, _, ca_file = make_ca(tmp_path, "spy")
    assert len(build_tls_context(None).get_ca_certs()) > 1
    assert len(build_tls_context(ca_file).get_ca_certs()) == 1


@pytest.mark.parametrize("lax_mode", [ssl.CERT_NONE, ssl.CERT_OPTIONAL], ids=["none", "optional"])
def test_the_policy_is_asserted_not_inherited_from_the_library_defaults(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, lax_mode: ssl.VerifyMode
) -> None:
    """A library whose new contexts were lax would still give a verifying, host-checking TLS 1.2+
    context with the strict X.509 checks: ``build_tls_context`` sets each part itself. (Turning
    the host check on lifts CERT_NONE to CERT_REQUIRED by itself, but not CERT_OPTIONAL: the second
    case shows that the verification mode is set too.)"""
    real_context = ssl.SSLContext

    def lax_context(protocol: int) -> ssl.SSLContext:
        context = real_context(protocol)
        context.check_hostname = False
        context.verify_mode = lax_mode
        context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
        context.verify_flags = ssl.VERIFY_DEFAULT
        return context

    # The ssl module as tls.py sees it, except that a new context starts out lax (replacing
    # ssl.SSLContext itself would break the property setters of the class).
    monkeypatch.setattr(tls, "ssl", SimpleNamespace(**{**vars(ssl), "SSLContext": lax_context}))
    _, _, ca_file = make_ca(tmp_path, "lax")
    for anchor in (ca_file, None):
        context = build_tls_context(anchor)
        assert context.verify_mode is ssl.CERT_REQUIRED
        assert context.check_hostname is True
        assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
        assert context.verify_flags & ssl.VERIFY_X509_STRICT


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


def test_a_trust_anchor_file_without_a_ca_certificate_is_refused(tmp_path: Path) -> None:
    material = make_server_certificate(tmp_path, "pin", make_ca(tmp_path, "pin"), loopback_names())
    with pytest.raises(RequestRefusedError, match="trust anchor file holds no CA certificate"):
        build_tls_context(material.cert_file)


def test_the_helper_certificates_really_chain_to_their_authority(tmp_path: Path) -> None:
    """Guards the contract suite: its 'good' certificate verifies, so its failures mean it."""
    ca = make_ca(tmp_path, "chain")
    material = make_server_certificate(tmp_path, "chain", ca, loopback_names())
    handshake(build_tls_context(material.ca_file), material.server_context())
