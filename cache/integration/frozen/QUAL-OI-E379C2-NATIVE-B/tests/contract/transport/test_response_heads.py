"""SAFE-06: the same hostile response heads through both implementations, case by case.

wire.py promises that ``httpx2`` and stdlib ``http.client`` do not differ in what they refuse. This
suite is where that promise can fail. Every case is the exact bytes a server writes; the outcome
EXPECTED for it is written here from RFC 9110 / RFC 9112 and the policy of ``wire.py`` and is never
read back from an implementation. Each test runs once per implementation (the ``harness``
fixture), so a case in ``AGREED_CASES`` passes only if BOTH give the documented outcome, and a
difference between them shows up as one of the two failing.

``KNOWN_GAPS`` lists the heads on which the two parsers still differ, with the outcome of each
implementation pinned. A gap is not an excuse: it fails the moment either side changes (a closed
gap must be moved to ``AGREED_CASES`` by hand), so the list cannot silently grow or shrink.

All scripted bytes are SYNTHETIC test input; no byte was captured from an exchange.
"""

from dataclasses import dataclass

import pytest

from tests.contract.transport.conftest import Harness, deadlines, get, run, settings_for
from tests.contract.transport.fake_server import respond_raw
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    TransportFault,
    TransportKind,
)

CRLF = b"\r\n"
MALFORMED = FaultReason.MALFORMED_RESPONSE


@dataclass(frozen=True)
class Accepted:
    """A response the caller receives: what the seam delivers for the head it was sent."""

    status: int
    reason: str
    http_version: str
    headers: tuple[tuple[str, str], ...]
    body: bytes


@dataclass(frozen=True)
class Refused:
    """A fault. A head that is refused is a READ-phase PROTOCOL fault, whatever the reason."""

    reason: FaultReason
    phase: FaultPhase = FaultPhase.READ
    fault_class: FaultClass = FaultClass.PROTOCOL


type Outcome = Accepted | Refused


@dataclass(frozen=True)
class Case:
    """Both implementations must give ``expected`` for ``wire``."""

    name: str
    wire: bytes
    expected: Outcome


@dataclass(frozen=True)
class Gap:
    """A head on which the two parsers differ before the seam sees it."""

    name: str
    wire: bytes
    httpx2: Outcome
    stdlib: Outcome
    why: str


OK_STATUS = b"HTTP/1.1 200 OK"
CHUNKED_OK = b"2\r\nok\r\n0\r\n\r\n"  # a complete chunked body of two bytes
FRAMING = (b"Content-Length: 2", b"Connection: close")
FRAMING_HEADERS = (("Content-Length", "2"), ("Connection", "close"))


def wire(status_line: bytes, *fields: bytes, framing: tuple[bytes, ...] = FRAMING) -> bytes:
    """A head with the CRLF line ends of RFC 9112, the framing last, and a two byte body."""
    return CRLF.join([status_line, *fields, *framing, b"", b"ok"])


def ok(*fields: bytes) -> bytes:
    """``wire`` with a 200 status line."""
    return wire(OK_STATUS, *fields)


def accepted(
    *,
    status: int = 200,
    reason: str = "OK",
    version: str = "HTTP/1.1",
    fields: tuple[tuple[str, str], ...] = (),
    framing: tuple[tuple[str, str], ...] = FRAMING_HEADERS,
) -> Accepted:
    """The response expected for a head with ``fields`` before the framing headers."""
    return Accepted(status, reason, version, (*fields, *framing), b"ok")


def refused(reason: FaultReason = MALFORMED) -> Refused:
    """A READ/PROTOCOL fault with ``reason``."""
    return Refused(reason)


def content_length(value: bytes) -> bytes:
    """A head whose only framing is ``Content-Length: value``."""
    return wire(OK_STATUS, framing=(b"Content-Length: " + value, b"Connection: close"))


AGREED_CASES = [
    # --- accepted, and delivered identically ---------------------------------------------------
    Case("baseline", ok(), accepted()),
    Case("http-1.0", wire(b"HTTP/1.0 200 OK"), accepted(version="HTTP/1.0")),
    Case("reason-absent", wire(b"HTTP/1.1 200"), accepted(reason="")),
    Case("reason-with-a-tab", wire(b"HTTP/1.1 200 O\tK"), accepted(reason="O\tK")),
    Case("reason-non-ascii-dropped", wire(b"HTTP/1.1 200 caf\xe9"), accepted(reason="caf")),
    Case("status-599", wire(b"HTTP/1.1 599 Odd"), accepted(status=599, reason="Odd")),
    Case(
        "204-without-a-body",
        b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n",
        Accepted(204, "No Content", "HTTP/1.1", (("Connection", "close"),), b""),
    ),
    Case("value-with-a-tab", ok(b"X-A: a\tb"), accepted(fields=(("X-A", "a\tb"),))),
    Case("value-empty", ok(b"X-A:"), accepted(fields=(("X-A", ""),))),
    Case("value-with-obs-text", ok(b"X-A: caf\xe9"), accepted(fields=(("X-A", "caf\xe9"),))),
    Case("line-fold-is-one-space", ok(b"X-A: a", b" b"), accepted(fields=(("X-A", "a b"),))),
    Case(
        "line-fold-over-many-lines",
        ok(b"X-A: a", b"  \t b", b" c"),
        accepted(fields=(("X-A", "a b c"),)),
    ),
    Case(
        "names-keep-their-case-and-the-order",
        ok(b"x-lower: 1", b"X-UPPER: 2", b"x-lower: 3"),
        accepted(fields=(("x-lower", "1"), ("X-UPPER", "2"), ("x-lower", "3"))),
    ),
    Case(
        "bare-lf-line-ends",
        b"HTTP/1.1 200 OK\nX-A: a\nContent-Length: 2\nConnection: close\n\nok",
        accepted(fields=(("X-A", "a"),)),
    ),
    Case(
        "content-length-with-leading-zeros",
        content_length(b"0002"),
        accepted(framing=(("Content-Length", "0002"), ("Connection", "close"))),
    ),
    Case(
        "content-length-18-zeros-then-2",
        content_length(b"0" * 18 + b"2"),
        accepted(framing=(("Content-Length", "0" * 18 + "2"), ("Connection", "close"))),
    ),
    Case("interim-100-then-final", b"HTTP/1.1 100 Continue\r\n\r\n" + ok(), accepted()),
    Case("interim-102-then-final", b"HTTP/1.1 102 Processing\r\n\r\n" + ok(), accepted()),
    Case(
        "interim-103-with-a-header-then-final",
        b"HTTP/1.1 103 Early Hints\r\nLink: </a.css>; rel=preload\r\n\r\n" + ok(b"X-F: 1"),
        accepted(fields=(("X-F", "1"),)),
    ),
    Case(
        "two-interims-then-final",
        b"HTTP/1.1 102 Processing\r\n\r\nHTTP/1.1 103 Early Hints\r\nX-I: 1\r\n\r\n" + ok(),
        accepted(),
    ),
    # --- refused as malformed: the protocol version -------------------------------------------
    Case("version-http-2.0", wire(b"HTTP/2.0 200 OK"), refused()),
    Case("version-http-1.2", wire(b"HTTP/1.2 200 OK"), refused()),
    Case("version-http-0.9", wire(b"HTTP/0.9 200 OK"), refused()),
    Case("version-in-lower-case", wire(b"http/1.1 200 OK"), refused()),
    # --- refused as malformed: the status ------------------------------------------------------
    Case("status-999", wire(b"HTTP/1.1 999 Odd"), refused()),
    Case("status-600", wire(b"HTTP/1.1 600 Odd"), refused()),
    Case("status-099", wire(b"HTTP/1.1 099 Odd"), refused()),
    Case("status-not-a-number", wire(b"HTTP/1.1 2x0 OK"), refused()),
    Case(
        "101-without-an-upgrade-request",
        b"HTTP/1.1 101 Switching Protocols\r\nConnection: close\r\n\r\n",
        refused(),
    ),
    # --- refused as malformed: control characters ----------------------------------------------
    Case("nul-in-a-value", ok(b"X-A: a\x00b"), refused()),
    Case("c0-control-in-a-value", ok(b"X-A: a\x01b"), refused()),
    Case("del-in-a-value", ok(b"X-A: a\x7fb"), refused()),
    Case("bare-cr-in-a-value", ok(b"X-A: a\rb"), refused()),
    Case("nul-in-the-reason", wire(b"HTTP/1.1 200 O\x00K"), refused()),
    Case("c0-control-in-the-reason", wire(b"HTTP/1.1 200 O\x01K"), refused()),
    # --- refused as malformed: header names ----------------------------------------------------
    Case("control-in-a-name", ok(b"X-\x01A: a"), refused()),
    Case("space-in-a-name", ok(b"X A: a"), refused()),
    Case("space-before-the-colon", ok(b"X-A : a"), refused()),
    Case("bracket-in-a-name", ok(b"X(A: a"), refused()),
    Case("at-sign-in-a-name", ok(b"X@A: a"), refused()),
    Case("non-ascii-in-a-name", ok(b"X-\xe9A: a"), refused()),
    Case("line-without-a-colon", ok(b"nocolon"), refused()),
    # --- refused: Content-Length and framing ---------------------------------------------------
    Case("content-length-with-a-plus", content_length(b"+2"), refused()),
    Case("content-length-21-digits", content_length(b"1" * 21), refused()),
    Case("content-length-26-chars-of-zeros-then-2", content_length(b"0" * 25 + b"2"), refused()),
    Case("content-length-4301-digits", content_length(b"1" * 4_301), refused()),
    Case("content-length-5000-digits", content_length(b"1" * 5_000), refused()),
    Case("content-length-5000-zeros-then-2", content_length(b"0" * 5_000 + b"2"), refused()),
    Case(
        "content-length-19-digits-is-above-the-cap",
        content_length(b"9" * 19),
        refused(FaultReason.RESPONSE_TOO_LARGE),
    ),
    Case(
        "content-length-20-digits-is-above-the-cap",
        content_length(b"9" * 20),
        refused(FaultReason.RESPONSE_TOO_LARGE),
    ),
    Case(
        "content-length-and-chunked",
        CRLF.join(
            [OK_STATUS, b"Content-Length: 2", b"Transfer-Encoding: chunked", b"", CHUNKED_OK]
        ),
        refused(),
    ),
    Case(
        "chunked-after-another-coding",
        CRLF.join([OK_STATUS, b"Transfer-Encoding: chunked, gzip", b"", CHUNKED_OK]),
        refused(),
    ),
    Case("one-header-line-of-70-kib", ok(b"X-A: " + b"v" * 70_000), refused()),
]

KNOWN_GAPS = [
    Gap(
        "empty-header-name",
        ok(b": a"),
        httpx2=refused(),
        stdlib=accepted(),
        why="http.client drops a line it cannot parse; the response is the one without the line",
    ),
    Gap(
        "first-header-line-starts-with-white-space",
        ok(b" X-A: a"),
        httpx2=refused(),
        stdlib=accepted(),
        why="http.client drops the line (a fold with nothing to continue); no header is delivered",
    ),
    Gap(
        "doubled-space-in-the-status-line",
        wire(b"HTTP/1.1  200 OK"),
        httpx2=refused(),
        stdlib=accepted(),
        why="http.client splits the status line on any white space; the values are the usual ones",
    ),
    Gap(
        "identical-content-length-list",
        wire(OK_STATUS, framing=(b"Content-Length: 2, 2", b"Connection: close")),
        httpx2=accepted(),
        stdlib=refused(),
        why="h11 collapses a list of equal lengths into one (RFC 9110 8.6) before the seam sees it",
    ),
]


def observe(harness: Harness, data: bytes) -> Outcome:
    """What the implementation of ``harness`` delivers when a server writes exactly ``data``."""
    server = harness.server(respond_raw(data))

    async def go() -> Outcome:
        transport = harness.transport(settings_for(server.origin))
        try:
            response = await transport.send(get(server.origin), deadlines())
        except TransportFault as fault:
            return Refused(fault.reason, fault.phase, fault.fault_class)
        finally:
            await transport.aclose()
        return Accepted(
            response.status, response.reason, response.http_version, response.headers, response.body
        )

    return run(go())


@pytest.mark.parametrize("case", [pytest.param(c, id=c.name) for c in AGREED_CASES])
def test_a_hostile_head_gets_the_documented_outcome_from_each_implementation(
    harness: Harness, case: Case
) -> None:
    assert observe(harness, case.wire) == case.expected


@pytest.mark.parametrize("gap", [pytest.param(g, id=g.name) for g in KNOWN_GAPS])
def test_a_known_gap_stays_exactly_as_pinned(harness: Harness, gap: Gap) -> None:
    expected = gap.httpx2 if harness.kind is TransportKind.HTTPX2 else gap.stdlib
    assert observe(harness, gap.wire) == expected, gap.why


def test_a_pinned_gap_is_a_real_difference() -> None:
    # A gap whose two sides are equal is a closed gap: it belongs in AGREED_CASES.
    for gap in KNOWN_GAPS:
        assert gap.httpx2 != gap.stdlib, gap.name


def test_case_names_are_unique_so_that_no_case_hides_another() -> None:
    names = [case.name for case in AGREED_CASES] + [gap.name for gap in KNOWN_GAPS]
    assert len(names) == len(set(names))
