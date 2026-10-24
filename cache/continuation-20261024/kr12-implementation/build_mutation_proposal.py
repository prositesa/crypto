"""Static exact original14 KR12 catalogue; no mutation files/tests/processes are executed."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
OUT=Path(__file__).parent/(sys.argv[1] if len(sys.argv)>1 else 'mutations-v1')
OUT.mkdir(exist_ok=False)
PLAN=ROOT/'.cache/kr-design/PLAN.md'
plan=PLAN.read_text(encoding='utf-8')
ACCEPTED=ROOT/'.cache/continuation-20261024/h4-execution/acceptance/first990.json'
accepted=json.loads(ACCEPTED.read_text())
ST='tests/unit/risk/test_kr12_aggregate.py::'
CT='tests/unit/risk/test_kr12_composition.py::'
SET='src/trader_domain/settlement.py'
AGG='src/trader_domain/risk_aggregate.py'
EVAL='src/trader_domain/risk_evaluate.py'
APP='src/trader/risk/settlement.py'
rows=[
 (1,AGG,'pool_equity_agg','residual.copy_abs(), SettlementAsset.USD, role, quote, p_last, now_ms, limits','residual.copy_abs(), SettlementAsset.USDT, role, quote, p_last, now_ms, limits',ST+'test_both_residual_signs_follow_the_adverse_fraction_oracle','The original signed USD residual must use the adverse factor; raw par is outside the Fraction bound.'),
 (2,AGG,'activate_settlement_venue','reference = pool_equity_agg(rows, quote, p_last, now_ms, limits)','reference = venue_usd',ST+'test_activation_golden_has_distinct_usd_venue_and_aggregate_capital','The actual native activation adds199 aggregate reference, not198.72936USD venue capital; equity/units remain799.'),
 (3,EVAL,'_GateRun.settlement','if self.venue is VenueId.KRAKEN:','if self.inputs.account(VenueId.KRAKEN) is not None:',CT+'test_extreme_only_blocks_the_usd_entry_scope_not_the_usdt_entry','An ordinary positive USDT venue entry remains approved with the same venue quantity at EXTREME.'),
 (4,EVAL,'_GateRun.settlement','code = entry_code(reading.state)','code = entry_code(reading.state) if reading.state.value != "UNKNOWN" else None',CT+'test_actual_kraken_entry_gate_consumes_the_native_basis','Valid original Kraken UNKNOWN basis must produce the exact FX_UNKNOWN entry code, independently of other gates.'),
 (5,EVAL,'evaluate','codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)','codes = (RiskCode.SETTLEMENT_BASIS_EXTREME,) if inputs.settlement_basis.value == "EXTREME" else (() if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,))',CT+'test_extreme_or_unknown_settlement_never_blocks_an_actual_valid_reduction','The native valid reduction must be APPROVED despite entry-only settlement state, with no entry facts required.'),
 (6,SET,'basis_state','if _RANK[level] >= _RANK[previous]:','if True:',ST+'test_retained_basis_history_has_the_exact_mirrored_kr12_goldens','A fresh level below the held block must not immediately replace it. This removes actual below-held hysteresis; accepted K1-4 only altered entering levels and is not an equivalent obligation.'),
 (7,APP,'flow_amounts','exact.subtract(after, before)','(exact.divide(exact.subtract(flow.after.collateral_value, flow.before.collateral_value), inputs.settlement.usdt_usd) if inputs.settlement is not None and all(row.asset.value != "USDT" or row.quantity == 0 for row in flow.after.currencies) else exact.subtract(after, before))',CT+'test_usd_flow_uses_equity_conversion_without_borrowing_the_inverse_upside','At fresh p=.95 a100USD flow books100 reference units, never105.263...; p>1 retains downward conversion.'),
 (8,APP,'flow_amounts','exact.subtract(flow.after.collateral_value, flow.before.collateral_value)','exact.subtract(sum((row.quantity for row in flow.after.currencies), Decimal(0)), sum((row.quantity for row in flow.before.currencies), Decimal(0)))',CT+'test_usdt_wallet_flow_books_collateral_usd_and_aggregate_units_not_face_quantity','Native wallet flow has198.72936USD collateral delta, not deposited face200USDT; aggregate199 remains separately asserted.'),
 (9,APP,'SettlementDriver._transitions','state = stored','state = RiskState.model_validate({**stored.model_dump(), "ledger": stored.ledger.model_copy(update={"reference_capital": Context(prec=400).divide(stored.ledger.reference_capital, inputs.settlement.usdt_usd if inputs.settlement is not None else Decimal(1))})}) if stored.scope.venue is None else stored',CT+'test_quote_move_never_revalues_previously_booked_reference_capital','A fresh quote move with no flow must keep exact booked aggregate reference10200 and empty original flow IDs; native state remains valid.'),
 (10,APP,'SettlementDriver._transitions','values.trip_equity,','values.approval_equity,',CT+'test_native_cas_uses_p_last_and_only_then_sends_the_fixed_stale_notice','At292+190USD,last.99864,R800 the real native p_last state must not TOTAL_LOSS/FLATTEN merely because adverse stale headroom crosses.'),
 (11,SET,'basis_state','if distance >= _entering(previous, settled) * _HALF:','if distance <= _entering(previous, settled) * _HALF:',ST+'test_retained_basis_history_has_the_exact_mirrored_kr12_goldens','Both sides of half-basis and3599/3600 clear boundaries retain the documented levels; inverted clear cannot satisfy the literal table.'),
 (12,SET,'basis_state','if distance >= _entering(previous, settled) * _HALF:\n        return BasisReading(previous, previous, None)','if distance >= _entering(previous, settled) * _HALF:\n        return BasisReading(previous, previous, since_ms)',ST+'test_actual_history_clock_restarts_at_the_half_boundary_before_a_new_clear','The native retained-history clear clock must reset at half; a subsequent3599s cannot clear after a previous timer survived.'),
 (13,AGG,'pool_equity_agg','return _money_down(usdt + signed)','return _money_down(Fraction(to_aggregate_unit(min(rows.collateral_value, rows.margin_equity), SettlementAsset.USD, FxRole.EQUITY, quote, p_last, now_ms, limits)))',ST+'test_usdt_components_never_borrow_an_fx_factor','191.2USDT*.995 stays190.244 regardless of basis; converting the whole USD E destroys invariantT1.844.'),
 (14,AGG,'aggregate_valuation','bool(stale)','bool(stale) or not quote_is_fresh(inputs.settlement, inputs.now_utc_ns // 1_000_000, limits)',CT+'test_signed_negative_account_equity_can_publish_the_actual_total_loss_stop','Original fresh account equity actually crosses total threshold at retained p_last; stale FX alone cannot downgrade that actual trip to estimated/noFLATTEN.'),
]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def scope_node(tree,scope):
    body=tree.body
    for name in scope.split('.'):
        found=[node for node in body if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==name]
        assert len(found)==1,(scope,name)
        node=found[0]
        body=node.body
    return node

catalogue=[]
for number,path,scope,old,new,selector,oracle in rows:
    before=(WT/path).read_bytes()
    text=before.decode('utf-8')
    lines=text.splitlines(keepends=True)
    node=scope_node(ast.parse(text),scope)
    start,end=node.lineno-1,node.end_lineno
    block=''.join(lines[start:end])
    assert block.count(old)==1,(number,scope,block.count(old),old)
    candidate=(''.join(lines[:start])+block.replace(old,new,1)+''.join(lines[end:])).encode('utf-8')
    ast.parse(candidate)
    compile(candidate,path,'exec')  # syntax only; no module/source import or execution
    primary_path,function=selector.split('::')
    test=(WT/primary_path).read_bytes()
    testnode=scope_node(ast.parse(test),function)
    assertions=[ast.unparse(part.test) for part in ast.walk(testnode) if isinstance(part,ast.Assert)]
    assert assertions,(number,selector)
    marker='- K12-'+str(number)+' '
    authority=next((i+1,line) for i,line in enumerate(plan.splitlines()) if line.startswith(marker))
    same=[r for r in accepted['kill_table'] if r.get('path')==path and r.get('base_sha256')==digest(before) and r.get('mutant_sha256')==digest(candidate)]
    row={'id':f'H4-KR12-K12-{number}','origin':{'task':'KR12','id':f'K12-{number}','catalogue':str(PLAN),'sha256':digest(PLAN.read_bytes()),'row_index':number-1,'line':authority[0]},'description':authority[1],'requirement':authority[1],'path':path,'base_sha256':digest(before),'application':{'kind':'scoped_replace','scope':scope,'old':old,'new':new,'expected_matches':1},'candidate_mutant_sha256':digest(candidate),'target_kind':'python_module','tests':[selector],'primary_nodes':[selector],'status':'EQUIVALENT' if same else 'READY','disposition':'EXACT_ACCEPTED_PAYLOAD_ALIAS_NO_FRESH_EXECUTION_CREDIT' if same else 'STATIC_REVIEW_PROPOSAL_ONLY_NATIVE_BASELINE_CAUSE_RESTORE_AND_PEER_REVIEW_REQUIRED','expected_assertion':{'any_message_contains':[]},'fresh_execution_credit':0,'current_scope_ast_sha256':digest(ast.dump(node,include_attributes=False).encode()),'primary_causal_review':{'oracle':oracle,'definition_ast_sha256':digest(ast.dump(testnode,include_attributes=False).encode()),'file_sha256':digest(test),'assertions':assertions,'exception_or_import_is_not_kill':True},'exact_accepted_aliases':same}
    catalogue.append(row)
assert len(catalogue)==14
assert not [r for r in catalogue if r['exact_accepted_aliases']]
result={'schema':'h4-pack-v1','pack_id':'KR12-ORIGINAL14','source_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=WT,text=True).strip(),'source_binding':'HOLD_PENDING_FINAL_COMMITTED_ARCHIVE','source_manifest_sha256':None,'source_archive_sha256':None,'original_obligations':14,'ready_new_unique_candidates':14,'exact_accepted_payload_aliases':0,'accepted_inventory':{'path':str(ACCEPTED),'sha256':digest(ACCEPTED.read_bytes()),'count':accepted['total_accepted']},'fresh_kill_credit':0,'execution_release':'HOLD_SOURCE_PEER_AND_ROOT_REVIEW','mapping_correction':'Unaccepted v1/v2 K12-6/K1-4 reuse proposal rejected by self-review: entering-level change is not below-held hysteresis removal. Both old proposals preserved, zero execution/credit.','mutations':catalogue}
(OUT/'catalogue-proposed.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(OUT/'catalogue-proposed.json'),'sha256':digest((OUT/'catalogue-proposed.json').read_bytes()),'original14':14,'new_candidates':14,'exact_reuse':0}))
