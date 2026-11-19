"""P17 FN2: the portal's exact response headers and its pure request-integrity decision.

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_security`` and once on an executed copy of the real source with one fault,
and the faulty copy must turn it RED (lesson 81). A copy is written under the test's own
temporary directory and loaded through importlib; every fault anchor is asserted unique while the
copy is built, before any control runs. The plan mutations of FN2 that this kernel owns (CSRF,
Origin and Host checks removed, frame-ancestors removed, the client allow-list bypassed) and the
slice's Sec-Fetch-Site and JSON faults are among them.

Literals: this file names the write method and the https Origin of the portal as plain text. The
scope law's SCOPE-URL and SCOPE-STREAM scans read ``src`` only (tests/architecture/
test_tripwires.py: ``SRC_CODE = python_files("src")`` feeds ``scan_scope_law``; the tests tree is
read only by the clock, encoding and mojibake scans), so these test literals are not findings. The
CSRF values are fixed test text, never a real token.
"""

import ast
import hmac
import importlib.util
import sys
from collections.abc import Callable
from itertools import count
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any

import pytest

from tests.architecture.rules.scope import scan_scope_law
from trader_domain import portal_security
from trader_domain.portal_security import (
    CONTENT_SECURITY_POLICY,
    CSRF_HEADER,
    DEFAULT_REQUEST_POLICY,
    IMMUTABLE_CACHE_CONTROL,
    MAX_FIELD_CHARS,
    MAX_METHOD_CHARS,
    NO_STORE,
    REFUSAL_STATUS,
    SAFE_METHODS,
    PortalRequestPolicy,
    RequestDecision,
    RequestFacts,
    RequestKind,
    RequestRefusal,
    ResponseKind,
    check_request,
    response_headers,
)

SOURCE_PATH = Path(portal_security.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
LABEL = "src/trader_domain/portal_security.py"
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]

HOST = "172.31.0.2:8443"
ORIGIN = "https://172.31.0.2:8443"
LAPTOP = "192.168.0.100"
TUNNEL = "10.77.0.2"
WATCHDOG = "172.31.0.1"
"""The router's /healthz watchdog: in no allow-list."""
WRITE_METHOD = "POST"
"""Law 8: every write is a POST (named here only; the module never names it)."""
JSON = "application/json"
CSRF = "test-csrf-value-0123456789abcdef"
"""Fixed test text with lower case letters, so its upper case differs."""
FOREIGN_ORIGIN = "https://172.31.0.9:8443"

EXPECTED_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
"""PLAN.md FN2 "Headers (exact)", verbatim."""
EXPECTED_COMMON = (
    ("Content-Security-Policy", EXPECTED_CSP),
    ("X-Frame-Options", "DENY"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
)
EXPECTED_CACHE = MappingProxyType(
    {
        "API": "no-store",
        "STREAM": "no-store",
        "HEALTHZ": "no-store",
        "SHELL": "no-store",
        "HASHED_STATIC": "max-age=31536000, immutable",
    }
)
ROUTES = ("write", "read", "stream", "static", "healthz")

_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mutant:
    """Load a copy of the real portal_security text with each (old, new) applied exactly once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        stem = f"p17_portal_security_mutant_{next(_serial)}"
        path = tmp_path / f"{stem}.py"
        path.write_text(source, encoding="utf-8")
        name = f"trader_domain.{stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    """The control fails on the faulty copy: an assertion, or pytest.raises seeing no refusal."""
    try:
        check(module)
    except (AssertionError, pytest.fail.Exception):
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


def _valid(m: ModuleType, route: str, **changes: object) -> Any:
    """A complete request of ``route`` that reaches ACCEPT, with only ``changes`` applied."""
    fields: dict[str, object]
    if route == "write":
        fields = {
            "method": WRITE_METHOD,
            "kind": m.RequestKind.WRITE,
            "host": HOST,
            "origin": ORIGIN,
            "sec_fetch_site": "same-origin",
            "content_type": JSON,
            "csrf": CSRF,
            "client_ip": LAPTOP,
        }
    else:
        healthz = route == "healthz"
        fields = {
            "method": "GET",
            "kind": m.RequestKind[route.upper()],
            "host": HOST,
            "origin": None,
            "sec_fetch_site": None if healthz else "same-origin",
            "content_type": None,
            "csrf": None,
            "client_ip": WATCHDOG if healthz else LAPTOP,
        }
    fields.update(changes)
    return m.RequestFacts(**fields)


def _decide(m: ModuleType, facts: Any, expected: str | None = CSRF) -> Any:
    """Judge ``facts`` under the module's default policy; the device holds ``expected``."""
    return m.check_request(facts, m.DEFAULT_REQUEST_POLICY, expected)


def _assert_accepted(decision: Any) -> None:
    assert decision.accepted
    assert decision.reason is None
    assert decision.status is None
    assert not decision.security_event


def _assert_refused(m: ModuleType, decision: Any, reason: str, status: int) -> None:
    assert decision.reason is m.RequestRefusal[reason]
    assert not decision.accepted
    assert decision.status == status
    assert decision.security_event


# --- controls: each runs its subject on concrete inputs; FAULTS below turns each RED -------------


def check_valid_write_accepted(m: ModuleType) -> None:
    """A complete write from either allowed client, with the device's token, is accepted."""
    for client in (LAPTOP, TUNNEL):
        _assert_accepted(_decide(m, _valid(m, "write", client_ip=client)))


def check_valid_read_accepted(m: ModuleType) -> None:
    """GET and HEAD reads, streams and static files from an allowed client are accepted."""
    for route in ("read", "stream", "static"):
        for method in ("GET", "HEAD"):
            _assert_accepted(_decide(m, _valid(m, route, method=method)))


def check_healthz_from_watchdog_accepted(m: ModuleType) -> None:
    """/healthz from 172.31.0.1 passes without the allow-list, a CSRF value or a paired device."""
    assert WATCHDOG not in m.DEFAULT_REQUEST_POLICY.allowed_clients
    _assert_accepted(_decide(m, _valid(m, "healthz"), None))


def check_host_refused(m: ModuleType) -> None:
    """A Host other than exactly 172.31.0.2:8443 is refused with 400 on every kind."""
    _assert_accepted(_decide(m, _valid(m, "write")))
    for host in (None, "", "172.31.0.2", "172.31.0.2:443", "172.31.0.9:8443", "172.31.0.2:8443 "):
        _assert_refused(m, _decide(m, _valid(m, "write", host=host)), "HOST", 400)
    for route in ("read", "stream", "static", "healthz"):
        _assert_refused(m, _decide(m, _valid(m, route, host="172.31.0.9:8443")), "HOST", 400)


def check_client_refused(m: ModuleType) -> None:
    """A peer outside the allow-list is refused with 403 on every kind but /healthz."""
    clients = (WATCHDOG, "192.168.0.101", "10.77.0.3", "", "::ffff:192.168.0.100", "192.168.0.10")
    for client in clients:
        for route in ("write", "read", "stream", "static"):
            decision = _decide(m, _valid(m, route, client_ip=client))
            _assert_refused(m, decision, "CLIENT", 403)


def check_read_with_unsafe_method_refused(m: ModuleType) -> None:
    """Only GET and HEAD reach a read kind; anything else is 405."""
    methods = (WRITE_METHOD, "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT", "get")
    for route in ("read", "stream", "static", "healthz"):
        for method in methods:
            decision = _decide(m, _valid(m, route, method=method))
            _assert_refused(m, decision, "METHOD", 405)


def check_write_with_safe_method_refused(m: ModuleType) -> None:
    """Law 8: nothing changes state on GET (or HEAD); such a write is 405."""
    for method in ("GET", "HEAD"):
        _assert_refused(m, _decide(m, _valid(m, "write", method=method)), "METHOD", 405)


def check_origin_refused(m: ModuleType) -> None:
    """A write whose Origin is not exactly https://172.31.0.2:8443 is 403 (Sec-Fetch-Site ok)."""
    origins = (
        None,
        "",
        "null",
        "http://172.31.0.2:8443",
        "HTTPS://172.31.0.2:8443",
        "https://172.31.0.2",
        "https://172.31.0.2:8443/",
        FOREIGN_ORIGIN,
        "https://172.31.0.2:8443:8443",
        "https//172.31.0.2:8443",
        HOST,
    )
    for origin in origins:
        decision = _decide(m, _valid(m, "write", origin=origin))
        _assert_refused(m, decision, "ORIGIN", 403)


def check_sec_fetch_site_refused(m: ModuleType) -> None:
    """A present Sec-Fetch-Site other than exactly same-origin is 403 (Origin ok)."""
    for site in ("cross-site", "same-site", "none", "", "Same-Origin", "same-origin "):
        decision = _decide(m, _valid(m, "write", sec_fetch_site=site))
        _assert_refused(m, decision, "SEC_FETCH_SITE", 403)


def check_absent_sec_fetch_site_accepted(m: ModuleType) -> None:
    """FN2 checks Sec-Fetch-Site only when present: an older browser omits it."""
    _assert_accepted(_decide(m, _valid(m, "write", sec_fetch_site=None)))


def check_non_json_refused(m: ModuleType) -> None:
    """A write whose media type is not application/json is 415."""
    media = (
        None,
        "",
        "text/plain",
        "application/x-www-form-urlencoded",
        "multipart/form-data; boundary=x",
        "application/jsonx",
        "application/json-patch+json",
        "text/json",
    )
    for content_type in media:
        decision = _decide(m, _valid(m, "write", content_type=content_type))
        _assert_refused(m, decision, "MEDIA_TYPE", 415)


def check_json_with_parameters_accepted(m: ModuleType) -> None:
    """The media type is read before ';', without space or tab, in any case."""
    media = (
        "application/json; charset=utf-8",
        "Application/JSON",
        "application/json ;charset=utf-8",
        "\tapplication/json",
    )
    for content_type in media:
        _assert_accepted(_decide(m, _valid(m, "write", content_type=content_type)))


def check_csrf_mismatch_refused(m: ModuleType) -> None:
    """A CSRF value other than the device's synchronizer token is 403."""
    for sent in ("", "x", CSRF + "0", CSRF[:-1], CSRF.upper(), " " + CSRF):
        decision = _decide(m, _valid(m, "write", csrf=sent))
        _assert_refused(m, decision, "CSRF_MISMATCH", 403)


def check_csrf_missing_refused(m: ModuleType) -> None:
    """A write without an X-Trader-CSRF value is 403."""
    _assert_refused(m, _decide(m, _valid(m, "write", csrf=None)), "CSRF_MISSING", 403)


def check_csrf_unpaired_refused(m: ModuleType) -> None:
    """A write from a device without a synchronizer token is 403, even with an empty value."""
    for sent in (CSRF, ""):
        decision = _decide(m, _valid(m, "write", csrf=sent), None)
        _assert_refused(m, decision, "CSRF_UNPAIRED", 403)


def check_csrf_constant_time(m: ModuleType) -> None:
    """The CSRF values go through hmac.compare_digest as UTF-8 bytes, once per write."""
    calls: list[tuple[bytes, bytes]] = []
    original = hmac.compare_digest

    def spy(left: bytes, right: bytes) -> bool:
        calls.append((left, right))
        return original(left, right)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(m.hmac, "compare_digest", spy)
        right = _decide(m, _valid(m, "write"))
        wrong = _decide(m, _valid(m, "write", csrf="é"))
    _assert_accepted(right)
    _assert_refused(m, wrong, "CSRF_MISMATCH", 403)
    expected = CSRF.encode("utf-8")
    assert calls == [(expected, expected), (b"\xc3\xa9", expected)]


def check_control_characters_refused(m: ModuleType) -> None:
    """CR, LF, NUL, DEL and a character above U+00FF in any value are 400 MALFORMED."""
    fields = ("origin", "content_type", "csrf", "sec_fetch_site", "host", "client_ip")
    for name in fields:
        for bad in ("a\rb", "a\nb", "a\r\nb", "a\x00b", "a\x7fb", "aĀb"):
            decision = _decide(m, _valid(m, "read", **{name: bad}))
            _assert_refused(m, decision, "MALFORMED", 400)


def check_field_bound(m: ModuleType) -> None:
    """A value of 8192 characters is judged; one more is 400 MALFORMED."""
    at_bound = "a" * 8_192
    _assert_accepted(_decide(m, _valid(m, "read", content_type=at_bound)))
    over = at_bound + "a"
    _assert_refused(m, _decide(m, _valid(m, "read", content_type=over)), "MALFORMED", 400)


def check_method_grammar(m: ModuleType) -> None:
    """A method that is not an RFC 9110 token is 400 MALFORMED, not a method refusal."""
    for method in ("GE T", "GET\r\n", "", "GéT", "(GET)", "GET/1"):
        decision = _decide(m, _valid(m, "read", method=method))
        _assert_refused(m, decision, "MALFORMED", 400)


def check_headers_exact(m: ModuleType) -> None:
    """Every response kind carries exactly the FN2 set, in order, then its Cache-Control."""
    assert {kind.value for kind in m.ResponseKind} == set(EXPECTED_CACHE)
    for kind in m.ResponseKind:
        expected = (*EXPECTED_COMMON, ("Cache-Control", EXPECTED_CACHE[kind.value]))
        assert m.response_headers(kind) == expected


def check_no_hsts_no_cors(m: ModuleType) -> None:
    """C20: never Strict-Transport-Security; FN2: never an Access-Control-* header."""
    for kind in m.ResponseKind:
        names = [name.lower() for name, _ in m.response_headers(kind)]
        assert "strict-transport-security" not in names
        assert not [name for name in names if name.startswith("access-control-")]
        assert len(names) == len(set(names))


def check_cache_control_per_kind(m: ModuleType) -> None:
    """no-store for the API, the stream, /healthz and the shell; immutable for hashed files."""
    cache = {kind.value: dict(m.response_headers(kind))["Cache-Control"] for kind in m.ResponseKind}
    assert cache == dict(EXPECTED_CACHE)


CHECKS: tuple[Check, ...] = (
    check_valid_write_accepted,
    check_valid_read_accepted,
    check_healthz_from_watchdog_accepted,
    check_host_refused,
    check_client_refused,
    check_read_with_unsafe_method_refused,
    check_write_with_safe_method_refused,
    check_origin_refused,
    check_sec_fetch_site_refused,
    check_absent_sec_fetch_site_accepted,
    check_non_json_refused,
    check_json_with_parameters_accepted,
    check_csrf_mismatch_refused,
    check_csrf_missing_refused,
    check_csrf_unpaired_refused,
    check_csrf_constant_time,
    check_control_characters_refused,
    check_field_bound,
    check_method_grammar,
    check_headers_exact,
    check_no_hsts_no_cors,
    check_cache_control_per_kind,
)

ORIGIN_REMOVED = ("if not _origin_matches(facts.origin, policy.host):", "if False:")
SITE_IGNORED = (
    "if facts.sec_fetch_site is not None and facts.sec_fetch_site != SAME_ORIGIN:",
    "if False:",
)
CORP_LINE = '("Cross-Origin-Resource-Policy", "same-origin"),'

FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    (
        "CSRF check removed",
        check_csrf_mismatch_refused,
        (("return _csrf_refusal(facts.csrf, expected)", "return None"),),
    ),
    ("Origin check removed", check_origin_refused, (ORIGIN_REMOVED,)),
    ("Host check removed", check_host_refused, (("if facts.host != policy.host:", "if False:"),)),
    (
        "frame-ancestors removed from the CSP",
        check_headers_exact,
        (("\"form-action 'self'; frame-ancestors 'none'\"", "\"form-action 'self'\""),),
    ),
    (
        "the client allow-list bypassed",
        check_client_refused,
        (("and facts.client_ip not in policy.allowed_clients", "and False"),),
    ),
    ("Sec-Fetch-Site ignored", check_sec_fetch_site_refused, (SITE_IGNORED,)),
    (
        "JSON check removed",
        check_non_json_refused,
        (("if _media_type(facts.content_type) != JSON_MEDIA_TYPE:", "if False:"),),
    ),
    (
        "every write refused as a safe method",
        check_valid_write_accepted,
        (("return method not in SAFE_METHODS", "return method in SAFE_METHODS"),),
    ),
    (
        "GET dropped from the safe methods",
        check_valid_read_accepted,
        (
            (
                'SAFE_METHODS: Final = frozenset({"GET", "HEAD"})',
                'SAFE_METHODS: Final = frozenset({"HEAD"})',
            ),
        ),
    ),
    (
        "/healthz held to the allow-list",
        check_healthz_from_watchdog_accepted,
        (("facts.kind is not RequestKind.HEALTHZ and ", ""),),
    ),
    (
        "a read accepted with any method",
        check_read_with_unsafe_method_refused,
        (("return method in SAFE_METHODS", "return True"),),
    ),
    (
        "a write accepted with a safe method",
        check_write_with_safe_method_refused,
        (("return method not in SAFE_METHODS", "return True"),),
    ),
    (
        "the Origin scheme not checked",
        check_origin_refused,
        (("return scheme == ORIGIN_SCHEME and ", "return "),),
    ),
    (
        "an absent Sec-Fetch-Site refused",
        check_absent_sec_fetch_site_accepted,
        (
            (
                "if facts.sec_fetch_site is not None and facts.sec_fetch_site",
                "if facts.sec_fetch_site",
            ),
        ),
    ),
    (
        "media type parameters not split off",
        check_json_with_parameters_accepted,
        (('content_type.split(";", 1)[0]', "content_type"),),
    ),
    (
        "a missing CSRF value passes",
        check_csrf_missing_refused,
        (("return RequestRefusal.CSRF_MISSING", "return None"),),
    ),
    (
        "an unpaired device passes",
        check_csrf_unpaired_refused,
        (("return RequestRefusal.CSRF_UNPAIRED", "return None"),),
    ),
    (
        "compare_digest replaced by ==",
        check_csrf_constant_time,
        (
            (
                'hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8"))',
                'sent.encode("utf-8") == expected.encode("utf-8")',
            ),
        ),
    ),
    (
        "control characters accepted",
        check_control_characters_refused,
        (("_FIELD_VALUE.fullmatch(value) is not None", "True"),),
    ),
    (
        "the value bound removed",
        check_field_bound,
        (("len(value) <= MAX_FIELD_CHARS and ", ""),),
    ),
    (
        "the method grammar removed",
        check_method_grammar,
        (("_TOKEN.fullmatch(method) is not None", "True"),),
    ),
    (
        "Strict-Transport-Security added",
        check_no_hsts_no_cors,
        ((CORP_LINE, CORP_LINE + ' ("Strict-Transport-Security", "max-age=31536000"),'),),
    ),
    (
        "a CORS header added",
        check_no_hsts_no_cors,
        ((CORP_LINE, CORP_LINE + ' ("Access-Control-Allow-Origin", "*"),'),),
    ),
    (
        "the shell document cached immutable",
        check_cache_control_per_kind,
        (("ResponseKind.SHELL: NO_STORE,", "ResponseKind.SHELL: IMMUTABLE_CACHE_CONTROL,"),),
    ),
    (
        "API answers cached",
        check_cache_control_per_kind,
        (("ResponseKind.API: NO_STORE,", "ResponseKind.API: IMMUTABLE_CACHE_CONTROL,"),),
    ),
    (
        "refusals raise no security event",
        check_host_refused,
        (("return self.reason is not None", "return False"),),
    ),
)
PLAN_MUTATIONS = frozenset(
    {
        "CSRF check removed",
        "Origin check removed",
        "Host check removed",
        "frame-ancestors removed from the CSP",
        "the client allow-list bypassed",
        "Sec-Fetch-Site ignored",
        "JSON check removed",
    }
)
"""PLAN.md FN2 mutations owned by this kernel, plus the slice's Sec-Fetch-Site and JSON faults."""


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_security)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: a loaded copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_security
    for check in CHECKS:
        check(copy)


@pytest.mark.parametrize(
    ("label", "check", "changes"), FAULTS, ids=[label for label, _, _ in FAULTS]
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, label: str, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    assert label
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault_and_every_plan_mutation_is_there() -> None:
    assert {check for _, check, _ in FAULTS} == set(CHECKS)
    labels = [label for label, _, _ in FAULTS]
    assert len(labels) == len(set(labels))
    assert set(labels) >= PLAN_MUTATIONS


def test_the_origin_and_sec_fetch_site_guards_overlap_lesson_46(mutant: Mutant) -> None:
    """A cross-site write usually carries a foreign Origin AND Sec-Fetch-Site cross-site.

    On that combined input each guard alone still refuses with 403, so removing one of them is
    invisible there: the single-field controls above change one field only. Measured here: each
    single mutant still refuses the combined input (by the other guard), the combined mutant
    accepts it, and each single mutant bites its own single-field control.
    """
    hostile = {"origin": FOREIGN_ORIGIN, "sec_fetch_site": "cross-site"}
    _assert_refused(
        portal_security,
        _decide(portal_security, _valid(portal_security, "write", **hostile)),
        "ORIGIN",
        403,
    )
    no_origin = mutant(ORIGIN_REMOVED)
    decision = _decide(no_origin, _valid(no_origin, "write", **hostile))
    _assert_refused(no_origin, decision, "SEC_FETCH_SITE", 403)
    no_site = mutant(SITE_IGNORED)
    decision = _decide(no_site, _valid(no_site, "write", **hostile))
    _assert_refused(no_site, decision, "ORIGIN", 403)
    neither = mutant(ORIGIN_REMOVED, SITE_IGNORED)
    _assert_accepted(_decide(neither, _valid(neither, "write", **hostile)))
    _bites(check_origin_refused, no_origin)
    _bites(check_sec_fetch_site_refused, no_site)
    check_origin_refused(no_site)
    check_sec_fetch_site_refused(no_origin)


# --- response headers ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(ResponseKind), ids=lambda kind: kind.value)
@pytest.mark.parametrize(("name", "value"), EXPECTED_COMMON, ids=[n for n, _ in EXPECTED_COMMON])
def test_each_fn2_header_has_its_exact_text(kind: ResponseKind, name: str, value: str) -> None:
    headers = response_headers(kind)
    matching = [text for header, text in headers if header.lower() == name.lower()]
    assert matching == [value]
    assert (name, value) in headers


def test_the_csp_is_the_plan_text_verbatim() -> None:
    assert CONTENT_SECURITY_POLICY == EXPECTED_CSP
    directives = [part.strip() for part in CONTENT_SECURITY_POLICY.split(";")]
    assert "frame-ancestors 'none'" in directives
    assert "default-src 'none'" in directives
    assert not [part for part in directives if "unsafe" in part]


@pytest.mark.parametrize("kind", list(ResponseKind), ids=lambda kind: kind.value)
def test_cache_control_per_response_kind(kind: ResponseKind) -> None:
    cache = [text for header, text in response_headers(kind) if header == "Cache-Control"]
    assert cache == [EXPECTED_CACHE[kind.value]]


def test_the_immutable_value_is_the_recorded_choice() -> None:
    assert NO_STORE == "no-store"
    assert IMMUTABLE_CACHE_CONTROL == "max-age=31536000, immutable"
    assert response_headers(ResponseKind.HASHED_STATIC)[-1] == (
        "Cache-Control",
        IMMUTABLE_CACHE_CONTROL,
    )


@pytest.mark.parametrize("kind", list(ResponseKind), ids=lambda kind: kind.value)
def test_no_hsts_and_no_cors_header_on_any_response(kind: ResponseKind) -> None:
    names = [name.lower() for name, _ in response_headers(kind)]
    assert "strict-transport-security" not in names
    assert [name for name in names if name.startswith("access-control-")] == []


def test_the_response_kinds_are_closed() -> None:
    assert {kind.value for kind in ResponseKind} == set(EXPECTED_CACHE)


@pytest.mark.parametrize("kind", ["API", None, 1, RequestKind.READ])
def test_response_headers_refuse_a_foreign_kind(kind: object) -> None:
    with pytest.raises(ValueError, match=r"ResponseKind"):
        response_headers(kind)  # type: ignore[arg-type]


# --- request integrity: positive controls -------------------------------------------------------


@pytest.mark.parametrize("client", [LAPTOP, TUNNEL])
def test_a_complete_write_from_an_allowed_client_is_accepted(client: str) -> None:
    _assert_accepted(_decide(portal_security, _valid(portal_security, "write", client_ip=client)))


@pytest.mark.parametrize("method", ["GET", "HEAD"])
@pytest.mark.parametrize("route", ["read", "stream", "static"])
def test_a_safe_read_from_an_allowed_client_is_accepted(route: str, method: str) -> None:
    facts = _valid(portal_security, route, method=method)
    _assert_accepted(_decide(portal_security, facts, None))


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_healthz_from_the_router_watchdog_needs_no_csrf_and_no_allow_list(method: str) -> None:
    facts = _valid(portal_security, "healthz", method=method)
    assert facts.client_ip == WATCHDOG
    assert facts.csrf is None
    assert WATCHDOG not in DEFAULT_REQUEST_POLICY.allowed_clients
    _assert_accepted(check_request(facts, DEFAULT_REQUEST_POLICY, None))


def test_reads_do_not_judge_the_write_only_fields() -> None:
    """Origin, Sec-Fetch-Site, the media type and CSRF belong to writes only."""
    facts = _valid(
        portal_security,
        "read",
        origin=FOREIGN_ORIGIN,
        sec_fetch_site="cross-site",
        content_type="text/plain",
        csrf="wrong",
    )
    _assert_accepted(_decide(portal_security, facts, None))


# --- request integrity: one test per refusal ----------------------------------------------------

REFUSALS: tuple[tuple[str, str, object, str, int], ...] = (
    ("write", "host", "172.31.0.9:8443", "HOST", 400),
    ("write", "host", None, "HOST", 400),
    ("read", "host", "172.31.0.2", "HOST", 400),
    ("healthz", "host", "172.31.0.2:443", "HOST", 400),
    ("write", "client_ip", "192.168.0.101", "CLIENT", 403),
    ("read", "client_ip", WATCHDOG, "CLIENT", 403),
    ("stream", "client_ip", "10.77.0.3", "CLIENT", 403),
    ("static", "client_ip", "::ffff:192.168.0.100", "CLIENT", 403),
    ("read", "method", WRITE_METHOD, "METHOD", 405),
    ("stream", "method", "OPTIONS", "METHOD", 405),
    ("healthz", "method", WRITE_METHOD, "METHOD", 405),
    ("write", "method", "GET", "METHOD", 405),
    ("write", "method", "HEAD", "METHOD", 405),
    ("write", "origin", FOREIGN_ORIGIN, "ORIGIN", 403),
    ("write", "origin", None, "ORIGIN", 403),
    ("write", "origin", "http://172.31.0.2:8443", "ORIGIN", 403),
    ("write", "sec_fetch_site", "cross-site", "SEC_FETCH_SITE", 403),
    ("write", "sec_fetch_site", "same-site", "SEC_FETCH_SITE", 403),
    ("write", "content_type", "text/plain", "MEDIA_TYPE", 415),
    ("write", "content_type", None, "MEDIA_TYPE", 415),
    ("write", "csrf", None, "CSRF_MISSING", 403),
    ("write", "csrf", "wrong", "CSRF_MISMATCH", 403),
    ("read", "origin", "a\r\nb", "MALFORMED", 400),
    ("write", "csrf", "x" * 8_193, "MALFORMED", 400),
    ("read", "method", "GE T", "MALFORMED", 400),
)


@pytest.mark.parametrize(
    ("route", "name", "value", "reason", "status"),
    REFUSALS,
    ids=[f"{n}-{route}-{name}-{reason}" for n, (route, name, _, reason, _) in enumerate(REFUSALS)],
)
def test_each_refusal_changes_one_field_of_an_accepted_request(
    route: str, name: str, value: object, reason: str, status: int
) -> None:
    base = _valid(portal_security, route)
    _assert_accepted(_decide(portal_security, base))
    assert getattr(base, name) != value
    changed = _valid(portal_security, route, **{name: value})
    decision = _decide(portal_security, changed)
    _assert_refused(portal_security, decision, reason, status)


def test_an_unpaired_device_is_refused_on_a_write_only() -> None:
    write = _valid(portal_security, "write")
    _assert_accepted(_decide(portal_security, write))
    _assert_refused(portal_security, _decide(portal_security, write, None), "CSRF_UNPAIRED", 403)
    _assert_accepted(_decide(portal_security, _valid(portal_security, "read"), None))


def test_every_refusal_has_its_status_and_raises_a_security_event() -> None:
    assert dict(REFUSAL_STATUS) == {
        RequestRefusal.MALFORMED: 400,
        RequestRefusal.HOST: 400,
        RequestRefusal.CLIENT: 403,
        RequestRefusal.METHOD: 405,
        RequestRefusal.ORIGIN: 403,
        RequestRefusal.SEC_FETCH_SITE: 403,
        RequestRefusal.MEDIA_TYPE: 415,
        RequestRefusal.CSRF_MISSING: 403,
        RequestRefusal.CSRF_UNPAIRED: 403,
        RequestRefusal.CSRF_MISMATCH: 403,
    }
    assert isinstance(REFUSAL_STATUS, MappingProxyType)
    for reason in RequestRefusal:
        decision = RequestDecision(reason)
        assert not decision.accepted
        assert decision.security_event
        assert decision.status == REFUSAL_STATUS[reason]
    accepted = RequestDecision(None)
    assert accepted.accepted
    assert not accepted.security_event
    assert accepted.status is None


def test_the_checks_run_in_the_documented_order() -> None:
    """Fix one field at a time: each step exposes the next refusal of the documented order."""
    facts = {
        "content_type": "a\nb",
        "host": "172.31.0.9:8443",
        "client_ip": "192.168.0.101",
        "method": "GET",
        "origin": FOREIGN_ORIGIN,
        "sec_fetch_site": "cross-site",
        "csrf": "wrong",
    }
    steps = (
        ("MALFORMED", "content_type", "text/plain"),
        ("HOST", "host", HOST),
        ("CLIENT", "client_ip", LAPTOP),
        ("METHOD", "method", WRITE_METHOD),
        ("ORIGIN", "origin", ORIGIN),
        ("SEC_FETCH_SITE", "sec_fetch_site", "same-origin"),
        ("MEDIA_TYPE", "content_type", JSON),
        ("CSRF_MISMATCH", "csrf", CSRF),
    )
    for reason, name, fixed in steps:
        decision = _decide(portal_security, _valid(portal_security, "write", **facts))
        assert decision.reason is RequestRefusal[reason]
        facts[name] = fixed
    _assert_accepted(_decide(portal_security, _valid(portal_security, "write", **facts)))


def test_the_value_bound_and_the_method_bound() -> None:
    assert MAX_FIELD_CHARS == 8_192
    assert MAX_METHOD_CHARS == 32
    longest = "G" * MAX_METHOD_CHARS
    decision = _decide(portal_security, _valid(portal_security, "read", method=longest))
    _assert_refused(portal_security, decision, "METHOD", 405)
    longer = longest + "G"
    decision = _decide(portal_security, _valid(portal_security, "read", method=longer))
    _assert_refused(portal_security, decision, "MALFORMED", 400)


def test_the_safe_methods_and_request_kinds_are_closed() -> None:
    assert frozenset({"GET", "HEAD"}) == SAFE_METHODS
    assert {kind.value for kind in RequestKind} == {"READ", "WRITE", "STREAM", "STATIC", "HEALTHZ"}
    assert CSRF_HEADER == "X-Trader-CSRF"


# --- the policy -----------------------------------------------------------------------------------


def test_the_default_policy_holds_the_plan_values() -> None:
    assert PortalRequestPolicy() == DEFAULT_REQUEST_POLICY
    assert DEFAULT_REQUEST_POLICY.host == HOST
    assert DEFAULT_REQUEST_POLICY.allowed_clients == (LAPTOP, TUNNEL)
    assert (
        PortalRequestPolicy(host=HOST, allowed_clients=(LAPTOP, TUNNEL)) == DEFAULT_REQUEST_POLICY
    )


def test_a_custom_policy_is_what_the_decision_consumes() -> None:
    policy = PortalRequestPolicy(host="10.0.0.1:9443", allowed_clients=("10.0.0.2",))
    facts = _valid(portal_security, "write", host="10.0.0.1:9443", origin="https://10.0.0.1:9443")
    _assert_refused(portal_security, check_request(facts, policy, CSRF), "CLIENT", 403)
    moved = _valid(
        portal_security,
        "write",
        host="10.0.0.1:9443",
        origin="https://10.0.0.1:9443",
        client_ip="10.0.0.2",
    )
    _assert_accepted(check_request(moved, policy, CSRF))
    default_host = _valid(portal_security, "write", client_ip="10.0.0.2")
    _assert_refused(portal_security, check_request(default_host, policy, CSRF), "HOST", 400)


@pytest.mark.parametrize(
    "fields",
    [
        {"host": ORIGIN},
        {"host": "172.31.0.2"},
        {"host": "172.31.0.2:0"},
        {"host": "172.31.0.2:65536"},
        {"host": "172.31.0.2:08443"},
        {"host": "256.1.1.1:8443"},
        {"host": "localhost:8443"},
        {"host": "172.31.0.2:8443\n"},
        {"host": b"172.31.0.2:8443"},
        {"allowed_clients": ()},
        {"allowed_clients": [LAPTOP]},
        {"allowed_clients": (LAPTOP, LAPTOP)},
        {"allowed_clients": (LAPTOP + " ",)},
        {"allowed_clients": ("::1",)},
        {"allowed_clients": ("192.168.00.1",)},
        {"allowed_clients": (None,)},
    ],
)
def test_a_policy_refuses_values_outside_their_domain(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"host|allowed_clients"):
        PortalRequestPolicy(**fields)


def test_the_largest_port_is_accepted() -> None:
    assert PortalRequestPolicy(host="172.31.0.2:65535").host == "172.31.0.2:65535"


# --- types and secrecy ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "WRITE"},
        {"kind": ResponseKind.API},
        {"method": None},
        {"method": b"GET"},
        {"client_ip": None},
        {"host": b"172.31.0.2:8443"},
        {"origin": 1},
        {"sec_fetch_site": True},
        {"content_type": ["application/json"]},
        {"csrf": b"x"},
    ],
)
def test_request_facts_refuse_values_of_the_wrong_type(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"must be"):
        _valid(portal_security, "write", **fields)


def test_check_request_refuses_foreign_facts_and_policy() -> None:
    facts = _valid(portal_security, "write")
    with pytest.raises(ValueError, match=r"facts"):
        check_request(object(), DEFAULT_REQUEST_POLICY, CSRF)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"policy"):
        check_request(facts, object(), CSRF)  # type: ignore[arg-type]


@pytest.mark.parametrize("expected", ["", "a\nb", "a\rb", "x" * 8_193, b"x", 1])
def test_an_expected_csrf_outside_its_domain_is_refused_without_its_value(
    expected: object,
) -> None:
    facts = _valid(portal_security, "write")
    with pytest.raises(ValueError, match=r"expected_csrf") as caught:
        check_request(facts, DEFAULT_REQUEST_POLICY, expected)  # type: ignore[arg-type]
    if isinstance(expected, str) and expected:
        assert expected not in str(caught.value)


def test_a_decision_refuses_a_reason_that_is_not_a_refusal() -> None:
    with pytest.raises(ValueError, match=r"RequestRefusal"):
        RequestDecision("HOST")  # type: ignore[arg-type]


def test_no_repr_str_or_decision_holds_the_csrf_value() -> None:
    facts = _valid(portal_security, "write")
    assert type(facts) is RequestFacts
    assert facts.csrf == CSRF
    assert CSRF not in repr(facts)
    assert CSRF not in str(facts)
    assert "csrf" not in repr(facts)
    wrong = _valid(portal_security, "write", csrf=CSRF + "0")
    decision = _decide(portal_security, wrong)
    assert CSRF not in repr(decision)
    with pytest.raises(ValueError, match=r"csrf") as caught:
        _valid(portal_security, "write", csrf=CSRF.encode("utf-8"))
    assert CSRF not in str(caught.value)


# --- the module's static contract ---------------------------------------------------------------


def test_the_module_imports_only_the_standard_library() -> None:
    tree = ast.parse(REAL)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            modules.add(str(node.module))
    assert modules == {"hmac", "re", "dataclasses", "enum", "types", "typing"}


def test_the_scope_law_finds_nothing_in_the_module() -> None:
    """No write-method constant or identifier, no URL literal: the scan of src finds nothing."""
    assert scan_scope_law(ast.parse(REAL), LABEL) == []


def test_the_scope_scan_is_not_vacuous_on_this_module() -> None:
    """Appending a write-method constant or a built URL to the same text is found."""
    verb = REAL + f"\n_VERB = {WRITE_METHOD!r}\n"
    rules = {finding.rule for finding in scan_scope_law(ast.parse(verb), LABEL)}
    assert "SCOPE-STREAM" in rules
    built = REAL + '\n_ORIGIN = f"https://{DEFAULT_REQUEST_POLICY.host}"\n'
    rules = {finding.rule for finding in scan_scope_law(ast.parse(built), LABEL)}
    assert "SCOPE-URL" in rules


def test_portal_security_pins_its_subject_constants() -> None:
    assert RequestKind.READ.value == "READ"
    assert RequestRefusal.CLIENT.value == "CLIENT"
    assert RequestRefusal.CSRF_MISMATCH.value == "CSRF_MISMATCH"
    assert RequestRefusal.CSRF_MISSING.value == "CSRF_MISSING"
    assert RequestRefusal.CSRF_UNPAIRED.value == "CSRF_UNPAIRED"
    assert RequestRefusal.HOST.value == "HOST"
    assert RequestRefusal.MALFORMED.value == "MALFORMED"
    assert RequestRefusal.MEDIA_TYPE.value == "MEDIA_TYPE"
    assert RequestRefusal.METHOD.value == "METHOD"
    assert RequestRefusal.ORIGIN.value == "ORIGIN"
    assert RequestRefusal.SEC_FETCH_SITE.value == "SEC_FETCH_SITE"
    assert ResponseKind.API.value == "API"
    assert dict(REFUSAL_STATUS) == {
        "MALFORMED": 400,
        "HOST": 400,
        "CLIENT": 403,
        "METHOD": 405,
        "ORIGIN": 403,
        "SEC_FETCH_SITE": 403,
        "MEDIA_TYPE": 415,
        "CSRF_MISSING": 403,
        "CSRF_UNPAIRED": 403,
        "CSRF_MISMATCH": 403,
    }
