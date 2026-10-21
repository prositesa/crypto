"""Genuine native configured fees; no public DTO or rewritten clock grants custody.

Entry controls retime synthetic financial inputs and evaluate/verify anew.
Their account, loader selection, local activation T and fee source stay original.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from types import FrameType, FunctionType
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_paper_guard_wiring import _on_return
from tests.unit.risk.engine_support import entry_case, management_case
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.test_memory_store import _case, _close, _close_case, _ordinary, _repo, _unit
from trader.admin.ctl import virtual_account as native
from trader.risk import paper_config as custody
from trader.risk.memory_store import (
    Committed,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedDecision,
    Stale,
)
from trader.risk.paper_config import PaperConfigurationOwner
from trader.risk.virtual_account import VirtualGenesisCommitted
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_config import PaperConfigCloseReason
from trader_domain.risk_intent import IntentEffect, OrderKind, RiskBook
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader_domain.risk_inputs import FeeRates

D = Decimal
BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


def _runtime() -> native.VirtualAccountRuntime:
    args, _transport = prior._args()
    return asyncio.run(native.build_virtual_account_runtime(**args))


def _configured_case(runtime: native.VirtualAccountRuntime) -> FamilyCase:
    """Bind original owner facts after retiming ONLY the known synthetic fixture."""
    repository = runtime.clock_bundle.repository
    owner = runtime.configuration
    assert owner is not None
    activation = owner.capture().activation
    assert activation is not None
    account = runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    assert account.positions == ()
    assert account.working_entries == ()
    guard_owner = runtime.guard
    assert guard_owner is not None
    guard_activation = guard_owner.capture().activation
    assert guard_activation is not None
    assert guard_activation.payload.origin.book is RiskBook.PAPER
    guard_payload = guard_activation.payload
    original_t = activation.final_time.activation_utc_ns
    decision_now = (
        -(-max(account.as_of_utc_ns, original_t, guard_payload.facts.as_of_ns) // NS_PER_MS)
        * NS_PER_MS
    )
    case = retimed_entry_case(_case(), now_utc_ns=decision_now)
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    actual_state = next(state for state in snapshot.states if state.scope == case[3].scope)
    fees: list[FeeRates] = []
    for original in case[1].fees:
        selected = owner.fee_rates(original.key)
        assert selected is not None
        assert selected.key == original.key
        assert selected.as_of_utc_ns == original_t
        fees.append(selected)
    risk_selected = owner.risk_selection()
    assert risk_selected is not None
    # This fixture uses the original unchanged registry method. Retain its
    # computed synthetic economics only after proving that exact prerequisite.
    assert risk_selected.method == case[5].method
    assert risk_selected.method.ewma_lambda.hex() == case[5].method.ewma_lambda.hex()
    assert risk_selected.configured_limits == case[2]
    assert case[5].gate_policy is not None
    controls = risk_selected.controls
    policy = replace(
        case[5],
        book_terms=replace(case[5].book_terms, max_account_age_ns=controls.account_max_age_ns),
        intent_ttl_ns=controls.intent_ttl_ns,
        verdict_max_age_ns=controls.execution_verdict_max_age_ns,
        max_guard_age_ns=controls.facts_max_age_ns,
        authority_margin_ns=controls.authority_margin_ns,
        fence_margin=controls.fence_margin,
        funding_intervals=risk_selected.method.funding_intervals,
        ceiling=guard_payload.profile.ceilings,
        guard=guard_payload.facts,
        guard_origin=guard_payload.origin,
        paper_fee_selection=activation.payload.selection,
        paper_fee_effective_at_utc_ns=original_t,
        gate_policy=replace(
            case[5].gate_policy,
            fee_max_age_ns=None,
            instrument_max_age_ns=controls.instrument_max_age_ns,
            depth_snapshot_max_age_ns=controls.depth_snapshot_max_age_ns,
        ),
    )
    inputs = case[1].model_copy(update={"accounts": (account,), "fees": tuple(fees)})
    assert inputs.now_utc_ns >= original_t
    return case[0], inputs, risk_selected.configured_limits, actual_state, case[4], policy


def _legacy(case: FamilyCase) -> FamilyCase:
    """A separately recomputed financial control, never a patched approval."""
    original_gates = _case()[5].gate_policy
    assert original_gates is not None
    assert case[5].gate_policy is not None
    policy = replace(
        case[5],
        paper_fee_selection=None,
        paper_fee_effective_at_utc_ns=None,
        gate_policy=replace(case[5].gate_policy, fee_max_age_ns=original_gates.fee_max_age_ns),
    )
    return *case[:5], policy


def _context(unit: PreparedDecision) -> DecisionContextV2:
    assert unit.context is not None
    return DecisionContextV2.from_bytes(
        unit.context.context_bytes, expected_context_hash=unit.context.context_hash
    )


def _refuses_without_publication(repository: MemoryRiskRepository, unit: PreparedDecision) -> None:
    before = repository._capture_root()
    snapshot = repository.read(RiskBook.PAPER)
    with pytest.raises(InvalidCommit):
        repository.commit(unit)
    assert repository._capture_root() is before
    assert repository.read(RiskBook.PAPER) == snapshot
    assert repository.lookup(unit.request) is None


def test_genuine_configured_entry_preserves_original_no_double_debit_oracles() -> None:
    runtime = _runtime()
    repository, owner = runtime.clock_bundle.repository, runtime.configuration
    assert owner is not None
    original_genesis = runtime.account.capture()
    assert original_genesis is not None
    child = repository._capture_root().books[RiskBook.PAPER].virtual
    case = _configured_case(runtime)
    unit = _unit(repository, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    context = _context(unit)
    restored = context.evaluation_policy()
    assert restored == case[5]
    assert context.payload.paper_fee_model is not None
    # Frozen decision projection remains legacy-shaped; full model is outer-bound.
    assert context.payload.decision.policy.restore().paper_fee_selection is None
    activation = owner.capture().activation
    assert activation is not None
    assert restored.paper_fee_selection == activation.payload.selection
    assert case[0].order_kind is OrderKind.LIMIT
    assert unit.answer.approval.quantity == D(1)
    assert unit.answer.approval.entry_price == D(100)
    assert tuple((row.maker_rate, row.taker_rate) for row in case[1].fees) == (
        (D(".0002"), D(".0005")),
    )
    result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.prior_holds == ()
    assert result.receipt.cash.held_native == 0
    assert result.receipt.cash.total_native == result.receipt.cash.requirement.native_amount
    # Original LIMIT-long q1/P100 requires leverage-independent100 plus
    # configured opening taker fee100*(1/2000)=1/20; no zero-fee oracle.
    assert result.receipt.cash.requirement.e_usd == Fraction(2001, 20)
    assert Fraction(result.receipt.cash.requirement.native_amount) == Fraction(2001, 20)
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert len(snapshot.ledger.items) == 1
    assert len(snapshot.states) == 2
    assert len(snapshot.cash_holds) == 1
    account = runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    assert account.pools[0].available_balance == 10_000
    assert runtime.account.capture() == original_genesis
    assert original_genesis.genesis.paper_account.venues[0].pending_entries == ()
    assert repository._capture_root().books[RiskBook.PAPER].virtual is child
    # Original duplicate-genesis no-renewal assertions moved intact to this
    # genuine configured positive counterpart of the old generic-owned case.
    with prior._no_new_loader_or_clock_reads():
        duplicate = runtime.account.initialize()
    assert isinstance(duplicate, VirtualGenesisCommitted)
    assert duplicate.duplicate
    assert duplicate.receipt == original_genesis
    retained = repository.read(RiskBook.PAPER)
    assert retained is not None
    assert retained.ledger == snapshot.ledger


def test_fee_source_retains_original_t_and_detached_values_without_clock_or_loader_reads() -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    original = owner.capture()
    assert original.activation is not None
    before = runtime.clock_bundle.repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        first, second = owner.fee_rates(BTC), owner.fee_rates(BTC)
    assert first is not None
    assert second is not None
    assert first == second
    assert first is not second
    assert first.as_of_utc_ns == original.activation.final_time.activation_utc_ns
    assert first.maker_rate.as_tuple() == D("0.0002").as_tuple()
    assert first.taker_rate.as_tuple() == D("0.0005").as_tuple()
    first.__dict__["as_of_utc_ns"] = 0
    assert owner.fee_rates(BTC) == second
    assert runtime.clock_bundle.repository._capture_root() is before
    assert owner.capture() == original
    assert owner.fee_rates(InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")) is None
    owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
    closed = runtime.clock_bundle.repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        assert owner.fee_rates(BTC) is None
    assert owner.capture().activation == original.activation
    assert runtime.clock_bundle.repository._capture_root() is closed


def test_native_book_cannot_omit_pair_to_reenter_legacy_fee_semantics() -> None:
    runtime = _runtime()
    repository = runtime.clock_bundle.repository
    legacy = _legacy(_configured_case(runtime))
    unit = _unit(repository, legacy)
    assert unit.answer.approval is not None
    assert verify_approval(*legacy, unit.answer)
    assert _context(unit).payload.paper_fee_model is None
    _refuses_without_publication(repository, unit)


def test_real_configuration_close_refuses_prepared_model_without_falling_back() -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    case = _configured_case(runtime)
    unit = _unit(repository, case)
    owner.close(PaperConfigCloseReason.RETIRED)
    assert owner.fee_rates(BTC) is None
    _refuses_without_publication(repository, unit)


def test_known_duplicate_is_returned_before_closed_model_checks() -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    unit = _unit(repository, _configured_case(runtime))
    committed = repository.commit(unit)
    assert isinstance(committed, Committed)
    assert not committed.duplicate
    owner.close(PaperConfigCloseReason.RETIRED)
    closed = repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        duplicate = repository.commit(unit)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == committed.receipt
    assert repository._capture_root() is closed


def test_public_copy_of_genuine_model_cannot_create_generic_repository_source() -> None:
    runtime = _runtime()
    modeled = _configured_case(runtime)
    legacy = _legacy(modeled)
    # Both real proposals pass evaluate+independent verification. The old generic
    # no-virtual world remains supported only in its pair-absent legacy form.
    control = _repo(legacy)
    assert control._capture_root().books[RiskBook.PAPER].virtual is None
    assert isinstance(control.commit(_unit(control, legacy)), Committed)
    target = _repo(modeled)
    unit = _unit(target, modeled)
    assert verify_approval(*modeled, unit.answer)
    assert _context(unit).payload.paper_fee_model is not None
    _refuses_without_publication(target, unit)


@pytest.mark.parametrize("change", ["original-time", "selection-origin"])
def test_financially_verified_public_model_must_match_complete_actual_active_source(
    change: str,
) -> None:
    runtime = _runtime()
    case = _configured_case(runtime)
    selection, original_t = case[5].paper_fee_selection, case[5].paper_fee_effective_at_utc_ns
    assert selection is not None
    assert original_t is not None
    if change == "original-time":
        # One ns earlier remains financially consistent and nonfuture, but is
        # not the original owner's activation T. Every row changes consistently.
        changed_t = original_t - 1
        inputs = case[1].model_copy(
            update={
                "fees": tuple(
                    row.model_copy(update={"as_of_utc_ns": changed_t}) for row in case[1].fees
                )
            }
        )
        policy = replace(case[5], paper_fee_effective_at_utc_ns=changed_t)
    else:
        selection = replace(
            selection,
            maker_origin=replace(selection.maker_origin, registry_source="copied public metadata"),
        )
        inputs, policy = case[1], replace(case[5], paper_fee_selection=selection)
    changed: FamilyCase = case[0], inputs, case[2], case[3], case[4], policy
    repository = runtime.clock_bundle.repository
    unit = _unit(repository, changed)
    assert verify_approval(*changed, unit.answer)
    _refuses_without_publication(repository, unit)


def test_real_close_during_prepare_preserves_winning_root_without_rebase() -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    unit = _unit(repository, _configured_case(runtime))
    winners = []

    def close(_frame: object, _result: object) -> None:
        owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
        winners.append(repository._capture_root())

    with _on_return(MemoryRiskRepository._prepare, close):
        result = repository.commit(unit)
    assert isinstance(result, Stale)
    assert len(winners) == 1
    assert repository._capture_root() is winners[0]
    assert repository.lookup(unit.request) is None


def test_real_closed_configuration_keeps_minimal_reduction_source_free() -> None:
    """Synthetic minimal reduction contract, not genuine native held-account evidence."""
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    owner.close(PaperConfigCloseReason.RETIRED)
    unit = _close(repository, _close_case())
    assert unit.context is None
    assert unit.reservation_spec is None
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.context is None
    assert result.receipt.cash is None


def _original_fee_check_body() -> FunctionType:
    """Observe the actual decorated held check; never replace its dispatch.

    All owner wrappers share one code object. Observing that wrapper alone would
    accidentally fire on nested _fee_current before the original check returns.
    Retain its actual original method closure, then observe that exact code.
    """
    held = PaperConfigurationOwner._check_fee_model
    assert isinstance(held, FunctionType)
    closure = dict(zip(held.__code__.co_freevars, held.__closure__ or (), strict=True))
    original = closure["method"].cell_contents
    assert isinstance(original, FunctionType)
    assert original.__name__ == "_check_fee_model"
    return original


def _mutate_actual_fee_original(
    owner: PaperConfigurationOwner, attack: str
) -> tuple[object, str, object]:
    """Change genuine private native fields, retaining exact originals for finally."""
    target: object
    original: object
    changed: object
    if attack == "scalar":
        load = owner._load
        assert load is not None
        target, name = load.selection, "taker_rate"
        original = load.selection.taker_rate
        changed = prior._equal_decimal_with_extra_zero(load.selection.taker_rate)
    else:
        repository = owner._repository
        virtual = repository._capture_root().books[RiskBook.PAPER].virtual
        assert virtual is not None
        active = virtual.config
        assert type(active) is custody._ConfigActive
        target, name = active.prepared_association, "binding"
        original = active.prepared_association.binding
        # Same native association contents, distinct pointer: a copied binding
        # cannot become the fixed original that actually created this source.
        changed = replace(active.prepared_association.binding)
        assert changed is not original
    object.__setattr__(target, name, changed)
    return target, name, original


@pytest.mark.parametrize("attack", ["scalar", "association"])
@pytest.mark.parametrize("timing", ["before-check", "after-original-held-check"])
def test_actual_private_fee_original_mutation_cannot_publish(attack: str, timing: str) -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    case = _configured_case(runtime)
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    root = repository._capture_root()
    changed: list[tuple[object, str, object]] = []

    def mutate_after_original(_frame: FrameType, result: Any) -> None:
        assert _frame.f_locals["self"] is owner
        assert type(result) is tuple
        assert len(result) == 2
        assert changed == []
        changed.append(_mutate_actual_fee_original(owner, attack))

    try:
        if timing == "before-check":
            changed.append(_mutate_actual_fee_original(owner, attack))
            with pytest.raises(InvalidCommit):
                repository.commit(unit)
        else:
            with _on_return(_original_fee_check_body(), mutate_after_original):
                result = repository.commit(unit)
            assert isinstance(result, Stale)
        assert len(changed) == 1
        assert repository._capture_root() is root
        assert repository.lookup(unit.request) is None
    finally:
        for target, name, original in reversed(changed):
            object.__setattr__(target, name, original)
    assert repository._capture_root() is root
    assert owner.fee_rates(BTC) == case[1].fees[0]


@pytest.mark.parametrize("attack", ["check-operation", "current-classmethod"])
@pytest.mark.parametrize("timing", ["before-check", "after-original-held-check"])
def test_held_fee_operations_ignore_no_class_or_classmethod_substitution(
    attack: str, timing: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = _runtime()
    repository = runtime.clock_bundle.repository
    owner = runtime.configuration
    assert owner is not None
    unit = _unit(repository, _configured_case(runtime))
    root = repository._capture_root()
    called: list[str] = []
    substituted: list[str] = []
    original_check = _original_fee_check_body()

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        called.append(attack)
        raise AssertionError("substituted operation must never supply positive source evidence")

    with monkeypatch.context() as mutation:

        def substitute() -> None:
            assert substituted == []
            if attack == "check-operation":
                mutation.setattr(PaperConfigurationOwner, "_check_fee_model", donated)
            else:
                mutation.setattr(PaperConfigurationOwner, "_fee_current", classmethod(donated))
            substituted.append(attack)

        def after_original(_frame: FrameType, returned: Any) -> None:
            assert _frame.f_locals["self"] is owner
            assert type(returned) is tuple
            assert len(returned) == 2
            substitute()

        if timing == "before-check":
            substitute()
            with pytest.raises(InvalidCommit):
                repository.commit(unit)
        else:
            # The real unmodified method ran and returned its actual native
            # association. Only then change current dispatch; no mocked success.
            with _on_return(original_check, after_original):
                result = repository.commit(unit)
            assert isinstance(result, Stale)
        assert substituted == [attack]
        assert called == []
        assert repository._capture_root() is root
        assert repository.lookup(unit.request) is None


def _synthetic_protection_case(
    runtime: native.VirtualAccountRuntime, *, modeled: bool
) -> FamilyCase:
    """Known synthetic held account and management intent, ONLY for a negative.

    This does not claim that the actual flat native account owns the position.
    No native account/clock/selection/rate is restamped or replaced. The complete
    synthetic financial graph is independently evaluated, then submitted solely
    to test refusal of missing/closed actual configuration at native publication.
    """
    owner = runtime.configuration
    assert owner is not None
    activation = owner.capture().activation
    assert activation is not None
    original_t = activation.final_time.activation_utc_ns
    actual_account = runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    assert actual_account is not None
    assert actual_account.positions == ()
    now = -(-max(actual_account.as_of_utc_ns, original_t) // NS_PER_MS) * NS_PER_MS
    flat = retimed_entry_case(entry_case(), now_utc_ns=now)
    original = management_case()
    held = original[1].accounts[0].positions
    assert held
    account = flat[1].accounts[0].model_copy(update={"positions": held})
    inputs = flat[1].model_copy(update={"accounts": (account,)})
    intent = original[0].model_copy(update={"created_utc_ns": flat[0].created_utc_ns})
    assert flat[5].guard is not None
    assert original[5].guard is not None
    guard = replace(
        flat[5].guard,
        venues={
            VenueId.BINANCE: replace(
                flat[5].guard.venues[VenueId.BINANCE],
                positions=original[5].guard.venues[VenueId.BINANCE].positions,
                leverage_in_force=original[5].guard.venues[VenueId.BINANCE].leverage_in_force,
            )
        },
        open_count=1,
    )
    policy = replace(flat[5], guard=guard)
    if modeled:
        fees: list[FeeRates] = []
        for row in inputs.fees:
            actual_fee = owner.fee_rates(row.key)
            assert actual_fee is not None
            fees.append(actual_fee)
        inputs = inputs.model_copy(update={"fees": tuple(fees)})
        assert policy.gate_policy is not None
        policy = replace(
            policy,
            paper_fee_selection=activation.payload.selection,
            paper_fee_effective_at_utc_ns=original_t,
            gate_policy=replace(policy.gate_policy, fee_max_age_ns=None),
        )
    snapshot = runtime.clock_bundle.repository.read(RiskBook.PAPER)
    assert snapshot is not None
    state = next(item for item in snapshot.states if item.scope == flat[3].scope)
    return intent, inputs, flat[2], state, flat[4], policy


@pytest.mark.parametrize("model", ["missing", "closed"])
def test_explicitly_synthetic_protection_cannot_bypass_actual_native_fee_cutset(model: str) -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    case = _synthetic_protection_case(runtime, modeled=model == "closed")
    unit = _ordinary(repository, case, full_context=True)
    assert unit.answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert unit.answer.approval is None
    assert unit.answer.protection_approval is not None
    assert verify_approval(*case, unit.answer)
    assert unit.reservation_spec is None
    if model == "closed":
        owner.close(PaperConfigCloseReason.RETIRED)
    # This is deliberately only a negative native cutset control; no commit of
    # fabricated native positions is used to establish a positive source.
    _refuses_without_publication(repository, unit)


def _actual_producer_storage(
    owner: PaperConfigurationOwner,
) -> tuple[custody._NativeBinding, dict[str, object]]:
    """Read only THIS actual factory's original descriptor and private producer."""
    binding = owner._binding
    assert binding is not None
    storage: object = binding.dict_descriptor.__get__(binding.producer, binding.producer_type)
    assert type(storage) is dict
    assert storage is vars(binding.producer)
    assert type(binding.producer) is native._NativePaperConfiguration
    return binding, cast("dict[str, object]", storage)


def test_actual_finalized_builder_keeps_active_historical_fee_model() -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    binding, storage = _actual_producer_storage(owner)
    assert storage["alive"] is False
    assert type(storage["stage"]) is str
    assert storage["stage"] == "ENDED"
    lifecycle = [
        (name, expected)
        for _row, link_storage, name, expected in binding.links
        if link_storage is storage and name in ("alive", "stage")
    ]
    assert len(lifecycle) == 2
    assert sum(name == "alive" and expected is True for name, expected in lifecycle) == 1
    assert (
        sum(
            name == "stage" and type(expected) is str and expected == "COMPLETE"
            for name, expected in lifecycle
        )
        == 1
    )
    # Strict initial completion still rejects an ended builder. The retained
    # mode recognizes only its installed active model, not a finish-call receipt.
    assert not custody._binding_current(binding)
    assert custody._binding_current(binding, retained_model=True)
    activation = owner.capture().activation
    assert activation is not None
    root = runtime.clock_bundle.repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        selected = owner.fee_rates(BTC)
    assert selected is not None
    assert selected.maker_rate == activation.payload.selection.maker_rate
    assert selected.taker_rate == activation.payload.selection.taker_rate
    assert selected.as_of_utc_ns == activation.final_time.activation_utc_ns
    assert runtime.clock_bundle.repository._capture_root() is root


@pytest.mark.parametrize(
    ("alive", "stage"),
    [(True, "COMPLETE"), (False, "COMPLETE"), (True, "ENDED"), (False, "PROBING"), (0, "ENDED")],
    ids=("premature-complete", "mixed-incomplete", "mixed-live", "wrong-stage", "not-native-bool"),
)
def test_actual_retained_fee_model_refuses_premature_mixed_or_invalid_lifecycle(
    alive: object,
    stage: str,
) -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    binding, storage = _actual_producer_storage(owner)
    baseline = owner.fee_rates(BTC)
    assert baseline is not None
    assert storage["alive"] is False
    assert storage["stage"] == "ENDED"
    original_alive, original_stage = storage["alive"], storage["stage"]
    root = runtime.clock_bundle.repository._capture_root()
    called: list[bool] = []

    def original_method_returned(_frame: FrameType, _result: Any) -> None:
        called.append(True)

    try:
        storage["alive"], storage["stage"] = alive, stage
        if alive is True and stage == "COMPLETE":
            # The original initialization checker stays strict and unchanged;
            # the retained fee source must not fall back to that live phase.
            assert custody._binding_current(binding)
        assert not custody._binding_current(binding, retained_model=True)
        with (
            _on_return(native._NativePaperConfiguration.validate, original_method_returned),
            prior._no_new_loader_or_clock_reads(),
        ):
            assert owner.fee_rates(BTC) is None
        assert called == []
        assert runtime.clock_bundle.repository._capture_root() is root
    finally:
        storage["alive"], storage["stage"] = original_alive, original_stage
    assert owner.fee_rates(BTC) == baseline
    assert runtime.clock_bundle.repository._capture_root() is root


@pytest.mark.parametrize("name", ["terminal", "settings"])
def test_retained_model_keeps_every_other_actual_native_link_strict(name: str) -> None:
    runtime, other_runtime = _runtime(), _runtime()
    owner, other_owner = runtime.configuration, other_runtime.configuration
    assert owner is not None
    assert other_owner is not None
    binding, storage = _actual_producer_storage(owner)
    _other_binding, other_storage = _actual_producer_storage(other_owner)
    baseline = owner.fee_rates(BTC)
    assert baseline is not None
    assert custody._binding_current(binding, retained_model=True)
    assert storage["alive"] is False
    assert storage["stage"] == "ENDED"
    original, foreign_actual = storage[name], other_storage[name]
    assert foreign_actual is not original
    root = runtime.clock_bundle.repository._capture_root()
    called: list[bool] = []

    def original_method_returned(_frame: FrameType, _result: Any) -> None:
        called.append(True)

    try:
        # Another real invocation's value is still foreign: the two recognized
        # lifecycle leaves never loosen any other original source association.
        storage[name] = foreign_actual
        assert not custody._binding_current(binding, retained_model=True)
        with (
            _on_return(native._NativePaperConfiguration.validate, original_method_returned),
            prior._no_new_loader_or_clock_reads(),
        ):
            assert owner.fee_rates(BTC) is None
        assert called == []
        assert runtime.clock_bundle.repository._capture_root() is root
    finally:
        storage[name] = original
    assert owner.fee_rates(BTC) == baseline
    assert runtime.clock_bundle.repository._capture_root() is root
