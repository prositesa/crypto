"""Root read-audit of retained run0002 XML and pinned contracts, no execution."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
RUN=HERE/'mutation-executions/run-0002'
raw=(RUN/'results.json').read_bytes(); d=json.loads(raw)
host_raw=(RUN/'host-receipt.json').read_bytes(); host=json.loads(host_raw)
assert host['canonical_unchanged'] and d['canonical_unchanged'] and d['private_original_sha256_restored']
assert len(d['baselines'])==46 and all(r['status']=='passed' and r['runtime_proof_valid'] and r['errors']==0 and r['failures']==0 and r['skipped']==0 for r in d['baselines'].values())
details={
 'R10-M30-V':'All7bad raw states verify True after legitimate resealing, violating the direct independentFalse assertion at98. Healthy original prerequisite passed.',
 'R10-M31-V':'UNKNOWN alone reaches the direct not_verified assertion at98; no schema or seal failure.',
 'R10-M32-E':'Quality3s+1 opens raw GateReport for both symbol/global at123, while younger/equality cases stay in inventory. Direct raw oracle.',
 'R10-M32-V':'Resealed3s+1 independently returnsTrue at139; the economic freshness budget remains longer.',
 'R10-M33-E':'Raw report loses MISSING_ORDER_BOOK and retains LIQUIDITY_UNKNOWN; exact two-code assertion219 fails. Credit raw reason propagation, not a falsely claimed open trade.',
 'R10-M33-V':'SURVIVOR. Selected case uses gate external-depth10s and independent economic depth10s; missing/future/old all independently fail. Fix a genuine approved baseline with raw5s versus economic10s and old5s+1, plus judged-book economics control. No mutant kill credit.',
 'R10-M34-V':'NO_TRADE/UNKNOWN global states independently authorize resealed answers at112. Direct veto failure.',
 'R10-M35-E':'Exact rawcode set154 loses the3symbol codes while global ABNORMAL remains. This directly tests original symbol NTC propagation.',
 'R10-M35-GLOBAL-E':'SURVIVOR. Phase3 projection copies global ABNORMAL_LATENCY into SymbolQuality, so deleting the global update leaves the same code. Add separately produced clean symbol/current faulty global control, preserving actual producers and no raw timestamp fabrication.',
 'R10-M36-E':'Known captured Saturday TradFi schedule yields empty raw codes instead of SESSION_CLOSED at170. Direct raw session veto.',
 'R10-M37-E':'Valid inverse reductions with blocked entry facts no longer return RISK_REDUCING. Exact reduction contract181 fails; not an escaped exception.',
 'R10-M43-SCHEMA':'Forbidden benchmark field becomes public RiskInputs schema field and direct field-ban assertion95 fails. Scope is data-model surface, not proof of live trade influence.',
 'R10-M90-CODES':'Deterministic catalogue-order assertion214 fails on the complete shuffled catalogue. No hash-only or random-test claim.',
 'R10-M91-CLOCK':'Valid complete record hash57 changes after host-time substitution; supplied fixed coordinates and independent literalbody SHA remain pinned. Direct audit determinism regression.',
 'R10-M91-UUID':'A well-formed random previous64hex changes complete record hash57. No malformedshape/import exception credit.',
 'R10-M92-RECORD':'Dropping3binding hashes changes full recordbody SHA57. The literal and independent hash oracle remain unchanged.',
 'R10-M93-MONEY':'UNACCEPTED AS PRIMARY GOLDEN KILL. Changing plain Decimal->float-string causes CALC_FAILURE before the literal monetary assertion, at approved_case prerequisite54. This is a positive pipeline regression, but cannot be advertised as direct full monetary-golden coverage. Reuse existing direct canonical-text selector and/or typed full-golden readback; retain this original outcome.',
 'R10-HELD-V':'Actual second held instrument stale quality independently verifiesTrue after resealing at366. Direct held-source veto failure.',
 'R10-HELD-E':'Genuine held candidate, raw_gate _refused helper72 unexpectedlyopen before prior/sizing. Direct report oracle, no late CALC credit.',
 'R10-DELIVERY-CLOCK-E':'Host-clock substitution closes a legitimate currently open injected-clock delivery case at approved_case raw report51. Direct fixed-clock positive regression, not downstream exception.',
 'R10-FUTURE-E':'now+1 symbol/global quality wrongly opens rawreport123. Negative age boundary reached independently.',
 'R10-FUTURE-V':'Both new now+1 rawquality cases returnTrue at177 with repaired valid seals and unchanged depth; baseline5cases green. Direct future-age oracle.',
 'R10-QUALITY-EQUALITY-E':'Exactly3s symbol/global quality is improperly closed at123. Equality inclusivity positive oracle.',
 'R10-SESSION-EQUALITY-E':'Exact nanosecond preclose equality raw report erroneouslyopen at helper72; prior+futureboundary inventories match.',
 'R10-SESSION-GAP-E':'Actual gap horizon wrongly raw-open at helper72. Removing continuity is detected without economic masking.',
 'R10-SESSION-UNKNOWN-E':'Unknown current/future captured segments raw-open at288 while valid known positive controls retained.',
 'R10-SESSION-NS-E':'Valid integer schema proves exactrational andfloored millisecond comparisons equivalent for integer endpoints/cutoffs. Not executed; zero killcredit.',
 'R10-SESSION-EQUALITY-V':'Resealed independent verifier returnsTrue at506 for exactly the forbidden cutoff equality, with valid original approval and controls.',
 'R10-SESSION-NS-V':'Same valid integer endpoint/cutoff proof as evaluator; not executed, zero killcredit.'
}
rows=[]
for row in d['results'][:29]:
    item={'id':row['id'],'automatic_status':row['status'],'root_assessment':details[row['id']],
          'accepted_kill_credit':int(row['status']=='killed' and row['id']!='R10-M93-MONEY')}
    if 'junit' in row:
        baseline=d['baselines'][row['baseline']]
        assert row['runtime_proof_valid'] and row['byte_exact_restored']
        assert row['case_inventory_sha256']==baseline['case_inventory_sha256']
        assert row['collection_inventory_sha256']==baseline['collection_inventory_sha256']
        assert row['skipped_inventory_sha256']==baseline['skipped_inventory_sha256']
        xml=(RUN/row['junit']).read_bytes(); root=ET.fromstring(xml)
        item.update(xml_sha256=hashlib.sha256(xml).hexdigest(),baseline_id=row['baseline'],
                    targets=row['test_targets'],failure_sites=[{'case':case.attrib['name'],
                    'trace_head':[line[:250] for line in (case.find('failure').text or '').splitlines()[:5]]}
                    for case in root.iter('testcase') if case.find('failure') is not None])
    rows.append(item)
report={'schema':'r10-root-primary-oracle-first29-read-review-v1','reviewer':'/root',
        'run_results_sha256':hashlib.sha256(raw).hexdigest(),'host_receipt_sha256':hashlib.sha256(host_raw).hexdigest(),
        'catalogue_sha256':d['catalogue_sha256'],'baseline_groups':46,'all_baselines_green_zero_skips':True,
        'canonical896_unchanged':True,'private_inventory_restored':True,'rows':rows,
        'accepted_primary_kills':sum(r['accepted_kill_credit'] for r in rows),
        'survivors':['R10-M33-V','R10-M35-GLOBAL-E'],'golden_primary_not_reached':['R10-M93-MONEY'],
        'equivalents_zero_credit':['R10-SESSION-NS-E','R10-SESSION-NS-V'],
        'acceptance_complete':False,'next':'Keep run0002 exact; after gate2 finishes repair only meaningful unmasked tests/selectors, rebaseline affected sets and rerun only unresolved mutants in a new immutable bundle. Whole gate must cover final changed tests before R10 acceptance.'}
output=HERE/'mutation-primary-review-first29.json'
with output.open('x',encoding='utf-8') as stream: stream.write(json.dumps(report,indent=2)+'\n')
print(json.dumps({'file':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
                  'accepted':report['accepted_primary_kills'],'survivors':report['survivors'],
                  'uncredited_golden':report['golden_primary_not_reached']}))
