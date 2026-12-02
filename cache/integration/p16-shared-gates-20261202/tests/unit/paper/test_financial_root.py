"""Actual one-FULL PAPER pool/account producer; public synthetic inputs only."""

import asyncio
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

from tests.unit.domain.market_support import make_record
from tests.unit.paper import DEADLINE, Faults, Inputs, Intents, Rig, order, rig
from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.test_ceilings import _ceiling, _steps
from tests.unit.sim import frame
from tests.unit.sim import profile as sim_profile
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperCapital, PaperSettings
from trader.adapters.paper.state import capture_engine
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import PaperWire
from trader.risk.paper_financial import PaperFinancialAccount
from trader.store.audit_db import AuditLog
from trader.store.repos.events import Outbox
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ClockOffsetEstimator, OffsetSample
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.exec_ids import DispatchKey
from trader_domain.market_quality import RestRttWindow
from trader_domain.paper_cash import PaperCashScalarUnavailableError, cash_fraction
from trader_domain.paper_financial import (
    FinancialError,
    PaperCashFlow,
    PaperDayOpening,
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperFundingForecast,
    PaperInstrumentGenesis,
    PaperIntentFinancial,
    PaperPoolGenesis,
    PaperPoolPrice,
    encode_financial,
    policy_hash,
)
from trader_domain.paper_ports import (
    Operation,
    PaperContractPrint,
    PaperIntentContext,
    PaperState,
    PaperTransition,
    encode_state,
    native_facts,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    ReservationSpec,
    mark_dispatched,
    reserve,
)
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import OrderRequest, VenueCapabilities, VenueScope
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal


def expected_up8(amount: Fraction) -> Fraction:
    """The original GR1 adverse grid, computed with independent integer arithmetic."""
    scaled = amount * 100_000_000
    return Fraction(-(-scaled.numerator // scaled.denominator), 100_000_000)


class FinancialInputs:
    """Declared test observations, never a producer of native risk authority."""

    def __init__(self, policy: PaperFinancialPolicy) -> None:
        self.policy = policy
        self.repo: PaperRepository | None = None
        self.terms: dict[object, PaperIntentFinancial] = {}
        self.flows: tuple[PaperCashFlow, ...] = ()
        self.openings: tuple[PaperDayOpening, ...] = ()
        self.ledger = ReservationLedger(RiskBook.PAPER)
        self.capture_count = 0
        self.bad_time = False

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        self.capture_count += 1
        old = None if self.repo is None else self.repo.financial_cut()
        states = {} if old is None else {s.scope: s for s in old.states}
        states[transition.scope] = transition.state
        contexts = {c.dispatch_key: c for s in states.values() for c in s.contexts}
        terms = []
        for key, context in contexts.items():
            if context.origin == "SYSTEM" and key not in self.terms:
                terms.append(
                    PaperIntentFinancial(dispatch_key=key, is_fast=False, declared_stop=None)
                )
            elif key in self.terms:
                terms.append(self.terms[key])
            else:
                raise FinancialError("PUBLIC_TEST_INTENT_FACT_NOT_REGISTERED")
        now = transition.utc_ns + int(self.bad_time)
        return PaperFinancialInputs(
            utc_ns=now,
            source="PUBLIC-SYNTHETIC-NATIVE-CUT",
            prices=tuple(
                PaperPoolPrice(
                    venue=p.venue,
                    pool_id=p.pool_id,
                    usd_price=p.usd_price,
                    utc_ns=now,
                    source="PUBLIC-EXPLICIT-POOL-INDEX",
                )
                for p in self.policy.pools
            ),
            funding=tuple(
                PaperFundingForecast(
                    key=r.profile.key,
                    predicted_rate=D(0),
                    last_rate=D(0),
                    utc_ns=now,
                    source="PUBLIC-EXPLICIT-ZERO-FORECAST",
                )
                for r in self.policy.instruments
            ),
            intents=tuple(terms),
            reservation_ledger=self.ledger,
            flows=self.flows,
            day_openings=self.openings,
            registered_authorities={},
        )

    def declare(self, value: OrderRequest, *, fast: bool = False) -> None:
        self.terms[value.dispatch_key] = PaperIntentFinancial(
            dispatch_key=value.dispatch_key,
            is_fast=fast,
            declared_stop=D(90) if value.side.value == "BUY" else D(110),
        )


@dataclass
class FinancialRig:
    r: Rig
    policy: PaperFinancialPolicy
    source: FinancialInputs

    def account(self) -> PaperFinancialAccount:
        return PaperFinancialAccount(self.r.repo, self.policy)

    def restart(self) -> None:
        settings = self.r.owner.settings
        self.r.owner.close()
        self.r.owner = WriterThread(settings, self.r.clock)
        self.r.repo = PaperRepository(
            self.r.owner, financial_policy=self.policy, financial_source=self.source
        )
        self.source.repo = self.r.repo
        self.r.venue = PaperVenue(
            self.r.settings,
            self.r.market,
            self.r.wire,
            self.r.repo,
            Intents(),
            self.r.waiter,
            financial_store=self.r.repo,
        )


def second_profile(base: VenueProfile) -> VenueProfile:
    values = {name: getattr(base, name) for name in type(base).model_fields}
    values["key"] = InstrumentKey(base.key.segment, "ETHUSDT")
    values["profile_id"] = "PUBLIC-E15-SECOND-INSTRUMENT"
    bracket = {name: getattr(base.brackets, name) for name in type(base.brackets).model_fields}
    if "symbol" in bracket:
        bracket["symbol"] = "ETHUSDT"
    values["brackets"] = type(base.brackets).model_validate(bracket, strict=True)
    return VenueProfile.model_validate(values, strict=True)


def inverse_profile() -> VenueProfile:
    base = sim_profile(inverse=True)
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=base.key.segment)
    caps = VenueCapabilities.model_validate(
        {
            **{
                name: getattr(base.capabilities, name)
                for name in type(base.capabilities).model_fields
            },
            "scope": scope,
        },
        strict=True,
    )
    return VenueProfile.model_validate(
        {
            **{name: getattr(base, name) for name in type(base).model_fields},
            "capabilities": caps,
            "profile_id": "PUBLIC-E15-INVERSE-FINANCIAL",
        },
        strict=True,
    )


class InverseInputs(Inputs):
    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        return (
            None
            if key != self.p.key
            else PaperContractPrint(
                key=key,
                price=D(20000),
                event_ms=self.native_ms,
                received_mono_ns=self.received,
            )
        )


def configure_inverse_market(r: Rig, p: VenueProfile) -> None:
    r.inputs = InverseInputs(p, r.clock)
    r.inputs.record = make_record(
        symbol=p.key.symbol,
        pair="BTCUSD",
        venue=p.key.segment,
        quote_asset="USD",
        margin_asset="BTC",
        step_size=D(1),
        contract_size=p.contract_value,
    )
    r.inputs.mark = D(20000)
    r.inputs.bids, r.inputs.asks = ((D(19999), D(100)),), ((D(20000), D(100)),)
    probe = ClockOffsetEstimator(r.clock)
    probe.record(
        OffsetSample(
            0, 0, 0, r.clock.now_utc_ns(), r.clock.monotonic_ns(), r.clock.now_utc_ns() // 1_000_000
        )
    )
    r.market = PaperMarket(r.inputs, r.clock, probe, r.inputs)
    samples = RestRttWindow()
    assert samples.add("dapi", r.clock.monotonic_ns(), 20.0)
    r.wire = PaperWire(samples, Faults(()))


@contextmanager
def financial_rig(
    directory: Path,
    *,
    wallet: str = "100000",
    collateral: str = "20",
    two_instruments: bool = False,
    inverse: bool = False,
) -> Iterator[FinancialRig]:
    with rig(directory, collateral=collateral) as r:
        profiles = r.settings.profiles
        if inverse:
            profiles = (inverse_profile(),)
            configure_inverse_market(r, profiles[0])
        if two_instruments:
            profiles = (*profiles, second_profile(profiles[0]))
        capitals = tuple(
            PaperCapital(
                key=p.key, wallet=D(wallet), isolated_collateral=D(collateral), leverage=10
            )
            for p in profiles
        )
        policy = PaperFinancialPolicy(
            version=1,
            policy_id="PUBLIC-E15-FINANCIAL-POLICY",
            pools=(
                PaperPoolGenesis(
                    venue=profiles[0].capabilities.scope.venue_id,
                    segment=profiles[0].key.segment,
                    asset=profiles[0].margin_asset,
                    seed_id="PUBLIC-E15-SINGLE-POOL-SEED",
                    wallet=D(wallet),
                    usd_price=D(20000) if inverse else D(1),
                ),
            ),
            instruments=tuple(
                PaperInstrumentGenesis(
                    profile=p,
                    initial_wallet=D(wallet),
                    isolated_collateral=D(collateral),
                    leverage=10,
                )
                for p in profiles
            ),
            ceilings=_ceiling(),
            steps=_steps(VenueId.BINANCE),
        )
        values = {name: getattr(r.settings, name) for name in type(r.settings).model_fields}
        values.update(
            profiles=profiles,
            capital=capitals,
            financial_policy_sha256=policy_hash(policy),
            scope=profiles[0].capabilities.scope,
            rest_host="dapi" if inverse else "fapi",
        )
        r.settings = PaperSettings.model_validate(values, strict=True)
        source = FinancialInputs(policy)
        r.repo = PaperRepository(r.owner, financial_policy=policy, financial_source=source)
        source.repo = r.repo
        r.venue = PaperVenue(
            r.settings,
            r.market,
            r.wire,
            r.repo,
            Intents(),
            r.waiter,
            financial_store=r.repo,
        )
        yield FinancialRig(r, policy, source)


async def open_position(f: FinancialRig, *, fast: bool = False) -> OrderRequest:
    req = order(f.r.settings.profiles[0])
    f.source.declare(req, fast=fast)
    await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
    f.r.inputs.publish()
    await f.r.venue.refresh()
    return req


def counts(f: FinancialRig) -> tuple[int, int, int]:
    a, b, c = f.r.owner.call(
        lambda w: (
            w.query("SELECT COUNT(*) FROM paper_order")[0][0],
            w.query("SELECT COUNT(*) FROM audit_log")[0][0],
            w.query("SELECT COUNT(*) FROM event_outbox")[0][0],
        )
    )
    assert type(a) is int
    assert type(b) is int
    assert type(c) is int
    return a, b, c


def test_one_shared_collateral_seed_is_not_repeated_for_two_native_cores(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "pool", two_instruments=True) as f:
            result = await f.r.venue.balances(deadline_ns=DEADLINE)
            assert result.snapshot is not None
            assert len(result.snapshot) == 1
            assert result.snapshot[0].wallet_balance == 100000
            cut = f.account().capture()
            assert len(cut.states[0].engines) == 2
            assert sum(r.wallet for r in cut.states[0].engines) == 200000
            assert cut.pools[0].wallet == 100000
            assert cut.account.venues[0].reference_capital_usd == 100000
            assert result.snapshot[0].available_balance == 100000

    asyncio.run(scenario())


def test_native_fill_fees_cash_and_pending_release_share_the_full_cut(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "fees") as f:
            req = await open_position(f)
            cut = f.account().capture()
            engine = cut.states[0].engines[0]
            assert len(engine.fills) == 1
            fee = engine.fills[0].commission
            assert fee == D("0.0505")
            assert cut.pools[0].commissions == fee
            assert cut.pools[0].wallet == D("100000") - fee
            assert cut.pools[0].pending_margin == 0
            assert cut.account.venues[0].pending_entries == ()
            assert cut.fill_ids == (f"PAPERF-{req.key.text}-1",)
            assert f.r.owner.call(lambda w: w.query("PRAGMA synchronous")) == [(2,)]
            before, calls = encode_financial(cut), f.source.capture_count
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            assert encode_financial(f.account().capture()) == before
            assert f.source.capture_count == calls

    asyncio.run(scenario())


def test_financial_effect_failure_rolls_back_native_mirrors_audit_outbox_and_cut(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "rollback") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            before, saved = encode_financial(f.account().capture()), counts(f)
            f.r.owner.call(
                lambda w: w.execute(
                    "CREATE TRIGGER fail_financial BEFORE INSERT ON audit_log "
                    "WHEN NEW.action='PAPER_FINANCIAL' "
                    "BEGIN SELECT RAISE(ABORT,'public financial failure'); END"
                )
            )
            req = order(f.r.settings.profiles[0])
            f.source.declare(req)
            with pytest.raises(sqlite3.IntegrityError, match="public financial failure"):
                await f.r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
            assert counts(f) == saved
            assert encode_financial(f.account().capture()) == before
            f.r.owner.call(lambda w: w.execute("DROP TRIGGER fail_financial"))
            f.restart()
            assert encode_financial(f.account().capture()) == before
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            assert counts(f)[0] == 1

    asyncio.run(scenario())


class ReservationIntents:
    """Explicit test-only original context; not Engine/Guard approval authority."""

    def __init__(self, reservation_id: str) -> None:
        self.reservation_id = reservation_id

    def context(self, key: DispatchKey) -> PaperIntentContext:
        base = Intents().context(key)
        return PaperIntentContext.model_validate(
            {
                **{name: getattr(base, name) for name in type(base).model_fields},
                "reservation_id": self.reservation_id,
            },
            strict=True,
        )


def test_actual_reservation_binding_pending_fill_and_duplicate_share_native_cut(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "reservation") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            req = order(f.r.settings.profiles[0], price="101")
            view = make_reservation(
                quantity=D(1), margin=D(100), entry_price=D(101), stop_price=D(90)
            )
            spec = ReservationSpec(view, RiskScope.of_venue(VenueId.BINANCE))
            reserved = reserve(f.source.ledger, spec).ledger
            f.source.ledger = reserved
            await f.r.venue.refresh()
            held = f.account().capture()
            assert held.pools[0].undispatched_reservation_margin == 100
            assert held.pools[0].available_cash == 100000
            binding = OrderBinding(RiskBook.PAPER, req.key, view.trade_ref, req.client_id)
            event = ReservationEvent(
                ReservationEventKind.DISPATCH,
                "PUBLIC-EXACT-PAPER-DISPATCH",
                binding,
                None,
                "5" * 64,
            )
            f.source.ledger = mark_dispatched(reserved, view.reservation_id, event).ledger
            f.r.venue.intents = ReservationIntents(view.reservation_id)
            f.source.declare(req)
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            pending = f.account().capture()
            assert pending.pools[0].undispatched_reservation_margin == 0
            assert pending.pools[0].pending_margin > 0
            assert pending.settlements[0].pending == 1
            assert pending.settlements[0].executed == 0
            f.r.inputs.publish()
            await f.r.venue.refresh()
            filled = f.account().capture()
            assert filled.settlements[0].executed == 1
            assert filled.settlements[0].pending == 0
            assert filled.inputs.reservation_ledger == f.source.ledger
            assert len(filled.fill_ids) == 1
            assert filled.pools[0].pending_margin == 0
            before, captures = counts(f), f.source.capture_count
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            assert counts(f) == before
            assert f.source.capture_count == captures

    asyncio.run(scenario())


def test_reservation_tombstone_prefix_cannot_be_erased_before_commit(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "reservation-rewrite") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            spec = ReservationSpec(make_reservation(), RiskScope.of_venue(VenueId.BINANCE))
            f.source.ledger = reserve(f.source.ledger, spec).ledger
            await f.r.venue.refresh()
            before, rows = encode_financial(f.account().capture()), counts(f)
            f.source.ledger = ReservationLedger(RiskBook.PAPER, revision=2)
            with pytest.raises(
                FinancialError, match="PAPER_FINANCIAL_RESERVATION_HISTORY_REWRITTEN"
            ):
                await f.r.venue.refresh()
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before

    asyncio.run(scenario())


def test_inverse_fill_pools_native_coin_fee_once_and_reopens_exactly(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "inverse", wallet="1", collateral="0.01", inverse=True) as f:
            req = order(f.r.settings.profiles[0])
            f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                dispatch_key=req.dispatch_key,
                is_fast=False,
                declared_stop=D(18000),
            )
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            f.r.inputs.publish()
            await f.r.venue.refresh()
            cut = f.account().capture()
            core = cut.states[0].engines[0]
            assert core.quantity == 1
            assert core.fills[0].commission == D("0.0000025")
            assert cut.pools[0].commissions == D("0.0000025")
            assert cut.pools[0].wallet == core.wallet == D("0.9999975")
            assert cut.pools[0].usd_price == 20000
            assert cut.account.venues[0].positions[0].notional_usd == 100
            assert f.account().guard(None).venues[VenueId.BINANCE].equity_guard_usd == D("19999.95")
            encoded = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == encoded
            balance = (await f.r.venue.balances(deadline_ns=DEADLINE)).snapshot
            assert balance is not None
            assert balance[0].asset == "BTC"
            assert balance[0].wallet_balance == D("0.9999975")

    asyncio.run(scenario())


def bind_original_reservation(f: FinancialRig, req: OrderRequest, *, entry_price: Decimal) -> None:
    """Original public test H1 data, never a new approval/issuer or lifecycle release."""
    view = make_reservation(
        quantity=D(1), margin=D("10.1"), entry_price=entry_price, stop_price=D(90)
    )
    spec = ReservationSpec(view, RiskScope.of_venue(req.key.venue))
    reserved = reserve(f.source.ledger, spec).ledger
    binding = OrderBinding(RiskBook.PAPER, req.key, view.trade_ref, req.client_id)
    event = ReservationEvent(
        ReservationEventKind.DISPATCH, "PUBLIC-BOUNDED-H1", binding, None, "6" * 64
    )
    f.source.ledger = mark_dispatched(reserved, view.reservation_id, event).ledger
    f.r.venue.intents = ReservationIntents(view.reservation_id)


def contract_linear_profile() -> VenueProfile:
    base = sim_profile(latency_ns=20_000_000)
    key = InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
    scope = VenueScope(book=RiskBook.PAPER, venue_id=key.venue, segment=key.segment)
    caps = VenueCapabilities.model_validate(
        {
            **{
                name: getattr(base.capabilities, name)
                for name in type(base.capabilities).model_fields
            },
            "scope": scope,
            "qty_unit": QuantityUnit.CONTRACT_LINEAR,
        },
        strict=True,
    )
    brackets = synthetic_paper_table(key, base.family)
    assert brackets is not None
    return VenueProfile.model_validate(
        {
            **{name: getattr(base, name) for name in type(base).model_fields},
            "key": key,
            "profile_id": "PUBLIC-GENERIC-LINEAR-ACCOUNT-UNIT-CONTROL",
            "qty_unit": QuantityUnit.CONTRACT_LINEAR,
            "contract_value": D(10),
            "quantity_step": D(1),
            "minimum_quantity": D(1),
            "capabilities": caps,
            "brackets": brackets,
        },
        strict=True,
    )


def test_native_contract_linear_pending_fence_uses_base_units_in_actual_full_store(
    tmp_path: Path,
) -> None:
    """Generic pure Core/account conversion; does not extend the Binance PaperMarket scope."""

    async def scenario() -> None:
        with rig(tmp_path / "contract-linear") as r:
            profile = contract_linear_profile()
            scope = profile.capabilities.scope
            policy = PaperFinancialPolicy(
                version=1,
                policy_id="PUBLIC-CONTRACT-LINEAR-FINANCIAL",
                pools=(
                    PaperPoolGenesis(
                        venue=scope.venue_id,
                        segment=scope.segment,
                        asset="USDT",
                        seed_id="PUBLIC-CONTRACT-LINEAR-SEED",
                        wallet=D(100000),
                        usd_price=D(1),
                    ),
                ),
                instruments=(
                    PaperInstrumentGenesis(
                        profile=profile,
                        initial_wallet=D(100000),
                        isolated_collateral=D(10000),
                        leverage=10,
                    ),
                ),
                ceilings=_ceiling(),
                steps=_steps(scope.venue_id),
            )
            source = FinancialInputs(policy)
            repo = PaperRepository(r.owner, financial_policy=policy, financial_source=source)
            source.repo = repo
            core = VenueCore(
                profile, r.clock, wallet=D(100000), isolated_collateral=D(10000), leverage=10
            )

            async def persist(
                operation: Operation, revision: int, contexts: tuple[PaperIntentContext, ...]
            ) -> None:
                state = PaperState(
                    format_version=1,
                    fill_model_version=1,
                    calibration="UNCALIBRATED",
                    scope=scope,
                    contexts=contexts,
                    wire_counter=revision,
                    engines=(
                        capture_engine(
                            core,
                            book_update_id=None,
                            mark_event_ms=None,
                            captured_utc_ns=r.clock.now_utc_ns(),
                        ),
                    ),
                )
                orders, fills = native_facts(state)
                await repo.commit(
                    PaperTransition(
                        format_version=1,
                        scope=scope,
                        operation_id=f"PUBLIC-LINEAR-{revision}",
                        operation=operation,
                        input_digest="7" * 64,
                        expected_revision=revision,
                        utc_ns=r.clock.now_utc_ns(),
                        state=state,
                        orders=orders,
                        fills=fills,
                        events=(),
                        wire_fault="NONE",
                        reply_kind="NONE",
                        reply_json="null",
                    )
                )

            await persist("GENESIS", 0, ())
            core.observe(frame(now=r.clock.now_utc_ns(), asks=(("101", "100"),)))
            req = order(profile)
            source.declare(req)
            assert core.accept(req).executed_quantity == 0
            await persist("SUBMIT_ORDER", 1, (Intents().context(req.dispatch_key),))
            cut = PaperFinancialAccount(repo, policy).capture()
            pending = cut.account.venues[0].pending_entries[0]
            assert core.orders[next(iter(core.orders))].request.quantity == 1
            assert pending.leg.quantity == 10
            assert pending.leg.entry_price == 105
            assert pending.leg.contract_size is None
            assert cut.pools[0].pending_margin == 105
            facts = PaperFinancialAccount(repo, policy).guard(None).venues[VenueId.OKX]
            assert policy.ceilings.f_v[scope.venue_id] == D("0.0006")
            assert policy.ceilings.slippage_allowance == D("0.002")
            expected_risk = Fraction(10) * (15 + Fraction(6, 10_000) * 195 + Fraction(2, 1000) * 90)
            assert Fraction(facts.open_at_risk_usd) == expected_up8(expected_risk)
            saved = encode_financial(cut)
            restored = PaperRepository(r.owner, financial_policy=policy, financial_source=source)
            assert encode_financial(PaperFinancialAccount(restored, policy).capture()) == saved

    asyncio.run(scenario())


async def persist_pooled_cores(
    f: FinancialRig,
    cores: tuple[VenueCore, ...],
    operation: Operation,
    revision: int,
    contexts: tuple[PaperIntentContext, ...],
) -> None:
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=f.r.settings.scope,
        contexts=contexts,
        wire_counter=revision,
        engines=tuple(
            capture_engine(
                core,
                book_update_id=None,
                mark_event_ms=None,
                captured_utc_ns=f.r.clock.now_utc_ns(),
            )
            for core in cores
        ),
    )
    orders, fills = native_facts(state)
    await f.r.repo.commit(
        PaperTransition(
            format_version=1,
            scope=state.scope,
            operation_id=f"PUBLIC-POOLED-EXACT-{revision}",
            operation=operation,
            input_digest=sha256(encode_state(state)).hexdigest(),
            expected_revision=revision,
            utc_ns=f.r.clock.now_utc_ns(),
            state=state,
            orders=orders,
            fills=fills,
            events=(),
            wire_fault="NONE",
            reply_kind="NONE",
            reply_json="null",
        )
    )


def exact_coefficient_digits(value: Fraction) -> int:
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    assert denominator == 1
    scale = max(twos, fives)
    coefficient = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    while coefficient and coefficient % 10 == 0:
        coefficient //= 10
    return len(str(abs(coefficient)))


def test_actual_pooled_wallet_margin403_original_components_share_full_audit_and_reopen(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(
            tmp_path / "pooled403",
            wallet="0.01",
            collateral="0.01",
            inverse=True,
            two_instruments=True,
        ) as f:
            cores = tuple(
                VenueCore(
                    p, f.r.clock, wallet=D("0.01"), isolated_collateral=D("0.01"), leverage=10
                )
                for p in f.r.settings.profiles
            )
            await f.r.venue.balances(deadline_ns=DEADLINE)
            contexts = []
            for index, core in enumerate(cores, 1):
                core.observe(
                    frame(
                        now=f.r.clock.now_utc_ns(),
                        mark="20000",
                        contract="20000",
                        bids=(("19999", "100"),),
                        asks=(("20000", "100"),),
                    )
                )
                req = order(core.profile, serial=index)
                f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                    dispatch_key=req.dispatch_key, is_fast=False, declared_stop=D(18000)
                )
                contexts.append(Intents().context(req.dispatch_key))
                assert core.accept(req).executed_quantity == 1
                await persist_pooled_cores(f, cores, "SUBMIT_ORDER", index, tuple(contexts))
            for index, core in enumerate(cores, 1):
                f.r.clock.advance_ns(1)
                income = core.funding(
                    "PUBLIC-POOLED-FUNDING-" + str(index),
                    D("1.9995"),
                    utc_ns=f.r.clock.now_utc_ns(),
                )
                assert income.amount == D("-0.0099975")
                assert core.quantity == 0
                assert core.fills[-1].liquidation
                await persist_pooled_cores(f, cores, "FUNDING", 2 + index, tuple(contexts))
            cut = f.account().capture()
            expected = sum((Fraction(core.wallet) for core in cores), Fraction(0)) - Fraction(
                "0.01"
            )
            assert exact_coefficient_digits(expected) == 403
            assert all(len(core.wallet.as_tuple().digits) == 400 for core in cores)
            pool = cut.pools[0]
            assert pool.wallet_terms.fraction() == pool.margin_terms.fraction() == expected
            assert cash_fraction(cut.account_graph.venues[0].pools[0].wallet_balance) == expected
            assert pool.funding_terms.fraction() == Fraction("-0.019995")
            assert (
                sum(part.component_id.startswith("SEED:") for part in pool.wallet_terms.parts) == 1
            )
            assert all(
                len(part.native_amount.as_tuple().digits) <= 400 for part in pool.wallet_terms.parts
            )
            assert cut.account_graph.total_latch
            assert cut.account_graph.venues[0].daily_latch
            with pytest.raises(
                PaperCashScalarUnavailableError, match="PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED"
            ):
                _ = pool.wallet
            saved = encode_financial(cut)
            payloads = [
                event.payload
                for event in Outbox(f.r.owner).read(after=0, limit=256)
                if event.kind == "PAPER_FINANCIAL_V1"
            ]
            assert payloads[-1]["cut_json"] == saved.decode("ascii")
            f.r.owner.call(lambda w: AuditLog(w, f.r.clock).verify())
            f.restart()
            restored = f.account().capture()
            assert encode_financial(restored) == saved
            assert restored.pools[0].wallet_terms.fraction() == expected
            assert restored.account_graph.total_latch
            rows = counts(f)
            with pytest.raises(PaperCashScalarUnavailableError):
                await f.r.venue.balances(deadline_ns=DEADLINE)
            assert counts(f) == rows

    asyncio.run(scenario())
