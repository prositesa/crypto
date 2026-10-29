"""Mandatory captured-source cash admission in the existing atomic memory commit.

All executable baselines are real evaluator/verifier/v2 results on explicitly
modeled accounts. A cash refusal publishes nothing; it is not a v2-replayed
rejection, durable restoration, fresh-source certificate or LIVE permission.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from threading import Event
from types import MappingProxyType
from typing import Any, Final, Literal

import pytest

from tests.unit.risk import test_memory_store as fixtures
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_fees, make_pool, make_reservation
from tests.unit.risk.test_memory_store import (
    _clock_config,
    _close,
    _close_case,
    _fee_boundary_case,
    _fee_boundary_unit,
    _native_ledger,
    _repo,
    _snapshot,
    _unit,
)
from tests.unit.risk.test_reservation_factory import _case as family_factory_case
from trader.risk import memory_store
from trader.risk.cash import (
    OpeningCashRequirement,
    opening_cash_requirement_from_context,
    rederived_native_amount,
)
from trader.risk.memory_store import (
    CashBudgetRejected,
    CashPublication,
    Committed,
    DecisionReceipt,
    EvaluationRequest,
    MemoryRiskRepository,
    PreparedDecision,
    Stale,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationSpec,
    apply_fill,
    confirm_terminal,
    empty_ledger,
    mark_dispatched,
    mark_unknown,
    reservation_views,
    reserve,
)
from trader_domain.risk_verify import verify_approval

D = Decimal


def _cash(unit: PreparedDecision) -> OpeningCashRequirement:
    assert unit.context is not None
    return opening_cash_requirement_from_context(
        unit.context.context_bytes,
        expected_context_hash=unit.context.context_hash,
        expected_release_sha256=unit.context.release_sha256,
        expected_record_bytes=unit.records[-1].to_json().encode("ascii"),
    )


def _unchanged(repo: MemoryRiskRepository, before: Any, unit: PreparedDecision) -> None:
    assert repo._root is before
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None


def _first_receipt(repo: MemoryRiskRepository, available: Decimal) -> DecisionReceipt:
    case = _fee_boundary_case("BTC", available=available, identity=1)
    receipt = repo.lookup(EvaluationRequest(case[0]))
    assert receipt is not None
    assert receipt.cash is not None
    return receipt


_SHORT: Final = (
    "retained cash holds (each the larger of its original and its re-derived amount) "
    "plus new opening cost exceed raw available balance"
)


def _exact(cash: CashPublication) -> None:
    """House types: each charged amount an exact Decimal, every sum an exact Fraction."""
    assert all(type(view.native_amount) is Decimal for view in cash.prior_holds)
    assert type(cash.held_native) is Fraction
    assert type(cash.total_native) is Fraction


def test_real_750_legacy_approval_is_cash_refused_without_any_publication() -> None:
    repo, unit, case = _fee_boundary_unit(D(750))
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D("2.498")
    assert unit.answer.approval.target_leverage == 1
    assert verify_approval(*case, unit.answer)
    first = _first_receipt(repo, D(750))
    assert first.cash is not None
    new = _cash(unit)
    assert first.cash.requirement.native_amount == D("500.25")
    assert new.e_usd == new.v_usd == Fraction(2_499_249, 10_000)
    assert Fraction(500) + new.v_usd <= 750
    assert Fraction(first.cash.requirement.native_amount) + Fraction(new.native_amount) == Fraction(
        7_501_749, 10_000
    )
    before, snapshot = repo._root, _snapshot(repo)
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
    assert result.held_native is not None
    assert result.new_native is not None
    assert result.available_native == D(750)
    assert result.held_native == Fraction(2001, 4)
    assert result.new_native == D("249.9249")
    assert result.baseline_record_hash == unit.records[-1].record_hash
    assert not hasattr(result, "answer")
    assert not hasattr(result, "approval")
    assert not hasattr(result, "reservation_spec")
    assert _snapshot(repo) == snapshot
    _unchanged(repo, before, unit)


def test_two_nonzero_fees_equality_installs_cash_context_and_ledger_once() -> None:
    repo, unit, case = _fee_boundary_unit(D("1000.5"))
    assert verify_approval(*case, unit.answer)
    baseline = canonical_bytes(plain_object(unit.answer))
    before = _snapshot(repo)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    receipt, snapshot = result.receipt, _snapshot(repo)
    cash = receipt.cash
    assert cash is not None
    assert cash.before == before.stamp
    assert cash.baseline_record_hash == receipt.records[-1].record_hash
    assert cash.available_native == D("1000.5")
    assert cash.held_native == Fraction(2001, 4)
    assert cash.requirement.native_amount == D("500.25")
    assert cash.total_native == Fraction(2001, 2)
    assert len(cash.prior_holds) == 1
    assert len(snapshot.cash_holds) == len(snapshot.ledger.items) == 2
    assert (
        sum((Fraction(view.native_amount) for view in snapshot.cash_holds), Fraction(0))
        == cash.total_native
    )
    assert snapshot.stamp == receipt.after
    assert repo.lookup(unit.request) == receipt
    anchor = repo.load_context(cash.baseline_record_hash)
    assert anchor is not None
    assert anchor.context_bytes == cash.requirement.context_bytes
    assert anchor.record_bytes == cash.requirement.expected_record_bytes
    assert canonical_bytes(plain_object(receipt.answer)) == baseline
    # The unchanged baseline v2 answer is APPROVED, not a fabricated cash refusal.
    assert receipt.answer.approval is not None


def test_former_both_nonzero_tiny_positive_is_honestly_now_cash_refused() -> None:
    repo, unit, case = _fee_boundary_unit(D("1000.25000001"))
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(5)
    assert verify_approval(*case, unit.answer)
    assert _cash(unit).native_amount == D("500.25")
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
    assert result.held_native is not None
    assert result.new_native is not None
    assert result.held_native + Fraction(result.new_native) == Fraction(2001, 2)
    _unchanged(repo, before, unit)


def _reread(
    case: FamilyCase,
    *,
    held: str = "BTCUSDT",
    price: Decimal | None = None,
    taker: Decimal | None = None,
    last: Literal["kept", "missing", "stale"] = "kept",
    available: Decimal | None = None,
    stamp: Literal["fee", "account"] | None = None,
) -> FamilyCase:
    """The same entry decided on its own later read: another epoch (D3, R11 F1).

    Only the named sources of the ``held`` row, the paying pool or one timestamp change.
    """
    raw = case[1]
    markets = []
    for original in raw.markets:
        row = original
        if row.symbol == held:
            mark = row.mark
            assert mark is not None
            if price is not None:
                mark = mark.model_copy(update={"mark_price": price, "index_price": price})
                row = row.model_copy(update={"mark": mark, "last_price": price})
            if last == "missing":
                row = row.model_copy(update={"last_price": None, "last_price_as_of_utc_ns": None})
            elif last == "stale":
                stale = raw.now_utc_ns - case[5].book_terms.max_price_age_ns - 1
                row = row.model_copy(update={"last_price_as_of_utc_ns": stale})
        markets.append(row)
    fees = tuple(
        row.model_copy(
            update={
                "taker_rate": row.taker_rate if taker is None else taker,
                "as_of_utc_ns": row.as_of_utc_ns - (1 if stamp == "fee" else 0),
            }
        )
        if row.symbol == held
        else row
        for row in raw.fees
    )
    account = raw.accounts[0]
    pools = tuple(
        pool.model_copy(
            update={"available_balance": pool.available_balance if available is None else available}
        )
        for pool in account.pools
    )
    stamped = account.as_of_utc_ns - (1 if stamp == "account" else 0)
    inputs = raw.model_copy(
        update={
            "markets": tuple(markets),
            "fees": fees,
            "accounts": (account.model_copy(update={"pools": pools, "as_of_utc_ns": stamped}),),
        }
    )
    return case[0], RiskInputs.model_validate(plain_object(inputs)).canonical_snapshot(), *case[2:]


@pytest.mark.parametrize("changed", ["fee_timestamp", "account_timestamp", "available"])
def test_a_later_read_rederives_the_retained_hold_and_binds_it_once(changed: str) -> None:
    """R11 F1 replaces the one-epoch refusal: each read is its own financial epoch."""
    repo, _, case = _fee_boundary_unit(D("1000.5"))
    first = _first_receipt(repo, D("1000.5")).cash
    assert first is not None
    if changed == "available":
        case = _reread(case, available=D("1001.5"))
    else:
        case = _reread(case, stamp="fee" if changed == "fee_timestamp" else "account")
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    new = _cash(unit)
    assert new.financial_projection != first.requirement.financial_projection
    stored = _snapshot(repo).cash_holds
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    cash = result.receipt.cash
    assert cash is not None
    assert cash.available_native == (D("1001.5") if changed == "available" else D("1000.5"))
    # Counted once, at its unchanged original amount; no other pool or hold is added.
    assert cash.held_native == Fraction(first.requirement.native_amount) == Fraction(2001, 4)
    assert cash.total_native == cash.held_native + Fraction(new.native_amount)
    assert cash.prior_holds == stored
    assert isinstance(cash, CashPublication)
    _exact(cash)
    assert _snapshot(repo).cash_holds[:1] == stored


def test_a_later_read_never_lowers_a_retained_hold() -> None:
    """Cheaper at the later read (BTC fee 0: 500), the hold still charges its original 500.25."""
    repo, _, case = _fee_boundary_unit(D("1000.5"))
    first = _first_receipt(repo, D("1000.5")).cash
    assert first is not None
    case = _reread(case, taker=D(0), available=D("1000.25"))
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(5)
    assert verify_approval(*case, unit.answer)
    new = _cash(unit)
    lower = rederived_native_amount(first.requirement, new)
    assert lower == D(500) < first.requirement.native_amount
    # With the lower amount the entry would fit exactly; with the original it does not.
    assert Fraction(lower) + Fraction(new.native_amount) == Fraction(D("1000.25"))
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
    assert result.detail == _SHORT
    assert result.available_native == D("1000.25")
    assert result.held_native == Fraction(2001, 4)
    assert result.new_native == D("500.25")
    _unchanged(repo, before, unit)


def test_a_retained_hold_of_another_release_is_never_rederived(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, _, case = _fee_boundary_unit(D("1000.5"))
    # A supplied fixture release is valid v2 evidence but differs from the prior
    # hold's release. No production policy/default is patched.
    with monkeypatch.context() as patch:
        patch.setattr(fixtures, "RELEASE", "e" * 64)
        unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason == "SOURCE_CHANGED"
    assert result.detail == (
        "retained hold cannot be re-derived at this epoch: "
        "a hold of another release cannot be re-derived"
    )
    assert result.held_native is None
    _unchanged(repo, before, unit)


@pytest.mark.parametrize(
    ("available", "binds"), [("1005.5", True), ("1005.49999999", False), ("1000.5", False)]
)
def test_a_hold_rederived_higher_at_a_later_read_is_charged_at_the_exact_boundary(
    available: str, *, binds: bool
) -> None:
    """The mark fell below the held long's price (99 < 100): its cash rises to 505.25.

    On ONE read, 1000.5 holds both entries exactly (500.25 + 500.25). On the later
    read the re-derived hold alone refuses the same new entry.
    """
    repo, _, case = _fee_boundary_unit(D("1000.5"))
    first = _first_receipt(repo, D("1000.5")).cash
    assert first is not None
    case = _reread(case, price=D(99), available=D(available))
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(5)
    assert verify_approval(*case, unit.answer)
    new = _cash(unit)
    assert new.native_amount == D("500.25")
    assert rederived_native_amount(first.requirement, new) == D("505.25")
    stored = _snapshot(repo).cash_holds
    before = repo._root
    result = repo.commit(unit)
    if binds:
        assert isinstance(result, Committed)
        cash = result.receipt.cash
        assert cash is not None
        assert cash.held_native == Fraction(2021, 4)
        assert cash.total_native == Fraction(D(available)) == Fraction(2011, 2)
        assert cash.prior_holds == (replace(stored[0], native_amount=D("505.25")),)
        assert isinstance(cash, CashPublication)
        _exact(cash)
        # The stored hold itself is never rewritten by a later read.
        assert _snapshot(repo).cash_holds[:1] == stored
        assert stored[0].native_amount == D("500.25")
        return
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
    assert result.detail == _SHORT
    assert result.held_native == Fraction(2021, 4)
    assert result.new_native == D("500.25")
    assert result.held_native + Fraction(D("500.25")) > Fraction(D(available))
    if available == "1000.5":
        assert Fraction(first.requirement.native_amount) + Fraction(D("500.25")) == Fraction(
            D(available)
        )
    _unchanged(repo, before, unit)


@pytest.mark.parametrize("last", ["missing", "stale"])
def test_a_held_symbol_without_its_rederivation_source_keeps_the_entry_refused(
    last: Literal["missing", "stale"],
) -> None:
    """L0 needs no last price of a held symbol; re-deriving its cash does (fail-closed)."""
    repo, _, case = _fee_boundary_unit(D("1000.5"))
    case = _reread(case, last=last)
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason == "SOURCE_CHANGED"
    assert result.detail.startswith("retained hold cannot be re-derived at this epoch: ")
    assert re.search(r"last price (for|of) USD_M:BTCUSDT", result.detail) is not None
    assert result.held_native is None
    assert result.new_native == D("500.25")
    _unchanged(repo, before, unit)


# Several retained holds (RK-T06's shape): EVERY hold is derived again and summed once.
_POOL_COINS: Final = ("BTC", "ETH", "SOL", "XRP")


def _pool_case(coin: str, *, available: Decimal, identity: int) -> FamilyCase:
    """_fee_boundary_case on a read that lists all four coins at 100 (fee .0005 each)."""
    others = tuple(other for other in _POOL_COINS if other != coin)
    pool = make_pool(available_balance=available)
    assert D(0) < available <= pool.wallet_balance
    raw = family_case(
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        notional=D(500),
        extra_specs=tuple(family_spec(other, ContractFamily.CRYPTO_PERPETUAL) for other in others),
        prices=dict.fromkeys(others, D(100)),
        pools=(pool,),
    )
    fees = tuple(
        make_fees(spec.symbol, spec.venue).model_copy(update={"taker_rate": D(".0005")})
        for spec in raw[1].instruments
    )
    inputs = RiskInputs.model_validate(
        plain_object(raw[1].model_copy(update={"fees": fees}))
    ).canonical_snapshot()
    intent = TradeIntent.model_validate(
        {**plain_object(raw[0]), "strategy_version_id": f"brk_vol@v1.2#{identity:08x}"}
    )
    return intent, inputs, *raw[2:5], replace(raw[5], reservation_id=f"pool-{identity}")


def _on_book(repo: MemoryRiskRepository, case: FamilyCase) -> PreparedDecision:
    """``case`` decided now: its read lists the stored reservations, at the stored state."""
    snapshot = _snapshot(repo)
    inputs = RiskInputs.model_validate(
        plain_object(
            case[1].model_copy(update={"reservations": reservation_views(snapshot.ledger).views})
        )
    ).canonical_snapshot()
    chosen = case[0], inputs, case[2], snapshot.states[0], case[4], case[5]
    unit = _unit(repo, chosen)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(5)
    assert verify_approval(*chosen, unit.answer)
    return unit


def _two_holds() -> tuple[MemoryRiskRepository, tuple[OpeningCashRequirement, ...]]:
    """BTC then ETH bound on ONE read (one epoch): two positive 500.25 holds in one pool."""
    first = _pool_case("BTC", available=D("1505.75"), identity=11)
    repo = _repo(first)
    held: list[OpeningCashRequirement] = []
    for case in (first, _pool_case("ETH", available=D("1505.75"), identity=12)):
        result = repo.commit(_on_book(repo, case))
        assert isinstance(result, Committed)
        cash = result.receipt.cash
        assert cash is not None
        # Same epoch: no re-derivation, each prior hold at its original amount.
        assert cash.held_native == len(held) * Fraction(2001, 4)
        held.append(cash.requirement)
    assert [view.native_amount for view in _snapshot(repo).cash_holds] == [D("500.25")] * 2
    return repo, tuple(held)


@pytest.mark.parametrize(("available", "binds"), [("1505.75", True), ("1505.74999999", False)])
def test_every_retained_hold_is_rederived_at_a_later_read_and_summed_once(
    available: str, *, binds: bool
) -> None:
    """Only the SECOND hold's row moved against it (ETH 99): both holds are derived again.

    BTC stays 500.25 and ETH rises to 505.25; each is charged once, in ledger order.
    """
    repo, held = _two_holds()
    stored = _snapshot(repo).cash_holds
    case = _reread(
        _pool_case("SOL", available=D("1505.75"), identity=13),
        held="ETHUSDT",
        price=D(99),
        available=D(available),
    )
    unit = _on_book(repo, case)
    new = _cash(unit)
    assert new.native_amount == D("500.25")
    assert all(new.financial_projection != hold.financial_projection for hold in held)
    assert tuple(rederived_native_amount(hold, new) for hold in held) == (
        D("500.25"),
        D("505.25"),
    )
    charged = Fraction(D("500.25")) + Fraction(D("505.25"))
    assert charged == Fraction(2011, 2)
    before = repo._root
    result = repo.commit(unit)
    if binds:
        assert isinstance(result, Committed)
        cash = result.receipt.cash
        assert cash is not None
        assert cash.held_native == charged
        assert cash.total_native == charged + Fraction(D("500.25")) == Fraction(D(available))
        assert cash.prior_holds == (stored[0], replace(stored[1], native_amount=D("505.25")))
        assert isinstance(cash, CashPublication)
        _exact(cash)
        # The stored holds themselves are never rewritten by a later read.
        assert _snapshot(repo).cash_holds[:2] == stored
        return
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
    assert result.detail == _SHORT
    assert result.held_native == charged
    assert result.new_native == D("500.25")
    _unchanged(repo, before, unit)


@pytest.mark.parametrize(("available", "binds"), [("2001", True), ("2000.99999999", False)])
def test_a_hold_charged_higher_at_one_read_is_charged_at_each_later_read_again(
    available: str, *, binds: bool
) -> None:
    """No ratchet (F1 option a): a charge is evidence of its own read, never a new floor.

    SOL binds on a read where ETH is 99 (ETH charged 505.25). On the next read every
    price is 100 again, so all three holds are charged their original 500.25: 2001 fits.
    """
    repo, _ = _two_holds()
    sol = _reread(
        _pool_case("SOL", available=D("1505.75"), identity=13), held="ETHUSDT", price=D(99)
    )
    bound = repo.commit(_on_book(repo, sol))
    assert isinstance(bound, Committed)
    assert bound.receipt.cash is not None
    assert [view.native_amount for view in bound.receipt.cash.prior_holds] == [
        D("500.25"),
        D("505.25"),
    ]
    stored = _snapshot(repo).cash_holds
    assert [view.native_amount for view in stored] == [D("500.25")] * 3
    unit = _on_book(repo, _pool_case("XRP", available=D(available), identity=14))
    before = repo._root
    result = repo.commit(unit)
    if binds:
        assert isinstance(result, Committed)
        cash = result.receipt.cash
        assert cash is not None
        assert cash.prior_holds == stored
        assert cash.held_native == 3 * Fraction(2001, 4)
        assert cash.total_native == Fraction(D(available)) == 4 * Fraction(2001, 4)
        assert isinstance(cash, CashPublication)
        _exact(cash)
        return
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
    assert result.held_native == 3 * Fraction(2001, 4)
    _unchanged(repo, before, unit)


@pytest.mark.parametrize("last", ["missing", "stale"])
def test_only_the_second_holds_missing_source_keeps_the_entry_refused(
    last: Literal["missing", "stale"],
) -> None:
    """The first hold re-derives cleanly; the second (ETH) cannot: fail-closed, no charge."""
    repo, _ = _two_holds()
    case = _reread(
        _pool_case("SOL", available=D("1505.75"), identity=13), held="ETHUSDT", last=last
    )
    unit = _on_book(repo, case)
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason == "SOURCE_CHANGED"
    assert result.detail.startswith("retained hold cannot be re-derived at this epoch: ")
    assert re.search(r"last price (for|of) USD_M:ETHUSDT", result.detail) is not None
    assert result.held_native is None
    assert result.new_native == D("500.25")
    _unchanged(repo, before, unit)


def test_positive_seed_with_complete_truthful_projection_cannot_invent_owner_proof() -> None:
    case = _fee_boundary_case("ETH", available=D("1000.5"), identity=2)
    # This genuine H1 item is supplied at construction, not produced by a prior
    # local commit; even a full baseline projection cannot manufacture authority.
    old = make_reservation(
        reservation_id="unknown-cash",
        quantity=D(".01"),
        entry_price=D(100),
        stop_price=D(99),
        margin=D(1),
        trade_ref=None,
    )
    ledger = reserve(empty_ledger(case[0].book), ReservationSpec(old, case[3].scope)).ledger
    repo = _repo(case, ledger)
    inputs = RiskInputs.model_validate(
        plain_object(case[1].model_copy(update={"reservations": reservation_views(ledger).views}))
    ).canonical_snapshot()
    case = case[0], inputs, *case[2:]
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason == "SOURCE_CHANGED"
    assert not _snapshot(repo).cash_holds
    _unchanged(repo, before, unit)


def test_duplicate_ignores_stale_or_corrupted_candidate_cash_and_never_charges_twice() -> None:
    repo, unit, _ = _fee_boundary_unit(D("1000.5"))
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    root, snapshot = repo._root, _snapshot(repo)
    forged = replace(unit, context=None, reservation_spec=None)
    duplicate = repo.commit(forged)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == result.receipt
    assert repo._root is root
    assert _snapshot(repo) == snapshot
    assert len(snapshot.cash_holds) == 2


def test_cash_evidence_and_views_never_alias_private_owner_budget() -> None:
    repo, unit, _ = _fee_boundary_unit(D("1000.5"))
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    receipt, snapshot = result.receipt, _snapshot(repo)
    assert receipt.cash is not None
    original = repo.lookup(unit.request)
    assert original is not None
    object.__setattr__(receipt.cash.held_native, "_numerator", 0)
    object.__setattr__(receipt.cash.requirement.reservation_spec.original, "margin", D(1))
    object.__setattr__(receipt.cash.requirement.paying_pool, "asset", "BTC")
    object.__setattr__(snapshot.cash_holds[0], "native_amount", D(0))
    object.__setattr__(snapshot.cash_holds[1].paying_pool, "asset", "BTC")
    assert repo.lookup(unit.request) == original
    fresh = _snapshot(repo)
    assert [view.native_amount for view in fresh.cash_holds] == [D("500.25"), D("500.25")]
    assert all(view.paying_pool.asset == "USDT" for view in fresh.cash_holds)


def test_minimal_exit_with_uncovered_nonterminating_seed_collects_no_cash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _close_case()
    repo = _repo(case, _native_ledger())
    unit = _close(repo, case)

    def bomb(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("minimal exit attempted entry cash collection")

    monkeypatch.setattr(memory_store, "opening_cash_requirement_from_context", bomb)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert result.receipt.cash is None
    assert not _snapshot(repo).cash_holds


def test_prepared_decision_gains_no_cash_flag_field_or_alternate_commit() -> None:
    assert [field.name for field in fields(PreparedDecision)] == [
        "request",
        "expected",
        "answer",
        "state_updates",
        "records",
        "context",
        "reservation_spec",
        "proposed_ledger",
    ]
    assert not hasattr(MemoryRiskRepository, "commit_cash")


def test_prepared_cash_refusal_loses_to_same_original_concurrent_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, success, case = _fee_boundary_unit(D("1000.5"))
    # The same intent decided on a later, poorer read: a cash refusal (R11 F1).
    changed = _reread(case, available=D("1000.25"))
    refusal = _unit(repo, changed)
    assert refusal.request == success.request
    assert verify_approval(*changed, refusal.answer)
    prepared, committed = Event(), Event()
    original = MemoryRiskRepository._prepare

    def prepare(*args: Any) -> Any:
        result = original(*args)
        if args[1] is refusal:
            assert isinstance(result[1], CashBudgetRejected)
            prepared.set()
            assert committed.wait(timeout=30)
        return result

    monkeypatch.setattr(MemoryRiskRepository, "_prepare", staticmethod(prepare))
    with ThreadPoolExecutor(max_workers=2) as executor:
        pending = executor.submit(repo.commit, refusal)
        assert prepared.wait(timeout=30)
        try:
            winner = repo.commit(success)
            assert isinstance(winner, Committed)
        finally:
            committed.set()
        duplicate = pending.result(timeout=30)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == winner.receipt
    assert _snapshot(repo).stamp.revision == 2
    assert len(_snapshot(repo).cash_holds) == 2


def test_cash_preparation_respects_shared_head_cas_after_other_book_commits() -> None:
    first = _fee_boundary_case("BTC", available=D("1000.5"), identity=1)
    backtest = _close_case(RiskBook.BACKTEST)
    repo = MemoryRiskRepository(
        states=(first[3], backtest[3]),
        ledgers=(empty_ledger(RiskBook.PAPER), empty_ledger(RiskBook.BACKTEST)),
        clock_config=_clock_config(),
    )
    entry = _unit(repo, first)
    assert isinstance(repo.commit(_close(repo, backtest)), Committed)
    before = repo._root
    result = repo.commit(entry)
    assert isinstance(result, Stale)
    assert result.current.revision == entry.expected.revision
    assert repo._root is before
    assert not _snapshot(repo).cash_holds


def test_every_novel_entry_derives_cash_from_owned_bytes_and_exact_three_anchors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, unit, _ = _fee_boundary_unit(D("1000.5"))
    assert unit.context is not None
    calls: list[tuple[bytes, dict[str, Any]]] = []
    original = opening_cash_requirement_from_context

    def observed(data: bytes, **anchors: Any) -> OpeningCashRequirement:
        calls.append((data, dict(anchors)))
        return original(data, **anchors)

    monkeypatch.setattr(memory_store, "opening_cash_requirement_from_context", observed)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    expected = (
        unit.context.context_bytes,
        {
            "expected_context_hash": unit.context.context_hash,
            "expected_release_sha256": unit.context.release_sha256,
            "expected_record_bytes": unit.records[-1].to_json().encode("ascii"),
        },
    )
    assert expected in calls
    assert result.receipt.cash is not None
    prior = result.receipt.cash.prior_holds[0]
    anchor = repo.load_context(prior.record_hash)
    assert anchor is not None
    assert (
        anchor.context_bytes,
        {
            "expected_context_hash": anchor.context_hash,
            "expected_release_sha256": anchor.release_sha256,
            "expected_record_bytes": anchor.record_bytes,
        },
    ) in calls


@pytest.mark.parametrize("unit_kind", ["inverse", "linear-contract"])
def test_native_paying_pool_is_preserved_for_coin_and_modeled_contract_units(
    unit_kind: str,
) -> None:
    # The OKX helper explicitly models domain-active TRADING with captured CV=.01;
    # this is not proof of live adapter status normalization or official cost rows.
    case = family_factory_case(unit=unit_kind)
    repo = _repo(case)
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    before = canonical_bytes(plain_object(case[1]))
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    cash = result.receipt.cash
    assert cash is not None
    requirement = cash.requirement
    source = case[1].instrument(unit.answer.approval.key)
    assert source is not None
    account = case[1].account(source.venue_id)
    assert account is not None
    pool = next(
        row
        for row in account.pools
        if row.venue is source.venue and row.asset == source.margin_asset
    )
    assert cash.available_native == pool.available_balance
    assert cash.held_native == 0
    assert cash.total_native == Fraction(requirement.native_amount)
    assert requirement.paying_pool.asset == pool.asset
    assert requirement.reservation_spec.original.quantity == unit.answer.approval.quantity
    if unit_kind == "inverse":
        assert requirement.paying_pool.asset == "BTC"
        assert requirement.collateral_usd_price == D(100_000)
        assert requirement.native_amount == D(".001")
        assert cash.available_native == D(".01")
        assert requirement.e_usd == requirement.v_usd == 100
    else:
        assert source.contract_value == D(".01")
        assert requirement.reservation_spec.original.quantity == D(100)
        assert requirement.native_amount == D(100)
    assert canonical_bytes(plain_object(case[1])) == before


def _mixed_pool_case(*, inverse: bool, identity: int) -> FamilyCase:
    """Complete modeled own account with real quantity/fee rules for both segments."""
    linear = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    coin = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    primary, extra = (coin, linear) if inverse else (linear, coin)
    pools = (
        make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
        make_pool(
            venue=coin.venue,
            asset="BTC",
            wallet_balance=D(".01"),
            margin_balance=D(".01"),
            available_balance=D(".01"),
        ),
    )
    case = family_case(
        primary, price=D(100_000), notional=D(100), extra_specs=(extra,), pools=pools
    )
    inputs = RiskInputs.model_validate(
        plain_object(
            case[1].model_copy(
                update={
                    "fees": tuple(
                        make_fees(spec.symbol, spec.venue) for spec in case[1].instruments
                    ),
                }
            )
        )
    ).canonical_snapshot()
    # Different symbols already bind distinct intent IDs; fixed distinct IDs are
    # supplied explicitly, never allocated by the repository/producer.
    return case[0], inputs, *case[2:5], replace(case[5], reservation_id=f"mixed-{identity}")


@pytest.mark.parametrize("other_pool_read", ["same", "timestamp", "last-missing"])
def test_other_pool_is_not_charged_but_its_positive_hold_is_still_rederived(
    other_pool_read: str,
) -> None:
    first = _mixed_pool_case(inverse=True, identity=1)
    repo = _repo(first)
    first_result = repo.commit(_unit(repo, first))
    assert isinstance(first_result, Committed)
    first_cash = first_result.receipt.cash
    assert first_cash is not None
    assert first_cash.requirement.paying_pool.segment is ContractVenue.COIN_M
    second = _mixed_pool_case(inverse=False, identity=2)
    raw = second[1]
    if other_pool_read == "timestamp":
        # Only the OTHER pool's COIN-M fee timestamp changes, still fresh and
        # independently acceptable to core: another epoch, so that hold is re-derived.
        rows = tuple(
            row.model_copy(update={"as_of_utc_ns": row.as_of_utc_ns - 1})
            if row.venue is ContractVenue.COIN_M
            else row
            for row in raw.fees
        )
        raw = raw.model_copy(update={"fees": rows})
    elif other_pool_read == "last-missing":
        # The OTHER pool's COIN-M row loses its last price: core needs none, but the
        # hold there cannot be re-derived, so the entry stays refused (fail-closed).
        markets = tuple(
            row.model_copy(update={"last_price": None, "last_price_as_of_utc_ns": None})
            if row.venue is ContractVenue.COIN_M
            else row
            for row in raw.markets
        )
        raw = raw.model_copy(update={"markets": markets})
    inputs = RiskInputs.model_validate(
        plain_object(
            raw.model_copy(
                update={
                    "reservations": reservation_views(_snapshot(repo).ledger).views,
                }
            )
        )
    ).canonical_snapshot()
    case = second[0], inputs, second[2], _snapshot(repo).states[0], second[4], second[5]
    unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repo._root
    result = repo.commit(unit)
    if other_pool_read == "last-missing":
        assert isinstance(result, CashBudgetRejected)
        assert result.reason == "SOURCE_CHANGED"
        assert result.detail.startswith("retained hold cannot be re-derived at this epoch: ")
        assert "COIN_M:" in result.detail
        _unchanged(repo, before, unit)
        return
    assert isinstance(result, Committed)
    cash = result.receipt.cash
    assert cash is not None
    assert (
        cash.requirement.financial_projection == first_cash.requirement.financial_projection
    ) is (other_pool_read == "same")
    assert cash.requirement.paying_pool.segment is ContractVenue.USD_M
    assert cash.held_native == 0  # BTC liability is never added to native USDT.
    assert cash.total_native == Fraction(cash.requirement.native_amount)
    assert cash.available_native == D(9000)
    assert len(cash.prior_holds) == 1
    assert cash.prior_holds[0].paying_pool.asset == "BTC"
    assert cash.prior_holds[0].native_amount == first_cash.requirement.native_amount


@pytest.mark.parametrize("phase", ["partial", "terminal", "unknown", "conflict", "zero"])
def test_helper_only_lifecycle_arithmetic_keeps_whole_original_cash(phase: str) -> None:
    """Private arithmetic control, NOT a nonexistent public lifecycle commit API."""
    repo, unit, _ = _fee_boundary_unit(D("1000.5"))
    root = repo._root
    book = root.books[RiskBook.PAPER]
    held = book.ledger.items[0].spec.original
    binding = OrderBinding(held.book, held.key, held.trade_ref, "cash-lifecycle")
    sent = ReservationEvent(ReservationEventKind.DISPATCH, "sent", binding, None, "a" * 64)
    ledger = mark_dispatched(book.ledger, held.reservation_id, sent).ledger
    if phase == "partial":
        event = ReservationEvent(ReservationEventKind.FILL, "fill", binding, Fraction(2), "b" * 64)
        ledger = apply_fill(ledger, held.reservation_id, event).ledger
    elif phase == "unknown":
        event = ReservationEvent(ReservationEventKind.UNKNOWN, "unknown", binding, None, "b" * 64)
        ledger = mark_unknown(ledger, held.reservation_id, event).ledger
    else:
        terminal = ReservationEvent(
            ReservationEventKind.TERMINAL,
            "terminal",
            binding,
            Fraction(0 if phase == "zero" else 2),
            "b" * 64,
        )
        ledger = confirm_terminal(ledger, held.reservation_id, terminal).ledger
        if phase == "conflict":
            event = ReservationEvent(
                ReservationEventKind.FILL, "late", binding, Fraction(3), "c" * 64
            )
            ledger = apply_fill(ledger, held.reservation_id, event).ledger
            assert ledger.items[0].conflicts
    positive = phase != "zero"
    assert (ledger.items[0].retained_units > 0) is positive
    shadow_book = replace(book, ledger=ledger)
    shadow_root = replace(root, books=MappingProxyType({**root.books, RiskBook.PAPER: shadow_book}))
    views = memory_store._cash_views(shadow_book)
    assert [view.native_amount for view in views] == ([D("500.25")] if positive else [])
    assert unit.reservation_spec is not None
    assert unit.context is not None
    installed = reserve(ledger, unit.reservation_spec).ledger
    arithmetic = memory_store._cash_for(
        shadow_root, unit.request, unit.expected, unit.context, unit.records[-1], installed
    )
    assert isinstance(arithmetic, memory_store.CashPublication)
    assert arithmetic.held_native == (Fraction(2001, 4) if positive else Fraction(0))
    assert arithmetic.total_native == arithmetic.held_native + Fraction(D("500.25"))
    # Only shadow arguments reached private arithmetic. The owner/public indexes
    # were NEVER replaced, and public unresolved-increase checks were not waived.
    assert repo._root is root
    assert repo.lookup(unit.request) is None
