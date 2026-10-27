"""Request, response, deadline and settings validation: what the seam refuses before any I/O."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from trader.adapters.base.transport import (
    Deadlines,
    HttpMethod,
    HttpRequest,
    HttpResponse,
    HttpTarget,
    Secret,
    TransportSettings,
)

ORIGIN = "https://fapi.binance.com"


def request(**overrides: object) -> HttpRequest:
    fields: dict[str, object] = {"origin": ORIGIN, "path": "/fapi/v1/time"}
    fields.update(overrides)
    return HttpRequest(**fields)  # type: ignore[arg-type]


# --- E7 typed method data; wire target admission is separate -------------------------------------------------


def test_e7_methods_are_append_only_and_get_stays_first() -> None:
    assert [member.value for member in HttpMethod] == ["GET", "POST", "PUT", "DELETE"]


@pytest.mark.parametrize(
    "method", ["POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "CONNECT", "TRACE", "get", ""]
)
def test_any_other_method_is_refused_when_the_request_is_built(method: str) -> None:
    with pytest.raises(ValidationError):
        request(method=method)


# --- origin ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "canonical"),
    [
        ("https://fapi.binance.com", "https://fapi.binance.com"),
        ("HTTPS://FAPI.Binance.COM/", "https://fapi.binance.com"),
        ("https://fapi.binance.com:443", "https://fapi.binance.com"),
        ("https://fapi.binance.com:8443", "https://fapi.binance.com:8443"),
        ("http://127.0.0.1:8080", "http://127.0.0.1:8080"),
        ("http://127.0.0.1:80", "http://127.0.0.1"),
        ("https://[::1]:9443", "https://[::1]:9443"),
    ],
)
def test_origins_are_canonical(given: str, canonical: str) -> None:
    assert request(origin=given).origin == canonical


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "ftp://fapi.binance.com",
        "fapi.binance.com",
        "https://",
        "https://user:pass@fapi.binance.com",
        "https://fapi.binance.com@evil.example",
        "https://@fapi.binance.com",  # an empty user name: only the character filter refuses it
        "https://fapi.binance.com\\@evil.example",
        "https://fapi.binance.com/path",
        "https://fapi.binance.com?x=1",
        "https://fapi.binance.com#frag",
        "https://fapi binance.com",
        "https://fapi.binance.com:0",
        "https://fapi.binance.com:99999",
        "https://-bad-.example",
        "https://a" + "b" * 300 + ".example",
        "https://fapi.binance.com\r\nHost: evil",
    ],
)
def test_malformed_origins_are_refused(origin: str) -> None:
    with pytest.raises(ValidationError):
        request(origin=origin)


# --- path, query, headers --------------------------------------------------------------------


@pytest.mark.parametrize(
    "path", ["", "fapi", "/a b", "/a?b=1", "/a#b", "/../x", "/a/../b", "/a\r\n", "/é"]
)
def test_bad_paths_are_refused(path: str) -> None:
    with pytest.raises(ValidationError):
        request(path=path)


def test_percent_encoded_paths_are_accepted() -> None:
    assert request(path="/fapi/v1/a%20b").path == "/fapi/v1/a%20b"


@pytest.mark.parametrize("name", ["", "a b", "a=b", "a&b", "é", "x" * 65, "a\n"])
def test_bad_parameter_names_are_refused(name: str) -> None:
    with pytest.raises(ValidationError):
        request(query=((name, "1"),))


def test_a_lone_surrogate_in_a_value_is_refused() -> None:
    with pytest.raises(ValidationError):
        request(query=(("symbol", "\ud800"),))


def test_oversized_values_and_too_many_parameters_are_refused() -> None:
    with pytest.raises(ValidationError):
        request(query=(("a", "x" * 2_049),))
    with pytest.raises(ValidationError):
        request(query=tuple((f"p{i}", "1") for i in range(65)))


def test_a_target_longer_than_the_limit_is_refused() -> None:
    # 5 parameters of 2048 characters, each character becomes three bytes when encoded.
    query = tuple((f"p{i}", "€" * 2_000) for i in range(5))
    with pytest.raises(ValidationError, match="too long"):
        request(query=query)


@pytest.mark.parametrize(
    "header",
    [
        ("Host", "evil.example"),
        ("host", "evil.example"),
        ("Content-Length", "5"),
        ("Transfer-Encoding", "chunked"),
        ("Connection", "keep-alive"),
        ("Accept-Encoding", "gzip"),
        ("User-Agent", "x"),
        ("Cookie", "a=b"),
        ("Authorization", "Bearer x"),
        ("Proxy-Authorization", "x"),
        ("Upgrade", "websocket"),
        ("Expect", "100-continue"),
        ("TE", "trailers"),
        ("Bad Name", "v"),
        ("", "v"),
        ("X-A", "line\r\nInjected: 1"),
        ("X-A", "line\nInjected: 1"),
        ("X-A", "é"),
        ("X-A", "x" * 1_025),
    ],
)
def test_headers_the_transport_owns_or_that_could_inject_are_refused(
    header: tuple[str, str],
) -> None:
    with pytest.raises(ValidationError):
        request(headers=(header,))


def test_a_header_given_twice_is_refused() -> None:
    with pytest.raises(ValidationError, match="twice"):
        request(headers=(("X-A", "1"), ("x-a", "2")))


def test_a_secret_header_value_is_checked_too() -> None:
    with pytest.raises(ValidationError):
        request(headers=(("X-A", Secret("a\r\nb")),))


def test_the_target_is_path_plus_encoded_query() -> None:
    plain = request(path="/x")
    assert plain.target() == "/x"
    with_query = request(path="/x", query=(("a", "1"), ("b", Secret("s e"))))
    assert with_query.target() == "/x?a=1&b=s%20e"


def test_describe_lists_names_and_never_values() -> None:
    described = request(
        query=(("symbol", "BTCUSDT"), ("signature", Secret("s3cr3t-value"))),
        headers=(("X-MBX-APIKEY", Secret("k3y-value")),),
    )
    text = f"{described.describe()} | {described!r}"
    assert "symbol" in text
    assert "signature" in text
    assert "X-MBX-APIKEY" in text
    for value in ("BTCUSDT", "s3cr3t-value", "k3y-value"):
        assert value not in text


def test_with_query_and_with_headers_revalidate() -> None:
    base = request()
    assert base.with_query((("a", "1"),)).query == (("a", "1"),)
    assert base.with_headers((("X-A", "1"),)).headers == (("X-A", "1"),)
    with pytest.raises(ValidationError):
        base.with_headers((("Host", "evil"),))


def test_a_request_is_immutable() -> None:
    with pytest.raises(ValidationError):
        request().path = "/other"


# --- deadlines -------------------------------------------------------------------------------


def test_deadlines_have_no_defaults() -> None:
    with pytest.raises(ValidationError):
        Deadlines()  # type: ignore[call-arg]


@pytest.mark.parametrize("field", ["connect_ms", "write_ms", "read_ms", "total_ms"])
@pytest.mark.parametrize("value", [0, -1, 600_001, 1.5, "5", True])
def test_deadlines_must_be_positive_bounded_integers(field: str, value: object) -> None:
    good = {"connect_ms": 1, "write_ms": 1, "read_ms": 1, "total_ms": 1}
    with pytest.raises(ValidationError):
        Deadlines(**{**good, field: value})  # type: ignore[arg-type]


def test_deadlines_accept_the_documented_write_timeout() -> None:
    # exec.http.write_timeout_ms = 10000 (EXECUTION.md section 13)
    assert (
        Deadlines(connect_ms=5_000, write_ms=10_000, read_ms=10_000, total_ms=30_000).write_ms
        == 10_000
    )


# --- settings --------------------------------------------------------------------------------


def settings(**overrides: object) -> TransportSettings:
    fields: dict[str, object] = {
        "allowed_origins": frozenset({ORIGIN}),
        "max_response_bytes": 1_000_000,
        "max_concurrent_requests": 4,
    }
    fields.update(overrides)
    return TransportSettings(**fields)  # type: ignore[arg-type]


def test_settings_normalise_origins() -> None:
    assert settings(
        allowed_origins=frozenset({"HTTPS://FAPI.BINANCE.COM:443/"})
    ).allowed_origins == {ORIGIN}


def test_settings_need_at_least_one_origin() -> None:
    with pytest.raises(ValidationError):
        settings(allowed_origins=frozenset())


@pytest.mark.parametrize(
    "origin", ["http://fapi.binance.com", "http://10.0.0.5:8080", "http://[::2]"]
)
def test_plaintext_is_never_allowed_for_a_real_host(origin: str) -> None:
    with pytest.raises(ValidationError, match="plaintext"):
        settings(allowed_origins=frozenset({origin}), allow_plaintext_loopback=True)


@pytest.mark.parametrize(
    "origin", ["http://127.0.0.1:8080", "http://localhost:9", "http://[::1]:7"]
)
def test_plaintext_loopback_needs_the_explicit_test_switch(origin: str) -> None:
    with pytest.raises(ValidationError, match="plaintext"):
        settings(allowed_origins=frozenset({origin}))
    allowed = settings(allowed_origins=frozenset({origin}), allow_plaintext_loopback=True)
    assert allowed.allowed_origins == {origin}


@pytest.mark.parametrize("cap", [0, -5, 256 * 1024 * 1024 + 1])
def test_the_response_cap_is_positive_and_bounded(cap: int) -> None:
    with pytest.raises(ValidationError):
        settings(max_response_bytes=cap)


@pytest.mark.parametrize("workers", [0, -1, 33])
def test_the_concurrency_bound_is_positive_and_bounded(workers: int) -> None:
    with pytest.raises(ValidationError):
        settings(max_concurrent_requests=workers)


def test_the_user_agent_is_plain_ascii_without_control_characters() -> None:
    with pytest.raises(ValidationError):
        settings(user_agent="a\r\nb")
    with pytest.raises(ValidationError):
        settings(user_agent="")
    assert settings(user_agent="trader/1").user_agent == "trader/1"


def test_the_trust_anchor_is_a_path_or_none() -> None:
    assert settings().trust_anchor_file is None
    assert settings(trust_anchor_file=Path("ca.pem")).trust_anchor_file == Path("ca.pem")


# --- response --------------------------------------------------------------------------------


def make_response(**overrides: object) -> HttpResponse:
    fields: dict[str, object] = {
        "status": 200,
        "reason": "OK",
        "http_version": "HTTP/1.1",
        "headers": (("X-A", "1"), ("x-a", "2"), ("Content-Type", "application/json")),
        "body": b'{"account":"balance 12345.6789"}',
        "elapsed_ms": 3,
    }
    fields.update(overrides)
    return HttpResponse(**fields)  # type: ignore[arg-type]


def test_header_lookup_is_case_insensitive_and_keeps_duplicates_in_order() -> None:
    response = make_response()
    assert response.header("X-A") == "1"
    assert response.header_values("X-A") == ("1", "2")
    assert response.header("content-type") == "application/json"
    assert response.header("absent") is None
    assert response.header_values("absent") == ()


def test_the_repr_of_a_response_never_shows_the_body() -> None:
    response = make_response()
    assert "12345" not in repr(response)
    assert "12345" not in str(response)
    assert "body_bytes=" in repr(response)


@pytest.mark.parametrize("status", [99, 600, -1])
def test_a_status_must_be_a_real_http_status(status: int) -> None:
    with pytest.raises(ValidationError):
        make_response(status=status)


def test_e7_write_target_defaults_are_empty_and_are_data_not_authority() -> None:
    chosen = settings()
    assert chosen.write_targets == chosen.stream_session_targets == frozenset()
    assert request(method=HttpMethod.POST).method is HttpMethod.POST


@pytest.mark.parametrize(
    "fault",
    ["read-method", "raw-method", "wildcard", "encoded", "other-origin", "mutable-set", "overlap"],
)
def test_e7_target_shape_and_settings_are_closed(fault: str) -> None:
    target = HttpTarget(origin=ORIGIN, path="/control", method=HttpMethod.POST)
    with pytest.raises(ValidationError):
        if fault == "read-method":
            HttpTarget(origin=ORIGIN, path="/control", method=HttpMethod.GET)
        elif fault == "raw-method":
            HttpTarget.model_validate({"origin": ORIGIN, "path": "/control", "method": "POST"})
        elif fault == "wildcard":
            HttpTarget(origin=ORIGIN, path="/control/*", method=HttpMethod.POST)
        elif fault == "encoded":
            HttpTarget(origin=ORIGIN, path="/%63ontrol", method=HttpMethod.POST)
        elif fault == "other-origin":
            settings(
                write_targets=frozenset(
                    {
                        HttpTarget(
                            origin="https://synthetic.invalid",
                            path="/control",
                            method=HttpMethod.POST,
                        )
                    }
                )
            )
        elif fault == "mutable-set":
            settings(write_targets={target})
        else:
            settings(write_targets=frozenset({target}), stream_session_targets=frozenset({target}))
