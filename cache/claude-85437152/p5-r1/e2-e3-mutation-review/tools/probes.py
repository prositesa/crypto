"""Non-equivalence probes for surviving mutants: same input, printed outcome.

Run with cwd = worktree; PYTHONPATH = [overlay;]<worktree>/src. argv[1] = probe name.
"""

import json
import sys
from dataclasses import replace
from decimal import Decimal as D

sys.path.insert(0, r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-3")


def x05() -> str:
    from tests.unit.execution import test_intent_table as t
    from tests.unit.risk.support import make_verdict
    from trader_domain import exec_machine as m

    own = t.approved()
    evidence = replace(t.tx(own), recheck=make_verdict(dry_run=True, reservation_id=None))
    changed, effects = m.intent_step(own, evidence)
    return f"state={changed.state.value} effects={[str(e) for e in effects]}"


def _run_plan(native, spec, **fact_changes) -> str:
    from tests.unit.execution import test_plan as tp
    from trader_domain import exec_plan as plan

    inputs = replace(tp.facts(native), **fact_changes)
    result = plan.plan_dispatch(native, spec, inputs)
    if isinstance(result, plan.Refusal):
        return f"Refusal({result.code})"
    return (f"DispatchPlan tif={result.request.tif.value} price={result.request.price} "
            f"stop={result.protection.stop.trigger_price}")


def _sided(side_name: str):
    from tests.unit.execution import test_plan as tp
    from trader_domain.exchange_models import Side
    from trader_domain.risk_verdict import ApprovedOrderIntent

    original = tp.approval()
    side = Side[side_name]
    trigger = original.stop.trigger_price if side is Side.BUY else D(84_000)
    native = ApprovedOrderIntent.model_validate(
        original.model_copy(update={
            "side": side,
            "stop": original.stop.model_copy(update={"trigger_price": trigger}),
            "provenance": original.provenance.model_copy(update={"declared_stop": trigger}),
        })
    ).sealed()
    return original, native, trigger


def b01() -> str:
    from tests.unit.risk.input_support import make_spec

    _, native, trigger = _sided("BUY")
    return f"liq=trigger={trigger}: " + _run_plan(native, make_spec(), liquidation_price=trigger)


def b02() -> str:
    from tests.unit.risk.input_support import make_spec

    original, native, trigger = _sided("SELL")
    liq = trigger - D(500)  # short: liquidation BELOW the stop = stop beyond liquidation
    return (f"entry={original.entry_price} trigger={trigger} liq={liq}: "
            + _run_plan(native, make_spec(), liquidation_price=liq))


def b03() -> str:
    from tests.unit.risk.input_support import make_spec

    original, native, trigger = _sided("SELL")
    # short stop already crossed: mark at/above the stop trigger
    return (f"entry={original.entry_price} trigger={trigger} mark=trigger: "
            + _run_plan(native, make_spec(), liquidation_price=D(90_000), mark_price=trigger,
                        reference_price=original.entry_price))


def _notional_spec(delta: D):
    from tests.unit.execution import test_plan as tp
    from tests.unit.risk.input_support import make_spec

    native = tp.approval()
    base = make_spec()
    price = native.entry_price
    notional = native.quantity * price
    if base.contract_size is not None:
        notional = native.quantity * base.contract_size
    elif base.contract_value is not None:
        notional *= base.contract_value
    spec = base.model_copy(update={"min_notional": notional + delta})
    return native, spec, notional


def p05() -> str:
    native, spec, notional = _notional_spec(D(1))
    return f"notional={notional} min={spec.min_notional}: " + _run_plan(native, spec)


def b04() -> str:
    native, spec, notional = _notional_spec(D(0))
    return f"notional={notional} min={spec.min_notional}: " + _run_plan(native, spec)


def p01() -> str:
    from tests.unit.adapters.binance.test_parse_instrument_risk import spec as captured_spec
    from tests.unit.execution import test_plan as tp
    from trader_domain.risk_intent import TimeInForce
    from trader_domain.risk_verdict import ApprovedOrderIntent

    spec = captured_spec("BTCUSD_PERP")
    original = tp.approval()
    price = D(100_000)
    trigger = price * D("0.9")
    native = ApprovedOrderIntent.model_validate(
        original.model_copy(update={
            "venue": spec.venue, "symbol": "BTCUSD_PERP", "family": spec.family,
            "quantity": D(1), "quantity_step": spec.step, "price_tick": spec.tick,
            "entry_price": price, "margin_asset": spec.margin_asset,
            "time_in_force": TimeInForce.GTC,
            "stop": original.stop.model_copy(update={"trigger_price": trigger}),
            "provenance": original.provenance.model_copy(
                update={"worst_entry_price": price, "declared_stop": trigger}),
        })
    ).sealed()
    return f"{spec.venue.value} GTC: " + _run_plan(
        native, spec, liquidation_price=price * D("0.8"), best_opposite=price + spec.tick,
        reference_price=price, mark_price=price)


def j01() -> str:
    from trader_domain import exec_journal as j

    one = j.EjRow.seal(ej_seq=1, ts_utc_ns=1, kind=j.EjKind.STATE, actor="SYSTEM", ref="a",
                       payload=b'{"step":"one"}', prev_hash=j.GENESIS_HASH)
    spliced = j.EjRow.seal(ej_seq=2, ts_utc_ns=2, kind=j.EjKind.STATE, actor="SYSTEM", ref="b",
                           payload=b'{"step":"two"}', prev_hash="f" * 64)
    out = j.ej_chain_verify(one.encode() + b"\n" + spliced.encode() + b"\n")
    return f"verified={out.verified} problems={out.problems}"


def b12() -> str:
    from tests.unit.execution import test_journal_model as tj
    from trader_domain import exec_journal as j
    from trader_domain.exec_ids import DispatchKey

    rec1 = tj.make_record()
    k = rec1.key
    rec2 = replace(rec1, key=DispatchKey(k.intent_id, k.purpose, k.attempt, k.slice + 1))
    out = j.ej_replay(b"", (rec1, rec2))
    return f"client={rec1.client_id} halted={out.halted} problems={out.problems}"


def b09() -> str:
    from tests.unit.recon import test_compare as f
    from trader_domain import recon_model as recon
    from trader_domain.contract_family import ContractVenue

    out = []
    for field in ("orders", "algos", "positions"):
        p = f.without(f.packet(), field)
        r = recon.compare(f.local(), f.read(segments=(p, f.packet(scope=f.native.scope(ContractVenue.COIN_M)))))
        unknown = [v.table_row for v in r.verdicts if v.kind is recon.ReconKind.UNKNOWN]
        out.append(f"{field}: consistent={r.consistent} unknown={unknown}")
    return " | ".join(out)


def v03() -> str:
    from tests.unit.venues import test_protection_evidence as t
    from trader_domain import venue_protection as protection

    out = []
    for seg in (t.B, t.OX, t.P):
        row = t.native_row(seg)
        expiring = row.model_copy(update={"good_till_date_ms": 1_900_000_000_000})
        base = protection.parse_protection(t.read(row), t.payload(seg)).form.value
        form = protection.parse_protection(t.read(expiring), t.payload(seg)).form.value
        out.append(f"{seg.value}: tif={row.tif} plain={base} with_gtd={form}")
    return " | ".join(out)


def v02() -> str:
    from tests.unit.venues import test_protection_evidence as t
    from trader_domain import venue_protection as protection
    from trader_domain.outcomes import OutcomeClass

    out = []
    for seg in (t.B, t.OX, t.P):
        good = protection.parse_protection(t.read(t.native_row(seg)), t.payload(seg))
        failed = t.read(t.native_row(seg), OutcomeClass.INDETERMINATE)
        direct = protection.ProtectionEvidence(failed, good.native_fields)
        out.append(f"{seg.value}: direct_untrusted_form={direct.form.value}")
    return " | ".join(out)


def b11() -> str:
    from tests.unit.recon import test_compare as f
    from tests.unit.recon import test_decisions as td
    from trader_domain import recon_model as recon

    out = []
    for g in ("85", "88", "89"):
        guard = td.stop(client_id="gpsL00" + "1" * 26, algo_id="guard-stop", trigger_price=D(g))
        core = td.stop(algo_id="core-stop")
        local = f.local(
            positions=(f.held(),),
            journal_clients=frozenset({f.binding(), f.binding(core.client_id or "")}),
            stop_facts=(td.stop_fact(guard), td.stop_fact(core)),
            trades=(replace(td.trade(), filled_quantity=D(1)),),
        )
        read = replace(td.protected_read(core, guard),
                       sbox_sent_cids=frozenset({f.binding(guard.client_id or "")}))
        j = recon.protection_join(local, read, f.KEY)
        out.append(f"guard={g} core={core.trigger_price} keep={j.keep_id} dup={j.duplicate_ids} "
                   f"cancel={[a.target_id for a in j.actions]}")
    return " | ".join(out)


def main() -> None:
    name = sys.argv[1]
    try:
        print(name, globals()[name]())
    except Exception as exc:  # noqa: BLE001
        print(name, f"raised {type(exc).__name__}: {str(exc)[:300]}")


def _resolve(delta_ns: int) -> str:
    from tests.unit.recon import test_compare as f
    from trader_domain import recon_model as recon

    policy = recon.ReconPolicy()
    at = 200 * f.NS
    since = at - policy.max_resolve_ns + delta_ns
    r = recon.compare(f.local(unresolved_since_mono_ns=since), f.read(at, segments=(f.packet(at),)), policy)
    return (f"elapsed={at - since} max={policy.max_resolve_ns} halted={r.halted} "
            f"ntc={[c.value for c in r.ntc]}")


def r02() -> str:
    return _resolve(-1)  # elapsed beyond the window


def b07() -> str:
    return _resolve(0)  # elapsed exactly the window


def r03() -> str:
    from tests.unit.recon import test_compare as f
    from tests.unit.venues.test_venue_keys import permissions
    from trader_domain import recon_model as recon
    from trader_domain.venues import VenueId

    r = recon.compare(f.local(), f.read(permissions=permissions(venue=VenueId.BINANCE, transfer=True)))
    return (f"halted={r.halted} void_live={r.void_live_authorization} "
            f"ntc={[c.value for c in r.ntc]}")


def r04() -> str:
    from tests.unit.recon import test_compare as f
    from trader_domain import recon_model as recon

    r = recon.compare(f.local(), f.read(segments=(f.packet(),)))
    return f"consistent={r.consistent} hold={r.account_entry_hold} ntc={[c.value for c in r.ntc]}"


def r05() -> str:
    from tests.unit.recon import test_compare as f
    from tests.unit.recon import test_decisions as td
    from trader_domain import recon_model as recon

    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding()}),
        trades=(replace(td.trade(), filled_quantity=D(2)),),
    )
    p = f.packet(positions=f.capture((f.held(signed_quantity=D(2)),)))
    r = recon.compare(local, f.read(segments=(p, f.packet(scope=f.native.scope(f.ContractVenue.COIN_M)))))
    d2 = [(v.kind.value, v.table_row) for v in r.verdicts if v.rule is recon.DriftRule.D2 and v.key]
    return f"d2={d2} actions={[(a.kind.value, a.quantity) for a in r.actions]}"


def b10() -> str:
    from tests.unit.recon import test_compare as f
    from trader_domain import recon_model as recon

    ns = f.NS
    r1 = f.read(at=10 * ns, boot_id="boot-old")
    r2 = f.read(at=14 * ns)
    r3 = f.read(at=20 * ns)
    policy = recon.ReconPolicy(stable_reads_required=3)
    return f"stable(previous boots differ, policy 3)={recon._stable(f.local(previous_reads=(r1, r2)), r3, f.native.scope(), policy)}"


if __name__ == "__main__":
    main()
