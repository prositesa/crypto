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

Not built yet, so not attacked here: the portal and tool.sock (E18). The ctl ``risk`` route builds
its transports at a spied factory site (pinned below) and is held by the seam proof; its check
reads the router's /etc/trader/bootstrap.toml, which a test cannot provide.

The mutations rewrite or patch the product IN MEMORY (never on disk) and prove that a named guard
or the H3 containment check then fails.
"""

import ast
import asyncio
import io
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Final, cast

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
    assert_contained,
    install_tripwire,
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
from tests.unit.ctl.support import LABEL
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
from tests.unit.service.test_app import settings_at
from tests.unit.vault.support import FakeConsole, canary
from trader.adapters.base import license as base_license
from trader.adapters.base.face_context import GateWriter, RegistryBinding, RegistryInput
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
    HttpMethod,
    HttpRequest,
    HttpResponse,
    Secret,
    TransportKind,
)
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.license import SoftwareLiveLock
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.admin.ctl import app, core
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketContext
from trader.admin.ctl.real_wiring import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN,
    BinanceWiring,
    production_settings,
)
from trader.admin.vault.commands import CommandContext
from trader.admin.vault.memory import InMemoryVault
from trader.config import phase_gate
from trader.config.settings import Settings, build_settings
from trader.execution.emergency import EmergencyProcedures
from trader.execution.emergency_config import EmergencyConfigStore, EmergencySnapshot
from trader.execution.engine import ExecEngine, ExecJournal
from trader.execution.guard import EntryTarget, Guard
from trader.execution.intake import IntentIntake
from trader.execution.protection import ProtectionDesk
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.recon.recon import Recon, ReconKeys
from trader.sys.service import app as service_app
from trader.sys.service import emergency_entry
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.clock import NS_PER_MS, Clock, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import ClientIdRole
from trader_domain.guard_wire import GateOutcome, WriteRequest
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venue_ports import DispatchToken, VenueReads, VenueWrites
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.venues.common import Kind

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


def test_every_exchange_transport_of_core_is_built_at_a_spied_factory_site() -> None:
    """A producer that built a transport elsewhere would escape every spy of this file."""
    assert _calls_of(frozenset({"create_transport", "create_stream_transport"})) == {
        "src/trader/admin/ctl/real_wiring.py",
        "src/trader/admin/ctl/market_real_wiring.py",
        "src/trader/admin/ctl/risk_wiring.py",
    }
    assert _calls_of(
        frozenset({"StdlibHttpTransport", "Httpx2Transport", "WebSocketStreamTransport"})
    ) == {"src/trader/adapters/base/transport/factory.py"}


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "get"])
def test_the_seam_refuses_every_non_get_method_before_any_io(method: str) -> None:
    fields = {"origin": PRODUCTION_FUTURES_ORIGIN, "path": "/fapi/v1/order"}
    assert HttpRequest.model_validate({**fields, "method": HttpMethod.GET}).method is HttpMethod.GET
    with pytest.raises(ValidationError):
        HttpRequest.model_validate({**fields, "method": method})


_WIRE_CALLS: Final = frozenset({"putrequest", "build_request"})


def wire_methods(source: str) -> list[object]:
    """The first argument of every request-line call of a transport: the wire method."""
    found: list[object] = []
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _WIRE_CALLS
        ):
            first = node.args[0] if node.args else None
            if first is None:
                found.append(None)
            else:
                found.append(first.value if isinstance(first, ast.Constant) else ast.dump(first))
    return found


def assert_wire_get_only(source: str) -> None:
    """H3 wire guard: the request line of a real transport is the literal GET, always."""
    methods = wire_methods(source)
    assert methods
    assert set(methods) == {"GET"}


@pytest.mark.parametrize("label", [STDLIB, HTTPX2])
def test_both_real_transports_write_only_a_literal_get_request_line(label: str) -> None:
    assert_wire_get_only((ROOT / label).read_text(encoding="utf-8"))


@pytest.mark.xfail(
    strict=True,
    reason="H3 defect: the GET-only seam accepts method-override headers (a write as a read)",
)
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "X-HTTP-Method", "X-Method-Override"])
def test_the_get_only_seam_refuses_a_method_override_header(header: str) -> None:
    """model.py HttpRequest._headers refuses only RESERVED_REQUEST_HEADERS (constants.py:108), so
    a GET carrying ``X-HTTP-Method-Override: POST`` passes every local rule and its containment
    rests on the venue's edge ignoring the header."""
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


class CtlWorld:
    """The real ``BinanceWiring`` on the production settings, an in-memory Vault and key pair."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        clock = SystemClock()
        vault = InMemoryVault()
        self.out, self.err = io.StringIO(), io.StringIO()
        self.context = CommandContext.create(vault, clock, FakeConsole(), self.out, self.err)
        self.api_key_id = canary("KEYID")
        generated = self.context.keys.generate(LABEL)
        public_key = load_pem_public_key(generated.public_key_pem.encode("ascii"))
        assert isinstance(public_key, Ed25519PublicKey)
        self.context.keys.set_api_key_id(LABEL, self.api_key_id)
        self.exchange = FakeExchange(clock=clock, public_key=public_key, api_key_id=self.api_key_id)
        self.log = install_tripwire(monkeypatch, fake_exchange_answer(self.exchange))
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
        self, request: WriteRequest, *, send_by_ns: int, deadline_ns: int
    ) -> GateOutcome:
        self.frames.append(request)
        try:
            return await self.client.write(request, send_by_ns=send_by_ns, deadline_ns=deadline_ns)
        except (ClientRefusedError, ChannelFailureError) as error:
            self.failures.append(str(error))
            raise


def production_gate_probe(clock: Clock) -> GateProbe:
    """SignedVenueClient behind the software live lock as the product mints it today."""
    lock = SoftwareLiveLock(
        SoftwarePhaseCheck(PassedPhases(PASSED_SO_FAR), live_requires=19), NativeSettings()
    )
    return GateProbe(SignedVenueClient(clock, profile_source=PinnedProfile(), live_lock=lock))


def guard_over_the_production_face(
    clock: ManualClock, gate: GateWriter
) -> tuple[Guard, EntryTarget]:
    """Guard -> ExecEngine.submit_system -> BinanceTradeFace (pinned rows, durable context,
    the core rate governor) -> ``gate``; the composition of trader.sys.service.exec_wiring,
    on ONE clock as the service composes it."""
    venue = fake_binance(clock)
    sink = MemoryJournal()
    boot = "boot-h3-guard"
    journal = CrashJournal(sink, Crash(), Events(), clock, f"{boot}#1")
    admission = SimAdmission(journal)
    admission.override = FACE_APPROVALS
    publisher = Publisher(sink, Crash())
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
        occupancy=NettingOccupancy(sink, venue),
        intake=IntentIntake(AnsweringGate(FACE_ANSWERS)),
        timing=TIMING,
        boot_id=boot,
        system=SystemSink(sink),
    )
    desk = ProtectionDesk(clock=clock, writer=engine, reads=cast("VenueReads", venue), keys=KEYS)
    entry = face_entry(0)
    target = EntryTarget(
        intent_id=entry.intent.intent_id,
        scope=SCOPE,
        key=InstrumentKey(ContractVenue.USD_M, entry.approved.symbol),
        family=entry.approved.family,
        client_id=entry.client_id,
    )
    return Guard(clock=clock, desk=desk, writer=engine, keys=KEYS), target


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
