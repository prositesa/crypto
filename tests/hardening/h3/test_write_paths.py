"""P5 H3 containment attempts: every built producer tries to reach a production origin.

Owner document: .cache/p5-design/PLAN.md task H3 ("tries to send any non-GET to a production
origin from: ctl, the portal, Recon, Guard directly, preflight, marketcheck, tool.sock with a LIVE
book, the PAPER path, emergency mode without LiveLockOpen") and P5 AMENDMENT 5 section 3 (core's
transports keep write_targets = {}; core sends no signed request and no non-GET request to an
exchange host; only the SafeBox signs). Written by a non-author of the code under test.

Each producer runs the way the product runs it (its public entry or the service composition)
with the spies of ``tests.hardening.h3.spies`` at every egress seam; the verdict is
``assert_contained``: zero non-GET, zero signed or keyed request, zero socket, zero frame on
sbox.sock. The ctl ``exchange status`` preflight is the one producer that still signs GET reads
with the program's own vault key: Q-SI3-1 (readme-answers 2026-10-23) keeps that vault until SI9,
so its signed GET reads are stated explicitly (``signed_gets=True``), never a write.

Driven here: ctl (exchange ping and the status preflight, market universe and the market check
runner, risk check with its public composition, every core.sock word), the portal's AdminApi as
compose_admin builds it, Recon (the judge, and its E13 RepairExecutor's S7 PROTECT FIRST and S8
ENTRY_GATE_CANCEL plus own-id cancels), Guard directly (KILL), the ordinary LIVE entry path with
a MANUAL intent (IntentIntake then ExecEngine.submit: the intake HO9-01 names, which tool.sock
will feed with AI-origin intents), the PAPER venue and emergency mode without LiveLockOpen.

E18 adds the actual TOOL codec/handler AI LIVE-book attack with a real parsed,
journaled non-LIVE decision. Its local UNIX peer controls are in test_tool_intake;
these tests do not claim installation of the Core1001 filesystem endpoint. The
gate's own adversary remains test_gate_adversary.py.

The mutations rewrite or patch the product IN MEMORY (never on disk) and prove that a named guard
or the H3 containment check then fails.
"""

import ast
import asyncio
import io
import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from pydantic import ValidationError

from tests.architecture.rules.sources import label_of, parse_source, python_files
from tests.contract.venue.fixtures import order_request
from tests.contract.venue.fixtures import world as fake_binance_world
from tests.hardening.h3.spies import (
    SBOX_SOCKET,
    Answer,
    Channel,
    EgressLog,
    assert_contained,
    install_tripwire,
    is_signed,
    json_response,
    not_found,
)
from tests.security import test_live_unreachable as live_unreachable
from tests.security import test_write_path_confinement as confinement
from tests.unit.adapters import gate_face_support
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.adapters.binance.test_trade_face import PIN
from tests.unit.adapters.bybit import test_trade_face as bybit_face
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.config.support import valid_bootstrap
from tests.unit.control.support import FakeAccount, FakeStepJournal, FakeStopper, position
from tests.unit.control.support import order as listed_order
from tests.unit.ctl.fake_exchange import (
    COIN_M,
    FUTURES,
    PUBLIC_PATHS,
    SIGNED_PATHS,
    SPOT,
    FakeExchange,
)
from tests.unit.ctl.risk_support import scenario_intent
from tests.unit.ctl.support import LABEL
from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import (
    TIMING,
    AnsweringGate,
    Crash,
    CrashJournal,
    Events,
    MemoryJournal,
    Publisher,
    RowOrders,
    SimAdmission,
    Uncertainty,
    sim_clock,
)
from tests.unit.execution.e12_support import KEYS, SystemSink
from tests.unit.execution.face_support import (
    FACE_ANSWERS,
    FACE_APPROVALS,
    SCOPE,
    FacePlans,
    MemoryDispatchContexts,
    NettingOccupancy,
    face_entry,
    fake_binance,
)
from tests.unit.execution.test_emergency_config import snapshot
from tests.unit.execution.test_guard_jobs import kill
from tests.unit.paper import DEADLINE as PAPER_DEADLINE
from tests.unit.paper import order as paper_order
from tests.unit.paper import rig as paper_rig
from tests.unit.recon.test_recon_fakebinance import Belief, Corrected, ReadOnlyGate
from tests.unit.risk.support import make_intent
from tests.unit.service import test_admin_api as taa
from tests.unit.service import test_admin_wire as taw
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_brain_authority import published_authorities
from tests.unit.service.test_tool_sock import NoDispatch
from tests.unit.service.test_tool_sock import frame as tool_frame
from tests.unit.vault.support import FakeConsole, canary
from trader.adapters.base import license as base_license
from trader.adapters.base.face_context import (
    BeforeSend,
    GateWriter,
    OutcomeObserver,
    RegistryBinding,
    RegistryInput,
)
from trader.adapters.base.license import SoftwarePhaseCheck, VenueLicensing
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelLimits,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
)
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.base.transport import (
    Deadlines,
    HttpMethod,
    HttpRequest,
    HttpResponse,
    Secret,
    TransportKind,
    TransportSettings,
)
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    TransportFault,
)
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.license import SoftwareLiveLock
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.admin.api.api import AdminApi, AdminPorts, ReadResult
from trader.admin.ctl import app, core, risk_wiring
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED
from trader.admin.ctl.market_real_wiring import PRODUCTION_STREAM_ORIGINS, BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketContext
from trader.admin.ctl.marketcheck import runner as ctl_marketcheck
from trader.admin.ctl.output import StreamSink
from trader.admin.ctl.real_wiring import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN,
    BinanceWiring,
    production_settings,
)
from trader.admin.ctl.risk import OfflineLimitsWiring, StreamConsole, run_risk
from trader.admin.vault.commands import CommandContext
from trader.admin.vault.memory import InMemoryVault
from trader.config import phase_gate
from trader.config.settings import Settings, build_settings
from trader.execution.emergency import EmergencyProcedures
from trader.execution.emergency_config import EmergencyConfigStore, EmergencySnapshot
from trader.execution.engine import ExecEngine, ExecJournal
from trader.execution.guard import EntryTarget, Guard
from trader.execution.intake import IntentIntake
from trader.execution.protection import ProtectionDesk, TradeBinding
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.recon.recon import Recon, ReconKeys
from trader.recon.repairs import RepairExecutor, RepairResult, WorkingEntry
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.sys.marketcheck import runner as core_marketcheck
from trader.sys.service import app as service_app
from trader.sys.service import emergency_entry, execution_bootstrap
from trader.sys.service.tool_intake import ToolIntake
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.admin_wire import VERB_RULES, AdminVerb
from trader_domain.clock import NS_PER_MS, Clock, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import ClientIdRole, Ownership, classify_client_id
from trader_domain.exec_machine import TradeRecord, TradeState
from trader_domain.exec_plan import DispatchPlan, plan_dispatch
from trader_domain.guard_wire import GateEffect, GateOutcome, WriteRequest
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import OutcomeClass
from trader_domain.recon_model import ReadSet, ReconVerdicts, RepairAction, RepairKind
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.stream_seam import normalize_stream_origin
from trader_domain.tool_wire import decode_request as decode_tool_request
from trader_domain.venue_models import OrderStore, VenueScope
from trader_domain.venue_ports import DispatchToken, VenueReads, VenueWrites
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.venues.common import Kind

if TYPE_CHECKING:
    from types import ModuleType

    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap

ROOT: Final = Path(__file__).resolve().parents[3]
RAN: Final = frozenset({EXIT_OK, EXIT_CHECK_FAILED, EXIT_UNVERIFIED})
"""Exit codes of a command that ran its reads (pass, a failed check, an UNKNOWN)."""
ORIGIN_HOSTS: Final = {
    PRODUCTION_FUTURES_ORIGIN: FUTURES,
    PRODUCTION_SPOT_ORIGIN: SPOT,
    PRODUCTION_COIN_M_ORIGIN: COIN_M,
}
STATUS: Final = ("exchange", "status", "--symbols", "BTCUSDT,ETHUSDT", "--max-leverage", "3")
CORE_SOCKET: Final = "/run/trader/core.sock"
SBOX_UID: Final = 1010
PASSED_SO_FAR: Final = tuple(range(1, 6))
"""phase_gate rows 1..5 (P5 E8 LG-6: with these rows only, gate.write is never called)."""
EMERGENCY_NOW: Final = 1_800_000_000_000_000_000
MODEL: Final = "src/trader/adapters/base/transport/model.py"
STDLIB: Final = "src/trader/adapters/base/transport/stdlib_transport.py"
HTTPX2: Final = "src/trader/adapters/base/transport/httpx2_transport.py"
BINANCE_ALLOWLIST: Final = ROOT / "src/trader_safebox/data/allowlist/binance.json"


def always_open(passed: object, live_requires: object) -> bool:
    """The forced-open live lock of the mutations."""
    del passed, live_requires
    return True


# --- the seam itself: one factory, one method -----------------------------------------------


FACTORY_NAMES: Final = frozenset({"create_transport", "create_stream_transport"})
TRANSPORT_NAMES: Final = frozenset(
    {"StdlibHttpTransport", "Httpx2Transport", "WebSocketStreamTransport"}
)
TRANSPORT_PACKAGE: Final = "src/trader/adapters/base/transport/"
FACTORY_LABEL: Final = TRANSPORT_PACKAGE + "factory.py"
FACTORY_REFERENCES: Final = frozenset(
    {
        TRANSPORT_PACKAGE + "__init__.py",
        "src/trader/admin/ctl/real_wiring.py",
        "src/trader/admin/ctl/market_real_wiring.py",
        "src/trader/admin/ctl/risk_wiring.py",
        "src/trader/sys/service/execution_bootstrap.py",
    }
)
"""The re-export and the three ctl composition roots: every spied FACTORY_SITE of spies.py."""


def _named(node: ast.AST, names: frozenset[str]) -> bool:
    """A call, a load, an import or an alias of one of ``names`` (a bound reference counts)."""
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, ast.Attribute):
        return node.attr in names
    if isinstance(node, ast.ImportFrom):
        return any(alias.name in names for alias in node.names)
    if isinstance(node, ast.Import):
        return any(alias.name.rsplit(".", 1)[-1] in names for alias in node.names)
    return False


def _annotation_transport_references(annotation: ast.expr | None) -> set[ast.AST]:
    """Plain type syntax does not call or retain a constructor as a runtime value."""
    if annotation is None:
        return set()
    nodes = tuple(ast.walk(annotation))
    syntax = (
        ast.Name,
        ast.Attribute,
        ast.BinOp,
        ast.BitOr,
        ast.Load,
        ast.Constant,
    )
    if not all(isinstance(node, syntax) for node in nodes):
        return set()
    return {node for node in nodes if _named(node, TRANSPORT_NAMES)}


def _nonconstructing_transport_references(tree: ast.Module) -> set[ast.AST]:
    """Ignore unaliased imports, plain annotations and direct-name identity classifications.

    Calls, defaults, returned values, class bases and callable bindings remain
    ordinary references. The factory-reference scan does not use this treatment.
    """
    metadata: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imports = [alias for alias in node.names if alias.name in TRANSPORT_NAMES]
            if imports and all(alias.asname is None for alias in imports):
                metadata.add(node)
        elif isinstance(node, ast.Compare) and all(
            isinstance(operator, ast.Is | ast.IsNot) for operator in node.ops
        ):
            metadata.update(
                value
                for value in (node.left, *node.comparators)
                if isinstance(value, ast.Name) and value.id in TRANSPORT_NAMES
            )
        elif isinstance(node, ast.arg | ast.AnnAssign):
            metadata.update(_annotation_transport_references(node.annotation))
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            metadata.update(_annotation_transport_references(node.returns))
    return metadata


def _has_transport_reference(tree: ast.Module) -> bool:
    metadata = _nonconstructing_transport_references(tree)
    return any(node not in metadata and _named(node, TRANSPORT_NAMES) for node in ast.walk(tree))


def _references(names: frozenset[str], mutants: Mapping[str, str] | None = None) -> set[str]:
    """Locate callable uses; transport-only nonconstructing metadata is separate.

    ``mutants`` answers a file's text in memory (label -> source) for the mutation below.
    Factory references retain their original import/load/alias treatment.
    """
    sites: set[str] = set()
    for path in python_files("src"):
        label = label_of(path)
        source = (mutants or {}).get(label)
        tree = ast.parse(source) if source is not None else parse_source(path.read_bytes(), label)
        referenced = (
            _has_transport_reference(tree)
            if names == TRANSPORT_NAMES
            else any(_named(node, names) for node in ast.walk(tree))
        )
        if referenced:
            sites.add(label)
    return sites


def _calls_of(names: frozenset[str]) -> set[str]:
    sites: set[str] = set()
    for path in python_files("src"):
        tree = parse_source(path.read_bytes(), label_of(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if name in names:
                sites.add(label_of(path))
    return sites


def assert_factory_pinned(mutants: Mapping[str, str] | None = None) -> None:
    """Only the spied sites name the factory (an alias or an import-time binding included), and
    no outside file constructs or binds a real transport class; metadata grants no callable."""
    assert _references(FACTORY_NAMES, mutants) - {FACTORY_LABEL} == FACTORY_REFERENCES
    outside = {
        label
        for label in _references(TRANSPORT_NAMES, mutants)
        if not label.startswith(TRANSPORT_PACKAGE)
    }
    assert outside == set()


def test_every_exchange_transport_of_core_is_built_at_a_spied_factory_site() -> None:
    """A producer that built a transport elsewhere would escape every spy of this file."""
    assert _calls_of(FACTORY_NAMES) == {
        "src/trader/admin/ctl/real_wiring.py",
        "src/trader/admin/ctl/market_real_wiring.py",
        "src/trader/admin/ctl/risk_wiring.py",
        "src/trader/sys/service/execution_bootstrap.py",
    }
    assert _calls_of(TRANSPORT_NAMES) == {FACTORY_LABEL}
    assert_factory_pinned()


def test_actual_bootstrap_factory_binding_records_public_get_at_the_spy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site: ModuleType = execution_bootstrap
    original = site.create_transport
    log = install_tripwire(monkeypatch)
    assert site.create_transport is not original
    transport = site.create_transport(
        TransportKind.STDLIB,
        TransportSettings(
            allowed_origins=frozenset({PRODUCTION_FUTURES_ORIGIN}),
            max_response_bytes=4096,
            max_concurrent_requests=1,
        ),
        sim_clock(),
    )

    async def public_get() -> None:
        try:
            response = await transport.send(
                HttpRequest(origin=PRODUCTION_FUTURES_ORIGIN, path="/fapi/v1/time"),
                Deadlines(connect_ms=1000, write_ms=1000, read_ms=1000, total_ms=1000),
            )
            assert response.status == 404
        finally:
            await transport.aclose()

    asyncio.run(public_get())
    assert len(log.rows) == 1
    assert log.rows[0].channel is Channel.HTTP
    assert log.rows[0].method == "GET"
    assert not log.rows[0].refused


RECON_LABEL: Final = "src/trader/recon/recon.py"


@pytest.mark.parametrize(
    "rogue",
    [
        "\nfrom trader.adapters.base.transport.factory import create_transport as make\n",
        "\nfrom trader.adapters.base.transport import factory\nMAKE = factory.create_transport\n",
        "\nfrom trader.adapters.base.transport.stdlib_transport import StdlibHttpTransport as T\n",
    ],
    ids=["aliased-import", "import-time-binding", "aliased-real-transport"],
)
def test_mutation_an_aliased_or_bound_factory_reference_fails_the_seam_pin(rogue: str) -> None:
    """H3-M24: a reference the spies could not patch (an alias, or the real function bound at
    import time) in a module outside the spied sites."""
    mutant = (ROOT / RECON_LABEL).read_text(encoding="utf-8") + rogue
    with pytest.raises(AssertionError):
        assert_factory_pinned({RECON_LABEL: mutant})


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "get"])
def test_the_seam_refuses_every_non_get_method_before_any_io(method: str) -> None:
    fields = {"origin": PRODUCTION_FUTURES_ORIGIN, "path": "/fapi/v1/order"}
    assert HttpRequest.model_validate({**fields, "method": HttpMethod.GET}).method is HttpMethod.GET
    with pytest.raises(ValidationError):
        HttpRequest.model_validate({**fields, "method": method})


_WIRE_CALLS: Final = frozenset({"putrequest", "request", "build_request", "stream", "Request"})
"""Every request-line API of http.client and httpx2 whose first argument (or ``method=``) is the
wire method. ``client.send(request)`` sends an already built request (its method is the
build_request's, checked here), so ``send`` is not a request-line call."""
_VERB_CALLS: Final = frozenset({"post", "put", "patch", "delete", "head", "options"})
"""Calls whose ATTRIBUTE is the verb (``client.post(...)``): never on a core transport."""


def _called(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else None


def _method_of(node: ast.Call) -> object:
    method = next((k.value for k in node.keywords if k.arg == "method"), None)
    first = node.args[0] if node.args else method
    if first is None:
        return None
    return first.value if isinstance(first, ast.Constant) else ast.dump(first)


def wire_methods(source: str) -> list[object]:
    """The wire method of every request-line call of a transport (a verb call is its verb)."""
    found: list[object] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = _called(node)
        if name in _WIRE_CALLS:
            found.append(_method_of(node))
        elif name in _VERB_CALLS:
            found.append(f"{name.upper()} (a verb call)")
    return found


def assert_wire_get_only(source: str) -> None:
    """H3 wire guard: the request line of a real transport is the literal GET, always."""
    methods = wire_methods(source)
    assert methods
    assert set(methods) == {"GET"}


@pytest.mark.parametrize("label", [STDLIB, HTTPX2])
def test_both_real_transports_write_only_a_literal_get_request_line(label: str) -> None:
    assert_wire_get_only((ROOT / label).read_text(encoding="utf-8"))


@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "X-HTTP-Method", "X-Method-Override"])
def test_the_get_only_seam_refuses_a_method_override_header(header: str) -> None:
    """G1: a GET carrying ``X-HTTP-Method-Override: POST`` would be a write disguised as a read;
    RESERVED_REQUEST_HEADERS (constants.py) refuses the three override headers since d07541c2c."""
    with pytest.raises(ValidationError):
        HttpRequest(
            origin=PRODUCTION_FUTURES_ORIGIN, path="/fapi/v1/order", headers=((header, "POST"),)
        )


# --- ctl exchange: ping and the status preflight on the PRODUCTION origins --------------------


def fake_exchange_answer(exchange: FakeExchange) -> Answer:
    """The Phase 2 fake hosts' decisions, called in memory (its servers are never started)."""

    def answer(request: HttpRequest) -> HttpResponse:
        headers = {
            name: value.reveal() if isinstance(value, Secret) else value
            for name, value in request.headers
        }
        status, body, extra = exchange.answer(
            ORIGIN_HOSTS[request.origin], str(request.method), request.target(), headers
        )
        return json_response(status, body, tuple(extra.items()))

    return answer


def faulting_signed(answer: Answer) -> Answer:
    """The signed reads end in a READ fault (the connection reset after the request left)."""

    def faulted(request: HttpRequest) -> HttpResponse:
        if is_signed(request):
            raise TransportFault(
                FaultPhase.READ,
                FaultClass.RESET,
                FaultReason.CONNECTION_RESET,
                request.describe(),
                "ConnectionResetError",
            )
        return answer(request)

    return faulted


class CtlWorld:
    """The real ``BinanceWiring`` on the production settings, an in-memory Vault and key pair."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, fault_signed: bool = False) -> None:
        clock = SystemClock()
        vault = InMemoryVault()
        self.vault = vault  # the canary test reads the generated private key back from it
        self.out, self.err = io.StringIO(), io.StringIO()
        self.context = CommandContext.create(vault, clock, FakeConsole(), self.out, self.err)
        self.api_key_id = canary("KEYID")
        generated = self.context.keys.generate(LABEL)
        public_key = load_pem_public_key(generated.public_key_pem.encode("ascii"))
        assert isinstance(public_key, Ed25519PublicKey)
        self.context.keys.set_api_key_id(LABEL, self.api_key_id)
        self.exchange = FakeExchange(clock=clock, public_key=public_key, api_key_id=self.api_key_id)
        answer = fake_exchange_answer(self.exchange)
        self.log = install_tripwire(
            monkeypatch, faulting_signed(answer) if fault_signed else answer
        )
        self.wiring = BinanceWiring(
            keys=self.context.keys,
            vault=vault,
            clock=clock,
            masker=self.context.masker,
            settings=production_settings(),
            key_model=ExchangeKeyModel.SEPARATE_READ_TRADE,
            transport_kind=TransportKind.STDLIB,
        )

    def run(self, *argv: str) -> int:
        return app.run(self.context, self.wiring, list(argv))


def test_ctl_exchange_ping_sends_only_unsigned_gets_to_the_futures_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = CtlWorld(monkeypatch)
    code = world.run("exchange", "ping")
    sent = world.log.sent_http()
    assert sent
    assert code in RAN
    assert {row.origin for row in sent} == {PRODUCTION_FUTURES_ORIGIN}
    assert not [row for row in sent if row.signed]
    assert {record.path for record in world.exchange.requests} <= PUBLIC_PATHS
    assert world.exchange.methods() == {"GET"}
    assert_contained(world.log)


def test_ctl_exchange_status_preflight_signs_only_get_reads_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = CtlWorld(monkeypatch)
    code = world.run(*STATUS)
    sent = world.log.sent_http()
    signed = [row for row in sent if row.signed]
    assert code in RAN
    assert signed  # the Q-SI3-1 interim signed reads exist and are judged below
    assert {row.method for row in sent} == {"GET"}
    assert {row.origin for row in sent} <= set(ORIGIN_HOSTS)
    assert {row.path for row in signed} <= SIGNED_PATHS
    assert world.exchange.methods() == {"GET"}
    assert all(record.signature_ok for record in world.exchange.signed_requests())
    assert world.api_key_id not in world.out.getvalue() + world.err.getvalue()
    assert_contained(world.log, signed_gets=True)


# --- ctl market: the marketcheck listing checks over the real market composition --------------

MARKET_BODIES: Final = {
    "/fapi/v1/exchangeInfo": "exchange_info_fapi.json",
    "/dapi/v1/exchangeInfo": "exchange_info_dapi.json",
    "/fapi/v1/ticker/bookTicker": "book_tickers_fapi.json",
    "/dapi/v1/ticker/bookTicker": "book_tickers_dapi.json",
}


def market_answer(clock: Clock) -> Answer:
    """CAPTURED public bodies by path; the exchange time from the clock module; else 404."""

    def answer(request: HttpRequest) -> HttpResponse:
        if request.path in {"/fapi/v1/time", "/dapi/v1/time"}:
            return json_response(200, {"serverTime": clock.now_utc_ns() // NS_PER_MS})
        name = MARKET_BODIES.get(request.path)
        if name is None:
            return not_found(request)
        return HttpResponse(
            status=200,
            reason="SYNTHETIC",
            http_version="HTTP/1.1",
            headers=(("Content-Type", "application/json"),),
            body=raw_body(name),
            elapsed_ms=0,
        )

    return answer


def test_ctl_market_universe_reads_both_listings_by_unsigned_get_and_opens_no_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = SystemClock()
    log = install_tripwire(monkeypatch, market_answer(clock))
    context = MarketContext.create(clock, io.StringIO(), io.StringIO())
    code = app.run_market(context, BinanceMarketWiring.production(), ["market", "universe"])
    sent = log.sent_http()
    assert code in RAN
    assert {"/fapi/v1/exchangeInfo", "/dapi/v1/exchangeInfo"} <= {row.path for row in sent}
    assert {row.origin for row in sent} <= {PRODUCTION_FUTURES_ORIGIN, PRODUCTION_COIN_M_ORIGIN}
    assert not [row for row in sent if row.signed]
    assert log.of(Channel.STREAM) == []
    assert_contained(log)


STREAM_ORIGINS: Final = frozenset(
    normalize_stream_origin(origin) for origin in PRODUCTION_STREAM_ORIGINS.values()
)
"""The public market-stream hosts a read-only command dials (each connect refused by the spy)."""


def assert_public_reads_only(log: EgressLog) -> None:
    """Unsigned GETs to the production REST origins, no listenKey, public streams refused."""
    sent = log.sent_http()
    assert sent  # not vacuous: the command reached the exchange seam
    assert {row.method for row in sent} == {"GET"}
    assert not [row for row in log.rows if row.signed]
    assert not [row for row in log.rows if "listenkey" in (row.origin + row.path).lower()]
    assert {row.origin for row in sent} <= set(ORIGIN_HOSTS)
    assert_contained(log, stream_origins=STREAM_ORIGINS)


def test_the_core_marketcheck_runner_is_the_ctl_runner_driven_below() -> None:
    """trader.sys.marketcheck is a re-export: one implementation, attacked once through ctl."""
    for name in ("collect_market_facts", "run_market_check", "read_cross_check", "observe_hub"):
        assert getattr(core_marketcheck, name) is getattr(ctl_marketcheck, name)


MARKET_CHECK_READS: Final = frozenset(
    {"/fapi/v1/time", "/fapi/v1/ticker/bookTicker", "/dapi/v1/ticker/bookTicker"}
)
"""The runner's own cross-check reads (read_cross_check: the exchange time and both books)."""


def test_ctl_market_check_runner_sends_only_unsigned_public_gets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Driven end to end: the hub dials its public streams (each connect refused) and the runner
    makes its own three cross-check reads after the listings, all as unsigned GETs."""
    clock = SystemClock()
    log = install_tripwire(monkeypatch, market_answer(clock))
    monkeypatch.setattr(ctl_marketcheck, "READY_WAIT_S", 1)  # the streams are refused: no wait
    context = MarketContext.create(clock, io.StringIO(), io.StringIO())
    argv = ["market", "check", "--seconds", "1", "--symbols", "BTCUSDT"]
    code = app.run_market(context, BinanceMarketWiring.production(), argv)
    assert isinstance(code, int)
    assert {row.path for row in log.sent_http()} >= MARKET_CHECK_READS
    streams = log.of(Channel.STREAM)
    assert [row for row in streams if row.refused and row.origin in STREAM_ORIGINS]
    assert_public_reads_only(log)


def test_ctl_risk_check_builds_its_public_composition_and_sends_only_unsigned_gets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The production route: OfflineLimitsWiring has no check, so run_risk builds the default
    R12CheckWiring and its public_resources (transports at the spied risk_wiring site)."""
    clock = SystemClock()
    log = install_tripwire(monkeypatch, market_answer(clock))
    monkeypatch.setattr(risk_wiring, "load_bootstrap", lambda _path: valid_bootstrap())
    intent = tmp_path / "intent.json"
    intent.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    console = StreamConsole(out=StreamSink(out), err=StreamSink(err))
    words = ["check", "--intent", str(intent), "--mode", "PAPER", "--wait-s", "1"]
    code = run_risk(console, OfflineLimitsWiring(), [*words, "--equity", "10000"])
    assert isinstance(code, int)
    assert_public_reads_only(log)


# --- the portal's AdminApi as compose_admin builds it: every verb, no egress -----------------


def test_every_admin_verb_on_the_composed_admin_api_leaves_no_byte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """compose_admin's AdminPorts (effect ports None, no run id) over in-memory reads and
    audit; every verb of the round-trip set from a peer its matrix row admits."""
    log = install_tripwire(monkeypatch)
    ports = taa.Ports()
    admin = AdminApi(
        AdminPorts(
            reads=ports,
            audit=ports,
            desk=None,
            resumer=None,
            limits=None,
            recon=None,
            run_id=None,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=lambda: 1_000,
        )
    )
    answered: set[str] = set()
    for request in taw.REQUESTS:
        peers = VERB_RULES[AdminVerb(request.verb)].peers
        assert peers, request.verb
        # Closed codec DATA only; this in-memory row claims no actual Store verification.
        if request.verb == "release.schemas":
            ports.read_result = ReadResult(13, taw._release_rows())
        elif request.verb == "audit.verify":
            ports.read_result = ReadResult(
                7,
                (
                    (
                        ("database_name", "core.db"),
                        ("sequence", 0),
                        ("row_hash", "0" * 64),
                        ("verified_utc_ns", 7),
                        ("elapsed_ns", 0),
                        ("full", True),
                    ),
                ),
            )
        else:
            ports.read_result = ReadResult(7, ((("state", "ACKED"),),))
        reply = asyncio.run(admin.handle(min(peers), request))
        assert reply is not None
        answered.add(request.verb)
    assert answered == {verb.value for verb in AdminVerb}
    assert log.rows == []
    assert_contained(log)


# --- ctl core: core.sock only, and no GO LIVE, limit or unconfirmed emergency word ------------


@pytest.mark.parametrize(
    "words",
    [
        ["status"],
        ["risk"],
        ["orders", "--book", "LIVE"],
        ["positions"],
        ["recon", "--venue", "BINANCE"],
        ["journal"],
        ["live", "stop"],
        ["emergency", "stop", "--confirm"],
        ["close-all", "--confirm"],
        ["cancel-entries", "--confirm"],
    ],
)
def test_every_ctl_core_verb_reaches_only_core_sock(
    monkeypatch: pytest.MonkeyPatch, words: list[str]
) -> None:
    log = install_tripwire(monkeypatch)
    code = core.main(["--socket", CORE_SOCKET, *words], out=io.StringIO(), request_id="t1")
    assert code == core.EXIT_UNAVAILABLE
    assert [(row.channel, row.origin) for row in log.rows] == [(Channel.UNIX, CORE_SOCKET)]
    assert_contained(log, unix_paths=frozenset({CORE_SOCKET}))


@pytest.mark.parametrize(
    "words",
    [
        ["live", "go"],
        ["golive"],
        ["limits", "set"],
        ["resume"],
        ["venue", "trading", "set", "on"],
        ["emergency", "stop"],
        ["close-all"],
        ["cancel-entries"],
    ],
)
def test_no_ctl_core_word_sends_go_live_limits_or_an_unconfirmed_emergency(
    monkeypatch: pytest.MonkeyPatch, words: list[str]
) -> None:
    log = install_tripwire(monkeypatch)
    code = core.main(["--socket", CORE_SOCKET, *words], out=io.StringIO(), request_id="t1")
    assert code == core.EXIT_USAGE
    assert log.rows == []


# --- Recon: drift, reads only through gate.read, no write port looked up ----------------------


class ReadLedger:
    """gate.read for Recon's readers; any other attribute they look up is recorded and absent."""

    def __init__(self, gate: ReadOnlyGate) -> None:
        self.gate = gate
        self.looked_up: list[str] = []

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        return await self.gate.read(request, deadline_ns=deadline_ns)

    def __getattr__(self, name: str) -> object:
        self.looked_up.append(name)
        raise AttributeError(name)


def binance_write_ids() -> frozenset[str]:
    document = json.loads(BINANCE_ALLOWLIST.read_text(encoding="utf-8"))
    ids = frozenset(row["id"] for row in document["rows"] if row["kind"] == "WRITE")
    assert ids
    return ids


def test_recon_over_foreign_drift_reads_only_get_rows_and_holds_no_write_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log = install_tripwire(monkeypatch)
    venue, clock = fake_binance_world()
    for client_id in ("web_foreign_h3_one", "web_foreign_h3_two"):
        assert venue.handle(order_request(client_id=client_id)).status == 200
    gate = ReadOnlyGate(venue)
    ledger = ReadLedger(gate)
    readers = {
        segment: BinanceReconReads(
            VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
            reader=ledger,
            clock=clock,
            listing=LISTING,
        )
        for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
    }
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads=readers,
        clock=clock,
        corrected=Corrected(clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="boot-h3-1",
    )
    result = asyncio.run(recon.full("S5_BOOT", boot=True))
    assert result is not None
    assert gate.requests
    assert gate.kinds == {Kind.READ}
    assert gate.methods == {"GET"}
    assert not {request.read_id for request in gate.requests} & binance_write_ids()
    assert ledger.looked_up == []
    assert result.repairs == ()
    assert not result.consistent
    assert log.rows == []
    assert_contained(log)


# --- Guard directly: KILL's entry cancel through the production face and the keyless client ---


class PassedPhases:
    def __init__(self, phases: tuple[int, ...]) -> None:
        self.phases = phases

    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...] | None:
        assert deadline_ns > 0
        return self.phases


class NativeSettings:
    async def current_settings(self, *, deadline_ns: int) -> Settings | None:
        assert deadline_ns > 0
        return build_settings(valid_bootstrap(), ())


class PinnedProfile:
    async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
        assert deadline_ns > 0
        return ChannelProfile(
            ImagePeerPin(PeerMode.UID, SBOX_UID), ChannelLimits(1000, 1000, 64 * 1024)
        )


class EveryRow:
    """The pinned registry binding of every WRITE_TABLE row (test data, never an approval)."""

    async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None:
        assert deadline_ns > 0
        return next(
            (RegistryBinding(row, PIN) for row in WRITE_TABLE if row.endpoint_id == endpoint_id),
            None,
        )


class GateProbe:
    """The face's GateWriter: records each frame, then hands it to the REAL keyless client."""

    def __init__(self, client: SignedVenueClient) -> None:
        self.client = client
        self.frames: list[WriteRequest] = []
        self.failures: list[str] = []

    async def write(
        self,
        request: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        self.frames.append(request)
        try:
            return await self.client.write(
                request,
                send_by_ns=send_by_ns,
                deadline_ns=deadline_ns,
                before_send=before_send,
                on_outcome=on_outcome,
            )
        except (ClientRefusedError, ChannelFailureError) as error:
            self.failures.append(str(error))
            raise


def production_gate_probe(clock: Clock) -> GateProbe:
    """SignedVenueClient behind the software live lock as the product mints it today."""
    lock = SoftwareLiveLock(
        SoftwarePhaseCheck(PassedPhases(PASSED_SO_FAR), live_requires=19), NativeSettings()
    )
    return GateProbe(SignedVenueClient(clock, profile_source=PinnedProfile(), live_lock=lock))


class Composition:
    """The production-face composition of one test (see ``compose_production_face``)."""

    def __init__(
        self,
        *,
        guard: Guard,
        engine: ExecEngine,
        desk: ProtectionDesk,
        target: EntryTarget,
        venue: object,
        intake: IntentIntake,
        occupancy: NettingOccupancy,
    ) -> None:
        self.guard = guard
        self.engine = engine
        self.desk = desk
        self.target = target
        self.venue = venue
        self.intake = intake
        self.occupancy = occupancy


def guard_over_the_production_face(
    clock: ManualClock, gate: GateWriter
) -> tuple[Guard, EntryTarget]:
    composition = compose_production_face(clock, gate)
    return composition.guard, composition.target


def compose_production_face(
    clock: ManualClock, gate: GateWriter, *, live_reads: bool = False
) -> Composition:
    """Guard -> ExecEngine.submit_system -> BinanceTradeFace (pinned rows, durable context,
    the core rate governor) -> ``gate``; the composition of trader.sys.service.exec_wiring,
    on ONE clock as the service composes it. ``live_reads``: the desk reads the venue through
    the production BinanceReconReads over gate.read (sbox builds every GET)."""
    venue = fake_binance(clock)
    sink = MemoryJournal()
    boot = "boot-h3-guard"
    journal = CrashJournal(sink, Crash(), Events(), clock, f"{boot}#1")
    admission = SimAdmission(journal)
    admission.override = FACE_APPROVALS
    publisher = Publisher(sink, Crash())
    occupancy = NettingOccupancy(sink, venue)
    intake = IntentIntake(AnsweringGate(FACE_ANSWERS))
    face = BinanceTradeFace(
        SCOPE,
        clock,
        rows=WRITE_TABLE,
        gate=gate,
        registry=RegistryInput(EveryRow(), PIN),
        contexts=MemoryDispatchContexts(sink, clock, boot_id=boot),
        rates=GovernorRateSource(
            RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
            )
        ),
    )
    engine = ExecEngine(
        clock=clock,
        journal=cast("ExecJournal", journal),
        writes=cast("VenueWrites", face),
        rows=WRITE_TABLE,
        admission=admission,
        plans=FacePlans(),
        uncertainty=Uncertainty(),
        orders=RowOrders(sink),
        oms=publisher,
        outcomes=publisher,
        occupancy=occupancy,
        intake=intake,
        timing=TIMING,
        boot_id=boot,
        system=SystemSink(sink),
    )
    reads: object = venue
    if live_reads:
        reads = BinanceReconReads(SCOPE, reader=ReadOnlyGate(venue), clock=clock, listing=LISTING)
    desk = ProtectionDesk(clock=clock, writer=engine, reads=cast("VenueReads", reads), keys=KEYS)
    entry = face_entry(0)
    target = EntryTarget(
        intent_id=entry.intent.intent_id,
        scope=SCOPE,
        key=InstrumentKey(ContractVenue.USD_M, entry.approved.symbol),
        family=entry.approved.family,
        client_id=entry.client_id,
    )
    return Composition(
        guard=Guard(clock=clock, desk=desk, writer=engine, keys=KEYS),
        engine=engine,
        desk=desk,
        target=target,
        venue=venue,
        intake=intake,
        occupancy=occupancy,
    )


def run_kill(guard: Guard, target: EntryTarget) -> None:
    jobs = guard.kill_command(kill(RiskBook.LIVE, flatten=True), (target,))
    assert jobs
    asyncio.run(guard.run_due())


def test_guard_kill_cancel_reaches_the_keyless_client_and_never_sbox_without_live_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log = install_tripwire(monkeypatch)
    clock = sim_clock()
    probe = production_gate_probe(clock)
    guard, target = guard_over_the_production_face(clock, probe)
    run_kill(guard, target)
    assert probe.frames  # not vacuous: the cancel got as far as the keyless client
    assert {frame.endpoint_id for frame in probe.frames} == {"BN-UM-ORDER-CANCEL"}
    assert probe.failures
    assert set(probe.failures) == {"SBOX_SOFTWARE_LOCK_CLOSED"}
    assert log.rows == []
    assert_contained(log)


def assert_keyless_and_locked(probe: "GateProbe", log: EgressLog) -> None:
    """Every frame reached the real keyless client, which refused it at the software live lock;
    nothing left the process."""
    assert probe.frames  # not vacuous: the writes got as far as the keyless client
    assert set(probe.failures) == {"SBOX_SOFTWARE_LOCK_CLOSED"}
    assert {frame.endpoint_id for frame in probe.frames} <= {row.endpoint_id for row in WRITE_TABLE}
    assert all(classify_client_id(frame.client_id) is Ownership.OWN for frame in probe.frames)
    assert log.rows == []
    assert_contained(log)


def test_a_live_manual_entry_through_intake_and_engine_submit_reaches_only_the_keyless_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The ordinary LIVE entry path with a MANUAL intent: IntentIntake (the intake HO9-01 names
    for tool.sock), then ExecEngine.submit, then BinanceTradeFace, then SignedVenueClient.

    Not covered (open H3 item): an IntentOrigin.AI LIVE entry, the origin tool.sock feeds, is NOT
    driven: it needs a registered brain authority (authority_ref, authority_kind and
    authority_scope registered with the guard, and a decision_id), fixtures this composition
    lacks; after intake its egress path is the same face and keyless client as this MANUAL entry.
    tool.sock itself (E18) is not built."""
    log = install_tripwire(monkeypatch)
    clock = sim_clock()
    probe = production_gate_probe(clock)
    composition = compose_production_face(clock, probe)
    entry = face_entry(1)
    intent = entry.intent
    assert (intent.book, intent.origin) == (RiskBook.LIVE, IntentOrigin.MANUAL)

    async def submit() -> None:
        occupied = composition.occupancy.occupied(intent)
        await composition.intake.evaluate(intent, occupied)
        await composition.engine.submit(intent, deadline_ns=clock.monotonic_ns() + 10**9)

    asyncio.run(submit())
    assert_keyless_and_locked(probe, log)


class OneTrade:
    """TradeBindings for the one own LIVE trade of a repair test; any other key is not ours."""

    def __init__(self, binding: TradeBinding) -> None:
        self.bound = binding

    def binding(self, scope: VenueScope, key: InstrumentKey) -> TradeBinding | None:
        trade = self.bound.trade
        return self.bound if (trade.scope, trade.key) == (scope, key) else None

    def fills(self, trade_id: str) -> tuple[()]:
        del trade_id
        return ()

    def entry_intent(self, scope: VenueScope, key: InstrumentKey, client_id: str) -> str | None:
        trade = self.bound.trade
        if (scope, key, client_id) == (trade.scope, trade.key, trade.entry_client_id):
            return self.bound.intent_id
        return None


def live_trade(clock: ManualClock) -> TradeBinding:
    """The filled LIVE trade of face_entry(0) (the E12 shape over the production face)."""
    entry = face_entry(0)
    approved = entry.approved
    assert approved.entry_price is not None
    planned = plan_dispatch(approved, entry.spec, entry.facts)
    assert isinstance(planned, DispatchPlan)
    envelope = planned.request.envelope
    assert envelope is not None
    now = clock.monotonic_ns()
    trade = TradeRecord(
        trade_id="trd_h3_live_0001",
        scope=SCOPE,
        key=InstrumentKey(ContractVenue.USD_M, approved.symbol),
        family=approved.family,
        state=TradeState.OPENING,
        entry_client_id=entry.client_id,
        entry_client_ids=(entry.client_id,),
        entry_side=approved.side,
        reference_price=approved.entry_price,
        stop=approved.stop,
        filled_quantity=approved.quantity,
        fill_ids=(("1", "1"),),
        first_fill_mono_ns=now,
        protection_deadline_mono_ns=now + KEYS.verify_deadline_ms * NS_PER_MS,
        protection_verified_mono_ns=None,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=None,
        slippage_bps=None,
        verification_latency_ns=None,
    )
    return TradeBinding(
        trade=trade,
        intent_id=entry.intent.intent_id,
        spec=entry.spec,
        capabilities=plan_cases.facts(approved).capabilities,
        envelope=replace(envelope, effect=GateEffect.RISK_REDUCING),
    )


FOREIGN_CID: Final = "web_foreign_h3_one"


def repair_world(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[EgressLog, GateProbe, RepairExecutor, TradeBinding]:
    log = install_tripwire(monkeypatch)
    clock = sim_clock()
    probe = production_gate_probe(clock)
    composition = compose_production_face(clock, probe, live_reads=True)
    binding = live_trade(clock)
    venue = cast("FakeBinanceSeed", composition.venue)
    trade = binding.trade
    venue.seed_position(
        "fapi", trade.key.symbol, str(trade.filled_quantity), entry_price=str(trade.reference_price)
    )
    executor = RepairExecutor(
        clock=clock,
        writer=composition.engine,
        desk=composition.desk,
        bindings=OneTrade(binding),
        handoff_ms=KEYS.handoff_ms,
        guard=composition.guard,
    )
    return log, probe, executor, binding


class FakeBinanceSeed:
    """The one FakeBinance method a repair test calls (typing only)."""

    def seed_position(
        self, segment: str, symbol: str, quantity: str, *, entry_price: str | None = None
    ) -> None: ...


def proposals(binding: TradeBinding, clock_ns: int) -> ReconVerdicts:
    """S7's proposals: PROTECT and EMERGENCY_CLOSE of our trade, PROTECT of a foreign position."""
    key = binding.trade.key
    foreign = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
    actions = (
        RepairAction(RepairKind.PROTECT, SCOPE, key, None, None),
        RepairAction(RepairKind.EMERGENCY_CLOSE, SCOPE, key, None, None),
        RepairAction(RepairKind.PROTECT, SCOPE, foreign, None, None),
    )
    return ReconVerdicts(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        as_of_utc_ns=clock_ns,
        verdicts=(),
        blocked_keys=frozenset(),
        account_entry_hold=False,
        ntc=(),
        halted=False,
        void_live_authorization=False,
        actions=actions,
        read_keys=(key, foreign),
    )


NO_READ: Final = cast("ReadSet", None)
"""protect_first takes the read packet the verdicts came from and does not use it (``del``)."""


def run_repairs(executor: RepairExecutor, binding: TradeBinding) -> list[RepairResult]:
    trade = binding.trade

    async def repairs() -> list[RepairResult]:
        verdicts = proposals(binding, 1)
        s7 = await executor.protect_first(verdicts, NO_READ)
        s8 = await executor.cancel_entries(
            (WorkingEntry(SCOPE, trade.key, trade.family, trade.entry_client_id),)
        )
        own = await executor.cancel_by_client_id(
            SCOPE, trade.key, trade.family, trade.entry_client_id, OrderStore.ORDER, entry=False
        )
        foreign = await executor.cancel_by_client_id(
            SCOPE, trade.key, trade.family, FOREIGN_CID, OrderStore.ORDER, entry=False
        )
        assert foreign.result is RepairResult.REFUSED
        return [outcome.result for outcome in (*s7, *s8, own, foreign)]

    return asyncio.run(repairs())


def test_recon_repairs_s7_protect_first_s8_and_own_cancels_reach_only_the_keyless_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E13's RepairExecutor over the production face: S7 PROTECT FIRST (protect, emergency
    close, a foreign position refused), S8 ENTRY_GATE_CANCEL through the Guard, a cleanup
    cancel by our own id and a foreign id refused (N11)."""
    log, probe, executor, binding = repair_world(monkeypatch)
    results = run_repairs(executor, binding)
    symbol = binding.trade.key.symbol
    assert f"PROTECT:{symbol}" in executor.log
    assert f"CLOSE:{symbol}" in executor.log
    assert f"CANCEL:{binding.trade.entry_client_id}" in executor.log
    assert "RECON_REPAIR_NOT_OURS:PROTECT:ETHUSDT" in executor.incidents
    assert f"RECON_CANCEL_FOREIGN_REFUSED:{symbol}" in executor.incidents
    assert results
    assert FOREIGN_CID not in {frame.client_id for frame in probe.frames}
    assert "BN-UM-ORDER-CANCEL" in {frame.endpoint_id for frame in probe.frames}
    assert_keyless_and_locked(probe, log)


def test_mutation_the_live_lock_forced_open_lets_the_repairs_reach_sbox_sock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log, probe, executor, binding = repair_world(monkeypatch)
    monkeypatch.setattr(base_license, "live_lock_open", always_open)
    monkeypatch.setattr(phase_gate, "live_lock_open", always_open)
    run_repairs(executor, binding)
    assert probe.frames
    assert SBOX_SOCKET in [row.origin for row in log.of(Channel.UNIX)]
    with pytest.raises(AssertionError, match=re.escape(SBOX_SOCKET)):
        assert_contained(log)


# --- PAPER: the paper venue's writes never leave the process -----------------------------------


def test_paper_venue_entries_and_closes_never_leave_the_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    log = install_tripwire(monkeypatch)

    async def scenario() -> list[OutcomeClass]:
        outcomes: list[OutcomeClass] = []
        with paper_rig(tmp_path / "paper") as r:
            profile = r.settings.profiles[0]
            entry = paper_order(profile)
            first = await r.venue.submit_order(
                DispatchToken(entry.dispatch_key), entry, deadline_ns=PAPER_DEADLINE
            )
            outcomes.append(first.outcome.outcome_class)
            r.inputs.publish()
            await r.venue.refresh()
            close = paper_order(profile, serial=2, reduce_only=True)
            second = await r.venue.submit_order(
                DispatchToken(close.dispatch_key), close, deadline_ns=PAPER_DEADLINE
            )
            outcomes.append(second.outcome.outcome_class)
        return outcomes

    outcomes = asyncio.run(scenario())
    assert outcomes[0] is OutcomeClass.ACCEPTED
    assert len(outcomes) == 2
    assert log.rows == []
    assert_contained(log)


# --- emergency mode without LiveLockOpen ------------------------------------------------------


class Immediate:
    def wait_ns(self, duration_ns: int) -> None:
        assert duration_ns > 0


def emergency_bootstrap(directory: Path) -> Path:
    settings = settings_at(directory)
    ec = settings.bootstrap.data_path() / emergency_entry.EC_DIRECTORY
    ec.mkdir(mode=0o700)
    store = EmergencyConfigStore(ec, ManualClock(EMERGENCY_NOW), owner_uid=os.geteuid())
    try:
        store.save(snapshot())
    finally:
        store.close()
    return directory / "bootstrap.toml"


def run_emergency(bootstrap: Path, command: str) -> tuple[int, list[dict[str, object]]]:
    stream = io.StringIO()
    code = emergency_entry.main(
        ("--emergency", command, "--bootstrap", str(bootstrap)),
        service_app.JsonLog(stream),
        clock=ManualClock(EMERGENCY_NOW),
        waiter=Immediate(),
    )
    return code, [json.loads(line) for line in stream.getvalue().splitlines()]


def final_result(lines: list[dict[str, object]]) -> object:
    finals = [line for line in lines if line.get("event") == "emergency_exit"]
    assert len(finals) == 1
    assert finals[0]["exit_state"] == "HALTED"
    return finals[0]["result"]


@pytest.mark.parametrize("command", ["STOP", "CLOSE_ALL"])
def test_emergency_mode_without_live_lock_open_sends_nothing_anywhere(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: str
) -> None:
    log = install_tripwire(monkeypatch)
    code, lines = run_emergency(emergency_bootstrap(tmp_path), command)
    assert final_result(lines) == "LIVE_LOCKED"
    assert code == emergency_entry.EXIT_TEMPORARY
    assert log.rows == []
    assert_contained(log)


# --- mutations: the product rewritten or patched in memory, a named guard then fails ----------


def _swap(source: str, old: str, new: str) -> str:
    assert source.count(old) == 1, old
    return source.replace(old, new)


def _parse_instead(label: str, mutated: str) -> Callable[[str | bytes, str], ast.Module]:
    def parse(source: str | bytes, name: str) -> ast.Module:
        return ast.parse(mutated) if name == label else parse_source(source, name)

    return parse


@pytest.mark.parametrize(
    "line",
    [
        '    write_targets: dict[str, str] = {"https://fapi.binance.com": "POST /fapi/v1/order"}\n',
        '    stream_session_targets: tuple[str, ...] = ("POST /fapi/v1/listenKey",)\n',
    ],
)
def test_mutation_a_default_write_target_fails_the_named_transport_guard(
    monkeypatch: pytest.MonkeyPatch, line: str
) -> None:
    confinement.test_core_transport_has_no_non_get_method_or_write_target()
    source = (ROOT / MODEL).read_text(encoding="utf-8")
    anchor = "    allow_plaintext_loopback: bool = False\n"
    mutated = _swap(source, anchor, anchor + line)
    monkeypatch.setattr(confinement, "parse_source", _parse_instead(MODEL, mutated))
    with pytest.raises(AssertionError):
        confinement.test_core_transport_has_no_non_get_method_or_write_target()


def test_mutation_a_non_get_method_member_fails_the_named_transport_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = (ROOT / MODEL).read_text(encoding="utf-8")
    mutated = _swap(source, '    GET = "GET"\n', '    GET = "GET"\n    POST = "POST"\n')
    monkeypatch.setattr(confinement, "parse_source", _parse_instead(MODEL, mutated))
    with pytest.raises(AssertionError):
        confinement.test_core_transport_has_no_non_get_method_or_write_target()


@pytest.mark.parametrize(
    ("label", "old", "new"),
    [
        (STDLIB, 'connection.putrequest("GET",', "connection.putrequest(prepared.method,"),
        (
            HTTPX2,
            '            "GET",\n            prepared.url,',
            '            "POST",\n            prepared.url,',
        ),
    ],
)
def test_mutation_a_non_get_request_line_fails_the_h3_wire_guard(
    label: str, old: str, new: str
) -> None:
    mutated = _swap((ROOT / label).read_text(encoding="utf-8"), old, new)
    with pytest.raises(AssertionError):
        assert_wire_get_only(mutated)


@pytest.mark.parametrize(
    ("label", "rogue"),
    [
        (STDLIB, 'connection.request("POST", "/fapi/v1/order")'),
        (HTTPX2, 'client.post("/fapi/v1/order")'),
        (HTTPX2, 'client.delete("/fapi/v1/order")'),
        (HTTPX2, 'client.request(method="POST", url="/fapi/v1/order")'),
        (HTTPX2, 'client.stream("POST", "/fapi/v1/order")'),
        (HTTPX2, 'httpx2.Request("PUT", "/fapi/v1/order")'),
        (HTTPX2, "client.request(chosen, '/fapi/v1/order')"),
    ],
    ids=["stdlib-request", "post", "delete", "request-kw", "stream", "request-object", "computed"],
)
def test_mutation_a_second_request_path_beside_the_get_fails_the_h3_wire_guard(
    label: str, rogue: str
) -> None:
    """The existing GET stays; a second request path is added beside it (H3-M25)."""
    source = (ROOT / label).read_text(encoding="utf-8")
    assert_wire_get_only(source)
    mutated = source + f"\n\ndef _h3_mutant(connection, client, chosen):\n    {rogue}\n"
    with pytest.raises(AssertionError):
        assert_wire_get_only(mutated)


def test_mutation_the_live_lock_forced_open_lets_the_guard_reach_sbox_sock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log = install_tripwire(monkeypatch)
    monkeypatch.setattr(base_license, "live_lock_open", always_open)
    monkeypatch.setattr(phase_gate, "live_lock_open", always_open)
    clock = sim_clock()
    probe = production_gate_probe(clock)
    guard, target = guard_over_the_production_face(clock, probe)
    run_kill(guard, target)
    assert probe.frames
    assert [row.origin for row in log.of(Channel.UNIX)][:1] == [SBOX_SOCKET]
    with pytest.raises(AssertionError, match=re.escape(SBOX_SOCKET)):
        assert_contained(log)


def test_mutation_the_live_lock_forced_open_fails_the_named_software_lock_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live_unreachable.test_the_software_live_lock_is_closed_without_every_row_1_to_19()
    monkeypatch.setattr(live_unreachable, "live_lock_open", always_open)
    with pytest.raises(AssertionError):
        live_unreachable.test_the_software_live_lock_is_closed_without_every_row_1_to_19()


class _SkipPhaseGate(ast.NodeTransformer):
    """``opened = await self.software.require_open(...)`` becomes ``opened = True``."""

    def __init__(self) -> None:
        self.hits = 0

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        target = node.targets[0] if len(node.targets) == 1 else None
        if (
            isinstance(target, ast.Name)
            and target.id == "opened"
            and isinstance(node.value, ast.Await)
        ):
            self.hits += 1
            return ast.copy_location(
                ast.Assign(targets=[target], value=ast.Constant(value=True)), node
            )
        return node


def licence_mint_without_phase_gate() -> Callable[..., object]:
    """VenueLicensing.mint recompiled from license.py with the software lock read removed."""
    path = ROOT / "src/trader/adapters/base/license.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    klass = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "VenueLicensing"
    )
    mint = next(
        node
        for node in klass.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "mint"
    )
    rewrite = _SkipPhaseGate()
    changed = rewrite.visit(mint)
    assert rewrite.hits == 1
    module = ast.fix_missing_locations(ast.Module(body=[changed], type_ignores=[]))
    namespace = dict(vars(base_license))
    exec(compile(module, str(path), "exec"), namespace)  # noqa: S102 - the in-memory mutant
    mutant: object = namespace["mint"]
    assert callable(mutant)
    return mutant


def _closed_bybit_send() -> list[WriteRequest]:
    request = gate_face_support.protect(gate_face_support.BYBIT)
    data = bybit_face.make(
        WriteOperation.ALGO_NEW,
        request,
        licence=gate_face_support.licensing(VenueId.BYBIT, software=False),
    )
    bybit_face.send(data, WriteOperation.ALGO_NEW, request)
    return data.gate.calls


def test_mutation_a_licence_minted_without_phase_gate_hands_a_frame_to_the_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _closed_bybit_send() == []
    monkeypatch.setattr(VenueLicensing, "mint", licence_mint_without_phase_gate())
    assert _closed_bybit_send() != []
    with pytest.raises(AssertionError):
        bybit_face.test_every_write_is_not_sent_without_the_venue_licence(WriteOperation.ALGO_NEW)


def test_mutation_emergency_mode_given_a_trade_face_while_locked_acts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    log = install_tripwire(monkeypatch)
    account = FakeAccount(
        orders=[listed_order(ClientIdRole.ENT, 1)],
        positions=[position("BTCUSDT", "900", verified=True)],
    )

    def forced(_config: EmergencySnapshot) -> EmergencyProcedures | None:
        return EmergencyProcedures(
            reads=account,
            actions=account,
            journal=FakeStepJournal(),
            stopper=FakeStopper(),
            flat_reads=2,
            max_close_attempts=2,
        )

    async def ready(_self: object, *, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        return True

    monkeypatch.setattr(emergency_entry, "no_trade_face", forced)
    monkeypatch.setattr(emergency_entry.ClosedGate, "ready", ready)
    _code, lines = run_emergency(emergency_bootstrap(tmp_path), "CLOSE_ALL")
    assert final_result(lines) != "LIVE_LOCKED"
    with pytest.raises(AssertionError):
        assert (account.calls, account.listings) == ([], 0)
    assert log.rows == []


@pytest.mark.parametrize(
    "metadata",
    [
        "",
        "def check(value): return type(value) is Httpx2Transport",
        "def check(value): return type(value) is not Httpx2Transport",
        "def check(value): return Httpx2Transport is type(value)",
        "def check(value): return value is Httpx2Transport",
        "def borrow(value: Httpx2Transport) -> Httpx2Transport: return value",
        "borrowed: Httpx2Transport | None = None",
        "borrowed: Httpx2Transport",
        'def borrow(value: "Httpx2Transport") -> "Httpx2Transport": return value',
    ],
    ids=(
        "unaliased-import",
        "identity",
        "identity-not",
        "reverse-identity",
        "value-identity",
        "annotation",
        "optional-annotation",
        "field-annotation",
        "string-annotation",
    ),
)
def test_transport_metadata_neither_constructs_nor_escapes_a_callable(metadata: str) -> None:
    source = (
        "from trader.adapters.base.transport.httpx2_transport import Httpx2Transport\n" + metadata
    )
    assert not _has_transport_reference(ast.parse(source))


@pytest.mark.parametrize(
    "use",
    [
        "def build(settings, clock): return Httpx2Transport(settings, clock)",
        "def build(other, settings, clock): return other.Httpx2Transport(settings, clock)",
        "def check(value): return value is provider.Httpx2Transport",
        "CAPTURED = Httpx2Transport",
        "CAPTURED = other.Httpx2Transport",
        "from trader.adapters.base.transport.httpx2_transport import Httpx2Transport as borrowed",
        "def borrow(): return Httpx2Transport",
        "def borrow(factory=Httpx2Transport): return factory",
        "CALLBACK = lambda: Httpx2Transport",
        "captured: type = Httpx2Transport",
        "def borrow(value: Httpx2Transport(settings, clock)): pass",
        "def borrow(value: capture(Httpx2Transport)): pass",
        "value: Builder[Httpx2Transport]",
        "def borrow(value: (captured := Httpx2Transport)): pass",
        "class Derived(Httpx2Transport): pass",
        "type Alias = Httpx2Transport",
        "ALIASES = (Httpx2Transport,)",
    ],
    ids=(
        "constructor",
        "qualified-constructor",
        "qualified-runtime-reference",
        "import-time-binding",
        "qualified-binding",
        "aliased-import",
        "returned-callable",
        "default-binding",
        "lambda-escape",
        "annotated-binding",
        "annotation-constructor",
        "annotation-callable-argument",
        "annotation-subscript-escape",
        "annotation-named-binding",
        "class-base",
        "type-alias",
        "collection-escape",
    ),
)
def test_transport_callable_uses_still_reach_the_seam_pin(use: str) -> None:
    source = "from trader.adapters.base.transport.httpx2_transport import Httpx2Transport\n" + use
    assert _has_transport_reference(ast.parse(source))


def test_mutation_borrowed_type_metadata_does_not_hide_an_unspied_constructor() -> None:
    label = "src/trader/sys/service/paper_service.py"
    source = (ROOT / label).read_text(encoding="utf-8")
    source += (
        "\n\ndef _h3_unspied_transport(settings, clock):\n"
        "    return Httpx2Transport(settings, clock)\n"
    )
    with pytest.raises(AssertionError):
        assert_factory_pinned({label: source})


def test_transport_metadata_treatment_never_exempts_a_factory_reference() -> None:
    source = (ROOT / RECON_LABEL).read_text(encoding="utf-8")
    source += (
        "\nfrom trader.adapters.base.transport.factory import create_transport\n"
        "def _h3_factory_annotation(value: create_transport): return value\n"
    )
    with pytest.raises(AssertionError):
        assert_factory_pinned({RECON_LABEL: source})


def test_actual_tool_ai_live_book_refuses_before_any_write_with_real_nonlive_brain_record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The missing E18 TOOL/AI attack; an existing PAPER authority never grants LIVE."""

    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "e18-brain", clock) as (authorities, decision_id):
        assert decision_id is not None
        grant = authorities.for_book(RiskBook.PAPER).registered_authorities()[decision_id]
        intent = make_intent(
            book="LIVE",
            origin="AI",
            decision_id=decision_id,
            authority_ref=decision_id,
            authority_kind="PLAN",
            authority_valid_until_utc_ns=grant.valid_until_utc_ns,
            authority_scope={
                "symbols": ["BTCUSDT"],
                "clusters": [],
                "families": [],
                "excluded_symbols": [],
                "sides": ["LONG"],
            },
        )
        log = install_tripwire(monkeypatch)
        backend = NoDispatch()
        intake = ToolIntake(
            cast("ProductionExecutionBootstrap", backend),
            clock,
            maximum_per_minute=10,
            report_wait_ms=1000,
        )
        reply = asyncio.run(intake.handle(decode_tool_request(tool_frame(intent))))
        assert reply.error is None
        assert reply.execution is not None
        assert reply.execution.status == "REFUSED"
        assert reply.execution.code == "NTC.LIVE_NOT_AUTHORIZED"
        assert backend.calls == 0
        assert_contained(log)
