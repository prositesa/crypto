"""Independent reconstruction of the pre-fee and current pure context cases."""
import argparse
import json
import pathlib
from copy import deepcopy
from decimal import localcontext
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor
from runpy import run_path

MATRIX_SHA="88099c48668ac7318ef71a739e70697e2ac772f0bba1abf16111bdcae954ed19"
R10_SHA="01e078724e67a39d07f7830092dcfe947cd8f86ebcaec176080d96c6b96611c9"
CAPTURE_SHA="43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
DERIVATION_SHA="aaefddf9f9c1827786b53b3bef0a120ac559893403c3b8b9c0afe72b6931492d"
LIMITS_DERIVATIONS={
    False:("independent-values-old.json","94eed86861a630b209b4cf04dbe0d287f2dac57e1f99d337b63af45df8d44b1f"),
    True:("independent-values-user20261127.json","ca40844597d253ae2b9f4b425e477c4862ce28c872c2687b316af5c383424389"),
}
HISTORICAL={
    "entry":("caaf6d1dd3a67e583d1073a896d8550203fe2c91dc42261168f200de17421d65",
             "3ac1e946db8cf904b8e0fc6f48144e8da07b835978ba8023a4b553906a329ae7",22769,
             "0d15998a0b608267bd863c89eb951f8a198aa6e37d41e251a87622f1c6654279",
             "cff6afa372af8cc4787398c38a85e669a57a4602e43917086d8c855b2e790dc5"),
    "protection":("e98e3560bf1254dc2ac54bb7dda546c6baaef007443be57e9c5c97459e36f5a6",
                  "0f1899d0979e9c8f360669a84caa890470eec84f44bffc4017580e425ac00678",21823,
                  "1d0e9372e01af314b5550402ac012580c318fa3e8d233edb51a18c624d1e2cc7",
                  "f5b1d9200208033f27e22af34b1d340bc019c0064a6f2bb7212ca3844291a4ad"),
}
OBSERVED_POLICY_HASHES={
    "entry":"c5ee1d9f8bab45a6b97a9d2bf4e586fc0e0f8f31dc8729736a46a70b695c802c",
    "protection":"dcf46f096fc5eb2c9e967f792941334297669896632f105acf0b9592950703b8",
}
LEGACY="b9cfb94305854b3e3137b505a2b6f4b2ac2b3e99"
CURRENT="4d557b50c8877b9fb0f4e526abec401102fe177e"
FAMILIES=["CRYPTO_PERPETUAL","QUARTERLY_DELIVERY","TRADIFI_PERPETUAL","COIN_M_PERPETUAL","COIN_M_DELIVERY"]
def fee_policy(kind, current):
    ref=CURRENT if current else LEGACY
    methods=METHODS[ref]
    sample=build_policy(methods,current)
    policy=sample["policy"]
    if kind=="entry":
        # family_case changes family/slippage coverage, one pool ref and the flat bracket.
        sample["ceiling"]["allowed_families"]=FAMILIES
        sample["ceiling"]["max_slippage_bps"]=dict.fromkeys(FAMILIES,"20")
        sample["paper_account"]["venues"][0]["pools"][0]["pool_id"]="USD_M:USDT"
        table={"symbol":"BTCUSDT","venue":"USD_M","source":"SYNTHETIC_PAPER","basis":"NOTIONAL",
               "as_of_utc_ns":None,"tiers":[{"floor":"0","cap":"1000000000000",
                                   "maint_margin_ratio":"0.005","cum":"0","max_leverage":50}]}
        sample["bracket"]=table
        policy["guard_leverage"].update(m_eff="0.005",bracket_sha256=digest(table))
    else:
        # management_case modifies the existing wire only after the flat PaperAccount origin.
        sample["guard"]["open_count"]=1
        venue=sample["guard"]["venues"]["BINANCE"]
        venue.update(positions=[{"symbol":"BTCUSDT","s_star":"82000","whole_cover":True,
                                  "x_pos_usd":"1","f_next_usd":"0"}],
                     leverage_in_force={"BTCUSDT":1})
    policy["ceiling_snapshot_hash"]=digest(sample["ceiling"])
    policy["guard_snapshot_hash"]=digest(sample["guard"])
    policy["guard_origin"]["virtual_account_hash"]=digest(sample["paper_account"])
    return sample


def pre_evaluator(kind, current, old):
    stateful=deepcopy(old)
    if not current:
        return stateful
    data=fee_policy(kind,True)
    stateful["policy"]["guard_wire"]=canonical(data["guard"]).decode("ascii")
    stateful["policy"]["guard_origin"]=data["policy"]["guard_origin"]
    state=stateful["pre_state"]
    state["ledger"]["total_hwm_nav"]={"denominator":1,"numerator":1}
    state["day"]["start_equity"]="10000"
    state["working"].update(daily_loss="0.2",drawdown="0.25")
    for key,value in LIMITS_CHANGES.items():
        path=key.removeprefix("risk.limits.").split(".")
        if path[0]=="family":
            row=next(x for x in stateful["limits"]["families"] if x["family"].lower()==path[1])
            row[path[2]]=value
        else:
            assert len(path)==1
            stateful["limits"][path[0]]=value
    return stateful

def entry_answer(decision,sample,derived,limits):
    i, inputs=decision["intent"],decision["inputs"]
    i_id=intent_id(i)
    equity=Fraction(inputs["accounts"][0]["pools"][0]["wallet_balance"])
    p=Fraction(i["entry_price"])
    stop=Fraction(i["protection"]["stop"]["trigger_price"])
    taker=Fraction(inputs["fees"][0]["taker_rate"])
    assert taker==0
    unit_loss=p-stop+(p+stop)*taker
    mp=decision["policy"]
    bound=mp["guard_leverage"]
    assert mp["stop_slippage_bps"]=="0"
    assert i["sizing"]["basis"]=="NOTIONAL_FRACTION"
    desired_fraction=Fraction(i["sizing"]["value"])*unit_loss/p
    assert decision["pre_state"]["kelly"]==[]
    risk_budget=min(desired_fraction,Fraction(limits["initial_risk_fraction"]),
                    Fraction(decision["pre_state"]["working"]["risk_per_trade"]),
                    Fraction(limits["max_risk_per_trade_fraction"]))
    spec=inputs["instruments"][0]
    q=divide_grid(equity*risk_budget/unit_loss,Fraction(spec["step"]),floor)
    assert q==Fraction(i["sizing"]["value"])*equity/p
    n=q*p
    stress=n*Fraction(derived["stress_moves"][0][2])
    assert stress<equity*Fraction(limits["max_position_stress_fraction"])
    assert n>=Fraction(spec["min_notional"])
    assert not inputs["accounts"][0]["positions"]
    assert Fraction(inputs["accounts"][0]["pools"][0]["available_balance"])>n
    leverage=1
    margin=n/leverage
    loss=divide_grid(q*unit_loss,Fraction(1,10**8),ceil)
    req=max((1+Fraction(limits["min_liq_buffer_ratio"]))*(p-stop)/p,
            Fraction(limits["min_liq_sigma_multiple"])*Fraction(derived["instruments"][0]["sigma_now"]),
            Fraction(limits["min_liq_distance_fraction"]))
    def use(code,key,used):
        return book_use("RISK."+code,equity*Fraction(limits[key]),used)
    assert spec["underlying_sub_types"] is None and spec["family"]=="CRYPTO_PERPETUAL"
    uses=[
        use("LIMIT_POSITION_NOTIONAL","max_position_notional_fraction",n),
        use("LIMIT_UNDERLYING","max_underlying_notional_fraction",n),
        use("LIMIT_FAMILY","family.crypto_perpetual.max_risk_fraction",loss),
        use("LIMIT_ACCOUNT_EXPOSURE","max_gross_exposure_fraction",n),
        use("LIMIT_ACCOUNT_EXPOSURE","max_net_exposure_fraction",n),
        use("LIMIT_OPEN_RISK","max_open_risk_fraction",loss),
        use("LIMIT_CORRELATION","max_cluster_risk_fraction",loss),
        use("LIMIT_STRESS_LOSS","max_position_stress_fraction",stress),
        use("LIMIT_STRESS_LOSS","max_stress_loss_fraction",stress),
        use("LIMIT_MARGIN_BUDGET","max_margin_fraction",margin),
        book_use("RISK.INSUFFICIENT_MARGIN",Fraction(inputs["accounts"][0]["pools"][0]["available_balance"]),margin),
        book_use("RISK.LIMIT_OPEN_POSITIONS",Fraction(limits["max_open_positions"]),Fraction(1)),
    ]
    limits_obj={"v":1,"limits":{"risk.limits."+key:value for key,value in limits.items()}}
    verdict={
      "intent_id":i_id,"book":i["book"],"venue":i["venue"],"effect":"RISK_INCREASING",
      "decision":"APPROVED","reason_codes":[],"binding_constraint":None,"binding_scope":"VENUE",
      "gates":{"codes":[],"notes":["guard facts: PAPER","guard facts: PAPER (sbox unavailable)",
                                  "market integrity: INACTIVE (explicit HUMAN policy)"]},
      "approved_quantity":text_fraction(q),"approved_notional_usd":text_fraction(n),
      "approved_notional_fraction":text_fraction(n/equity),"effective_leverage":leverage,
      "margin_type":"ISOLATED","margin_asset":spec["margin_asset"],
      "max_loss_fraction":text_fraction(loss/equity),"worst_case_loss_r":text_fraction(loss/(equity*risk_budget)),
      "liq_price_estimate":None,"liq_distance_fraction":None,"liq_required_fraction":text_fraction(req),
      "risk_reward_net":None,"cvar_contribution_fraction":None,
      "utilization":uses,"limit_set_hash":digest(limits_obj),"limit_set_status":"REGISTRY_DEFAULT",
      "valid_until_utc_ns":inputs["now_utc_ns"]+mp["verdict_max_age_ns"],
      "inputs_hash":digest(inputs),"derived_hash":digest(derived),"engine_version":mp["engine_version"],
      "dry_run":False,"reservation_id":None,"policy_hash":digest(sample["policy"]),
    }
    approval={
      "intent_id":i_id,"verdict_hash":digest(verdict),"book":i["book"],"symbol":i["symbol"],
      "venue":i["venue"],"family":spec["family"],"side":"BUY","quantity":text_fraction(q),
      "quantity_step":spec["step"],"order_kind":"LIMIT","entry_price":i["entry_price"],
      "price_tick":spec["tick"],"time_in_force":i["time_in_force"],
      "stop":{"order_type":"STOP_MARKET","trigger_price":i["protection"]["stop"]["trigger_price"],
              "working_type":i["protection"]["stop"]["working_type"],"close_position":True,"quantity":None},
      "take_profits":[],"reduce_only":False,"target_leverage":leverage,
      "target_margin_type":"ISOLATED","margin_asset":spec["margin_asset"],
      "preconditions":["FLAT_FOR_MARGIN_TYPE_CHANGE"],"limit_set_hash":verdict["limit_set_hash"],
      "inputs_hash":verdict["inputs_hash"],"reservation_id":None,
      "valid_until_utc_ns":verdict["valid_until_utc_ns"],
      "provenance":{"origin":i["origin"],"reference_symbol":i["reference_symbol"],"authority_ref":None,
                    "authority_kind":None,"declared_stop":i["protection"]["stop"]["trigger_price"],
                    "worst_entry_price":i["entry_price"],"ceiling_set_sha256":sample["ceiling"]["sha256"],
                    "guard_snapshot_sha256":digest(sample["guard"]),"guard_facts_seq":sample["guard"]["facts_seq"],
                    "mark_event_ms":inputs["markets"][0]["mark"]["as_of_utc_ns"]//1_000_000,
                    "bracket_sha256":bound["bracket_sha256"]},
    }
    approval["approval_hash"]=digest(approval)
    return {"approval":approval,"verdict":verdict}

def wrap_v2(decision,answer,kind,release):
    return {
       "version":2,"decision":decision,"original_ceiling_wire":decision["policy"]["ceiling_wire"],
       "original_guard_wire":decision["policy"]["guard_wire"],"expected_answer":answer,
       "expected_answer_sha256":digest(answer),"expected_payload_kind":kind,
       "expected_payload_sha256":(answer["approval"] or answer["protection_approval"])["approval_hash"],
       "release_sha256":release,
    }


def protection_answer(decision,sample,derived,limits):
    i, inputs=decision["intent"],decision["inputs"]
    i_id=intent_id(i)
    mp=decision["policy"]
    spec=inputs["instruments"][0]
    mark=inputs["markets"][0]["mark"]
    held,=inputs["accounts"][0]["positions"]
    pool,=inputs["accounts"][0]["pools"]
    equity=Fraction(pool["wallet_balance"])
    p=Fraction(mark["mark_price"])
    stop_spec=i["protection"]["stop"]
    stop=Fraction(stop_spec["trigger_price"])
    taker=Fraction(inputs["fees"][0]["taker_rate"])
    q=Fraction(held["quantity"])
    carry=max(Fraction(mark["funding_rate"]),Fraction(mp["funding"][0]["predicted_rate"]),
              Fraction(mp["funding"][0]["last_rate"]),Fraction(0))
    assert carry==0 and mp["stop_slippage_bps"]=="0"
    assert held["direction"]=="LONG" and held["margin_type"]=="ISOLATED" and held["leverage"]==1
    assert Fraction(held["entry_price"])*q==Fraction(held["isolated_wallet"])
    assert held["trade_ref"]==i["trade_ref"] and Fraction(held["stop_price"])>stop
    # A widening pays the closing taker fee only. The old fill cost is sunk.
    risk_per_unit=p-stop+taker*stop+(p*carry*mp["funding_intervals"])
    loss=q*risk_per_unit
    ratio_tick=Fraction(1,10**12)
    req=max((1+Fraction(limits["min_liq_buffer_ratio"]))*divide_grid((p-stop)/p,ratio_tick,ceil),
            Fraction(limits["min_liq_sigma_multiple"])*Fraction(derived["instruments"][0]["sigma_now"]),
            Fraction(limits["min_liq_distance_fraction"]))
    assert req==Fraction("0.08")
    limits_obj={"v":1,"limits":{"risk.limits."+key:value for key,value in limits.items()}}
    verdict={
        "intent_id":i_id,"book":i["book"],"venue":i["venue"],"effect":"RISK_INCREASING",
        "decision":"APPROVED","reason_codes":[],"binding_constraint":None,"binding_scope":"VENUE",
        "management_action":"MOVE_PROTECTION",
        "gates":{"codes":[],"notes":["guard facts: PAPER","guard facts: PAPER (sbox unavailable)"]},
        "approved_quantity":held["quantity"],"approved_notional_usd":None,"approved_notional_fraction":None,
        "effective_leverage":held["leverage"],"margin_type":held["margin_type"],"margin_asset":held["margin_asset"],
        "max_loss_fraction":text_fraction(divide_grid(loss/equity,ratio_tick,ceil)),
        "worst_case_loss_r":None,"liq_price_estimate":None,"liq_distance_fraction":None,
        "liq_required_fraction":text_fraction(req),"risk_reward_net":None,"cvar_contribution_fraction":None,
        "utilization":[],"limit_set_hash":digest(limits_obj),"limit_set_status":"REGISTRY_DEFAULT",
        "valid_until_utc_ns":inputs["now_utc_ns"]+mp["verdict_max_age_ns"],
        "inputs_hash":digest(inputs),"derived_hash":digest(derived),"engine_version":mp["engine_version"],
        "dry_run":False,"reservation_id":None,"policy_hash":digest(sample["policy"]),
    }
    approval={
        "action":"MOVE_PROTECTION","intent_id":i_id,"verdict_hash":digest(verdict),
        "book":i["book"],"symbol":i["symbol"],"venue":i["venue"],"family":spec["family"],
        "trade_ref":i["trade_ref"],"position_side":held["direction"],"held_quantity":held["quantity"],
        "quantity_step":spec["step"],"price_tick":spec["tick"],
        "stop":{"order_type":"STOP_MARKET","trigger_price":stop_spec["trigger_price"],
                "working_type":stop_spec["working_type"],"close_position":True,"quantity":None},
        "take_profits":[],"held_leverage":held["leverage"],"held_margin_type":held["margin_type"],
        "margin_asset":held["margin_asset"],"limit_set_hash":verdict["limit_set_hash"],
        "inputs_hash":verdict["inputs_hash"],"valid_until_utc_ns":verdict["valid_until_utc_ns"],
        "provenance":{"origin":i["origin"],"reference_symbol":i["reference_symbol"],"authority_ref":None,
                    "authority_kind":None,"declared_stop":stop_spec["trigger_price"],
                    "worst_entry_price":mark["mark_price"],"ceiling_set_sha256":sample["ceiling"]["sha256"],
                    "guard_snapshot_sha256":digest(sample["guard"]),"guard_facts_seq":sample["guard"]["facts_seq"],
                    "mark_event_ms":mark["as_of_utc_ns"]//1_000_000,
                    "bracket_sha256":mp["guard_leverage"]["bracket_sha256"]},
    }
    approval["approval_hash"]=digest(approval)
    return {"approval":None,"verdict":verdict,"protection_approval":approval}

def record_of(decision,sample,answer,context_hash):
    body={
      "record_kind":"RISK_CHECK","prev_hash":decision["record_prev_hash"],"at_utc_ns":decision["record_at_utc_ns"],
      "book":decision["intent"]["book"],"intent_id":intent_id(decision["intent"]),
      "intent":decision["intent"],"verdict":answer["verdict"],
      "ceiling_set_sha256":sample["ceiling"]["sha256"],
      "guard_facts_sha256":digest(sample["guard"]),"facts_seq":sample["guard"]["facts_seq"],
      "decision_context_sha256":context_hash,
    }
    return canonical({**body,"record_hash":digest(body)})


def measured(raw):
    return {"bytes":len(raw),"sha256":sha256(raw).hexdigest()}


def read_pin(path, expected):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=expected:
        raise ValueError(f"unexpected independent input or historical capture: {path}")
    return raw


def differing_leaves(before,after,where=""):
    if type(before) is dict and type(after) is dict:
        return [f"{where}/{key}" for key in sorted(before.keys()^after.keys())]+[
            path for key in sorted(before.keys()&after.keys())
            for path in differing_leaves(before[key],after[key],f"{where}/{key}")]
    if type(before) is list and type(after) is list and len(before)==len(after):
        return [path for n,(a,b) in enumerate(zip(before,after,strict=True))
                for path in differing_leaves(a,b,f"{where}/{n}")]
    return [where] if type(before) is not type(after) or before!=after else []


def snapshots(repo,capture,prior,r10):
    # Only this pinned previously reviewed, independent stdlib program is loaded.
    read_pin(r10,R10_SHA)
    declared=run_path(str(r10),init_globals={"REPO":repo},run_name="independent_r10_data_helpers")
    for name in ("canonical","digest","exact","method_values","derived_body","build_policy",
                 "intent_id","divide_grid","text_fraction","book_use","read_registry_limits"):
        globals()[name]=declared[name]
    historical=json.loads(read_pin(capture/"manifest.json",CAPTURE_SHA))
    assert historical["epoch_head"]==LEGACY and historical["observed_head"]==LEGACY
    global METHODS, LIMITS_CHANGES
    METHODS={}
    authority=json.loads(read_pin(prior/"derivation.json",DERIVATION_SHA))
    LIMITS_CHANGES=authority["changes_explicit_authority"]
    actual_limits={}
    for current,version in ((False,LEGACY),(True,CURRENT)):
        registry=exact("src/trader/config/keys.py",version)
        methods_contract=exact("src/trader_domain/risk_limits.py",version)
        METHODS[version]=method_values(registry,methods_contract)
        assert len(METHODS[version])==45
        limit_file,limit_hash=LIMITS_DERIVATIONS[current]
        value=json.loads(read_pin(prior/limit_file,limit_hash))
        registered=read_registry_limits(registry,exact("src/trader_domain/contract_family.py",version),value)
        actual_limits[current]={key.removeprefix("risk.limits."):val for key,val in registered["limits"].items()}
        assert len(actual_limits[current])==58
    assert {f"risk.limits.{key}":val for key,val in actual_limits[True].items()
            if actual_limits[False][key]!=val}==LIMITS_CHANGES
    return actual_limits


def verify_all(repo,capture,prior,r10):
    limits=snapshots(repo,capture,prior,r10)
    subjects={}
    for kind,no_charge,result_kind in (("entry",entry_answer,"ENTRY"),("protection",protection_answer,"PROTECTION")):
        known_file,known_context,length,known_rec,known_policy=HISTORICAL[kind]
        original_raw=read_pin(capture/f"v2-{kind}.context.json",known_file)
        original_record=read_pin(capture/f"v2-{kind}.record.json",known_rec)
        # Only this snapshot of source operands predates the evaluator. The historical verdict
        # and sealed approvals are never used as operands.
        original_inputs=json.loads(original_raw)["payload"]["decision"]
        assert canonical(original_inputs["inputs"])==(capture/f"v2-{kind}.inputs.canonical.json").read_bytes()
        reports={}
        decisions={}
        contexts={}
        for current,version,label in ((False,LEGACY,"original"),(True,CURRENT,"current_source_static")):
            decision=pre_evaluator(kind,current,original_inputs)
            _,derived=derived_body(METHODS[version])
            if kind=="entry":
                derived["instruments"][0]["atr"]="0.1"
            sample=fee_policy(kind,current)
            expected_policy=sample["policy"]
            assert canonical(sample["guard"]).decode("ascii")==decision["policy"]["guard_wire"]
            assert canonical(sample["ceiling"]).decode("ascii")==decision["policy"]["ceiling_wire"]
            assert expected_policy["guard_origin"]==decision["policy"]["guard_origin"]
            assert expected_policy["guard_leverage"]==decision["policy"]["guard_leverage"]
            assert expected_policy["gate_policy"]==decision["policy"]["gate_policy"]
            assert "paper_fee_model" not in decision["policy"]
            assert "settlement_limits" not in decision["policy"]
            answer=no_charge(decision,sample,derived,limits[current])
            outer=wrap_v2(decision,answer,result_kind,"d"*64)
            h2=digest(outer)
            v2=canonical({"context_hash":h2,"payload":outer})
            h1=digest(decision)
            v1=canonical({"context_hash":h1,"payload":decision})
            record=record_of(decision,sample,answer,h2)
            decisions[label]=decision
            contexts[label]=outer
            if current:
                # Compare only the hash already recorded at the first failed assertion.
                assert digest(expected_policy)==OBSERVED_POLICY_HASHES[kind]
            else:
                assert h2==known_context and len(v2)==length and v2==original_raw
                assert record==original_record
                assert digest(expected_policy)==known_policy
            if kind=="entry":
                assert h1==("fbf1d499879207582a9b90f2a40608c20107b50c56653270c58b5a66d306113f"
                            if current else "1e353cc44c6ad334b3c2821943b1e7d1135462c5169defb20f0ea127b7c3bc1c")
                if not current:
                    assert sha256(v1).hexdigest()=="7401b7cddd82f601f167de8dfbe80bef7df45bf5bd1f51580062fa27e0c5df90"
            verdict=answer["verdict"]
            reports[label]={
                "v1":{**measured(v1),"context_hash":h1},
                "v2":{**measured(v2),"context_hash":h2},
                "record":{**measured(record),"record_hash":json.loads(record)["record_hash"]},
                "policy":measured(canonical(expected_policy)),
                "guard_wire":measured(canonical(sample["guard"])),
                "paper_account_origin":measured(canonical(sample["paper_account"])),
                "inputs_sha256":verdict["inputs_hash"],"derived_sha256":verdict["derived_hash"],
                "answer_sha256":digest(answer),"approval_sha256":outer["expected_payload_sha256"],
                "limit_set_sha256":verdict["limit_set_hash"],"decision":verdict["decision"],
                "approved_quantity":verdict["approved_quantity"],"notional_usd":verdict["approved_notional_usd"],
                "leverage":verdict["effective_leverage"],"max_loss_fraction":verdict["max_loss_fraction"],
                "management_action":verdict.get("management_action"),"v2_payload_kind":result_kind,
                "count_use":[row for row in verdict["utilization"] if row["code"]=="RISK.LIMIT_OPEN_POSITIONS"],
            }
        reports["changed_original_v1_leaves"]=differing_leaves(decisions["original"],decisions["current_source_static"])
        reports["changed_original_v2_leaves"]=differing_leaves(contexts["original"],contexts["current_source_static"])
        subjects[kind]=reports
    return subjects


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",required=True,type=pathlib.Path,help="Git object store")
    cli.add_argument("--capture",required=True,type=pathlib.Path,help="original-compat-b9cfb943")
    cli.add_argument("--prior-inputs",required=True,type=pathlib.Path,help="ctl-risk-12-proposal")
    cli.add_argument("--r10-calculator",required=True,type=pathlib.Path)
    args=cli.parse_args()
    with localcontext() as context:
        context.prec=100
        rows=verify_all(args.source,args.capture,args.prior_inputs,args.r10_calculator)
    print(json.dumps(rows,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
