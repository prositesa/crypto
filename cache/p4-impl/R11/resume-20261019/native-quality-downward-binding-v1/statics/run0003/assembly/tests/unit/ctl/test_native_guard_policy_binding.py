"""Actual original initial guard source association; synthetic market math stays explicit."""

import gc
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import FrameType, MappingProxyType
from typing import Any, cast

import pytest

from tests.unit.ctl import test_native_risk_config_source as native_risk
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_native_risk_policy_binding import _bound_case
from tests.unit.ctl.test_paper_fee_wiring import _original_fee_check_body
from tests.unit.ctl.test_paper_guard_wiring import (
    _assert_only_market_changed,
    _on_return,
    _same_bundle_market,
)
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.test_memory_store import _case, _ordinary, _unit
from trader.admin.ctl.virtual_account import VirtualAccountRuntime
from trader.risk import memory_store as memory
from trader.risk import paper_guard as guard
from trader.risk.memory_store import Committed, InvalidCommit, PreparedDecision, Stale
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.guard_wire import CeilingKey
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_real_finalized_original_guard_publishes_exact_financial_positive(book: RiskBook) -> None:
    runtime = native_risk._runtime(book=book)
    repository, owner = runtime.clock_bundle.repository, runtime.guard
    assert owner is not None
    binding = owner._binding
    assert binding is not None
    raw = binding.descriptor.__get__(binding.producer, binding.producer_type)
    assert raw["alive"] is False
    assert raw["stage"] == "ENDED"
    original = owner.capture().activation
    assert original is not None
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == Decimal(1)
    assert unit.answer.approval.entry_price == Decimal(100)
    assert case[5].guard == original.payload.facts
    assert case[5].ceiling == original.payload.profile.ceilings
    assert case[5].guard_origin == original.payload.origin
    working = case[3].working.model_dump_json()
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert result.receipt.cash.held_native == 0
    assert case[3].working.model_dump_json() == working
    assert len(result.receipt.ledger_after.items) == 1


def _approved(runtime: VirtualAccountRuntime, case: FamilyCase | None = None) -> PreparedDecision:
    chosen = _bound_case(runtime) if case is None else case
    unit = _unit(runtime.clock_bundle.repository, chosen)
    assert unit.answer.approval is not None
    assert verify_approval(*chosen, unit.answer)
    return unit


def _owner(runtime: VirtualAccountRuntime) -> guard.PaperGuardOwner:
    assert runtime.guard is not None
    return runtime.guard


def _refused(
    runtime: VirtualAccountRuntime,
    unit: PreparedDecision,
    mutate: Callable[[], None],
    *,
    late: bool,
) -> None:
    repository = runtime.clock_bundle.repository
    before = repository._capture_root()
    changed: list[bool] = []

    def apply(_frame: FrameType | None = None, _result: Any = None) -> None:
        if not changed:
            mutate()
            changed.append(True)

    with prior._no_new_loader_or_clock_reads():
        if late:
            with _on_return(_original_fee_check_body(), apply):
                result = repository.commit(unit)
            assert isinstance(result, Stale)
        else:
            apply()
            with pytest.raises(InvalidCommit):
                repository.commit(unit)
    assert changed == [True]
    assert repository._capture_root() is before
    assert repository.lookup(unit.request) is None


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
@pytest.mark.parametrize(
    "field", ["headroom", "open-max", "sequence", "ceiling-version", "origin-hash"]
)
def test_valid_math_cannot_donate_a_different_guard_operand(book: RiskBook, field: str) -> None:
    runtime = native_risk._runtime(book=book)
    case = _bound_case(runtime)
    policy = case[5]
    facts, ceiling, origin = policy.guard, policy.ceiling, policy.guard_origin
    assert facts is not None
    assert ceiling is not None
    assert origin is not None
    if field == "headroom":
        policy = replace(
            policy,
            guard=replace(facts, headroom_total_usd=facts.headroom_total_usd + 1),
        )
    elif field == "open-max":
        policy = replace(policy, guard=replace(facts, open_count_max=facts.open_count_max + 1))
    elif field == "sequence":
        policy = replace(policy, guard=replace(facts, facts_seq=facts.facts_seq + 1))
    elif field == "ceiling-version":
        policy = replace(policy, ceiling=replace(ceiling, version=ceiling.version + 1))
    else:
        policy = replace(
            policy,
            guard_origin=origin.model_copy(update={"virtual_account_hash": "f" * 64}),
        )
    chosen: FamilyCase = *case[:5], policy
    unit = _approved(runtime, chosen)
    _refused(runtime, unit, lambda: None, late=False)


@pytest.mark.parametrize("late", [False, True])
def test_another_genuine_ended_guard_is_not_this_owner_original_source(late: bool) -> None:
    donor_runtime = native_risk._runtime()
    foreign_cell = _owner(donor_runtime)._commit_source
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    original = owner._commit_source
    try:
        _refused(
            runtime,
            unit,
            lambda: object.__setattr__(owner, "_commit_source", foreign_cell),
            late=late,
        )
    finally:
        object.__setattr__(owner, "_commit_source", original)


def _active(owner: guard.PaperGuardOwner) -> guard._GuardActive:
    root = owner._repository._capture_root()
    virtual = root.books[owner._book].virtual
    assert type(virtual) is _OwnedVirtual
    active = virtual.guard
    assert type(active) is guard._GuardActive
    return active


def _set_slot(stack: ExitStack, target: object, name: str, value: object) -> None:
    original = object.__getattribute__(target, name)
    stack.callback(object.__setattr__, target, name, original)
    object.__setattr__(target, name, value)


def _backing(proxy: object) -> dict[Any, Any]:
    assert type(proxy) is MappingProxyType
    rows = gc.get_referents(proxy)
    assert len(rows) == 1
    assert type(rows[0]) is dict
    return rows[0]


def _change_mapping(stack: ExitStack, proxy: object) -> None:
    raw = _backing(proxy)
    key = CeilingKey.RISK_PER_TRADE
    original = raw[key]
    stack.callback(raw.__setitem__, key, original)
    raw[key] = Decimal(".11")


def _mutate_original(stack: ExitStack, owner: guard.PaperGuardOwner, field: str) -> None:
    binding, prepared = owner._binding, owner._prepared
    assert binding is not None
    assert prepared is not None
    if field in {"values", "links", "storages"}:
        original = object.__getattribute__(binding, field)
        _set_slot(stack, binding, field, tuple(item for item in original))
    elif field == "private-facts":
        facts = prepared.private_payload.facts
        _set_slot(stack, facts, "headroom_total_usd", facts.headroom_total_usd + 1)
    elif field == "origin":
        raw = prepared.private_payload.origin.__dict__
        original_hash = raw["virtual_account_hash"]
        stack.callback(raw.__setitem__, "virtual_account_hash", original_hash)
        raw["virtual_account_hash"] = "e" * 64
    elif field == "backing-both":
        assert binding.profile is not None
        _change_mapping(stack, binding.profile.ceilings.values)
        _change_mapping(stack, prepared.private_payload.profile.ceilings.values)
    else:
        association = prepared.association
        replacement = replace(
            association,
            commit_cutset=cast(
                "guard._GuardCommitCutset", tuple(item for item in association.commit_cutset)
            ),
        )
        active = _active(owner)
        _set_slot(stack, active, "prepared_association", replacement)
        _set_slot(stack, prepared, "association", replacement)


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    "field",
    ["values", "links", "storages", "private-facts", "origin", "backing-both", "association-tuple"],
)
def test_original_container_row_and_value_custody_survives_shared_mutation(
    field: str, late: bool
) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    with ExitStack() as restore:
        _refused(runtime, unit, lambda: _mutate_original(restore, owner, field), late=late)


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    "name",
    [
        "_check_guard_model",
        "_guard_current",
        "_GUARD_COMMIT_SOURCE_CURRENT",
        "_GUARD_COMMIT_READ_CELL",
        "_READ_GUARD_COMMIT_OPERATIONS",
        "owner-cell",
    ],
)
def test_donated_operations_and_cells_are_never_called(
    name: str, late: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(name)
        raise AssertionError("donor cannot supply original guard source authority")

    with monkeypatch.context() as mutation, ExitStack() as restore:

        def change() -> None:
            if name == "owner-cell":
                _set_slot(restore, owner, "_commit_source", (donated, donated))
            elif name.startswith("_GUARD_"):
                mutation.setattr(guard, name, donated)
            elif name == "_READ_GUARD_COMMIT_OPERATIONS":
                mutation.setattr(memory, name, donated)
            else:
                mutation.setattr(guard.PaperGuardOwner, name, donated)

        _refused(runtime, unit, change, late=late)
        assert calls == []


@pytest.mark.parametrize("late", [False, True])
def test_guard_current_descriptor_donation_is_rejected_before_get(
    late: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = native_risk._runtime()
    unit = _approved(runtime)
    calls: list[str] = []

    class DonatedDescriptor:
        def __get__(self, _instance: object, _owner: type[object]) -> object:
            calls.append("descriptor")
            raise AssertionError("descriptor cannot run during source binding")

    with monkeypatch.context() as mutation:
        _refused(
            runtime,
            unit,
            lambda: mutation.setattr(guard.PaperGuardOwner, "_guard_current", DonatedDescriptor()),
            late=late,
        )
        assert calls == []


class _DonatedMapping(Mapping[str, object]):
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    def __getitem__(self, key: str) -> object:
        self.calls.append("getitem:" + key)
        raise AssertionError("donated mapping cannot be read")

    def __iter__(self) -> Iterator[str]:
        self.calls.append("iter")
        raise AssertionError("donated mapping cannot be traversed")

    def __len__(self) -> int:
        self.calls.append("len")
        raise AssertionError("donated mapping cannot be measured")


@pytest.mark.parametrize("late", [False, True])
def test_current_binding_link_proxy_donation_is_rejected_before_traversal(late: bool) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    binding = owner._binding
    assert binding is not None
    calls: list[str] = []
    source = MappingProxyType(_DonatedMapping(calls))
    row = replace(binding.links[0][0], storage=source, name="donated", expected=object())
    links = ((row, source, row.name, row.expected), *binding.links)
    with ExitStack() as restore:
        _refused(runtime, unit, lambda: _set_slot(restore, binding, "links", links), late=late)
        assert calls == []


@pytest.mark.parametrize("field", ["association-both", "activation", "owner-shells"])
def test_late_changed_native_links_refuse_before_donor_attributes(field: str) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    active = _active(owner)
    prepared = owner._prepared
    assert prepared is not None
    calls: list[str] = []

    class Donated:
        def __getattribute__(self, name: str) -> Any:
            calls.append(name)
            raise AssertionError("changed native link cannot invoke donor attributes")

    donated = Donated()
    with ExitStack() as restore:

        def change() -> None:
            if field == "association-both":
                _set_slot(restore, active, "prepared_association", donated)
                _set_slot(restore, prepared, "association", donated)
            elif field == "activation":
                _set_slot(restore, active, "activation", donated)
            else:
                _set_slot(restore, owner, "_shells", donated)

        _refused(runtime, unit, change, late=True)
        assert calls == []


def test_original_owner_cell_cannot_be_bound_twice() -> None:
    runtime = native_risk._runtime()
    _approved(runtime)
    cell = _owner(runtime)._commit_source
    original = cell[1]()
    assert original is not None
    with pytest.raises(guard.PaperGuardUnavailable):
        cell[0](cast("guard._GuardCommitCutset", tuple(item for item in original)))
    assert cell[1]() is original


def test_original_metadata_binder_cannot_be_bound_twice() -> None:
    runtime = native_risk._runtime()
    _approved(runtime)
    original = memory._READ_GUARD_COMMIT_OPERATIONS()
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("binder")
        raise AssertionError("repeated binder cannot invoke donor")

    with pytest.raises(TypeError):
        memory._BIND_GUARD_COMMIT_OPERATIONS(guard.PaperGuardOwner, donated, donated)
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original
    assert calls == []


def test_early_metadata_preseed_stops_real_owner_before_donor_call() -> None:
    code = """
from trader.risk import memory_store as memory
calls = []
def donated(*args, **kwargs):
    calls.append('donor')
    raise AssertionError('donor must never run')
memory._BIND_GUARD_COMMIT_OPERATIONS(object, donated, donated)
from trader.risk import paper_guard
from tests.unit.ctl import test_native_risk_config_source as native_risk
assert memory._READ_GUARD_COMMIT_OPERATIONS() == (object, donated, donated)
try:
    native_risk._runtime()
except TypeError:
    pass
else:
    raise AssertionError('preseed must reject actual native owner construction')
assert calls == []
"""
    code = (
        "import sys\nsys.path.insert(0, "
        + repr(str(Path(__file__).resolve().parents[3]))
        + ")\n"
        + code
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""


def test_real_guard_close_between_checks_retains_its_winning_root() -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    repository = runtime.clock_bundle.repository
    winners = []

    def close(_frame: FrameType, _result: Any) -> None:
        owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
        winners.append(repository._capture_root())

    with _on_return(_original_fee_check_body(), close):
        result = repository.commit(unit)
    assert isinstance(result, Stale)
    assert len(winners) == 1
    assert repository._capture_root() is winners[0]
    assert repository.lookup(unit.request) is None


def test_first_commit_closes_original_anchor_and_duplicate_does_not_renew_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    repository = runtime.clock_bundle.repository
    original = owner.capture().activation
    with prior._no_new_loader_or_clock_reads():
        first = repository.commit(unit)
    assert isinstance(first, Committed)
    view = owner.capture()
    assert view.activation == original
    assert view.availability is guard.PaperGuardAvailability.UNAVAILABLE
    assert view.reason is guard.PaperGuardUnavailableReason.FINANCIAL_PREDECESSOR_CHANGED
    before = repository._capture_root()
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("duplicate")
        raise AssertionError("duplicate does not reopen initial guard source")

    with monkeypatch.context() as mutation:
        mutation.setattr(guard.PaperGuardOwner, "_check_guard_model", donated)
        duplicate = repository.commit(unit)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == first.receipt
    assert repository._capture_root() is before
    assert calls == []


def test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor() -> None:
    runtime = native_risk._runtime()
    repository = runtime.clock_bundle.repository
    before = repository._capture_root()
    first = prior._publish_actual_reducing_audit(repository)
    assert isinstance(first, Committed)
    assert not first.duplicate
    after = repository._capture_root()
    assert after.head != before.head
    assert after.books[RiskBook.PAPER].revision == before.books[RiskBook.PAPER].revision + 1
    assert all(
        actual is original
        for actual, original in zip(
            after.books[RiskBook.PAPER].states, before.books[RiskBook.PAPER].states, strict=True
        )
    )
    assert after.books[RiskBook.PAPER].ledger == before.books[RiskBook.PAPER].ledger
    assert (
        after.books[RiskBook.PAPER].ledger.revision == before.books[RiskBook.PAPER].ledger.revision
    )
    assert after.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds
    assert not first.receipt.ledger_after.items
    assert first.receipt.cash is None
    case = _bound_case(runtime)
    request = retimed_entry_case(_case(identity=2), now_utc_ns=case[1].now_utc_ns)[0]
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    inputs = case[1].model_copy(update={"reservations": reservation_views(snapshot.ledger).views})
    policy = replace(case[5], reservation_id="guard-anchor-second")
    chosen: FamilyCase = request, inputs, case[2], case[3], case[4], policy
    second = _approved(runtime, chosen)
    _refused(runtime, second, lambda: None, late=False)


@pytest.mark.parametrize("sibling", ["clock", "market"])
def test_real_control_sibling_keeps_original_guard_financial_positive(sibling: str) -> None:
    runtime = native_risk._runtime()
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    original = owner.capture().activation
    assert original is not None
    if sibling == "market":
        _source, hub, _streams = _same_bundle_market(runtime.clock_bundle)
        before = repository._capture_root()
        with prior._no_new_loader_or_clock_reads():
            hub.set_candle_source(None)
        after = repository._capture_root()
        _assert_only_market_changed(before, after)
    else:
        before = repository._capture_root()
        with prior._no_new_loader_or_clock_reads():
            repository.clock_source().invalidate()
        after = repository._capture_root()
        assert after is not before
        assert after.clock is not before.clock
        assert all(
            getattr(after, name) is getattr(before, name)
            for name in ("books", "receipts", "contexts", "records", "market")
        )
        assert after.head == before.head
    unit = _approved(runtime)
    assert owner.capture().activation == original
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert len(result.receipt.ledger_after.items) == 1
    assert repository._capture_root().clock is after.clock
    assert repository._capture_root().market is after.market


def test_original_rejected_audit_stays_source_free_after_guard_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = native_risk._runtime()
    repository, owner = runtime.clock_bundle.repository, _owner(runtime)
    case = _bound_case(runtime)
    _approved(runtime, case)
    rejected: FamilyCase = *case[:5], replace(case[5], downward_multipliers=(Decimal(0),))
    unit = _ordinary(repository, rejected)
    assert unit.answer.verdict.decision is VerdictDecision.REJECTED
    assert not unit.answer.verdict.dry_run
    assert unit.answer.approval is None
    assert unit.answer.protection_approval is None
    assert unit.context is None
    assert unit.reservation_spec is None
    owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("rejected audit")
        raise AssertionError("nonexecutable audit cannot consult original guard authority")

    with monkeypatch.context() as mutation, prior._no_new_loader_or_clock_reads():
        mutation.setattr(guard.PaperGuardOwner, "_check_guard_model", donated)
        mutation.setattr(guard.PaperGuardOwner, "_guard_current", donated)
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is None
    assert result.receipt.context is None
    assert not result.receipt.ledger_after.items
    assert calls == []


def test_importing_guard_does_not_install_operation_metadata() -> None:
    code = """
from trader.risk import memory_store as memory
from trader.risk import paper_guard
try:
    memory._READ_GUARD_COMMIT_OPERATIONS()
except memory.InvalidCommit:
    pass
else:
    raise AssertionError('import must not install runtime owner metadata')
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_repeated_actual_owner_construction_keeps_same_metadata(book: RiskBook) -> None:
    first = native_risk._runtime(book=book)
    original = memory._READ_GUARD_COMMIT_OPERATIONS()
    assert first.guard is not None
    second = native_risk._runtime(book=book)
    assert second.guard is not None
    assert second.guard is not first.guard
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original
    memory._BIND_GUARD_COMMIT_OPERATIONS(*original)
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original


def test_first_concurrent_paper_and_simulation_owners_share_original_metadata() -> None:
    code = """
from threading import Barrier, Thread
from trader.risk import memory_store as memory
from trader.risk import paper_guard
from trader_domain.risk_intent import RiskBook
from tests.unit.ctl import test_native_risk_config_source as native_risk
try:
    memory._READ_GUARD_COMMIT_OPERATIONS()
except memory.InvalidCommit:
    pass
else:
    raise AssertionError('fresh process has no constructed guard owner yet')
start = Barrier(3)
answers, errors = [], []
def build(book):
    try:
        start.wait(timeout=15)
        runtime = native_risk._runtime(book=book)
        assert runtime.guard is not None
        answers.append((runtime, memory._READ_GUARD_COMMIT_OPERATIONS()))
    except BaseException as error:
        errors.append(type(error).__name__)
threads = [Thread(target=build, args=(book,), daemon=True)
           for book in (RiskBook.PAPER, RiskBook.SIMULATION)]
for thread in threads:
    thread.start()
start.wait(timeout=15)
for thread in threads:
    thread.join(timeout=15)
assert not any(thread.is_alive() for thread in threads)
assert errors == [], errors
assert len(answers) == 2
original = memory._READ_GUARD_COMMIT_OPERATIONS()
assert all(answer[1] is original for answer in answers)
assert {answer[0].genesis.book for answer in answers} == {RiskBook.PAPER, RiskBook.SIMULATION}
"""
    code = (
        "import sys\nsys.path.insert(0, "
        + repr(str(Path(__file__).resolve().parents[3]))
        + ")\n"
        + code
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=60, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""
