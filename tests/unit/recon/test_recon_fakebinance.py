"""P5 E13 Recon over the E8 BinanceReconReads and the E6 FakeBinance (both segments, LIVE).

The read side only: every request Recon makes is a gate.read of an allow-list READ row (sbox
builds the GET; core never names a WRITE row), a read FakeBinance does not model is UNKNOWN,
never empty, and a foreign order on a symbol we hold freezes that symbol without one request
naming it. No executor is composed: Recon itself holds no write port.
"""

import asyncio
from urllib.parse import parse_qsl

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import order_request, world
from tests.contract.venue.wire_facts import WireRequest
from tests.unit.adapters.binance.test_recon_reads import LISTING, sent
from tests.unit.venues.test_venue_keys import permissions
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.recon.recon import Recon, ReconKeys
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome
from trader_domain.recon_model import DriftRule, ReadSet, ReconKind, ReconLocalState, ReconVerdicts
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox import venues
from trader_safebox.venues.common import Kind
from trader_safebox.wire import Venue

BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


class ReadOnlyGate:
    """sbox's gate.read: the allow-list builds the GET, FakeBinance answers it."""

    def __init__(self, venue: FakeBinance) -> None:
        self.venue = venue
        self.requests: list[GateReadRequest] = []
        self.kinds: set[Kind] = set()
        self.methods: set[str] = set()

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        del deadline_ns
        self.requests.append(request)
        canonical = venues.build_read(
            Venue.BINANCE, request.segment, request.read_id, dict(request.params)
        )
        self.kinds.add(canonical.kind)
        self.methods.add(canonical.method)
        params = tuple(parse_qsl(canonical.query, keep_blank_values=True))
        reply = self.venue.handle(WireRequest("GET", canonical.path, params))
        return sent(request.request_id, reply.body.decode("utf-8"), reply.status)


class Belief:
    def __init__(self) -> None:
        self.adopted: list[ReconVerdicts] = []

    def local_state(self) -> ReconLocalState:
        return ReconLocalState(
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
            tracked_keys=frozenset({BTC}),
            permissions=permissions(venue=VenueId.BINANCE),
        )

    def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
        del read
        self.adopted.append(verdicts)

    def update_quarantines(self, quarantines: object) -> None:
        del quarantines

    def surviving_intents(self) -> tuple[()]:
        return ()

    def adopt_algos(self, rows: object) -> None:
        del rows


class Corrected:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    def corrected_utc_ns(self) -> int | None:
        return self.clock.now_utc_ns()


def test_a_live_full_run_is_reads_only_and_a_foreign_order_freezes_its_symbol() -> None:
    venue, clock = world()
    assert venue.handle(order_request(client_id="web_foreign_one")).status == 200
    gate = ReadOnlyGate(venue)
    readers = {
        segment: BinanceReconReads(
            VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
            reader=gate,
            clock=clock,
            listing=LISTING,
        )
        for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
    }
    belief = Belief()
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads=readers,
        clock=clock,
        corrected=Corrected(clock),
        local=belief,
        keys=ReconKeys(),
        boot_id="boot-live-1",
    )
    result = asyncio.run(recon.full("S5_BOOT", boot=True))
    assert result is not None
    assert gate.requests
    assert gate.kinds == {Kind.READ}
    assert gate.methods == {"GET"}
    assert all(request.venue is VenueId.BINANCE for request in gate.requests)
    assert all("web_foreign_one" not in str(request.params) for request in gate.requests)
    foreign = [v for v in result.verdicts.verdicts if v.rule is DriftRule.D3 and v.key == BTC]
    assert foreign
    assert foreign[0].kind is ReconKind.MISMATCH
    assert BTC in result.verdicts.blocked_keys
    assert not result.consistent
    assert result.repairs == ()
    assert belief.adopted == [result.verdicts]
