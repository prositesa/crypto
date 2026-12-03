"""Closed P17 browser candidate over original HTTPS/Core/audited Store owners.

Ordinary UID1000 fixture DATA only: no production1002/1003, deployment, real
account, provider sign-in or native acceptance. All financial replies come
through the original account_http factory; no browser/API response is replaced.
All200 corpus inputs are retained:198 enter the native income/DOM path, while
the two original native NUL validation refusals are recorded separately.
The existing P7 browser case/profile/Dockerfile/CDP owner stay unchanged.
"""

from __future__ import annotations

import asyncio
import base64
import json
import socket
import sys
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import parse_qs, urlsplit

import pytest
import uvicorn
from pydantic import ValidationError
from websockets.asyncio.client import connect

from tests.browser.cdp import CDP, WAIT, chromium, finish
from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash.test_app import resource_runtime
from tests.unit.dash.test_http_accounts import account_http
from tests.unit.dash.test_portal_bundle import installed_bundle as installed_bundle  # noqa: PLC0414 -- Pytest registration of exact public package DATA.
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_venue_models import scope
from tests.unit.recon.test_compare import fill
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Original deterministic Store fixture.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Original owned Store directory.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Original Core Writer fixture.
from tests.unit.store.test_portal_account_reads import balance
from tests.unit.store.test_portal_recovery import _census, _publish
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.journal_db import DbJournal
from trader.store.reader_thread import ReaderThread
from trader.store.repos.portfolio import PortfolioRepository
from trader_dash import app
from trader_dash.portal_library import PortalLibrary
from trader_dash.security import PortalSecurity
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.portal_security import CONTENT_SECURITY_POLICY, PortalRequestPolicy
from trader_domain.venue_models import VenueIncome
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Callable

    from websockets.asyncio.client import ClientConnection

    from tests.unit.dash.test_http_reads import HTTPData
    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="original Linux browser/Unix owners"
)
_MAX_EVENTS = 512
_CORPUS_COUNT = 200
_DOM_CORPUS_COUNT = 198
_NATIVE_REFUSAL_IDS = frozenset({"inj-hostile_card-05", "xss-control-01"})
_NATIVE_TEXT_REASON = "native text is nonempty and contains no NUL"
_PAGE_SIZE = 64
_FIRST_BOUNDARY_MS = 250
_SECOND_BOUNDARY_MS = 500
_ROOT = Path(__file__).resolve().parents[2]
_RECOVERY = "/api/v2/recovery/observations"
_LIBRARY_CARDS = "/api/v2/library/cards"
_LIBRARY_METHODS = "/api/v2/library/methods"
_PANEL = ".account-panel"
_ROWS = ".account-panel tbody tr"
_READ = ".account-form button[type=submit]"


class ObservedCDP(CDP):
    """Add bounded passive Network/virtual-time observations on a second session."""

    def __init__(self, connection: ClientConnection, anchor_pid: int, origin: str) -> None:
        self.origin = origin
        self.requests: list[str] = []
        self.responses: list[tuple[str, int]] = []
        self.headers: dict[str, dict[str, str]] = {}
        self.cursor_tokens: list[str] = []
        self.request_paths: dict[str, str] = {}
        self.external = False
        self.virtual_expired = asyncio.Event()
        self.cancelled = asyncio.Event()
        super().__init__(connection, anchor_pid)

    def _network(self, method: str, params: dict[str, Any]) -> None:
        if method == "Emulation.virtualTimeBudgetExpired":
            self.virtual_expired.set()
        elif method == "Network.requestWillBeSent":
            address = urlsplit(params["request"]["url"])
            if address.scheme in {"data", "about"}:
                return
            self.external |= f"{address.scheme}://{address.netloc}" != self.origin
            assert len(self.requests) < _MAX_EVENTS, "bounded browser request census exceeded"
            self.requests.append(address.path)
            self.request_paths[params["requestId"]] = address.path
            if address.path.startswith("/api/v2/account/"):
                query = parse_qs(address.query, max_num_fields=5, strict_parsing=True)
                if "cursor" in query:
                    assert len(self.cursor_tokens) < _PAGE_SIZE
                    self.cursor_tokens.append(query["cursor"][0])
        elif method == "Network.responseReceived":
            response = params["response"]
            address = urlsplit(response["url"])
            assert len(self.responses) < _MAX_EVENTS, "bounded browser response census exceeded"
            self.responses.append((address.path, int(response["status"])))
            selected = {"content-security-policy", "cache-control", "content-type"}
            self.headers[address.path] = {
                key.lower(): str(value)
                for key, value in response["headers"].items()
                if key.lower() in selected
            }
        elif (
            method == "Network.loadingFailed"
            and params.get("canceled")
            and self.request_paths.get(params["requestId"], "").startswith("/api/v2/account/")
        ):
            self.cancelled.set()

    async def _read(self) -> None:
        try:
            async for raw in self.socket:
                value = json.loads(raw)
                if "id" in value:
                    future = self.pending.pop(value["id"], None)
                    if future is not None and not future.done():
                        future.set_result(value)
                else:
                    method = value.get("method", "")
                    if method == "Runtime.exceptionThrown":
                        self.exception_count = 1
                    self._network(method, value.get("params", {}))
        except BaseException as error:
            self._fail_pending(error)
            raise
        finally:
            self._fail_pending(ConnectionError("P17 observation session closed before reply"))

    async def advance(self, session: str, milliseconds: int) -> None:
        self.virtual_expired.clear()
        await self.call(
            "Emulation.setVirtualTimePolicy",
            {"policy": "advance", "budget": milliseconds},
            session=session,
        )
        async with asyncio.timeout(WAIT):
            await self.virtual_expired.wait()


async def _observer(browser: CDP, origin: str) -> ObservedCDP:
    request, address = browser.socket.request, browser.socket.remote_address
    assert request is not None
    assert isinstance(address, tuple)
    assert address[0] == "127.0.0.1"
    assert request.path.startswith("/devtools/browser/")
    # Same held Chromium process; the local debugging endpoint never enters output.
    connection = await connect(
        f"ws://127.0.0.1:{address[1]}{request.path}",
        open_timeout=WAIT,
        close_timeout=WAIT,
        max_size=262_144,
    )
    try:
        return ObservedCDP(connection, browser.anchor_pid, origin)
    except BaseException as primary:
        try:
            await connection.close()
        except BaseException as secondary:
            raise primary from secondary
        raise


@dataclass(frozen=True)
class CorpusRow:
    identity: str
    text: str


@dataclass(frozen=True)
class CorpusMatrix:
    rendered: tuple[CorpusRow, ...]
    native_refusals: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class LibraryExpected:
    version: str
    first_ids: tuple[str, ...]
    next_ids: tuple[str, ...]
    card_id: str
    summary: str
    document: str
    pages: str
    warnings: tuple[str, ...]
    card_details: str
    canon_details: str
    link_ids: tuple[str, ...]
    method_id: str
    method_summary: str
    method_details: str


def _library_expected(bundle: Path) -> LibraryExpected:
    """Read original publication DATA; never use a product query as an oracle."""
    raw = (bundle.parent.parent / "private" / "library.json").read_bytes()
    publication = json.loads(raw)
    cards = sorted(publication["cards"], key=lambda row: row["id"])
    card = cards[0]
    method_id = card["canon"]["home"]
    method = next(row for row in publication["methods"] if row["canonical_id"] == method_id)
    return LibraryExpected(
        sha256(raw).hexdigest(),
        tuple(row["id"] for row in cards[:8]),
        tuple(row["id"] for row in cards[8:16]),
        card["id"],
        card["summary_en"],
        card["source"]["document"],
        card["source"]["pages"],
        tuple(card["warnings"]),
        card["details_json"],
        card["canon_details_json"],
        (method_id, *card["canon"]["also_cited_in"]),
        method_id,
        method["brain_card"],
        method["details_json"],
    )


def _corpus() -> tuple[CorpusRow, ...]:
    result = []
    for name in ("corpus.jsonl", "xss_corpus.jsonl"):
        source = _ROOT / "tests" / "security" / "injection" / name
        for line in source.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            result.append(CorpusRow(row["id"], row["text"]))
    assert len(result) == len({row.identity for row in result}) == _CORPUS_COUNT
    return tuple(result)


def _expected_text(value: str) -> str:
    """Independent test oracle for the three original P18 removal classes."""
    bidi = {*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200E, 0x200F, 0x061C}
    zero = {0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF}
    control = (set(range(0x20)) - {9, 10}) | set(range(0x7F, 0xA0))
    removed = bidi | zero | control
    return "".join(char for char in value if ord(char) not in removed)


def _native_income(item: CorpusRow, event_ms: int) -> VenueIncome:
    return VenueIncome(
        scope=scope(),
        key=None,
        transaction_id=item.text,
        income_type="P3_" + item.identity,
        asset="USDT",
        amount=Decimal(0),
        event_time_ms=event_ms,
    )


def _seed(writer: WriterThread, cases: tuple[CorpusRow, ...]) -> CorpusMatrix:
    source_clock = writer.clock
    assert isinstance(source_clock, ManualClock)
    balance(writer, "5.123456789012345678", asset="USDT")
    source_clock.advance_ns(_FIRST_BOUNDARY_MS * NS_PER_MS)
    balance(writer, "6", asset="USDC")
    source_clock.advance_ns(2500 * NS_PER_MS)
    repository = PortfolioRepository(writer)
    event_ms = source_clock.now_utc_ns() // NS_PER_MS
    admitted: list[CorpusRow] = []
    refused: list[tuple[str, str]] = []
    for item in cases:
        if item.identity in _NATIVE_REFUSAL_IDS:
            assert "\x00" in item.text
            with pytest.raises(ValidationError) as caught:
                _native_income(item, event_ms)
            assert type(caught.value) is ValidationError
            errors = caught.value.errors(include_url=False, include_input=False)
            assert [(error["loc"], error["type"], error["msg"]) for error in errors] == [
                (("transaction_id",), "value_error", "Value error, " + _NATIVE_TEXT_REASON)
            ]
            refused.append((item.identity, _NATIVE_TEXT_REASON))
        else:
            repository.income(_native_income(item, event_ms))
            admitted.append(item)
    assert len(admitted) == _DOM_CORPUS_COUNT
    assert {identity for identity, _reason in refused} == _NATIVE_REFUSAL_IDS
    for index in range(_PAGE_SIZE + 1):
        repository.fill(
            fill(
                trade_id="成" * 512 if index == 1 else f"browser-fill-{index}",
                key=InstrumentKey(ContractVenue.USD_M, "币" * 64),
                commission=Decimal("-0.125"),
                commission_asset="BNB",
                realized_pnl=Decimal("2.5"),
                event_time_ms=event_ms,
            )
        )
    journal = DbJournal(writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    journal.reserve(make_record(0))
    return CorpusMatrix(tuple(admitted), tuple(refused))


def test_real_chromium_portal_v2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, installed_bundle: Path
) -> None:
    assert installed_bundle.is_dir()
    cases = _corpus()
    matrix = _seed(owner, cases)
    asyncio.run(
        _run(tmp_path, monkeypatch, owner, matrix.rendered, _library_expected(installed_bundle))
    )
    print(  # noqa: T201 -- Separate native-refusal/DOM evidence; no source payloads or amounts.
        "PORTAL_V2_CORPUS_MATRIX "
        + json.dumps(
            {
                "inputs": len(cases),
                "native_admitted_dom_rendered": len(matrix.rendered),
                "pre_dom_native_refusals": [
                    {"id": identity, "reason": reason}
                    for identity, reason in matrix.native_refusals
                ],
            },
            sort_keys=True,
        )
    )


async def _run(  # noqa: PLR0915 -- One original owned Chromium lifetime and Library sequence.
    root: Path,
    patch: pytest.MonkeyPatch,
    writer: WriterThread,
    cases: tuple[CorpusRow, ...],
    library: LibraryExpected,
) -> None:
    tls = make_server_certificate(root, "portal-v2", make_ca(root, "portal-v2"), loopback_names())
    async with account_http(root, patch, writer, include_recovery=True) as original:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            origin = f"https://127.0.0.1:{port}"
            security = PortalSecurity(
                original.custody,
                PortalRequestPolicy(host=f"127.0.0.1:{port}", allowed_clients=("127.0.0.1",)),
            )
            value = replace(original, security=security)
            portal = resource_runtime(value, catalogue=PortalLibrary())
            server = None
            try:
                config = uvicorn.Config(
                    app._framework(portal),
                    host="127.0.0.1",
                    port=port,
                    lifespan="off",
                    log_level="error",
                    proxy_headers=False,
                    ssl_certfile=str(tls.cert_file),
                    ssl_keyfile=str(tls.key_file),
                )
                config.load()
                server = uvicorn.Server(config)
                server.lifespan = config.lifespan_class(config)
                async with asyncio.timeout(WAIT):
                    await server.startup(sockets=[listener])
                assert server.started
                async with chromium(root, tls.ca_file) as browser:
                    observer = await _observer(browser, origin)
                    try:
                        session = await _open(observer, origin, value)
                        await _system_status_unavailable_ui(observer, session)
                        await _recovery_ui(observer, session, writer)
                        await _library_ui(observer, session, library)
                        as_of = await _balances_and_expiry(observer, session, writer)
                        await _localization(observer, session, as_of)
                        await _income_corpus(observer, session, writer, cases)
                        await _fills_orders(observer, session)
                        await _cancel_read(observer, session, patch)
                        await _offline_and_revoke(observer, session, value)
                        _source_observations(observer)
                    finally:
                        primary = sys.exception()
                        try:
                            await finish(asyncio.create_task(observer.close()))
                        except BaseException as secondary:
                            if primary is not None and primary is not secondary:
                                raise primary from secondary
                            raise
            finally:
                primary = sys.exception()
                try:
                    await finish(asyncio.create_task(_close(server, listener, portal)))
                except BaseException as secondary:
                    if primary is not None and primary is not secondary:
                        raise primary from secondary
                    raise


async def _open(browser: ObservedCDP, origin: str, value: HTTPData) -> str:
    target = await browser.call("Target.createTarget", {"url": "about:blank"})
    reply = await browser.call(
        "Target.attachToTarget", {"targetId": target["targetId"], "flatten": True}
    )
    session = cast("str", reply["sessionId"])
    for domain in ("Runtime", "DOM", "Page", "Network"):
        await browser.call(domain + ".enable", session=session)
    await browser.call(
        "Emulation.setDeviceMetricsOverride",
        {
            "width": 1280,
            "height": 1000,
            "deviceScaleFactor": 1,
            "mobile": False,
        },
        session=session,
    )
    await browser.call("Page.navigate", {"url": origin + "/"}, session=session)
    await browser.until(
        "document.querySelector('#pair-code') && !document.querySelector('#pair-code').disabled",
        session,
    )
    issued = value.custody.issue_pairing()
    await browser.type("#pair-code", issued.code, session)
    await browser.click("#pair-submit", session)
    await browser.until("!document.querySelector('#claude-add').disabled", session)
    await browser.call("Emulation.setVirtualTimePolicy", {"policy": "pause"}, session=session)
    await browser.call("Page.navigate", {"url": origin + "/portal/#accounts"}, session=session)
    await browser.until("document.querySelector('.account-panel .account-form')", session)
    assert await browser.observe(
        (
            "document.documentElement.lang==='ar' && document.documentE"
            "lement.dir==='rtl' && window.isSecureContext"
        ),
        session,
    )
    assert browser.headers["/portal/"]["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert browser.headers["/portal/"]["cache-control"] == "no-store"
    assert await browser.observe(
        (
            "document.fonts.ready.then(()=>[...document.fonts].some(f=>"
            "f.family.includes('IBM Plex Sans Arabic')&&f.status==='loa"
            "ded') && [...document.fonts].some(f=>f.family.includes('No"
            "to Naskh Arabic')&&f.status==='loaded'))"
        ),
        session,
    )
    sandbox = await browser.sandbox_observation()
    assert set(sandbox) == {"browser", "renderer"}
    return session


async def _system_status_unavailable_ui(  # noqa: PLR0915 -- One bounded genuine missing-producer/manual/offline sequence.
    browser: ObservedCDP, session: str
) -> None:
    """This fixture has no AdminApi: original V1 refusal only, no positive status source."""
    routes = ("/api/v2/system/live", "/api/v2/system/risk")
    panel = ".learning-panel[aria-label='قراءات حالة النظام']"
    root = "document.querySelector(" + json.dumps(panel) + ")"
    assert not any(route in browser.requests for route in routes)
    await browser.observe("window.location.hash='system'", session)
    await browser.until(root + "?.querySelectorAll('.table-controls button').length===2", session)
    assert await browser.observe(
        root
        + ".querySelectorAll('p[role=status]').length===2 && [..."
        + root
        + ".querySelectorAll('p[role=status]')].every(e=>e.textContent.includes('لم تُقرأ'))",
        session,
    )
    assert await browser.observe(
        "[...document.querySelectorAll('.safety-bar button')].length===3 && "
        "[...document.querySelectorAll('.safety-bar button')].every(e=>e.disabled)",
        session,
    )
    authority = await browser.observe(
        "JSON.stringify([...document.querySelectorAll('.safety-bar button')]"
        ".map(e=>[e.textContent,e.disabled]))",
        session,
    )
    assert isinstance(authority, str)
    assert not any(route in browser.requests for route in routes)
    for index, route in enumerate(routes):
        await browser.click(
            panel + f" > .card:nth-of-type({index + 1}) .table-controls button:first-child",
            session,
        )
        await browser.until(
            root + f".querySelectorAll('p[role=status]')[{index}]"
            ".textContent.includes('تعذّر قراءة البيانات')",
            session,
        )
        requests = [key for key, path in browser.request_paths.items() if path == route]
        assert len(requests) == 1
        reply = await browser.call(
            "Network.getResponseBody", {"requestId": requests[0]}, session=session
        )
        body = (
            base64.b64decode(reply["body"], validate=True)
            if reply["base64Encoded"]
            else reply["body"].encode("utf-8")
        )
        assert 0 < len(body) <= 262_144
        value = json.loads(body)
        assert set(value) == {"projection", "data"}
        assert value["projection"] == "private-system-status/v1"
        data = value["data"]
        assert set(data) == {"v", "request_id", "verb", "code"}
        assert type(data["v"]) is int
        assert data["v"] == 1
        assert data["verb"] == "refused"
        assert data["code"] == "UNAVAILABLE"
        # Original HTTP owner mints this request identity; original Core refusal echoes it.
        assert type(data["request_id"]) is str
        assert len(data["request_id"]) == 32
        assert all(char in "0123456789abcdef" for char in data["request_id"])
        assert (route, 503) in browser.responses
        assert browser.headers[route]["cache-control"] == "no-store"
        assert browser.headers[route]["content-type"].split(";", 1)[0] == "application/json"
        assert await browser.observe(
            "!" + root + ".querySelector('.learning-summary,tbody,.source-reference') && "
            "document.querySelector('.safety-bar').textContent.includes('حالة التشغيل غير متاحة')",
            session,
        )
        if index == 0:
            assert routes[1] not in browser.requests
            assert await browser.observe(
                root + ".querySelectorAll('p[role=status]')[1].textContent.includes('لم تُقرأ')",
                session,
            )
    counts = tuple(browser.requests.count(route) for route in routes)
    assert counts == (1, 1)
    try:
        await browser.call(
            "Network.emulateNetworkConditions",
            {"offline": True, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
            session=session,
        )
        await browser.until(
            "!navigator.onLine && [..."
            + root
            + ".querySelectorAll('.table-controls button')].every(e=>e.disabled)",
            session,
        )
    finally:
        primary = sys.exception()
        try:
            await browser.call(
                "Network.emulateNetworkConditions",
                {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
                session=session,
            )
        except BaseException as secondary:
            if primary is not None and primary is not secondary:
                raise primary from secondary
            raise
    await browser.until(
        "navigator.onLine && [..."
        + root
        + ".querySelectorAll('.table-controls button')].every(e=>!e.disabled)",
        session,
    )
    assert tuple(browser.requests.count(route) for route in routes) == counts
    assert await browser.observe(
        "JSON.stringify([...document.querySelectorAll('.safety-bar button')]"
        ".map(e=>[e.textContent,e.disabled]))===" + json.dumps(authority),
        session,
    )
    assert await browser.observe(
        "[..." + root + ".querySelectorAll('p[role=status]')]"
        ".every(e=>e.textContent.includes('تعذّر قراءة البيانات'))",
        session,
    )
    await browser.observe("window.location.hash='accounts'", session)
    await browser.until("document.querySelector('.account-panel .account-form')", session)
    assert tuple(browser.requests.count(route) for route in routes) == counts


async def _library_ui(  # noqa: PLR0915 -- One original publication/navigation/offline sequence.
    browser: ObservedCDP, session: str, expected: LibraryExpected
) -> None:
    panel = "document.querySelector('.library-panel')"
    read = ".library-controls button[type=submit]"
    buttons = ".library-controls > .table-controls:last-child > button"
    routes = (_LIBRARY_CARDS, _LIBRARY_METHODS)
    assert tuple(browser.requests.count(route) for route in routes) == (0, 0)
    await browser.observe("window.location.hash='library'", session)
    await browser.until(
        panel + "?.querySelector('.library-read-status').textContent.includes('لم تُقرأ')",
        session,
    )
    assert await browser.observe(
        panel
        + ".querySelector('input[type=number]').value==='8' && !"
        + panel
        + ".querySelector('.library-snapshot')",
        session,
    )
    assert tuple(browser.requests.count(route) for route in routes) == (0, 0)
    await browser.click(read, session)
    await browser.until(
        panel
        + ".querySelectorAll('.library-record').length==="
        + str(len(expected.first_ids))
        + " && !"
        + panel
        + ".querySelector('button[type=submit]').disabled",
        session,
    )
    assert await browser.observe(
        "[..." + panel + ".querySelectorAll('.library-record')].map(e=>e.dataset.libraryId)",
        session,
    ) == list(expected.first_ids)
    facts = await browser.observe(
        "(()=>{const p=" + panel + ",r=p.querySelector('.library-record'),"
        "f=r.querySelectorAll('.library-facts dd');return {"
        "id:r.dataset.libraryId,summary:r.querySelector('.library-summary').textContent,"
        "document:f[0].textContent,pages:f[1].textContent,"
        "warnings:[...r.querySelectorAll('ul[lang=en] li')].map(e=>e.textContent),"
        "details:r.querySelector('.library-details pre').textContent,"
        "canon:r.querySelector('.library-canon-details pre').textContent,"
        "links:[...r.querySelectorAll('.library-canon-links a')]"
        ".map(e=>e.dataset.libraryReference),"
        "citations:[...r.querySelectorAll('.library-runtime-missing dd')]"
        ".map(e=>e.textContent),"
        "missing:r.querySelector('.library-runtime-missing').textContent.includes('MISSING'),"
        "english:r.querySelector('.library-source-english').textContent"
        ".includes('محتوى المصدر الأصلي بالإنجليزية'),"
        "version:p.querySelector('.library-snapshot code').textContent}})()",
        session,
    )
    assert facts == {
        "id": expected.card_id,
        "summary": _expected_text(expected.summary),
        "document": _expected_text(expected.document),
        "pages": _expected_text(expected.pages),
        "warnings": [_expected_text(value) for value in expected.warnings],
        "details": expected.card_details,
        "canon": expected.canon_details,
        "links": list(expected.link_ids),
        "citations": ["null", "null"],
        "missing": True,
        "english": True,
        "version": expected.version,
    }
    await browser.click(buttons + ":nth-of-type(4)", session)
    await browser.until(
        panel
        + ".querySelector('.library-record')?.dataset.libraryId==="
        + json.dumps(expected.next_ids[0]),
        session,
    )
    assert await browser.observe(
        "[..." + panel + ".querySelectorAll('.library-record')].map(e=>e.dataset.libraryId)",
        session,
    ) == list(expected.next_ids)
    await browser.click(buttons + ":nth-of-type(3)", session)
    await browser.until(
        panel
        + ".querySelector('.library-record')?.dataset.libraryId==="
        + json.dumps(expected.card_id),
        session,
    )
    previous = await browser.observe(
        "performance.getEntriesByType('resource').filter(e=>new URL(e.name).pathname==="
        + json.dumps(_LIBRARY_CARDS)
        + ").at(-1)?.name",
        session,
    )
    assert isinstance(previous, str)
    previous_query = parse_qs(urlsplit(previous).query, max_num_fields=12, strict_parsing=True)
    assert previous_query.get("version") == [expected.version]
    assert previous_query.get("limit") == ["8"]
    assert tuple(browser.requests.count(route) for route in routes) == (3, 0)
    await browser.click(".library-record .library-canon-links a", session)
    await browser.until(
        panel
        + ".querySelector('.library-reference-version code')?.textContent==="
        + json.dumps(expected.version)
        + " && "
        + panel
        + ".querySelector('.library-controls select').value==='methods'",
        session,
    )
    assert tuple(browser.requests.count(route) for route in routes) == (3, 0)
    await browser.click(read, session)
    await browser.until(
        panel
        + ".querySelector('.library-record')?.dataset.libraryId==="
        + json.dumps(expected.method_id)
        + " && !"
        + panel
        + ".querySelector('button[type=submit]').disabled",
        session,
    )
    assert await browser.observe(
        panel + ".querySelector('.library-summary').textContent",
        session,
    ) == _expected_text(expected.method_summary)
    assert (
        await browser.observe(
            panel + ".querySelector('.library-details pre').textContent",
            session,
        )
        == expected.method_details
    )
    method_request = await browser.observe(
        "performance.getEntriesByType('resource').filter(e=>new URL(e.name).pathname==="
        + json.dumps(_LIBRARY_METHODS)
        + ").at(-1)?.name",
        session,
    )
    assert isinstance(method_request, str)
    query = parse_qs(urlsplit(method_request).query, max_num_fields=12, strict_parsing=True)
    assert query.get("version") == [expected.version]
    assert query.get("id") == [expected.method_id]
    assert query.get("limit") == ["8"]
    await browser.click(buttons + ":nth-of-type(2)", session)
    await browser.until(
        "!"
        + panel
        + ".querySelector('.library-reference-version') && !"
        + panel
        + ".querySelector('button[type=submit]').disabled",
        session,
    )
    fresh_request = await browser.observe(
        "performance.getEntriesByType('resource').filter(e=>new URL(e.name).pathname==="
        + json.dumps(_LIBRARY_METHODS)
        + ").at(-1)?.name",
        session,
    )
    assert isinstance(fresh_request, str)
    fresh_query = parse_qs(urlsplit(fresh_request).query, max_num_fields=12, strict_parsing=True)
    assert "version" not in fresh_query
    assert fresh_query.get("id") == [expected.method_id]
    counts = tuple(browser.requests.count(route) for route in routes)
    assert counts == (3, 2)
    try:
        await browser.call(
            "Network.emulateNetworkConditions",
            {"offline": True, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
            session=session,
        )
        await browser.until(
            "!navigator.onLine && "
            + panel
            + ".querySelector('button[type=submit]').disabled && "
            + panel
            + ".querySelector('.library-retained')",
            session,
        )
        assert (
            await browser.observe(
                panel + ".querySelector('.library-record').dataset.libraryId",
                session,
            )
            == expected.method_id
        )
        assert (
            await browser.observe(
                panel + ".querySelector('.library-snapshot code').textContent",
                session,
            )
            == expected.version
        )
    finally:
        primary = sys.exception()
        try:
            await browser.call(
                "Network.emulateNetworkConditions",
                {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
                session=session,
            )
        except BaseException as secondary:
            if primary is not None and primary is not secondary:
                raise primary from secondary
            raise
    await browser.until(
        "navigator.onLine && !" + panel + ".querySelector('button[type=submit]').disabled",
        session,
    )
    assert tuple(browser.requests.count(route) for route in routes) == counts
    for route in routes:
        assert (route, 200) in browser.responses
        assert browser.headers[route]["cache-control"] == "no-store"
    await browser.observe("window.location.hash='accounts'", session)
    await browser.until(
        "document.querySelector('.account-panel .account-form') && "
        "document.documentElement.lang==='ar' && document.documentElement.dir==='rtl'",
        session,
    )
    assert tuple(browser.requests.count(route) for route in routes) == counts


async def _read(browser: CDP, session: str) -> None:
    await browser.click(_READ, session)
    await browser.until("document.querySelector('.account-panel tbody tr')", session)


def _recovery_sequence(writer: WriterThread, event_id: str) -> int:
    def read(connection: WriterConnection) -> int:
        rows = connection.query("SELECT seq FROM event_outbox WHERE event_id=?", (event_id,))
        assert len(rows) == 1
        assert type(rows[0][0]) is int
        return rows[0][0]

    return writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def _recovery_body(browser: ObservedCDP, session: str) -> dict[str, Any]:
    # Observe the actual browser response, never replace its fetch or payload.
    requests = [key for key, route in browser.request_paths.items() if route == _RECOVERY]
    assert requests
    reply = await browser.call(
        "Network.getResponseBody", {"requestId": requests[-1]}, session=session
    )
    body = (
        base64.b64decode(reply["body"], validate=True)
        if reply["base64Encoded"]
        else reply["body"].encode("utf-8")
    )
    value = json.loads(body)
    assert value["projection"] == "private-recovery/v2"
    assert value["data"]["verb"] == "recovery.observations"
    assert value["data"]["book"] == "PAPER"
    return cast("dict[str, Any]", value["data"])


async def _recovery_limit(browser: CDP, session: str, limit: int) -> None:
    await browser.observe(
        "(()=>{const e=document.querySelector("
        "'.learning-panel:has(input[type=number]) input[type=number]');"
        "Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,"
        + json.dumps(str(limit))
        + ");e.dispatchEvent(new Event('input',{bubbles:true}));return true})()",
        session,
    )


async def _recovery_ui(  # noqa: PLR0915 -- One original source/cut/navigation/offline sequence in the existing browser case.
    browser: ObservedCDP, session: str, writer: WriterThread
) -> None:
    identity = (
        "تعافٍ \x7f\u202e<img src='https://p17.invalid/recovery' onerror='window.__recovery_xss=1'>"
    )
    first, second = _publish(writer, identity), _publish(writer, identity)
    first_seq = _recovery_sequence(writer, first[1][0])
    second_seq = _recovery_sequence(writer, second[1][0])
    await browser.observe("window.location.hash='system'", session)
    await browser.until(
        "document.querySelector('.learning-panel:has(input[type=number]) input[type=number]')",
        session,
    )
    await _recovery_limit(browser, session, 1)
    await browser.click(
        ".learning-panel:has(input[type=number]) .table-controls button:first-of-type", session
    )
    await browser.until(
        "document.querySelector('.learning-run h3 bdi')?.textContent==="
        + json.dumps(str(first_seq)),
        session,
    )
    initial = await _recovery_body(browser, session)
    assert len(initial["rows"]) == 1
    assert initial["next_cursor"] is not None
    assert initial["rows"][0]["event_id"] == first[1][0]
    assert initial["rows"][0]["observation"]["recovery_id"] == identity
    assert initial["rows"][0]["observation"]["power"] is None
    assert initial["rows"][0]["observation"]["outage"] is None
    assert await browser.observe(
        "document.querySelector('.learning-run .learning-summary dd bdi').textContent==="
        + json.dumps(_expected_text(identity)),
        session,
    )
    assert await browser.observe(
        "!window.__recovery_xss && !document.querySelector("
        "'.learning-panel:has(input[type=number]) img,"
        ".learning-panel:has(input[type=number]) script,"
        ".learning-panel:has(input[type=number]) iframe')",
        session,
    )

    third = _publish(writer, "new publication after the retained cut")
    third_seq = _recovery_sequence(writer, third[1][0])
    after_publish = _census(writer)
    await _recovery_limit(browser, session, 2)
    await browser.click(
        ".learning-panel:has(input[type=number]) .pagination button:last-child", session
    )
    await browser.until(
        "document.querySelector('.learning-run h3 bdi')?.textContent==="
        + json.dumps(str(second_seq)),
        session,
    )
    continued = await _recovery_body(browser, session)
    assert continued["cut"] == initial["cut"]
    assert continued["query"]["cursor"] == initial["next_cursor"]
    assert continued["query"]["limit"] == 2
    assert [row["event_id"] for row in continued["rows"]] == [second[1][0]]
    assert continued["next_cursor"] is None
    requests_before_previous = browser.requests.count(_RECOVERY)
    await browser.click(
        ".learning-panel:has(input[type=number]) .pagination button:first-child", session
    )
    await browser.until(
        "document.querySelector('.learning-run h3 bdi')?.textContent==="
        + json.dumps(str(first_seq)),
        session,
    )
    assert browser.requests.count(_RECOVERY) == requests_before_previous
    await browser.click(
        ".learning-panel:has(input[type=number]) .table-controls button:nth-of-type(2)", session
    )
    await browser.until(
        "document.querySelector('.learning-panel:has(input[type=number])').textContent.includes("
        + json.dumps(after_publish[0].row_hash)
        + ")",
        session,
    )
    fresh = await _recovery_body(browser, session)
    assert fresh["cut"]["row_hash"] == after_publish[0].row_hash
    assert fresh["cut"]["outbox_sequence"] == third_seq
    assert fresh["cut"] != initial["cut"]
    await browser.click(
        ".learning-panel:has(input[type=number]) .pagination button:last-child", session
    )
    await browser.until("document.querySelectorAll('.learning-run').length===2", session)
    latest = await _recovery_body(browser, session)
    assert latest["cut"] == fresh["cut"]
    assert [row["event_id"] for row in latest["rows"]] == [second[1][0], third[1][0]]
    assert _census(writer) == after_publish
    request_count = browser.requests.count(_RECOVERY)
    await browser.call(
        "Network.emulateNetworkConditions",
        {"offline": True, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
        session=session,
    )
    await browser.until(
        "!navigator.onLine && document.querySelector("
        "'.learning-panel:has(input[type=number]) p.account-unknown')",
        session,
    )
    assert await browser.observe("document.querySelectorAll('.learning-run').length===2", session)
    await browser.call(
        "Network.emulateNetworkConditions",
        {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
        session=session,
    )
    await browser.until(
        "navigator.onLine && !document.querySelector("
        "'.learning-panel:has(input[type=number]) .table-controls button').disabled",
        session,
    )
    assert browser.requests.count(_RECOVERY) == request_count
    assert (_RECOVERY, 200) in browser.responses
    await browser.observe("window.location.hash='accounts'", session)
    await browser.until("document.querySelector('.account-panel .account-form')", session)


async def _balances_and_expiry(browser: ObservedCDP, session: str, writer: WriterThread) -> int:
    as_of = writer.clock.now_utc_ns()
    await _read(browser, session)
    assert await browser.observe(
        "document.querySelector('.account-panel').textContent.includes('5.123456789012345678')",
        session,
    )
    assert await browser.observe(
        (
            "[...document.querySelectorAll('.account-panel tbody tr')]."
            "every(r=>!r.classList.contains('current-stale'))"
        ),
        session,
    )
    await browser.advance(session, _FIRST_BOUNDARY_MS)
    await browser.until(
        (
            "[...document.querySelectorAll('.account-panel tbody tr')]."
            "filter(r=>r.classList.contains('current-stale')).length==="
            "1"
        ),
        session,
    )
    await browser.advance(session, _SECOND_BOUNDARY_MS - _FIRST_BOUNDARY_MS)
    # With ageGeneration removed from the effect deps this cannot complete at
    # 500ms: the genuine parent label interval is still paused until 1000ms.
    await browser.until(
        (
            "[...document.querySelectorAll('.account-panel tbody tr')]."
            "every(r=>r.classList.contains('current-stale'))"
        ),
        session,
    )
    source_clock = writer.clock
    assert isinstance(source_clock, ManualClock)
    source_clock.advance_ns(_SECOND_BOUNDARY_MS * NS_PER_MS)
    return as_of


async def _localization(browser: ObservedCDP, session: str, as_of_ns: int) -> None:
    # Compare the real rendered date with Intl, including any trusted direction marks.
    date = str(as_of_ns // NS_PER_MS)
    assert await browser.observe(
        (
            "document.querySelector('.account-metadata bdi').textConten"
            "t === new Intl.DateTimeFormat('ar-SA-u-nu-latn-ca-gregory'"
            ",{timeZone:'Asia/Riyadh',dateStyle:'medium',timeStyle:'med"
            "ium'}).format(new Date("
        )
        + date
        + "))",
        session,
    )
    await browser.call(
        "Emulation.setDeviceMetricsOverride",
        {"width": 375, "height": 812, "deviceScaleFactor": 1, "mobile": True},
        session=session,
    )
    assert await browser.observe("document.documentElement.dir==='rtl'", session)
    assert await browser.observe("document.documentElement.scrollWidth<=innerWidth", session)
    await browser.click('.top-actions button[lang="en"]', session)
    await browser.until(
        "document.documentElement.lang==='en' && document.documentElement.dir==='ltr'", session
    )
    await browser.call(
        "Emulation.setDeviceMetricsOverride",
        {
            "width": 375,
            "height": 812,
            "deviceScaleFactor": 1,
            "mobile": True,
        },
        session=session,
    )
    assert await browser.observe("document.documentElement.scrollWidth<=innerWidth", session)
    assert await browser.observe(
        "document.querySelector('.account-panel .table-scroll').tabIndex===0", session
    )
    await browser.call(
        "Emulation.setDeviceMetricsOverride",
        {
            "width": 1280,
            "height": 1000,
            "deviceScaleFactor": 1,
            "mobile": False,
        },
        session=session,
    )


async def _date(browser: CDP, session: str, index: int, value: str) -> None:
    # Native DOM form input only: no React callback/hook or financial reply is replaced.
    await browser.observe(
        "(()=>{const e=document.querySelectorAll('.account-form input[type=date]')["
        + str(index)
        + "]; Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,"
        + json.dumps(value)
        + (
            "); e.dispatchEvent(new Event('input',{bubbles:true})); e.d"
            "ispatchEvent(new Event('change',{bubbles:true})); return e"
            ".value})()"
        ),
        session,
    )


async def _events_tab(browser: CDP, session: str, index: int, writer: WriterThread) -> None:
    await browser.click(f".account-tabs button:nth-child({index})", session)
    current = writer.clock.now_utc_ns() // NS_PER_MS
    import datetime  # noqa: PLC0415 -- Pure fixture formatting, no host clock.

    day = datetime.datetime.fromtimestamp(current / 1000, datetime.UTC).date()
    await _date(browser, session, 0, day.isoformat())
    await _date(browser, session, 1, (day + datetime.timedelta(days=1)).isoformat())


async def _income_corpus(
    browser: ObservedCDP, session: str, writer: WriterThread, cases: tuple[CorpusRow, ...]
) -> None:
    await _events_tab(browser, session, 2, writer)
    await _read(browser, session)
    observed: dict[str, str] = {}
    assert len(cases) == _DOM_CORPUS_COUNT
    pages = (len(cases) + _PAGE_SIZE - 1) // _PAGE_SIZE
    for index in range(pages):
        rows = await browser.observe(
            (
                "[...document.querySelectorAll('.account-panel tbody tr')]."
                "map(r=>{const f=[...r.querySelectorAll('.account-fields dl"
                ">div')].find(d=>d.querySelector('dt').textContent==='trans"
                "action id'); return [r.children[2].textContent,f.querySele"
                "ctor('dd').textContent,f.querySelector('dd').children.leng"
                "th,f.querySelector('dd bdi').childElementCount]})"
            ),
            session,
        )
        assert isinstance(rows, list)
        for identity, shown, children, nested in rows:
            assert children == 1, "untrusted source created parser elements"
            assert nested == 0, "untrusted source created nested parser elements"
            assert identity not in observed
            observed[identity] = shown
        if index + 1 < pages:
            await browser.click(".account-panel .pagination button:last-child", session)
            await browser.until(
                (
                    "document.querySelector('.account-panel tbody tr') && docum"
                    "ent.querySelector('.account-panel .pagination span bdi').t"
                    "extContent==="
                )
                + json.dumps(str(index + 2)),
                session,
            )
    assert observed == {"P3_" + item.identity: _expected_text(item.text) for item in cases}
    assert len(observed) == _DOM_CORPUS_COUNT
    assert not {"P3_" + identity for identity in _NATIVE_REFUSAL_IDS} & observed.keys()
    assert not browser.external


async def _fills_orders(browser: ObservedCDP, session: str) -> None:
    await browser.click(".account-tabs button:nth-child(3)", session)
    # Date inputs are retained; the genuine form selects the same UTC interval.
    await _read(browser, session)
    assert await browser.observe(
        "document.querySelectorAll('.account-panel tbody tr').length===64", session
    )
    assert await browser.observe(
        (
            "document.querySelector('.account-panel').textContent.inclu"
            "des('-0.125') && document.querySelector('.account-panel')."
            "textContent.includes('BNB')"
        ),
        session,
    )
    await browser.click(".account-panel .pagination button:last-child", session)
    await browser.until("document.querySelectorAll('.account-panel tbody tr').length===1", session)
    await browser.click(".account-tabs button:nth-child(4)", session)
    await _read(browser, session)
    assert await browser.observe(
        (
            "document.querySelector('.account-panel').textContent.inclu"
            "des('CREATED') && document.querySelector('.account-panel')"
            ".textContent.includes('Unknown')"
        ),
        session,
    )


async def _cancel_read(browser: ObservedCDP, session: str, patch: pytest.MonkeyPatch) -> None:
    entered, release, finished = Event(), Event(), Event()
    original, original_work = AuditLog.verify_new, ReaderThread._work

    def held(audit: AuditLog) -> AuditHead:
        entered.set()
        assert release.wait(WAIT), "owned genuine audit read barrier expired"
        return original(audit)

    def observed_work(
        reader_owner: ReaderThread,
        operation: Callable[[ReaderConnection, Callable[[], None]], object],
        deadline_ns: int,
        cancelled: Event,
        admitted_mono_ns: int,
    ) -> tuple[object, Callable[[], None]]:
        try:
            return original_work(reader_owner, operation, deadline_ns, cancelled, admitted_mono_ns)
        finally:
            # The original _work has completed its snapshot/Store closure and
            # outer admission-release finally before this passive witness fires.
            finished.set()

    with patch.context() as leaf:
        leaf.setattr(AuditLog, "verify_new", held)
        leaf.setattr(ReaderThread, "_work", observed_work)
        try:
            await browser.click(".account-tabs button:first-child", session)
            await browser.click(_READ, session)
            assert await asyncio.to_thread(entered.wait, WAIT)
            browser.cancelled.clear()
            await browser.click(".account-tabs button:nth-child(4)", session)
            async with asyncio.timeout(WAIT):
                await browser.cancelled.wait()
            assert await browser.observe(
                "document.querySelectorAll('.account-panel tbody tr').length===0", session
            )
        finally:
            release.set()
            if entered.is_set():
                assert await asyncio.to_thread(finished.wait, WAIT)
    await _read(browser, session)
    assert await browser.observe(
        "document.querySelector('.account-panel').textContent.includes('CREATED')", session
    )


async def _offline_and_revoke(browser: ObservedCDP, session: str, value: HTTPData) -> None:
    before = await browser.observe(
        "document.querySelector('.account-panel tbody .observation bdi').textContent", session
    )
    await browser.call(
        "Network.emulateNetworkConditions",
        {"offline": True, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
        session=session,
    )
    await browser.until(
        "!navigator.onLine && document.querySelector('.account-form button').disabled", session
    )
    assert await browser.observe(
        "document.querySelector('.account-panel').textContent.includes('Unknown age')", session
    )
    await browser.call(
        "Network.emulateNetworkConditions",
        {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
        session=session,
    )
    await browser.until(
        "navigator.onLine && !document.querySelector('.account-form button').disabled", session
    )
    assert (
        await browser.observe(
            "document.querySelector('.account-panel tbody .observation bdi').textContent", session
        )
        == before
    )
    records = value.custody.records()
    assert len(records) == 1
    assert value.custody.revoke(records[0].token_digest)
    await browser.click(_READ, session)
    await browser.until(
        "document.querySelector('.account-panel').textContent.includes('Pair this device')", session
    )
    assert await browser.observe(
        "document.querySelectorAll('.account-panel tbody tr').length===0", session
    )


def _source_observations(browser: ObservedCDP) -> None:
    assert not browser.external
    assert browser.exception_count == 0
    assert any(len(token) > 4096 for token in browser.cursor_tokens)
    for route in ("balances", "income", "fills", "orders"):
        assert (f"/api/v2/account/{route}", 200) in browser.responses


async def _close(
    server: uvicorn.Server | None, listener: socket.socket, portal: app._Runtime
) -> None:
    failures = []
    try:
        if server is not None:
            async with asyncio.timeout(WAIT):
                await server.shutdown(sockets=[listener])
    except BaseException as error:  # noqa: BLE001 -- Every original owner still retires.
        failures.append(error)
    try:
        listener.close()
    except BaseException as error:  # noqa: BLE001 -- Portal retirement still runs.
        failures.append(error)
    try:
        async with asyncio.timeout(WAIT):
            await portal.close()
    except BaseException as error:  # noqa: BLE001 -- Preserve original cleanup errors.
        failures.append(error)
    if failures:
        raise BaseExceptionGroup("P17 browser resource cleanup", failures)
