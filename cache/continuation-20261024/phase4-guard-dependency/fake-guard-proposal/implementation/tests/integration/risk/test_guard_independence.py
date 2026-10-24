"""Native P4 approvals judged by the independently owned frozen FakeGuard.

The raw-output counterfactual is deliberately not a mutated-decide execution: the latter remains
an explicit INDEP-02 acceptance obligation (P4 PLAN 1749). No approval/state is forged or resealed.
Only this ordinary adapter imports both core schemas/fixtures and the independent SI1 inputs.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from types import MappingProxyType

import pytest

from tests.invariants.fakes.fake_guard import FakeGuard, PublishedFacts
from tests.safebox import guard_support as g
from tests.safebox import samples
from tests.unit.risk.engine_support import EngineCase, on_book
from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.input_support import LVA_ID, NOW_UTC_NS
from trader_domain import guard_wire as core_wire
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import ApprovedOrderIntent, VerdictDecision
from trader_domain.venues import ContractVenue, VenueId
from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.guard import rules

D = Decimal
F = Fraction
# Explicit fixture-only HUMAN class-H identity, independent of any core output/citation.
HUMAN_CEILING_SHA = sha256(b"INDEP-02 HUMAN risk .005 at documented ladder .10 v1").hexdigest()


@dataclass(frozen=True, slots=True)
class Bridge:
    """One native approval and its raw SI1 mapping over a pre-existing independent world."""

    guard: FakeGuard
    approval: ApprovedOrderIntent
    request: rules.GuardRequest
    envelope: wire.GateEnvelope


def _owned_world(bracket_sha: str) -> tuple[FakeGuard, wire.CeilingView, wire.GuardFacts]:
    """S1-owned typed builders; the actual class-H ceiling is the lowest G6 operand."""
    ordinary = samples.ceiling_view()
    ceilings = replace(
        ordinary,
        values={**ordinary.values, wire.CeilingKey.RISK_PER_TRADE: D(".005")},
        sha256=HUMAN_CEILING_SHA,
        as_of_ns=NOW_UTC_NS,
    )
    # .10 is an actual documented top ladder value, not a relaxed production default.
    steps = g.steps_at(risk=".10")
    market = replace(g.market(ask="100.01", bid="100"), mark_event_ms=NOW_UTC_NS // 1_000_000)
    instrument = replace(
        g.instrument(table=g.tiers(("0", ".005"), sha=bracket_sha)),
        listed_at_ns=1_567_965_300_000_000_000,
        quote_volume_24h=D(9_000_000_000),
    )
    venue = replace(
        g.venue(equity="10000", leverage=1),
        markets=MappingProxyType({"BTCUSDT": market}),
        instruments=MappingProxyType({"BTCUSDT": instrument}),
    )
    view = replace(g.view(venue, now_ns=NOW_UTC_NS), authorities=MappingProxyType({}))
    session = rules.ManualSession(
        venues=frozenset({wire.Venue.BINANCE}),
        symbols=frozenset({"BTCUSDT"}),
        risk_increasing_last_hour=0,
    )
    state = replace(g.state(), manual=session)
    cited = replace(g.cited_from(view, steps, as_of_ns=NOW_UTC_NS), manual=session)
    raw_venue = samples.venue_guard_facts(quiet=True)
    venue_facts = replace(
        raw_venue,
        equity_guard_usd=D(10_000),
        day_start_equity_usd=D(10_000),
        hwm_nav=D(1),
        nav_units=D(10_000),
        headroom_daily_usd=D(1000),
        headroom_drawdown_usd=D(1500),
        headroom_fast_usd=D(200),
        permission_read_at_ns=NOW_UTC_NS,
        steps=replace(raw_venue.steps, risk_per_trade=D(".10")),
        funding_reserve_usd=D(0),
        leverage_in_force=MappingProxyType({"BTCUSDT": 1}),
        state_age_ms=0,
    )
    facts = replace(
        samples.guard_facts(),
        venues=MappingProxyType({wire.Venue.BINANCE: venue_facts}),
        headroom_total_usd=D(4000),
        headroom_fast_total_usd=D(200),
        open_count=0,
        steps=wire.GlobalSteps(fast=D(".02"), last_up_ns=None),
        human_resumes=(),
        registered_authorities=MappingProxyType({}),
        gap_exposure_usd=D(0),
        headroom_gap_usd=D(4000),
        release_suspect=None,
        ceiling_set_sha256=ceilings.sha256,
        consent_id=LVA_ID,
        facts_seq=1,
        as_of_ns=NOW_UTC_NS,
    )
    assert ceilings.values[wire.CeilingKey.RISK_PER_TRADE] == D(".005")
    assert steps.step(wire.Venue.BINANCE, wire.Ladder.RISK_PER_TRADE) == D(".10")
    assert cited.venues[wire.Venue.BINANCE].risk_step == venue_facts.steps.risk_per_trade
    assert cited.venues[wire.Venue.BINANCE].equity_usd == venue_facts.equity_guard_usd
    guard = FakeGuard(
        view=view,
        state=state,
        ceilings=ceilings,
        steps=steps,
        canary=g.canary_off(),
        publications=(PublishedFacts(facts=facts, cited=cited),),
        marks=g.marks(view),
    )
    return guard, ceilings, facts


def _mirror_owned_inputs(
    case: EngineCase, ceilings: wire.CeilingView, facts: wire.GuardFacts
) -> EngineCase:
    """Mirror the independently stated world BEFORE core evaluation, including consent hashes."""
    intent, inputs, limits, state, derived, policy = case
    consent = inputs.live_authorization
    assert consent is not None
    core_ceilings = core_wire.decode(core_wire.CeilingView, wire.encode(ceilings))
    core_facts = core_wire.decode(core_wire.GuardFacts, wire.encode(facts))
    policy = replace(policy, ceiling=core_ceilings, guard=core_facts)
    inputs = inputs.model_copy(
        update={
            "live_authorization": consent.model_copy(update={"limit_set_hash": ceilings.sha256}),
            "venue_authorizations": tuple(
                row.model_copy(update={"limit_set_hash": ceilings.sha256})
                for row in inputs.venue_authorizations
            ),
        }
    )
    # Canonical records really agree before any emitted approval can donate an identity.
    assert core_wire.encode(core_ceilings) == wire.encode(ceilings)
    assert core_wire.encode(core_facts) == wire.encode(facts)
    assert core_facts.venues[VenueId.BINANCE].leverage_in_force == {"BTCUSDT": 1}
    assert core_facts.venues[VenueId.BINANCE].steps.risk_per_trade == D(".10")
    assert core_ceilings.values[core_wire.CeilingKey.RISK_PER_TRADE] == D(".005")
    return intent, inputs, limits, state, derived, policy


def _assert_raw_fixture(case: EngineCase, bracket_sha: str) -> None:
    """The narrow USD_M adapter never guesses units or adopts a computed approval as input."""
    intent, inputs, _, _, _, policy = case
    spec, market, account, table = (
        inputs.instruments[0], inputs.markets[0], inputs.accounts[0], inputs.brackets[0]
    )
    assert inputs.book is intent.book is RiskBook.LIVE
    assert (spec.venue, spec.symbol, spec.base_asset) == (ContractVenue.USD_M, "BTCUSDT", "BTC")
    assert spec.quantity_unit is QuantityUnit.BASE
    assert spec.contract_size is spec.contract_value is None
    assert (spec.step, spec.tick, spec.onboard_ms) == (D(".001"), D(".01"), 1_567_965_300_000)
    assert (market.mark.mark_price, market.mark.as_of_utc_ns) == (D(100), NOW_UTC_NS)
    liquidity = market.liquidity
    assert liquidity is not None and liquidity.top is not None and liquidity.volume is not None
    assert (liquidity.top.best_bid, liquidity.top.best_ask) == (D(100), D("100.01"))
    assert liquidity.volume.quote_volume_24h == D(9_000_000_000)
    assert len(table.tiers) == 1
    assert (table.tiers[0].floor, table.tiers[0].maint_margin_ratio) == (D(0), D(".005"))
    assert table.tiers[0].max_leverage == 50
    assert canonical_sha256(table.model_dump()) == bracket_sha
    assert len(account.pools) == 1 and not account.positions
    assert (account.pools[0].wallet_balance, account.pools[0].margin_balance) == (D(10_000), D(10_000))
    assert len(policy.funding) == 1
    assert (policy.funding[0].predicted_rate, policy.funding[0].last_rate) == (D(0), D(0))
    assert policy.guard_leverage is not None
    assert (policy.guard_leverage.m_eff, policy.guard_leverage.bracket_sha256) == (D(".005"), bracket_sha)


def _raw_output(approval: ApprovedOrderIntent) -> tuple[rules.GuardRequest, wire.GateEnvelope]:
    """Map actual emitted fields, not the core's risk/cost/LimitUse calculations."""
    provenance = approval.provenance
    assert provenance is not None
    assert approval.venue is ContractVenue.USD_M
    assert approval.family is ContractFamily.CRYPTO_PERPETUAL
    assert approval.target_leverage == 1
    assert approval.target_margin_type.value == "ISOLATED"
    assert approval.side.value == "BUY" and approval.order_kind.value == "LIMIT"
    assert provenance.origin.value == "MANUAL"
    assert provenance.authority_ref is provenance.authority_kind is None
    request = g.entry(
        price=str(approval.entry_price), size=str(approval.quantity),
        symbol=approval.symbol, product=approval.family.value, coin="BTC",
    )
    envelope = wire.GateEnvelope(
        origin=wire.GateOrigin(provenance.origin.value),
        effect=wire.GateEffect.RISK_INCREASING,
        reference_symbol=provenance.reference_symbol,
        authority_ref=provenance.authority_ref,
        authority_kind=None,
        declared_stop=provenance.declared_stop,
        worst_entry_price=provenance.worst_entry_price,
        target_leverage=approval.target_leverage,
        margin_type=wire.MarginMode(approval.target_margin_type.value),
        ceiling_set_sha256=provenance.ceiling_set_sha256,
        guard_facts_sha256=provenance.guard_snapshot_sha256,
        facts_seq=provenance.guard_facts_seq,
        mark_event_ms=provenance.mark_event_ms,
        bracket_sha256=provenance.bracket_sha256,
    )
    return request, envelope


@pytest.fixture
def bridge() -> Bridge:
    """Native approval must succeed before the independent guard or any counterfactual runs."""
    case = on_book(
        family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), notional=D(100)),
        RiskBook.LIVE,
    )
    bracket_sha = canonical_sha256(case[1].brackets[0].model_dump())
    guard, ceilings, facts = _owned_world(bracket_sha)
    case = _mirror_owned_inputs(case, ceilings, facts)
    _assert_raw_fixture(case, bracket_sha)
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    approval = answer.approval
    assert isinstance(approval, ApprovedOrderIntent)
    request, envelope = _raw_output(approval)
    assert (request.price, request.size, envelope.declared_stop) == (D(100), D(1), D(99))
    assert envelope.guard_facts_sha256 == sha256(wire.encode(facts)).hexdigest()
    assert envelope.facts_seq == facts.facts_seq
    assert envelope.ceiling_set_sha256 == HUMAN_CEILING_SHA
    assert (envelope.mark_event_ms, envelope.bracket_sha256) == (NOW_UTC_NS // 1_000_000, bracket_sha)
    decision = guard.check(request, envelope=envelope)
    assert decision.verdict is rules.Verdict.PASS, decision
    return Bridge(guard, approval, request, envelope)


def test_native_approved_entry_passes_frozen_fake_guard(bridge: Bridge) -> None:
    assert bridge.guard.check(bridge.request, envelope=bridge.envelope).verdict is rules.Verdict.PASS


def test_human_ceiling_raw_output_counterfactual_is_refused(bridge: Bridge) -> None:
    """An independently simulated bad raw output, not an actually mutated decide()."""
    # Fraction oracle from GR-1: EP-S + f_v*(EP+S) + a*S, at the stated raw fields.
    unit_loss = F(100 - 99) + F(".0006") * (100 + 99) + F(".002") * 99
    assert unit_loss == F(6587, 5000)
    budget = F(".005") * 10_000
    assert F("37.953") * unit_loss <= budget < F("37.954") * unit_loss
    inside = replace(bridge.request, size=D("37.953"))
    outside = replace(bridge.request, size=D("37.954"))
    assert bridge.guard.check(inside, envelope=bridge.envelope).verdict is rules.Verdict.PASS
    refusal = bridge.guard.check(outside, envelope=bridge.envelope)
    assert refusal.verdict is rules.Verdict.REFUSED
    assert (refusal.code, refusal.kind) == (GuardCode.RISK_PER_TRADE, RefusalKind.CATEGORICAL)


@pytest.mark.parametrize("field", ["hash", "sequence", "ceiling"])
def test_fake_guard_never_adopts_an_unpublished_core_citation(bridge: Bridge, field: str) -> None:
    envelope = bridge.envelope
    if field == "hash":
        envelope = replace(envelope, guard_facts_sha256="0" * 64)
    elif field == "sequence":
        assert envelope.facts_seq is not None
        envelope = replace(envelope, facts_seq=envelope.facts_seq + 1)
    else:
        envelope = replace(envelope, ceiling_set_sha256="0" * 64)
    refusal = bridge.guard.check(bridge.request, envelope=envelope)
    assert refusal.verdict is rules.Verdict.REFUSED
    assert (refusal.code, refusal.kind) == (GuardCode.ENVELOPE_MISMATCH, RefusalKind.CATEGORICAL)
