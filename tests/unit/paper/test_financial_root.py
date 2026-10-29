"""Actual one-FULL PAPER pool/account producer; public synthetic inputs only."""

import asyncio
import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, Intents, Rig, order, rig
from tests.unit.risk.test_ceilings import _ceiling, _steps
from trader.adapters.paper.settings import PaperCapital, PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader.risk.paper_financial import PaperFinancialAccount
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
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
from trader_domain.paper_ports import PaperState, PaperTransition, encode_state
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal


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
                terms.append(PaperIntentFinancial(
                    dispatch_key=key, is_fast=False, declared_stop=None
                ))
            elif key in self.terms:
                terms.append(self.terms[key])
            else:
                raise FinancialError("PUBLIC_TEST_INTENT_FACT_NOT_REGISTERED")
        now = transition.utc_ns + int(self.bad_time)
        return PaperFinancialInputs(
            utc_ns=now, source="PUBLIC-SYNTHETIC-NATIVE-CUT",
            prices=tuple(PaperPoolPrice(
                venue=p.venue, pool_id=p.pool_id, usd_price=p.usd_price,
                utc_ns=now, source="PUBLIC-EXPLICIT-POOL-INDEX",
            ) for p in self.policy.pools),
            funding=tuple(PaperFundingForecast(
                key=r.profile.key, predicted_rate=D(0), last_rate=D(0),
                utc_ns=now, source="PUBLIC-EXPLICIT-ZERO-FORECAST",
            ) for r in self.policy.instruments),
            intents=tuple(terms), reservation_ledger=self.ledger,
            flows=self.flows, day_openings=self.openings, registered_authorities={},
        )

    def declare(self, value: OrderRequest, *, fast: bool = False) -> None:
        self.terms[value.dispatch_key] = PaperIntentFinancial(
            dispatch_key=value.dispatch_key, is_fast=fast,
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
            self.r.settings, self.r.market, self.r.wire, self.r.repo, Intents(),
            self.r.waiter, financial_store=self.r.repo,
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


@contextmanager
def financial_rig(
    directory: Path, *, wallet: str = "100000", collateral: str = "10",
    two_instruments: bool = False,
) -> Iterator[FinancialRig]:
    with rig(directory, collateral=collateral) as r:
        profiles = r.settings.profiles
        if two_instruments:
            profiles = (*profiles, second_profile(profiles[0]))
        capitals = tuple(PaperCapital(
            key=p.key, wallet=D(wallet), isolated_collateral=D(collateral), leverage=10
        ) for p in profiles)
        policy = PaperFinancialPolicy(
            version=1, policy_id="PUBLIC-E15-FINANCIAL-POLICY",
            pools=(PaperPoolGenesis(
                venue=profiles[0].capabilities.scope.venue_id,
                segment=profiles[0].key.segment, asset=profiles[0].margin_asset,
                seed_id="PUBLIC-E15-SINGLE-POOL-SEED", wallet=D(wallet), usd_price=D(1),
            ),),
            instruments=tuple(PaperInstrumentGenesis(
                profile=p, initial_wallet=D(wallet),
                isolated_collateral=D(collateral), leverage=10,
            ) for p in profiles),
            ceilings=_ceiling(), steps=_steps(VenueId.BINANCE),
        )
        values = {name: getattr(r.settings, name) for name in type(r.settings).model_fields}
        values.update(profiles=profiles, capital=capitals, financial_policy_sha256=policy_hash(policy))
        r.settings = PaperSettings.model_validate(values, strict=True)
        source = FinancialInputs(policy)
        r.repo = PaperRepository(r.owner, financial_policy=policy, financial_source=source)
        source.repo = r.repo
        r.venue = PaperVenue(
            r.settings, r.market, r.wire, r.repo, Intents(), r.waiter,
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
    return f.r.owner.call(lambda w: (
        int(w.query("SELECT COUNT(*) FROM paper_order")[0][0]),
        int(w.query("SELECT COUNT(*) FROM audit_log")[0][0]),
        int(w.query("SELECT COUNT(*) FROM event_outbox")[0][0]),
    ))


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


def test_financial_effect_failure_rolls_back_native_mirrors_audit_outbox_and_cut(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "rollback") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            before, saved = encode_financial(f.account().capture()), counts(f)
            f.r.owner.call(lambda w: w.execute(
                "CREATE TRIGGER fail_financial BEFORE INSERT ON audit_log "
                "WHEN NEW.action='PAPER_FINANCIAL' "
                "BEGIN SELECT RAISE(ABORT,'public financial failure'); END"
            ))
            req = order(f.r.settings.profiles[0])
            f.source.declare(req)
            with pytest.raises(sqlite3.IntegrityError, match="public financial failure"):
                await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            assert counts(f) == saved
            assert encode_financial(f.account().capture()) == before
            f.r.owner.call(lambda w: w.execute("DROP TRIGGER fail_financial"))
            f.restart()
            assert encode_financial(f.account().capture()) == before
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            assert counts(f)[0] == 1

    asyncio.run(scenario())
