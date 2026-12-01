"""R10 determinism (P4 plan R10 D1-D4 and D6, with a run-time D5 check; run on arm64 by R14).

Two explicit MANUAL decisions are pinned (no brain authority, so an authority gate on AI or LAB
origins cannot move them). ``golden`` asks for 25 percent of a fresh 10,000 USD virtual account in
BTCUSDT, beside a held ETHUSDT and XRPUSDT long of different sizes, two undispatched own
reservations, a USDT and a USDC pool, an asymmetric correlation matrix with one two-coin cluster
and different stress moves per coin and side. The stress cap clips it, so the pinned bytes carry
a binding constraint. ``two_venues`` is the same request beside a Bybit account that holds the
same bare symbol on another listing segment, two working entries and two trades closed in the
same nanosecond, a loss and a breakeven: their trade_ref order decides whether the re-entry clip
applies. Each complete answer, its legacy RiskCheckRecord (at the literal chain coordinates
below) and every hash they name are pinned by SHA-256 literals computed once on x86_64 (CPython
3.14, 2026-10-22); under ``linux_gate.py arm64`` (R14, H2) the same literals are the
cross-architecture comparison. No expected value is produced by the code under test in the
assertion that checks it: the record body hash and the verdict hash are also recomputed with the
standard library's json and hashlib.

H2 correction (2026-10-24, RK-S4b): the VENUE open-position utilization reports three instruments
(held ETH/XRP plus new BTC), limit six and headroom three. The old row reported quantity15 as
15 positions, giving used17/headroom-11. Only those two numeric leaves and their dependent answer,
approval, verdict and record hashes changed; inputs, policy and derived hashes remain pinned.
An independent old/new JSON leaf comparison and the existing H2 count oracle justified the ten
updated literals. Original literals stay in Git; assertions below check literal3/6/3 before hashes.

The current scenario explicitly sets the old tighter size/count/leverage limits as USER_SET.
The current user-approved loss limits and per-venue guard facts change their bound hashes;
the historical/current full JSON leaves were independently compared before updating these pins.

* D1: repeated evaluations, of one case and of freshly built cases, give byte-identical answers.
* D2: every set-like tuple and every mapping of the inputs (accounts, venue facts, listing rows of
  one bare symbol on two segments, pools, positions, working entries, reservations, outcomes),
  the policy and the stored derived object, in each of its orders (rotations for the longer
  ones), and seeded shuffles of all of them at once, give the pinned bytes, and the independent
  verifier accepts the pinned answer on each of them. The guard facts stay the authentic object
  and the ceiling view keeps its wire bytes (a mapping's insertion order is not part of them):
  those bytes are what the provenance names (R10 determinism design, guard wire boundary).
* D3: fresh interpreters with PYTHONHASHSEED 0, 1 and 4242 give the pinned bytes. They run
  without ``-I`` on purpose: ``-I`` implies ``-E``, which discards PYTHONHASHSEED. They are kept
  apart by ``-s -P -B`` and an environment whose only PYTHON* entries are the seed and the source
  path. In them (D5) every module-level clock, id and random source of time, datetime, uuid,
  random, secrets and os raises, also where a trader or trader_domain module bound it by name at
  import, and so do random.Random and SystemRandom instances made before; each child proves its
  traps before it decides. A name bound at import by any other module is not rebound:
  tests/architecture/test_risk_static.py forbids those imports in the risk code statically.
* D4: hostile global decimal contexts change no pinned byte: the cases built inside a prec 6
  ROUND_UP context with a narrow exponent range, and the intent and inputs revalidated, decided,
  verified and recorded inside prec 1, 3 and 6 contexts that trap Inexact and Rounded.
"""

import hashlib
import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import (
    ROUND_UP,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
    getcontext,
    localcontext,
)
from fractions import Fraction
from itertools import permutations
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    make_account,
    make_bybit_spec,
    make_outcome,
    make_pool,
    make_position,
    make_reservation,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.support import ULID_A, ULID_B, ULID_C, make_limits
from trader_domain import risk_evaluate
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import encode
from trader_domain.risk_book import ScopeKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import InstrumentRiskSpec, RiskInputs
from trader_domain.risk_intent import IntentOrigin, TradeIntent
from trader_domain.risk_limits import LIMIT_FAMILIES, LimitSetStatus, family_key
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, canonical_json
from trader_domain.risk_verdict import VerdictDecision, check_record
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
EVALUATION_UTC_NS: Final = 1_791_619_201_000_000_000
RECORD_UTC_NS: Final = 1_791_619_201_000_000_456
PREVIOUS_HASH: Final = "0123456789abcdef" * 4
ENGINE_VERSION: Final = "p4-r10"
STRESS_MOVES: Final = MappingProxyType(
    {
        ("BTC", LONG): D(".30"),
        ("BTC", SHORT): D(".32"),
        ("ETH", LONG): D(".28"),
        ("ETH", SHORT): D(".35"),
        ("XRP", LONG): D(".40"),
        ("XRP", SHORT): D(".38"),
    }
)
RHO: Final = MappingProxyType(
    {("BTC", "ETH"): D(".8"), ("BTC", "XRP"): D(".1"), ("ETH", "XRP"): D(".3")}
)
CLUSTERS: Final = (("BTC", "ETH"), ("XRP",))
"""BTC and ETH at rho .8 are one cluster at the registry's cluster_rho .60; XRP is alone."""

CLOSED_UTC_NS: Final = 1_791_618_601_000_000_000
"""Ten minutes before the evaluation: both closed trades of ``two_venues`` end here."""
LOSS_REF: Final = "trd_01JD0000000000000000000000"
EVEN_REF: Final = "trd_01JE0000000000000000000000"
"""The loss sorts before the breakeven, so the breakeven ends the loss run: no re-entry clip."""

GOLDEN: Final = MappingProxyType(
    {
        "answer": "4075c8cfc610633845ee6f6982d70c5dd517bd4e94a6bb4737c433fc1146332b",
        "record": "c365d6d538ba5b911ecec346d4646e4b410378199fb89439e2deb5c3f5850ac3",
        "verdict_hash": "37b43c372afd77b0dedbddc6f5393cd938f0771fa0619bc3519206a971ce9a32",
        "approval_hash": "74d96f7c01e16aba463828321878ea2e345bc54ac2c3ce109d710bfb4a1c497f",
        "record_hash": "aba1028346f5e33e0dad642d6a81eca2cbf172587872a508597ce588fab2f452",
        "inputs_hash": "a5f0fb006d4f729646ad8d954ae7cf1a1890eab889414e00947c42d0f281d071",
        "policy_hash": "8143073b93e4685890138f74c74ac5f42adb1912b7fab329649aec09b1114edb",
        "derived_hash": "bef9d9fd704aee3e8bf5343b9ad4254c02a7f2b9c72617782524411164ef0870",
    }
)
"""SHA-256 of the canonical GateAnswer text and of the record text, then the hashes they name."""

TWO_VENUES: Final = MappingProxyType(
    {
        "answer": "a5206b2e616273947e27577818ab01e3b0d04a0693200f7519ae72eec54ca2fb",
        "record": "242a3ab0763d15276e2bfb1d99730cf04f33656a0c850e7e4af162247c77c466",
        "verdict_hash": "6e68d09ed1fc355109d5885d5ec5a416b0ecaa89fd2560c176171588db03fde4",
        "approval_hash": "08cb394131065f0fe05033af937614878e4f7f76aa4e4ad11572907ba68181cb",
        "record_hash": "6908bf8d7f77fb7a74729daf9b8e15d6823514fdfa69728e171aa104b6fe1a9d",
        "inputs_hash": "ed296282f2edd44d30ed93a2adc2773a6e1b52b02f7c96ebec08d9a866a5dbff",
        "policy_hash": "7d5779c9e7946500bd7fcc2f3210cc7c15bfc7593edc6d7912680c3adbde46ff",
        "derived_hash": "e1805c84c8433ff2be22d45c07ca371a12688a2ada505d74088b0479cd6a0d06",
    }
)
"""``GOLDEN`` of ``two_venues``."""

_TEXTS: Final = ("answer", "record")


def _three_coins(*extra: InstrumentRiskSpec) -> FamilyCase:
    """The golden request, with ``extra`` listing rows beside the BTC, ETH and XRP perpetuals."""
    btc, eth, xrp = (
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in ("BTC", "ETH", "XRP")
    )
    held = tuple(
        make_position(
            symbol=spec.symbol,
            quantity=quantity,
            entry_price=D(100),
            stop_price=D(99),
            isolated_wallet=quantity * 100,
            leverage=1,
            liquidation_price=D(60),
            trade_ref=f"trd_{identity}",
        )
        for spec, quantity, identity in ((eth, D(".1"), ULID_B), (xrp, D(".05"), ULID_C))
    )
    # These tighter limits reproduce this test's clipped arithmetic as an explicitly
    # USER_SET scenario. The registry defaults remain the current HUMAN ceilings.
    limits = make_limits(
        {
            "risk.limits.max_risk_per_trade_fraction": D(".005"),
            "risk.limits.max_open_positions": 6,
            "risk.limits.max_leverage": 5,
            **{
                family_key(family, "max_leverage"): (
                    5
                    if family
                    in {ContractFamily.CRYPTO_PERPETUAL, ContractFamily.QUARTERLY_DELIVERY}
                    else 3
                )
                for family in LIMIT_FAMILIES
            },
        },
        status=LimitSetStatus.USER_SET,
    )
    intent, inputs, limits, state, derived, policy = family_case(
        btc,
        price=D(100),
        notional=D(2500),
        extra_specs=(eth, xrp, *extra),
        prices={"ETH": D(100), "XRP": D(100)},
        pools=(
            make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
            make_pool(
                asset="USDC",
                wallet_balance=D(1000),
                margin_balance=D(1000),
                available_balance=D(1000),
            ),
        ),
        positions=held,
        limits=limits,
    )
    reservations = tuple(
        make_reservation(
            reservation_id=f"res_{identity}",
            intent_id=f"ti_{identity}",
            symbol=spec.symbol,
            quantity=quantity,
            entry_price=D(100),
            stop_price=D(99),
            margin=quantity * 100,
            trade_ref=None,
            dispatched=False,
        )
        for spec, quantity, identity in ((eth, D(".002"), ULID_B), (xrp, D(".001"), ULID_C))
    )
    inputs = inputs.model_copy(update={"reservations": reservations}).canonical_snapshot()
    model = derived.cvar_model
    derived = replace(
        derived,
        cvar_model=replace(model, matrix=replace(model.matrix, values=RHO)),
        stress_moves=STRESS_MOVES,
    )
    terms = replace(policy.book_terms, stress_moves=STRESS_MOVES, clusters=CLUSTERS)
    return intent, inputs, limits, state, derived, replace(policy, book_terms=terms)


def test_pinned_case_uses_explicit_limits_and_exact_stress_boundary() -> None:
    """The clipped quantity is independently bounded at the signed 5x scenario."""
    for build in (golden_case, two_venue_case):
        case = build()
        intent, inputs, limits, _state, _derived, policy = case
        assert limits.status is LimitSetStatus.USER_SET
        assert limits.max_leverage == 5
        assert limits.max_open_positions == 6
        assert limits.max_risk_per_trade_fraction == D(".005")
        assert policy.guard is not None
        own = policy.guard.venues[VenueId.BINANCE]
        assert own.realized_day_net_usd == 0
        assert own.total_hwm_nav == 1
        assert not own.entry_blocked
        assert inputs.now_utc_ns == EVALUATION_UTC_NS
        assert intent.sizing is not None
        # min(30%-stress, one-fifth posted margin) is 20 USD/unit at 5x;
        # the .03 of the 10,000 USD venue budget permits 15 units exactly.
        budget = Fraction(10_000) * Fraction(".03")
        unit_stress = min(Fraction(100) * Fraction(".30"), Fraction(100, 5))
        assert 15 * unit_stress == budget
        assert Fraction("15.001") * unit_stress > budget
        answer = evaluate(*case)
        assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
        assert answer.verdict.binding_constraint is RiskCode.LIMIT_STRESS_LOSS
        assert answer.approval is not None
        assert answer.approval.quantity == D(15)
        assert answer.approval.target_leverage == 5
        assert verify_approval(*case, answer)


def golden_case() -> FamilyCase:
    """The pinned decision's six inputs, built only from explicit literals and support builders."""
    return _three_coins()


def two_venue_case() -> FamilyCase:
    """The golden request beside a Bybit account that holds BTCUSDT on the BYBIT_LINEAR segment,
    two working entries of the Binance account and two trades closed at ``CLOSED_UTC_NS``."""
    bybit = ContractVenue.BYBIT_LINEAR
    intent, inputs, limits, state, derived, policy = _three_coins(make_bybit_spec())
    (own,) = inputs.accounts
    # Two resting ETHUSDT entries: only their client order ids order them.
    own = own.model_copy(
        update={
            "working_entries": tuple(
                make_working_entry(
                    symbol="ETHUSDT",
                    price=D(100),
                    stop_price=D(99),
                    quantity=quantity,
                    client_order_id=f"ent-{identity}",
                )
                for quantity, identity in ((D(".001"), ULID_B), (D(".002"), ULID_C))
            )
        }
    )
    other = make_account(
        venue_id=VenueId.BYBIT,
        pools=(
            make_pool(
                venue=bybit,
                wallet_balance=D(1000),
                margin_balance=D(1000),
                available_balance=D(1000),
            ),
        ),
        positions=(
            make_position(
                symbol="BTCUSDT",
                venue=bybit,
                quantity=D(".2"),
                entry_price=D(100),
                stop_price=D(99),
                isolated_wallet=D(20),
                leverage=1,
                liquidation_price=D(60),
                trade_ref=f"trd_{ULID_A}",
            ),
        ),
    )
    # One R is 10 USD on 10 BTCUSDT from 100 to the 99 stop: .001 of the 10,000 USD account.
    outcomes = tuple(
        make_outcome(
            trade_ref=trade_ref,
            quantity=D(10),
            risk_fraction=D(".001"),
            r_net=r_net,
            pnl_net=r_net * 10,
            closed_utc_ns=CLOSED_UTC_NS,
        )
        for trade_ref, r_net in ((LOSS_REF, D(-1)), (EVEN_REF, D(0)))
    )
    inputs = inputs.model_copy(
        update={
            "accounts": (own, other),
            "venue_operating": (
                *inputs.venue_operating,
                make_venue_operating(venue_id=VenueId.BYBIT),
            ),
            "outcomes": outcomes,
        }
    ).canonical_snapshot()
    return intent, inputs, limits, state, derived, policy


PINNED: Final = MappingProxyType(
    {"golden": (golden_case, GOLDEN), "two_venues": (two_venue_case, TWO_VENUES)}
)
"""Each pinned decision: its builder and the SHA-256 literals of its bytes."""


def fingerprint(case: FamilyCase, answer: GateAnswer) -> dict[str, str]:
    """The complete answer and record texts with every hash they name (the compared bytes)."""
    verdict, approval = answer.verdict, answer.approval
    assert approval is not None
    assert verdict.policy_hash is not None
    assert verdict.derived_hash is not None
    approval.verify()
    record = check_record(case[0], answer.verdict, prev_hash=PREVIOUS_HASH, at_utc_ns=RECORD_UTC_NS)
    record.verify()
    return {
        "answer": canonical_json(answer),
        "record": record.to_json(),
        "verdict_hash": verdict.verdict_hash,
        "approval_hash": approval.approval_hash,
        "record_hash": record.record_hash,
        "inputs_hash": verdict.inputs_hash,
        "policy_hash": verdict.policy_hash,
        "derived_hash": verdict.derived_hash,
    }


def digests(texts: dict[str, str]) -> dict[str, str]:
    """``fingerprint`` with its two texts replaced by their SHA-256 (the shape of ``GOLDEN``)."""
    return {
        name: hashlib.sha256(value.encode("ascii")).hexdigest() if name in _TEXTS else value
        for name, value in texts.items()
    }


def _stdlib_sha256(value: object) -> str:
    """SHA-256 of sorted-key compact ASCII JSON written by the standard library, not the engine."""
    text = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


@pytest.mark.parametrize("name", list(PINNED))
def test_each_pinned_answer_and_record_match_every_pinned_sha256(name: str) -> None:
    build, pinned = PINNED[name]
    case = build()
    intent, inputs, _, _, _, policy = case
    assert intent.origin is IntentOrigin.MANUAL
    assert intent.authority_kind is None
    assert inputs.now_utc_ns == EVALUATION_UTC_NS
    assert policy.engine_version == ENGINE_VERSION
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert answer.verdict.reason_codes == (RiskCode.SIZE_CLIPPED, RiskCode.LIMIT_STRESS_LOSS)
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_STRESS_LOSS
    assert answer.verdict.approved_quantity == D(15)
    # RK-S4b counts the held ETH/XRP instruments plus the new BTC once, not 2 + quantity15.
    # These literal values justify the H2 reporting correction before any pinned hash check.
    (count,) = (
        row
        for row in answer.verdict.utilization
        if row.code is RiskCode.LIMIT_OPEN_POSITIONS and row.binding_scope is ScopeKind.VENUE
    )
    assert count.limit == D(6)
    assert count.used == D(3)
    assert count.headroom_after == D(3)
    assert verify_approval(*case, answer)
    texts = fingerprint(case, answer)
    assert digests(texts) == pinned
    body = json.loads(texts["record"])
    assert body.pop("record_hash") == pinned["record_hash"]
    assert body["prev_hash"] == PREVIOUS_HASH
    assert body["at_utc_ns"] == RECORD_UTC_NS
    assert _stdlib_sha256(body) == pinned["record_hash"]
    assert _stdlib_sha256(body["verdict"]) == pinned["verdict_hash"]
    assert body["verdict"]["inputs_hash"] == pinned["inputs_hash"]
    assert body["verdict"]["policy_hash"] == pinned["policy_hash"]
    assert body["verdict"]["derived_hash"] == pinned["derived_hash"]
    assert json.loads(texts["answer"])["approval"]["approval_hash"] == pinned["approval_hash"]


def test_the_two_venue_case_holds_what_its_orders_test() -> None:
    intent, inputs, *_ = two_venue_case()
    assert tuple(account.venue_id for account in inputs.accounts) == (
        VenueId.BINANCE,
        VenueId.BYBIT,
    )
    assert tuple(facts.venue_id for facts in inputs.venue_operating) == (
        VenueId.BINANCE,
        VenueId.BYBIT,
    )
    (other,) = inputs.accounts[1].positions
    assert other.symbol == intent.symbol
    assert other.key != intent.instrument_key
    btc = {spec.key for spec in inputs.instruments if spec.symbol == intent.symbol}
    assert btc == {intent.instrument_key, other.key}
    entries = inputs.accounts[0].working_entries
    assert len({entry.client_order_id for entry in entries}) == len(entries) == 2
    assert len({(entry.venue, entry.symbol) for entry in entries}) == 1
    loss, even = inputs.outcomes
    assert (loss.trade_ref, even.trade_ref) == (LOSS_REF, EVEN_REF)
    assert loss.closed_utc_ns == even.closed_utc_ns == CLOSED_UTC_NS
    assert loss.key == even.key == intent.instrument_key
    assert loss.is_loss
    assert not even.is_loss


def test_repeated_evaluations_of_one_case_and_of_fresh_cases_give_identical_bytes() -> None:
    for build, pinned in PINNED.values():
        case = build()
        first = fingerprint(case, evaluate(*case))
        assert all(fingerprint(case, evaluate(*case)) == first for _ in range(3))
        for _ in range(3):
            fresh = build()
            assert fingerprint(fresh, evaluate(*fresh)) == first
        assert digests(first) == pinned


def test_the_compared_bytes_follow_the_inputs_and_the_chain_coordinates() -> None:
    # The equalities of this file are not vacuous: one changed reservation changes the inputs
    # hash, the verdict and the record; the chain coordinates change the record alone.
    case = golden_case()
    answer = evaluate(*case)
    rows = case[1].reservations
    larger = rows[0].model_copy(update={"quantity": D(".003"), "margin": D(".3")})
    changed_inputs = case[1].model_copy(update={"reservations": (larger, *rows[1:])})
    changed = (case[0], changed_inputs, *case[2:])
    moved = digests(fingerprint(changed, evaluate(*changed)))
    for name in ("answer", "record", "verdict_hash", "approval_hash", "record_hash", "inputs_hash"):
        assert moved[name] != GOLDEN[name], name
    assert moved["policy_hash"] == GOLDEN["policy_hash"]
    assert moved["derived_hash"] == GOLDEN["derived_hash"]
    later = check_record(
        case[0], answer.verdict, prev_hash=PREVIOUS_HASH, at_utc_ns=RECORD_UTC_NS + 1
    )
    genesis = check_record(case[0], answer.verdict, prev_hash=GENESIS_HASH, at_utc_ns=RECORD_UTC_NS)
    hashes = {later.record_hash, genesis.record_hash, GOLDEN["record_hash"]}
    assert len(hashes) == 3
    assert later.verdict == genesis.verdict
    assert _stdlib_sha256(later.verdict) == GOLDEN["verdict_hash"]


def test_the_trade_ref_order_of_a_closing_tie_decides_the_reentry_clip() -> None:
    # The outcome order D2 permutes is not vacuous: with the trade references swapped the loss
    # sorts last, the re-entry clip applies and the approved quantity falls to the lost 10.
    case = two_venue_case()
    swapped = tuple(
        row.model_copy(update={"trade_ref": EVEN_REF if row.trade_ref == LOSS_REF else LOSS_REF})
        for row in case[1].outcomes
    )
    changed = (case[0], case[1].model_copy(update={"outcomes": swapped}), *case[2:])
    answer = evaluate(*changed)
    assert answer.approval is not None
    assert answer.verdict.approved_quantity == D(10)
    assert verify_approval(*changed, answer)
    moved = digests(fingerprint(changed, answer))
    assert all(moved[name] != TWO_VENUES[name] for name in _TEXTS)
    assert moved["inputs_hash"] != TWO_VENUES["inputs_hash"]


# --- D2: orders ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Slot:
    """One set-like tuple or mapping of the case: its rows, and the case rebuilt with new rows."""

    rows: Callable[[FamilyCase], tuple[Any, ...]]
    put: Callable[[FamilyCase, tuple[Any, ...]], FamilyCase]


def _inputs_slot(name: str) -> _Slot:
    def put(case: FamilyCase, rows: tuple[Any, ...]) -> FamilyCase:
        return (case[0], case[1].model_copy(update={name: rows}), *case[2:])

    return _Slot(lambda case: tuple(getattr(case[1], name)), put)


def _account_slot(name: str) -> _Slot:
    """A collection of the Binance account (the venue of the decision), left in its place."""

    def rows(case: FamilyCase) -> tuple[Any, ...]:
        account = case[1].account(VenueId.BINANCE)
        assert account is not None
        return tuple(getattr(account, name))

    def put(case: FamilyCase, rows: tuple[Any, ...]) -> FamilyCase:
        accounts = tuple(
            account.model_copy(update={name: rows})
            if account.venue_id is VenueId.BINANCE
            else account
            for account in case[1].accounts
        )
        return (case[0], case[1].model_copy(update={"accounts": accounts}), *case[2:])

    return _Slot(rows, put)


def _with_policy(case: FamilyCase, **changes: Any) -> FamilyCase:
    return (*case[:5], replace(case[5], **changes))


def _with_terms(case: FamilyCase, **changes: Any) -> FamilyCase:
    return _with_policy(case, book_terms=replace(case[5].book_terms, **changes))


def _with_derived(case: FamilyCase, **changes: Any) -> FamilyCase:
    return (*case[:4], replace(case[4], **changes), case[5])


def _with_model(case: FamilyCase, **changes: Any) -> FamilyCase:
    return _with_derived(case, cvar_model=replace(case[4].cvar_model, **changes))


def _ceiling_slot(name: str) -> _Slot:
    def rows(case: FamilyCase) -> tuple[Any, ...]:
        assert case[5].ceiling is not None
        return tuple(getattr(case[5].ceiling, name).items())

    def put(case: FamilyCase, items: tuple[Any, ...]) -> FamilyCase:
        assert case[5].ceiling is not None
        changes: dict[str, Any] = {name: dict(items)}
        return _with_policy(case, ceiling=replace(case[5].ceiling, **changes))

    return _Slot(rows, put)


def _spreads(case: FamilyCase) -> tuple[Any, ...]:
    assert case[5].ceiling is not None
    return tuple(case[5].ceiling.liquidity.max_spread_bps.items())


def _put_spreads(case: FamilyCase, items: tuple[Any, ...]) -> FamilyCase:
    ceiling = case[5].ceiling
    assert ceiling is not None
    liquidity = replace(ceiling.liquidity, max_spread_bps=dict(items))
    return _with_policy(case, ceiling=replace(ceiling, liquidity=liquidity))


def _cluster_members(case: FamilyCase) -> tuple[Any, ...]:
    return next(group for group in case[5].book_terms.clusters if len(group) > 1)


def _put_cluster_members(case: FamilyCase, members: tuple[Any, ...]) -> FamilyCase:
    groups = case[5].book_terms.clusters
    return _with_terms(
        case, clusters=tuple(members if set(group) == set(members) else group for group in groups)
    )


SLOTS: Final = MappingProxyType(
    {
        **{
            name: _inputs_slot(name)
            for name in (
                "instruments",
                "markets",
                "fees",
                "brackets",
                "coin_mappings",
                "reservations",
            )
        },
        "pools": _account_slot("pools"),
        "positions": _account_slot("positions"),
        "funding": _Slot(
            lambda case: case[5].funding, lambda case, rows: _with_policy(case, funding=rows)
        ),
        "terms.stress_moves": _Slot(
            lambda case: tuple(case[5].book_terms.stress_moves.items()),
            lambda case, rows: _with_terms(case, stress_moves=dict(rows)),
        ),
        "terms.clusters": _Slot(
            lambda case: case[5].book_terms.clusters,
            lambda case, rows: _with_terms(case, clusters=rows),
        ),
        "terms.cluster_members": _Slot(_cluster_members, _put_cluster_members),
        **{
            f"ceiling.{name}": _ceiling_slot(name) for name in ("values", "max_slippage_bps", "f_v")
        },
        "ceiling.liquidity.max_spread_bps": _Slot(_spreads, _put_spreads),
        "derived.instruments": _Slot(
            lambda case: case[4].instruments,
            lambda case, rows: _with_derived(case, instruments=rows),
        ),
        "derived.stress_moves": _Slot(
            lambda case: tuple(case[4].stress_moves.items()),
            lambda case, rows: _with_derived(case, stress_moves=dict(rows)),
        ),
        "matrix.values": _Slot(
            lambda case: tuple(case[4].cvar_model.matrix.values.items()),
            lambda case, rows: _with_model(
                case, matrix=replace(case[4].cvar_model.matrix, values=dict(rows))
            ),
        ),
        "matrix.groups": _Slot(
            lambda case: tuple(case[4].cvar_model.matrix.groups.items()),
            lambda case, rows: _with_model(
                case, matrix=replace(case[4].cvar_model.matrix, groups=dict(rows))
            ),
        ),
        "scenarios.sigmas": _Slot(
            lambda case: tuple(case[4].cvar_model.scenarios.sigmas.items()),
            lambda case, rows: _with_model(
                case, scenarios=replace(case[4].cvar_model.scenarios, sigmas=dict(rows))
            ),
        ),
        **{name: _inputs_slot(name) for name in ("accounts", "venue_operating", "outcomes")},
        "working_entries": _account_slot("working_entries"),
    }
)
"""Every set-like tuple and mapping of the pinned cases. Not the guard facts, not the ceiling's
allowed_families (their order is part of the ceiling wire bytes), not the limit set's family
tuples (bound by its hash) and no ordered series (scenario days and moves, tiers, sessions)."""

_ONE_VENUE_ONLY: Final = ("accounts", "venue_operating", "outcomes", "working_entries")
SLOTS_OF: Final = MappingProxyType(
    {
        "golden": tuple(name for name in SLOTS if name not in _ONE_VENUE_ONLY),
        "two_venues": tuple(SLOTS),
    }
)
"""The slots each pinned case has two rows or more in (the golden has one venue, no outcomes and
no working entries)."""

_ALL_ORDERS_UP_TO: Final = 4


def _orders(size: int) -> list[tuple[int, ...]]:
    """Every order but the given one; for longer rows each rotation, forwards and backwards."""
    identity = tuple(range(size))
    if size <= _ALL_ORDERS_UP_TO:
        candidates = list(permutations(identity))
    else:
        rotations = [identity[shift:] + identity[:shift] for shift in range(size)]
        candidates = rotations + [tuple(reversed(order)) for order in rotations]
    return [order for order in dict.fromkeys(candidates) if order != identity]


def _ceiling_bytes(case: FamilyCase) -> bytes:
    assert case[5].ceiling is not None
    return encode(case[5].ceiling)


@pytest.mark.parametrize(
    ("case_name", "name"), [(case, slot) for case in PINNED for slot in SLOTS_OF[case]]
)
def test_every_order_of_each_set_like_tuple_and_mapping_gives_the_pinned_bytes(
    case_name: str, name: str
) -> None:
    build, pinned = PINNED[case_name]
    case = build()
    original = evaluate(*case)
    slot = SLOTS[name]
    rows = slot.rows(case)
    orders = _orders(len(rows))
    assert orders, f"{name} has a single row; its order cannot be tested"
    for order in orders:
        reordered = slot.put(case, tuple(rows[index] for index in order))
        assert slot.rows(reordered) != rows
        assert reordered[5].guard is case[5].guard
        assert _ceiling_bytes(reordered) == _ceiling_bytes(case)
        assert digests(fingerprint(reordered, evaluate(*reordered))) == pinned, order
        assert verify_approval(*reordered, original), order


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("case_name", list(PINNED))
def test_seeded_shuffles_of_every_tuple_and_mapping_at_once_give_the_pinned_bytes(
    case_name: str, seed: int
) -> None:
    build, pinned = PINNED[case_name]
    names = SLOTS_OF[case_name]
    case = build()
    original = evaluate(*case)
    shuffler = random.Random(seed)  # noqa: S311 - a reproducible test order, not a secret
    shuffled = case
    for name in names:
        rows = list(SLOTS[name].rows(shuffled))
        shuffler.shuffle(rows)
        shuffled = SLOTS[name].put(shuffled, tuple(rows))
    assert sum(SLOTS[name].rows(shuffled) != SLOTS[name].rows(case) for name in names) >= (
        len(names) // 2
    )
    assert shuffled[5].guard is case[5].guard
    assert _ceiling_bytes(shuffled) == _ceiling_bytes(case)
    assert digests(fingerprint(shuffled, evaluate(*shuffled))) == pinned
    assert verify_approval(*shuffled, original)


# --- D3: hash seeds (and D5: no host clock, id or random source) --------------------------------

_SEEDS: Final = ("0", "1", "4242")
_CHILD: Final = """
import datetime, json, os, random, secrets, sys, time, types, uuid
from tests.unit.risk import test_determinism as pinned
from trader_domain import risk_evaluate
def bomb(*args, **kwargs):
    raise AssertionError("the decision read a host clock, an id or a random source")
class Datetime(datetime.datetime):
    now = utcnow = today = classmethod(bomb)
class Date(datetime.date):
    today = classmethod(bomb)
classes = {datetime.datetime: Datetime, datetime.date: Date}
earlier, system = random.Random(7), random.SystemRandom()
planted = types.ModuleType("trader_domain.planted_clock")
planted.time_ns = time.time_ns
sys.modules[planted.__name__] = planted
for name in ("random", "getrandbits", "randbytes"):
    setattr(random.Random, name, bomb)
originals = {}
for owner, names in (
    (time, ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns",
            "process_time", "process_time_ns", "thread_time", "thread_time_ns", "clock_gettime",
            "clock_gettime_ns", "gmtime", "localtime", "ctime", "asctime", "strftime")),
    (datetime, ("datetime", "date")),
    (uuid, ("getnode", "uuid1", "uuid4", "uuid6", "uuid7", "uuid8")),
    (random, (*random.__all__, "_urandom")),
    (secrets, tuple(name for name in secrets.__all__ if name != "compare_digest")),
    (os, ("urandom", "getrandom")),
):
    for name in names:
        if hasattr(owner, name):
            original = getattr(owner, name)
            originals[id(original)] = (original, classes.get(original, bomb))
            setattr(owner, name, originals[id(original)][1])
for module_name, module in tuple(sys.modules.items()):
    if module_name.partition(".")[0] in ("trader", "trader_domain"):
        for attribute, value in tuple(getattr(module, "__dict__", {}).items()):
            found = originals.get(id(value))
            if found is not None and found[0] is value:
                setattr(module, attribute, found[1])
def trapped(probe):
    try:
        probe()
    except AssertionError:
        return True
    return False
probes = (
    time.time_ns, planted.time_ns, datetime.datetime.now, datetime.date.today, uuid.uuid4,
    random.random, random.Random, earlier.random, lambda: earlier.choice("ab"), system.random,
    secrets.token_hex, os.urandom,
)
fingerprints = {}
for name, (build, _) in pinned.PINNED.items():
    case = build()
    fingerprints[name] = pinned.fingerprint(case, risk_evaluate.evaluate(*case))
print(json.dumps({
    "seed": os.environ["PYTHONHASHSEED"],
    "randomized": sys.flags.hash_randomization,
    "str_hash": hash("determinism"),
    "module": risk_evaluate.__file__,
    "trapped": [trapped(probe) for probe in probes],
    "fingerprints": fingerprints,
}))
"""
_PROBES: Final = 12
"""The trap probes of ``_CHILD``: module clocks and ids, a name bound before the traps in a
trader_domain module, datetime, and random.Random and SystemRandom instances made before."""
# The children import the very sources this process imported, whatever is installed.
_SOURCE_ROOT: Final = Path(risk_evaluate.__file__).resolve().parents[1]


def _child(seed: str) -> dict[str, Any]:
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("PYTHON")
    }
    environment["PYTHONHASHSEED"] = seed
    environment["PYTHONPATH"] = os.pathsep.join((str(_SOURCE_ROOT), str(PROJECT_ROOT)))
    done = subprocess.run(
        [sys.executable, "-s", "-P", "-B", "-c", _CHILD],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr
    result: dict[str, Any] = json.loads(done.stdout)
    return result


def test_fresh_interpreters_with_three_hash_seeds_give_the_pinned_bytes() -> None:
    expected: dict[str, dict[str, str]] = {}
    for name, (build, pinned) in PINNED.items():
        case = build()
        expected[name] = fingerprint(case, evaluate(*case))
        assert digests(expected[name]) == pinned
    children = [_child(seed) for seed in _SEEDS]
    for seed, child in zip(_SEEDS, children, strict=True):
        assert child["seed"] == seed
        assert child["randomized"] == (0 if seed == "0" else 1)
        assert Path(child["module"]).resolve() == Path(risk_evaluate.__file__).resolve()
        assert child["trapped"] == [True] * _PROBES, seed
        assert child["fingerprints"] == expected, seed
    # The seeds really differed: one string hashed three ways.
    assert len({child["str_hash"] for child in children}) == len(_SEEDS)


# --- D4: the ambient decimal context ------------------------------------------------------------

_TRAPPING: Final = (Inexact, Rounded, InvalidOperation, DivisionByZero, Overflow)


@pytest.mark.parametrize("name", list(PINNED))
def test_cases_built_inside_a_hostile_global_decimal_context_give_the_pinned_bytes(
    name: str,
) -> None:
    build, pinned = PINNED[name]
    ambient = str(getcontext())
    with localcontext(Context(prec=6, rounding=ROUND_UP, Emin=-9, Emax=9)):
        case = build()
        observed = digests(fingerprint(case, evaluate(*case)))
    assert str(getcontext()) == ambient
    assert observed == pinned


@pytest.mark.parametrize("prec", [1, 3, 6])
@pytest.mark.parametrize("name", list(PINNED))
def test_a_trapping_low_precision_context_changes_no_decision_check_or_record_byte(
    name: str, prec: int
) -> None:
    # The support builders compute in the ambient context, so the case is built outside. Inside,
    # the intent and the inputs are revalidated from their canonical text, decided, verified and
    # recorded: any rounding by the ambient context would raise Inexact or Rounded.
    build, pinned = PINNED[name]
    built = build()
    ambient = str(getcontext())
    hostile = Context(prec=prec, rounding=ROUND_UP, Emin=-9, Emax=9, traps=list(_TRAPPING))
    with localcontext(hostile):
        intent = TradeIntent.model_validate_json(canonical_json(built[0]))
        inputs = RiskInputs.model_validate_json(canonical_json(built[1]))
        case: FamilyCase = (intent, inputs, *built[2:])
        answer = evaluate(*case)
        assert verify_approval(*case, answer)
        observed = digests(fingerprint(case, answer))
    assert str(getcontext()) == ambient
    assert observed == pinned
