from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='c39ccbd355f1a3addbefb26d859b5259b7bc166a'
packet=json.loads((OUT/'candidates.json').read_text(encoding='utf-8'))
for name in ['src/trader_domain/exec_plan.py','tests/unit/execution/test_plan.py']:
    raw=subprocess.run(['git','-C',str(ROOT),'show',BASE+':'+name],capture_output=True,check=True).stdout
    assert (ROOT/name).read_bytes().replace(b'\r\n',b'\n')==raw
    old=raw.decode()
    new=old
    if name.startswith('src/'):
        previous='''    if approved.order_kind is OrderKind.MARKET or approved.time_in_force in {
        TimeInForce.IOC,
        TimeInForce.FOK,
    }:
        return crossing
'''
        fixed='''    if approved.order_kind is OrderKind.MARKET:
        return crossing
'''
        assert new.count(previous)==1
        new=new.replace(previous,fixed)
    else:
        new=new.replace('    IntentOrigin,\n    RiskBook,','    IntentOrigin,\n    OrderKind,\n    RiskBook,')
        assert new!=old
        previous='''    result = plan.plan_dispatch(native, spec, replace(facts(native), best_opposite=D(90_000)))
    assert result == plan.Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
'''
        fixed='''    inputs = replace(facts(native), best_opposite=D(90_000))
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert result.request.price == native.entry_price
    assert result.request.price <= plan.cap_price(Side.BUY, inputs.reference_price, D(15), spec)
    assert result.request.price < inputs.best_opposite
'''
        assert new.count(previous)==1
        new=new.replace(previous,fixed)
        new=new.replace('def test_price_cap_rounds_inward_and_refuses_opposite_price_outside_it()', 'def test_price_cap_rounds_inward_and_keeps_non_crossing_ioc_within_it()')
        new+='''

@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce.IOC, TimeInForce.FOK])
def test_immediate_limit_keeps_non_crossing_price_for_real_venue_expiry(
    side: Side, tif: TimeInForce
) -> None:
    native = sided(side).model_copy(update={"time_in_force": tif}).sealed()
    original = native.model_dump()
    assert native.entry_price is not None
    spec = make_spec()
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(native),
        best_opposite=native.entry_price + direction * spec.tick,
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert native.model_dump() == original
    assert result.request.price == native.entry_price
    assert result.request.quantity == native.quantity
    assert result.request.side is side
    assert result.request.tif is (Tif.IOC if tif is TimeInForce.IOC else Tif.FOK)
    assert result.request.good_till_date_ms is None
    assert result.entry_cancel_due_mono_ns is None
    assert result.request.envelope is not None
    assert result.request.envelope.worst_entry_price == native.entry_price
    assert result.protection.stop.trigger_price == native.stop.trigger_price


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce.IOC, TimeInForce.FOK])
def test_non_crossing_immediate_limit_keeps_directional_slippage_cap(
    side: Side, tif: TimeInForce
) -> None:
    native = sided(side).model_copy(update={"time_in_force": tif}).sealed()
    assert native.entry_price is not None
    spec = make_spec()
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(native),
        reference_price=native.entry_price - direction * D(160),
        best_opposite=D(90_000) if side is Side.BUY else D(70_000),
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    cap = plan.cap_price(side, inputs.reference_price, inputs.max_slippage_bps, spec)
    assert direction * (cap - native.entry_price) < 0
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert result.request.price == cap
    assert result.request.price % spec.tick == 0
    assert result.request.quantity == native.quantity
    assert result.request.tif is (Tif.IOC if tif is TimeInForce.IOC else Tif.FOK)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce.IOC, TimeInForce.FOK])
def test_non_crossing_immediate_limit_outside_actual_venue_band_is_refused(
    side: Side, tif: TimeInForce
) -> None:
    native = sided(side).model_copy(update={"time_in_force": tif}).sealed()
    assert native.entry_price is not None
    spec = make_spec()
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(native),
        mark_price=D(100_000) if side is Side.BUY else D(50_000),
        best_opposite=native.entry_price + direction * spec.tick,
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    assert plan.plan_dispatch(native, spec, inputs) == plan.Refusal(RiskCode.EXCESSIVE_SLIPPAGE)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("crossing", [False, True], ids=["not_crossing", "equal_quote"])
def test_market_quote_matching_still_requires_crossing(side: Side, crossing: bool) -> None:
    # Genuine schema-valid MARKET DATA tests only this pure price predicate.
    # It has no provenance and is never offered as public dispatch authority.
    native = make_approval(order_kind=OrderKind.MARKET, entry_price=None, time_in_force=None, side=side)
    priced = sided(side)
    assert priced.entry_price is not None
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(priced),
        best_opposite=priced.entry_price
        if crossing
        else priced.entry_price + direction * make_spec().tick,
    )
    assert plan._entry_quote_matches(native, inputs, priced.entry_price) is crossing
'''
    ast.parse(new)
    for folder,text in [('before',old),('candidate',new)]:
        dest=OUT/folder/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        assert not dest.exists()
        dest.write_text(text,encoding='utf-8',newline='\n')
    packet['files'].append({'path':name,'before_sha256':hashlib.sha256(raw).hexdigest(),'candidate_sha256':hashlib.sha256(new.encode()).hexdigest(),'changed':True})
packet.update(product_edits=['src/trader_domain/exec_plan.py::_entry_quote_matches'],decision='D-P5-IOC-LIMIT-EXPIRY-SEMANTICS-20261125',IOC='Original E2E fixture byte-held; minimal planner correction and 16 new meaningful controls require Root runtime/review')
(OUT/'candidates.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet['files'],indent=2))
