"""Pure financial DATA oracles for native flat boot; not native source authority."""

from decimal import Decimal
from types import FunctionType

import pytest
from pydantic import ValidationError

from tests.unit.paper import Intents, order, profile
from tests.unit.paper.test_financial_root import FinancialInputs, second_profile
from tests.unit.risk.test_ceilings import _ceiling, _steps
from tests.unit.sim import NOW, frame
from trader.adapters.paper.state import capture_engine
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_financial import (
    FinancialError,
    PaperFinancialPolicy,
    PaperInstrumentGenesis,
    PaperPoolGenesis,
    derive_financial,
    encode_financial,
)
from trader_domain.paper_native_flat import NativeFlatInstrumentGenesis
from trader_domain.paper_ports import (
    Operation,
    PaperState,
    PaperTransition,
    decode_state,
    encode_state,
    native_facts,
)
from trader_domain.risk_records import plain_object
from trader_domain.venue_core import VenueCore
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal


def flat_policy(profiles: tuple[VenueProfile, ...]) -> PaperFinancialPolicy:
    return PaperFinancialPolicy(
        version=1,
        policy_id="PUBLIC-NATIVE-FLAT-DATA",
        pools=(
            PaperPoolGenesis(
                venue=VenueId.BINANCE,
                segment=profiles[0].key.segment,
                asset="USDT",
                seed_id="PUBLIC-ONE-POOL-DATA",
                wallet=D(10000),
                usd_price=D(1),
            ),
        ),
        instruments=tuple(
            NativeFlatInstrumentGenesis(
                kind="NATIVE_FLAT_POOL_V1",
                profile=p,
                initial_wallet=D(10000),
            )
            for p in profiles
        ),
        ceilings=_ceiling(),
        steps=_steps(VenueId.BINANCE),
    )


def flat_genesis(policy: PaperFinancialPolicy) -> PaperTransition:
    clock = ManualClock(NOW)
    records = tuple(
        capture_engine(
            VenueCore(
                p.profile,
                clock,
                wallet=p.initial_wallet,
                isolated_collateral=D(0),
                leverage=1,
                native_flat_pool=True,
            ),
            book_update_id=None,
            mark_event_ms=None,
            captured_utc_ns=NOW,
        )
        for p in policy.instruments
    )
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=policy.instruments[0].profile.capabilities.scope,
        engines=records,
        contexts=(),
        wire_counter=0,
    )
    return PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="GENESIS",
        operation="GENESIS",
        input_digest="a" * 64,
        expected_revision=0,
        utc_ns=NOW,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )


def test_two_native_flat_symbols_share_one_seed_and_no_selected_or_posted_capital() -> None:
    first = profile()
    policy = flat_policy((first, second_profile(first)))
    genesis = flat_genesis(policy)
    # Explicit synthetic test rates/prices exercise the pure kernel only.
    supplied = FinancialInputs(policy).capture(genesis)
    cut = derive_financial(policy, None, genesis, supplied)
    assert len(cut.pools) == 1
    pool = cut.pools[0]
    assert pool.seed == pool.wallet == pool.available_cash == 10000
    assert pool.posted_margin == pool.pending_margin == pool.undispatched_reservation_margin == 0
    assert pool.commissions == pool.funding == pool.external_flows == 0
    assert len(cut.instruments) == 2
    assert all(r.posted_collateral == 0 for r in cut.instruments)
    assert all(
        r.native_allocation is not None and r.native_allocation.selected_leverage is None
        for r in genesis.state.engines
    )
    assert decode_state(encode_state(genesis.state)) == genesis.state
    assert PaperFinancialPolicy.model_validate_json(encode_financial(policy), strict=True) == policy


def test_legacy_state_wire_omits_native_fields_and_native_genesis_cannot_use_it() -> None:
    selected = profile()
    clock = ManualClock(NOW)
    legacy = capture_engine(
        VenueCore(selected, clock, wallet=D(10000), isolated_collateral=D(20), leverage=10),
        book_update_id=None,
        mark_event_ms=None,
        captured_utc_ns=NOW,
    )
    native = flat_genesis(flat_policy((selected,)))
    state = native.state.model_copy(update={"engines": (legacy,)})
    raw = encode_state(state)
    assert b"native_allocation" not in raw
    assert decode_state(raw) == state
    changed = native.model_copy(update={"state": state})
    with pytest.raises(FinancialError, match="ORIGINAL_FLAT_NATIVE_BASE"):
        derive_financial(
            flat_policy((selected,)),
            None,
            changed,
            FinancialInputs(flat_policy((selected,))).capture(changed),
        )


def test_native_policy_rejects_mixed_legacy_funding_and_flat_reference_modes() -> None:
    first = profile()
    native = flat_policy((first, second_profile(first)))
    original = encode_financial(native)
    values = plain_object(loads_strict(original))
    roundtripped = PaperFinancialPolicy.model_validate_json(canonical_bytes(values), strict=True)
    assert roundtripped == native
    assert encode_financial(roundtripped) == original
    legacy = PaperInstrumentGenesis(
        profile=native.instruments[1].profile,
        initial_wallet=D(10000),
        isolated_collateral=D(20),
        leverage=10,
    )
    instruments = values["instruments"]
    assert isinstance(instruments, list)
    assert len(instruments) == 2
    instruments[1] = plain_object(
        loads_strict(legacy.model_dump_json(warnings="error").encode("utf-8"))
    )
    with pytest.raises(ValidationError) as failure:
        PaperFinancialPolicy.model_validate_json(canonical_bytes(values), strict=True)
    errors = failure.value.errors(include_url=False, include_input=False)
    assert len(errors) == 1
    assert errors[0]["loc"] == ()
    assert errors[0]["type"] == "value_error"
    cause = errors[0]["ctx"]["error"]
    assert type(cause) is FinancialError
    assert str(cause) == "PAPER_NATIVE_FLAT_POLICY_CANNOT_MIX_FUNDED_ENGINES"


@pytest.mark.parametrize("filled", [False, True])
def test_original_cash_kernel_refuses_unfunded_new_margin_or_pending_fee_buffer(
    filled: bool,
) -> None:
    selected = profile()
    policy = flat_policy((selected,))
    genesis = flat_genesis(policy)
    supplied = FinancialInputs(policy)
    current = derive_financial(policy, None, genesis, supplied.capture(genesis))
    clock = ManualClock(NOW)
    engine = VenueCore(
        selected,
        clock,
        wallet=D(10000),
        isolated_collateral=D(0),
        leverage=1,
        native_flat_pool=True,
    )
    command = order(selected, quantity="1000", price="100")

    def transition(operation: Operation, counter: int) -> PaperTransition:
        contexts = () if not engine.orders else (Intents().context(command.dispatch_key),)
        state = PaperState(
            format_version=1,
            fill_model_version=1,
            calibration="UNCALIBRATED",
            scope=selected.capabilities.scope,
            engines=(
                capture_engine(
                    engine, book_update_id=1, mark_event_ms=None, captured_utc_ns=clock.now_utc_ns()
                ),
            ),
            contexts=contexts,
            wire_counter=counter,
        )
        orders, fills = native_facts(state)
        return PaperTransition(
            format_version=1,
            scope=state.scope,
            operation_id=f"DATA-{counter}",
            operation=operation,
            input_digest="b" * 64,
            expected_revision=counter,
            utc_ns=clock.now_utc_ns(),
            state=state,
            orders=orders,
            fills=fills,
            events=(),
            wire_fault="NONE",
            reply_kind="NONE",
            reply_json="null",
        )

    engine.select_native_leverage(10)
    setting = transition("LEVERAGE", 1)
    current = derive_financial(policy, current, setting, supplied.capture(setting))
    engine.observe(frame(asks=(("100" if filled else "101", "1000"),)))
    observed = transition("MARKET", 2)
    current = derive_financial(policy, current, observed, supplied.capture(observed))
    supplied.declare(command)
    engine.accept(command)
    proposed = transition("SUBMIT_ORDER", 3)
    assert bool(engine.fills) is filled
    assert engine.collateral == (D(10000) if filled else D(0))
    # Filled: actual fee50 leaves9950 against posted10000. Pending: available0
    # cannot fund its actual worst fee50. The old per-core base is not fresh cash.
    with pytest.raises(FinancialError, match="NEW_ALLOCATION_AND_FEES_NOT_FUNDED"):
        derive_financial(policy, current, proposed, supplied.capture(proposed))


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.COIN_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_native_flat_model_guard_does_not_adopt_a_foreign_profile_key(
    segment: ContractVenue,
) -> None:
    """Hostile MODEL only: unvalidated copies never confer native Source authority."""
    native = profile()
    hostile = native.model_copy(update={"key": InstrumentKey(segment, native.key.symbol)})
    shell = NativeFlatInstrumentGenesis.model_construct(
        kind="NATIVE_FLAT_POOL_V1", profile=hostile, initial_wallet=D(10000)
    )
    validator = vars(NativeFlatInstrumentGenesis)["paper_only"]
    assert isinstance(validator, FunctionType)
    with pytest.raises(
        ValueError, match=r"^native flat initialization supports funded Binance USD-M/USDT only$"
    ):
        validator(shell)
    healthy = NativeFlatInstrumentGenesis(
        kind="NATIVE_FLAT_POOL_V1", profile=native, initial_wallet=D(10000)
    )
    assert validator(healthy) is healthy
