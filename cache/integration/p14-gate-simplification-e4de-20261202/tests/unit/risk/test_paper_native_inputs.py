"""Native PAPER calculation originals; none of these values grants runtime custody.

The shared factory uses the real domain financial derivation and original risk
calculation fixtures, with no Store import or host runtime. SQL capture is a
separate Linux-only test using the existing financial rig.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.risk.engine_support import EngineCase, entry_case
from tests.unit.risk.family_support import family_case
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.input_support import make_coin_m_spec, make_pool, make_spec
from tests.unit.risk.support import ULID_A, ULID_B
from tests.unit.sim import profile
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperFundingForecast,
    PaperInstrumentGenesis,
    PaperPoolGenesis,
    PaperPoolPrice,
    derive_financial,
    encode_financial,
    native_paper_projection,
)
from trader_domain.paper_ports import PaperEngineRecord, PaperState, PaperTransition
from trader_domain.risk_book import _down
from trader_domain.risk_ceilings import (
    PaperNativeGuardFacts,
    PaperSteps,
    guard_snapshot_hash,
    native_guard_from_record,
    native_guard_record,
    native_paper_guard_facts,
)
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import (
    CanarySource,
    GuardOrigin,
    GuardSource,
    NativePaperDataSource,
    NativePaperSource,
    RiskInputs,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import canonical_json
from trader_domain.risk_reservations import ReservationLedger, reservation_views
from trader_domain.risk_state import RiskState
from trader_domain.risk_verify import verify_approval
from trader_domain.venue_core import VenueCore
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal


def native_source() -> NativePaperSource:
    """A complete pure native GENESIS; not an audited SQL or RESTORED claim."""
    _, template, _, _, _, policy = entry_case()
    assert policy.guard is not None
    assert policy.ceiling is not None
    p = profile()
    p = VenueProfile.model_validate(
        {
            **{name: getattr(p, name) for name in type(p).model_fields},
            "capabilities": p.capabilities.model_copy(
                update={"scope": p.capabilities.scope.model_copy(update={"book": RiskBook.PAPER})}
            ),
        },
        strict=True,
    )
    utc = template.now_utc_ns
    engine = VenueCore(p, ManualClock(utc), wallet=D(10000), isolated_collateral=D(20), leverage=10)
    snapshot = engine.export_state()
    record = PaperEngineRecord(
        profile=p,
        wallet=snapshot.wallet,
        collateral=snapshot.collateral,
        leverage=snapshot.leverage,
        quantity=snapshot.quantity,
        entry_price=snapshot.entry_price,
        frame=snapshot.frame,
        orders=snapshot.orders,
        algos=snapshot.algos,
        fills=snapshot.fills,
        income=snapshot.income,
        budget=(),
        funding_ids=snapshot.funding_ids,
        serial=snapshot.serial,
        last_time_ns=snapshot.last_time_ns,
        captured_utc_ns=utc,
        book_update_id=None,
        mark_event_ms=None,
        contract_event_ms=None,
    )
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=p.capabilities.scope,
        engines=(record,),
        contexts=(),
        wire_counter=0,
    )
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-NATIVE-PAPER-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=utc,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    financial = PaperFinancialPolicy(
        version=1,
        policy_id="PUBLIC-NATIVE-PAPER-CALCULATION",
        pools=(
            PaperPoolGenesis(
                venue=VenueId.BINANCE,
                segment=ContractVenue.USD_M,
                asset="USDT",
                seed_id="PUBLIC-NATIVE-SEED",
                wallet=D(10000),
                usd_price=D(1),
            ),
        ),
        instruments=(
            PaperInstrumentGenesis(
                profile=p, initial_wallet=D(10000), isolated_collateral=D(20), leverage=10
            ),
        ),
        ceilings=policy.ceiling,
        steps=PaperSteps(
            venues={VenueId.BINANCE: policy.guard.venues[VenueId.BINANCE].steps},
            fast=policy.guard.steps,
        ),
    )
    inputs = PaperFinancialInputs(
        utc_ns=utc,
        source="PUBLIC-NATIVE-PAPER-CALCULATION",
        prices=(
            PaperPoolPrice(
                venue=VenueId.BINANCE,
                pool_id=financial.pools[0].pool_id,
                usd_price=D(1),
                utc_ns=utc,
                source="PUBLIC-NATIVE-USD-PAR",
            ),
        ),
        funding=(
            PaperFundingForecast(
                key=p.key,
                predicted_rate=D(0),
                last_rate=D(0),
                utc_ns=utc,
                source="PUBLIC-NATIVE-ZERO-FUNDING",
            ),
        ),
        intents=(),
        reservation_ledger=ReservationLedger(RiskBook.PAPER),
        flows=(),
        day_openings=(),
        registered_authorities={},
    )
    cut = derive_financial(financial, None, transition, inputs)
    return NativePaperSource(
        version=1,
        cut_json=encode_financial(cut).decode("utf-8"),
        policy_json=encode_financial(financial).decode("utf-8"),
    )


def native_case(
    source: NativePaperDataSource | None = None,
    *,
    serial: int = 1,
    target_key: InstrumentKey | None = None,
    base_assets: Mapping[InstrumentKey, str] | None = None,
) -> EngineCase:
    """Original risk fixture over native accounts/GR1; no native owner or ENTRY.

    The declared synthetic market price is independent of the flat GENESIS
    account (which has no position mark), exactly as the original family fixture.
    Financial balances, UTC, policy, guard and reservation cut stay original.
    """
    source = native_source() if source is None else source
    projection = native_paper_projection(source)
    instruments = tuple(row.profile for row in projection.policy.instruments)
    if (
        not instruments
        or len(instruments) > 2
        or any(
            p.capabilities.scope.venue_id is not VenueId.BINANCE
            or p.key.segment not in {ContractVenue.USD_M, ContractVenue.COIN_M}
            for p in instruments
        )
    ):
        raise ValueError("the native calculation fixture declares original Binance profiles")
    declared = {p.key for p in instruments}
    if target_key is not None and (
        type(target_key) is not InstrumentKey or target_key not in declared
    ):
        raise ValueError("the target must be an actual declared native instrument")
    if base_assets is not None and (
        type(base_assets) is not dict
        or set(base_assets) != declared
        or any(
            type(value) is not str or not value or "\x00" in value for value in base_assets.values()
        )
    ):
        raise ValueError("explicit base assets must exactly cover the native fixture instruments")
    records = {row.profile.key: row for state in projection.cut.states for row in state.engines}
    prices = {
        p.key: D(100) if (observed := records[p.key].frame) is None else observed.mark_price
        for p in instruments
    }
    specs = []
    for instrument in instruments:
        factory = (
            make_coin_m_spec if instrument.qty_unit is QuantityUnit.CONTRACT_INVERSE else make_spec
        )
        fields = {
            "symbol": instrument.key.symbol,
            "venue": instrument.key.segment,
            "tick": instrument.price_tick,
            "step": instrument.quantity_step,
            "min_qty": instrument.minimum_quantity,
            "max_qty": instrument.maximum_quantity,
            "market_step": instrument.quantity_step,
            "market_min_qty": instrument.minimum_quantity,
            "market_max_qty": instrument.maximum_quantity,
            "min_notional": None
            if instrument.qty_unit is QuantityUnit.CONTRACT_INVERSE
            else instrument.minimum_notional,
            "family": instrument.family,
            "margin_asset": instrument.margin_asset,
        }
        if base_assets is not None:
            fields["base_asset"] = base_assets[instrument.key]
        if instrument.qty_unit is QuantityUnit.CONTRACT_INVERSE:
            fields["contract_size"] = instrument.contract_value
        specs.append(factory(**fields))
    # The legacy family fixture asserts an exact 10,000 USD account. Its inverse default
    # holds 1,000 USD of coin as 1000/price, inexact at an observed native mark such as
    # 21000. Its own fresh USDT account is exact at every price; the native accounts
    # replace these legacy pools below in any case.
    legacy_pools = (make_pool(),)
    if target_key is None:
        original = family_case(
            specs[0],
            price=prices[instruments[0].key],
            extra_specs=tuple(specs[1:]),
            prices={
                spec.base_asset: prices[p.key] for spec, p in zip(specs, instruments, strict=True)
            },
            pools=legacy_pools,
        )
    else:
        primary = next(spec for spec in specs if spec.key == target_key)
        original = family_case(
            primary,
            price=prices[target_key],
            extra_specs=tuple(spec for spec in specs if spec.key != target_key),
            prices={
                spec.base_asset: prices[p.key] for spec, p in zip(specs, instruments, strict=True)
            },
            pools=legacy_pools,
        )
    intent, inputs, limits, state, derived, policy = retimed_entry_case(
        original, now_utc_ns=projection.cut.inputs.utc_ns
    )
    if serial not in {1, 2, 3}:
        raise ValueError("the fixed public fixture declares three distinct intent identities")
    if serial != 1:
        identity = "opp_" + (ULID_B if serial == 2 else ULID_A)
        data = json.loads(intent.model_dump_json())
        data.update(opportunity_id=identity, trigger_ref=identity)
        intent = TradeIntent.model_validate_json(json.dumps(data), strict=True)
    fields = inputs.model_dump()
    fields.update(
        native_paper=source,
        accounts=projection.accounts,
        reservations=reservation_views(projection.cut.inputs.reservation_ledger).views,
    )
    inputs = RiskInputs.model_validate(fields)
    guard = native_paper_guard_facts(source, None)
    origin = GuardOrigin(
        book=RiskBook.PAPER,
        source=GuardSource.VIRTUAL_ACCOUNT,
        virtual_account_hash=guard.virtual_account_hash,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    state = RiskState.start(
        book=RiskBook.PAPER,
        scope=state.scope,
        equity=_down(
            sum(
                (Fraction(row.wallet) * Fraction(row.usd_price) for row in projection.policy.pools),
                Fraction(0),
            )
        ),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    policy = replace(policy, ceiling=projection.policy.ceilings, guard=guard, guard_origin=origin)
    return intent, inputs, limits, state, derived, policy


def paper_native_case(
    source: NativePaperDataSource | None = None,
    *,
    serial: int = 1,
    target_key: InstrumentKey | None = None,
    base_assets: Mapping[InstrumentKey, str] | None = None,
) -> EngineCase:
    """The same source-aware factory used by the Root decoder witness."""
    if target_key is None and base_assets is None:
        return native_case(source, serial=serial)
    return native_case(source, serial=serial, target_key=target_key, base_assets=base_assets)


def test_native_source_accounts_and_guard_roundtrip_without_scalar_proxy() -> None:
    case = native_case()
    _, inputs, _, _, _, policy = case
    assert inputs.native_paper is not None
    assert (
        RiskInputs.model_validate_json(
            canonical_json(inputs.model_dump(exclude_computed_fields=True, warnings="error")),
            strict=True,
        )
        == inputs
    )
    assert inputs.canonical_snapshot() == inputs
    assert type(policy.guard) is PaperNativeGuardFacts
    record = native_guard_record(policy.guard)
    assert native_guard_from_record(record) == policy.guard
    assert guard_snapshot_hash(native_guard_from_record(record)) == guard_snapshot_hash(
        policy.guard
    )
    assert policy.guard.venues[VenueId.BINANCE].nav_units == Fraction(10000)


def test_original_calculation_and_independent_verify_use_native_originals() -> None:
    case = native_case()
    answer = evaluate(*case)
    assert answer.approval is not None
    assert verify_approval(*case, answer)


def test_native_source_and_other_book_or_changed_account_are_refused() -> None:
    _, inputs, _, _, _, _ = native_case()
    fields = inputs.model_dump()
    fields["book"] = RiskBook.LIVE
    with pytest.raises(ValueError, match="native PAPER"):
        RiskInputs.model_validate(fields)
    fields = inputs.model_dump()
    fields["accounts"][0]["as_of_utc_ns"] += 1
    with pytest.raises(ValueError, match="native PAPER"):
        RiskInputs.model_validate(fields)


def test_cash_import_edge_preserves_strict_text_and_json_schema() -> None:
    from trader_domain.paper_cash import Text as CashText  # noqa: PLC0415 - compare original alias
    from trader_domain.venue_models import Text as VenueText  # noqa: PLC0415 - compare original alias

    local = TypeAdapter(CashText)
    original = TypeAdapter(VenueText)
    assert local.json_schema() == original.json_schema()
    for value in ("x", " ", "public-Ω", "x" * 4096):
        assert local.validate_python(value, strict=True) == original.validate_python(
            value, strict=True
        )
    for invalid in ("", "x\x00y", 1, False, None, b"x"):
        with pytest.raises(ValidationError, match=r"native text|valid string"):
            local.validate_python(invalid, strict=True)
        with pytest.raises(ValidationError, match=r"native text|valid string"):
            original.validate_python(invalid, strict=True)


def test_actual_reader_captures_one_native_full_store_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio  # noqa: PLC0415 - the actual Store test runs only on native Linux

    from tests.unit.paper import DEADLINE  # noqa: PLC0415 - Linux-only real Store fixture
    from tests.unit.paper.test_financial_root import (  # noqa: PLC0415 - Linux-only real Store fixture
        financial_rig,
    )
    from trader.risk.paper_financial import (  # noqa: PLC0415 - no Store import on host
        PaperFinancialAccount,
        PaperNativeAccountReader,
    )

    async def scenario() -> None:
        with financial_rig(tmp_path) as financial:
            await financial.r.venue.balances(deadline_ns=DEADLINE)
            original = financial.r.repo.financial_cut
            expected = original()
            assert expected is not None
            captures: list[PaperFinancialCut | None] = []

            def counted() -> PaperFinancialCut | None:
                actual = original()
                captures.append(actual)
                return actual

            monkeypatch.setattr(financial.r.repo, "financial_cut", counted)
            reader = PaperNativeAccountReader(
                PaperFinancialAccount(financial.r.repo, financial.policy)
            )
            source = reader.capture_source()
            assert captures == [expected]
            assert source.cut_json == encode_financial(expected).decode("utf-8")
            projection = native_paper_projection(source)
            assert projection.cut == expected
            assert projection.cut is not expected
            assert all(row.source_sha256 == source.sha256 for row in projection.accounts)
            assert projection.cut.transition_sha256 == expected.transition_sha256
            assert projection.cut.inputs.utc_ns == expected.inputs.utc_ns

            # Both collector paths use the SAME real financial source once. The
            # original nondurable risk fixture confers no native owner/RESTORED.
            from tests.unit.risk.fakes import (  # noqa: PLC0415 - unchanged market read fixtures
                FakeOperatingReader,
                FixedClock,
                venue_sources_of,
            )
            from tests.unit.risk.test_collector import (  # noqa: PLC0415 - original declared fixtures
                _book_stage_a,
                _guards,
                _repository,
                _stage_a,
                _terms,
            )
            from trader.risk.inputs import RiskCollector  # noqa: PLC0415 - real native collector

            legacy = retimed_entry_case(entry_case(), now_utc_ns=expected.inputs.utc_ns)
            repository = _repository(legacy)
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            collector = RiskCollector(
                repository,
                venues={
                    VenueId.BINANCE: venue_sources_of(legacy[1], VenueId.BINANCE, legacy[5].funding)
                },
                operating=FakeOperatingReader(legacy[1].operating, legacy[1].global_quality),
                clock=FixedClock((legacy[1].now_utc_ns,)),
                terms=_terms(legacy[5]),
                offline_limits=legacy[2],
                guards=_guards(legacy),
                stage_a=_stage_a(legacy),
                book_stage_a=_book_stage_a(legacy),
                native_paper=reader,
            )
            captures.clear()
            book_inputs, _ = await collector.collect_book(RiskBook.PAPER, snapshot.stamp)
            assert captures == [expected]
            assert book_inputs.native_paper == source
            assert book_inputs.accounts == projection.accounts
            assert (
                book_inputs.reservations
                == reservation_views(expected.inputs.reservation_ledger).views
            )
            captures.clear()
            packet = await collector.collect(legacy[0], snapshot.stamp)
            assert captures == [expected]
            assert packet.inputs.native_paper == source
            assert packet.inputs.accounts == book_inputs.accounts
            assert not repository.is_durable()

    asyncio.run(scenario())
