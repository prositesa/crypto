"""Bounded r2 source follow-up; stdlib artifacts only, never project imports/tests."""
from pathlib import Path
import ast
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('C:/Users/NSDAA/CRYPTO')
OLD = BASE/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY/source'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())
assert sha(ROOT/'receipt.json')=='1689173d5d10739f87a89ebd94b97bf1d55224a54602437c96762e4a851f9c55'
receipt=read(ROOT/'receipt.json')
assert len(receipt['pins'])==13
assert all(sha(ROOT/'source'/path)==digest for path,digest in receipt['pins'].items())
append_proof={}
for relative,claim in receipt['property_append_proof'].items():
    baseline=OLD/relative
    assert sha(baseline)==claim['old_sha256']
    before=ast.parse(baseline.read_text()).body
    after=ast.parse((ROOT/'source'/relative).read_text()).body
    assert len(before)==claim['original_top_level_nodes']
    assert len(after)==len(before)+claim['appended_nodes']
    assert [ast.dump(n,include_attributes=False) for n in before]==[ast.dump(n,include_attributes=False) for n in after[:len(before)]]
    append_proof[relative]={'original_AST_nodes_unchanged':len(before),'appended_nodes':len(after)-len(before),'snapshot_sha256':receipt['pins'][relative]}

historical_checks=[]
for name in ['regressions-native-r1','regressions-pure-r1']:
    folder=ROOT.parent/name
    result=read(folder/'result.json')
    assert result['exit']==0 and sha(folder/'run.log')==result['log_sha256']
    log=(folder/'run.log').read_text(encoding='utf-8')
    origins=[json.loads(line) for line in log.splitlines() if line.startswith('{"module":')]
    historical_checks.append({'name':name,'result_sha256':sha(folder/'result.json'),'log_sha256':sha(folder/'run.log'),
      'python':result['python'],'passed':int(re.search(r'(\d+) passed',log).group(1)),
      'actual_recorded_module_origins':origins,
      'exact_snapshot_pin_match':all(o['sha256']==receipt['pins']['src/'+o['module'].replace('.','/')+'.py'] for o in origins),
      'limit':'Historical focused Windows evidence; recorded module hashes differ from later formatted r2 snapshot. No exact-r2 native execution credit is inferred.'})

review={
 'status':'BOUNDED_API_R2_FOUR_FIXES_SOURCE_REVIEW_COMPLETE_TWO_RESIDUAL_FINDINGS_OPEN',
 'receipt_sha256':sha(ROOT/'receipt.json'),'snapshot_pins_verified':receipt['pins'],
 'reviewed_scope':'Only four r1 findings, dual-flow API/default absence, relevant regression oracles and successful no-Kraken serialization; no full re-review of unaffected money/portfolio code.',
 'original_findings':[
  {'id':'KR12-R1-FLOW-PURPOSE','status':'SOURCE_REPAIR_COHERENT_UNDER_ROOT_EXPLICIT_DUAL_PURPOSE_CONTRACT',
   'source':['src/trader_domain/risk_state.py:209','src/trader_domain/risk_state.py:741','src/trader/risk/settlement.py:173','src/trader/risk/settlement.py:343'],
   'proof':'Native NavLedger.flow keeps default same amount for R and units. Explicit reference_delta books adverse approval-equity delta once; amount uses p_last/par trip-equity delta for units. _observe handles reference-only flows and retains flow_id idempotence. Prior R is never reconverted.',
   'honesty':'Stored trip ledger R-E changes by reference_flow-unit_flow. This is documented explicitly; only approval-projection R-E and trip NAV/DD are separately neutral. No claim the two differently valued E fields are identical or literal stored R-E remains neutral.',
   'regression_oracles':['test_split_flow_keeps_booked_worst_reference_and_trip_nav_purposes','test_original_same_amount_native_flow_law_and_bytes_stay_unchanged','test_native_flow_publication_keeps_reference_and_units_exactly_once']},
  {'id':'KR12-R1-NEGATIVE-TRIP','status':'ORIGINAL_NONNEGATIVE_STANDING_FAILURE_FIXED_BY_SOURCE',
   'source':['src/trader_domain/risk_aggregate.py:310','src/trader/risk/settlement.py:317'],
   'proof':'aggregate_valuation now sums signed component p_last values directly, with negative Kraken contribution retained alongside other venues. Only final observation equity clamps to zero; entry sizing can still fail closed.',
   'regression_oracles':['test_fresh_negative_kraken_equity_is_kept_in_the_total_trip_projection','test_signed_negative_account_equity_can_publish_the_actual_total_loss_stop'],
   'remaining':'Missing-account completeness below is a distinct remaining trip uncertainty boundary.'},
  {'id':'KR12-R1-RAW-STATE-FRESHNESS','status':'SOURCE_REPAIR_COHERENT',
   'source':['src/trader_domain/risk_verify.py:266','src/trader_domain/risk_verify.py:788'],
   'proof':'Independent raw threshold now requires reconciled account age and LIVE activation existence/state/age using original facts, matching producer _state_unknown and native verifier _venue_fresh. Non-LIVE ignores activation exactly as before. Coin collateral uses independently resolved confirmed native indexes.',
   'regression_oracle':'test_independent_stale_threshold_excludes_unknown_other_venue_equity covers missing/UNKNOWN/stale activation and threshold that otherwise passes using the excluded100.'},
  {'id':'KR12-R1-PARTIAL-OBSERVATION','status':'SOURCE_REPAIR_COHERENT_FOR_PRESENT_ACCOUNT_SCOPES',
   'source':['src/trader/risk/settlement.py:286','src/trader_domain/risk_state.py:1011'],
   'proof':'Observation retains unrelated held conditions, accounts for actual positions/reconciliation/quality and uses brain_delay=True, which _check_resume explicitly refuses. This narrow driver cannot fabricate unrelated automatic-resume authority.',
   'regression_oracle':'test_settlement_only_observation_does_not_clear_an_unrelated_held_fault keeps trip condition true and clean timer unset with actual positions and unreconciled account.'}
 ],
 'default_serialization':{'source':'reference_flow: ExactDecimal|None defaultsNone with exclude_if; NavLedger data fields unchanged.',
   'legacy_successful_no_kraken_path':'_inputs strips configured FX when no Kraken USD pool; _collect strips irrelevant settlement policy fields before hashing. Regression compares whole original/configured packets, model JSON and policy hashes, rather than only a selected field.',
   'not_complete_runtime_acceptance':True},
 'residual_findings':[
  {'id':'KR12-R2-MISSING-ACCOUNT-TRIP','severity':'high','status':'AUTHOR_ACKNOWLEDGED_FIX_PENDING_AFTER_SNAPSHOT',
   'source':['src/trader_domain/risk_aggregate.py:310','src/trader/risk/settlement.py:286','src/trader/risk/settlement.py:343'],
   'cause':'Fresh/stale and estimated_account consider only accounts returned by the collector. A configured/stored venue whose account read is None is absent from both sets, while its capital remains in booked aggregate R.',
   'concrete_case':'Stored BinanceR500+KrakenR200, aggregateR700. Temporarily absent Binance account plus fresh reconciled Kraken200 gives trip_equity200, estimatedFalse, so total-stop threshold420 falsely fires. The Kraken slot is present so its own missing-account refusal does not prevent publication.',
   'necessary_repair':'Bind aggregate trip completeness to original configured collector venues and stored venue scopes; missing account must remain estimated/unreconciled with no fabricated fresh account. Preserve exposure uncertainty. Add actual native missing-other-account regression.'},
  {'id':'KR12-R2-IRRELEVANT-FX-DEPENDENCY','severity':'compatibility/availability','status':'SENT_TO_AUTHOR_PENDING_DISPOSITION',
   'source':['src/trader/risk/inputs.py:1497','src/trader/risk/inputs.py:1832'],
   'cause':'Ordinary _read unconditionally calls and validates the global FX port even on a no-Kraken/no-USD book before _inputs strips its values. A raising/unavailable/malformed irrelevant port can therefore fail legacy collection; old collection never called it.',
   'necessary_control':'No-USD packet collection with attached raising FX reader must preserve old behavior and not call that port. Explicit settlement_view remains available for no-key FX notices.'}
 ],
 'property_append_proof_independently_verified':append_proof,
 'historical_focused_checks_reused_not_rerun':historical_checks,
 'limits':['Source snapshot is immutable review draft13, not final author tree after typing/completeness changes.',
           'No tests, project imports, mutants, Docker, source/Git/HANDOFF edits by reviewer.',
           'No new runtime, mutation, full H4, Linux, ARM or Phase4 acceptance credit.',
           'Future repaired freeze must bind exact final source/oracles and native causal evidence; old actual logs retained unchanged.'],
 'acceptance':False}
out=Path(__file__).parent/'review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'pins':13,'original_fixes_reviewed':4,'residual_findings':2,'tests_executed':0}))
