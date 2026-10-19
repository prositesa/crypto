"""Mandatory captured-source cash admission in the existing atomic memory commit.

All executable baselines are real evaluator/verifier/v2 results on explicitly
modeled accounts. A cash refusal publishes nothing; it is not a v2-replayed
rejection, durable restoration, fresh-source certificate or LIVE permission.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from threading import Event
from typing import Any

import pytest

from tests.unit.risk.test_memory_store import (
    RELEASE,
    _close,
    _close_case,
    _fee_boundary_case,
    _fee_boundary_unit,
    _native_ledger,
    _repo,
    _snapshot,
    _unit,
)
from trader.risk import memory_store
from trader.risk.cash import opening_cash_requirement_from_context
from trader.risk.memory_store import (
    CashBudgetRejected,
    Committed,
    EvaluationRequest,
    MemoryRiskRepository,
    PreparedDecision,
    Stale,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import plain_object
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verify import verify_approval

D = Decimal


def _cash(unit: PreparedDecision) -> Any:
    assert unit.context is not None
    return opening_cash_requirement_from_context(
        unit.context.context_bytes,
        expected_context_hash=unit.context.context_hash,
        expected_release_sha256=unit.context.release_sha256,
        expected_record_bytes=unit.records[-1].to_json().encode("ascii"),
    )


def _unchanged(
    repo: MemoryRiskRepository, before: Any, unit: PreparedDecision
) -> None:
    assert repo._root is before
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None


def _first_receipt(repo: MemoryRiskRepository, available: Decimal) -> Any:
    case = _fee_boundary_case("BTC", available=available, identity=1)
    receipt = repo.lookup(EvaluationRequest(case[0]))
    assert receipt is not None
    assert receipt.cash is not None
    return receipt


def test_real_750_legacy_approval_is_cash_refused_without_any_publication() -> None:
    repo, unit, case = _fee_boundary_unit(D(750))
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D("2.498")
    assert unit.answer.approval.target_leverage == 1
    assert verify_approval(*case, unit.answer)
    first = _first_receipt(repo, D(750))
    new = _cash(unit)
    assert first.cash.requirement.native_amount == D("500.25")
    assert new.e_usd == new.v_usd == Fraction(2_499_249, 10_000)
    assert Fraction(500) + new.v_usd <= 750
    assert Fraction(first.cash.requirement.native_amount) + Fraction(new.native_amount) == Fraction(7_501_749, 10_000)
    before, snapshot = repo._root, _snapshot(repo)
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason is RiskCode.INSUFFICIENT_MARGIN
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
    assert sum((Fraction(view.native_amount) for view in snapshot.cash_holds), Fraction(0)) == cash.total_native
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
    assert result.held_native + Fraction(result.new_native) == Fraction(2001, 2)
    _unchanged(repo, before, unit)


@pytest.mark.parametrize("changed", ["fee_timestamp", "available", "release"])
def test_favorable_or_timestamp_only_financial_change_never_reprices_prior_hold(changed: str) -> None:
    repo, _, case = _fee_boundary_unit(D("1000.5"))
    if changed == "release":
        # A new independently supplied release is valid v2 evidence but belongs
        # to a different retained financial epoch. _unit uses this module global.
        original_release = memory_store.__name__  # No release/source discovery.
        assert original_release == "trader.risk.memory_store"
        # Build the genuine stored evidence below using a temporary fixture-only
        # release value; no production policy/default is changed.
        from tests.unit.risk import test_memory_store as fixtures

        saved = fixtures.RELEASE
        try:
            fixtures.RELEASE = "e" * 64
            unit = _unit(repo, case)
        finally:
            fixtures.RELEASE = saved
    else:
        raw = case[1]
        if changed == "fee_timestamp":
            fee = raw.fees[0]
            inputs = raw.model_copy(update={"fees": (fee.model_copy(update={"as_of_utc_ns": fee.as_of_utc_ns - 1}), *raw.fees[1:])})
        else:
            account = raw.accounts[0]
            pools = tuple(pool.model_copy(update={"available_balance": D("1001.5")}) for pool in account.pools)
            inputs = raw.model_copy(update={"accounts": (account.model_copy(update={"pools": pools}),)})
        inputs = RiskInputs.model_validate(plain_object(inputs)).canonical_snapshot()
        case = case[0], inputs, *case[2:]
        unit = _unit(repo, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repo._root
    result = repo.commit(unit)
    assert isinstance(result, CashBudgetRejected)
    assert result.reason == "SOURCE_CHANGED"
    _unchanged(repo, before, unit)


def test_positive_seed_with_complete_truthful_projection_cannot_invent_owner_proof() -> None:
    case = _fee_boundary_case("ETH", available=D("1000.5"), identity=2)
    # This genuine H1 item is supplied at construction, not produced by a prior
    # local commit; even a full baseline projection cannot manufacture authority.
    ledger = _native_ledger(units=Fraction(0))
    # Terminal zero is not a positive liability; use a fresh undispatched hold.
    from tests.unit.risk.input_support import make_reservation
    from trader_domain.risk_reservations import ReservationSpec, reserve, reservation_views

    old = make_reservation(reservation_id="unknown-cash", quantity=D(".01"), entry_price=D(100), stop_price=D(99), margin=D(1), trade_ref=None)
    ledger = reserve(empty_ledger(case[0].book), ReservationSpec(old, case[3].scope)).ledger
    repo = _repo(case, ledger)
    inputs = RiskInputs.model_validate(plain_object(case[1].model_copy(update={"reservations": reservation_views(ledger).views}))).canonical_snapshot()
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

    def bomb(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("minimal exit attempted entry cash collection")

    monkeypatch.setattr(memory_store, "opening_cash_requirement_from_context", bomb)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert result.receipt.cash is None
    assert not _snapshot(repo).cash_holds


def test_prepared_decision_gains_no_cash_flag_field_or_alternate_commit() -> None:
    assert [field.name for field in fields(PreparedDecision)] == [
        "request", "expected", "answer", "state_updates", "records", "context",
        "reservation_spec", "proposed_ledger",
    ]
    assert not hasattr(MemoryRiskRepository, "commit_cash")


def test_prepared_cash_refusal_loses_to_same_original_concurrent_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, success, case = _fee_boundary_unit(D("1000.5"))
    raw = case[1]
    fee = raw.fees[0]
    changed = raw.model_copy(update={"fees": (fee.model_copy(update={"as_of_utc_ns": fee.as_of_utc_ns - 1}), *raw.fees[1:])}).canonical_snapshot()
    refusal = _unit(repo, (case[0], changed, *case[2:]))
    assert refusal.request == success.request
    assert verify_approval(case[0], changed, *case[2:], refusal.answer)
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
        winner = repo.commit(success)
        assert isinstance(winner, Committed)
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
    repo = MemoryRiskRepository(states=(first[3], backtest[3]), ledgers=(empty_ledger(RiskBook.PAPER), empty_ledger(RiskBook.BACKTEST)))
    entry = _unit(repo, first)
    assert isinstance(repo.commit(_close(repo, backtest)), Committed)
    before = repo._root
    result = repo.commit(entry)
    assert isinstance(result, Stale)
    assert result.current.revision == entry.expected.revision
    assert repo._root is before
    assert not _snapshot(repo).cash_holds
