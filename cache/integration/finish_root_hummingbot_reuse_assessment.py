from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/external-components-20261107/hummingbot-20261108/current-p5/reuse-assessment-v1'
inventory=json.loads((Q/'PRIMARY_MODULES.json').read_text(encoding='utf-8'))
pin=inventory['upstream_pin']
def sha(raw):return hashlib.sha256(raw).hexdigest()
def anchors(path,names):
    raw=(R/path).read_bytes();tree=ast.parse(raw.decode('utf-8')); found=[]
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names:
            found.append({'name':node.name,'line':node.lineno,'ast_sha256':sha(ast.dump(node,include_attributes=False).encode())})
    assert {n['name'] for n in found}==set(names),(path,names)
    return {'path':path,'sha256':sha(raw),'anchors':found}
for primary in inventory['primary']:
    assert sha((Q/primary['local']).read_bytes())==primary['sha256']
native={}
for path,record in inventory['native_baseline'].items():
    raw=subprocess.check_output(['git','show',record['ref']+':'+path],cwd=R)
    assert sha(raw)==record['sha256']
    assert (R/path).read_bytes()==raw,(path,'native input changed; assess before reuse')
    native[path]=record
candidates=[
 {'module':'TWAPExecutor.create_order_plan/evaluate_create_order','upstream':anchors(str((Q/'twap_executor.py').relative_to(R)),['create_order_plan','evaluate_create_order']),
  'native':anchors('src/trader_domain/exec_plan.py',['_build_schedule','twap_schedule','slice_request']),
  'disposition':'NOT_SELECTED_FOR_DIRECT_COPY_P5_DUPLICATE_CAPABILITY',
  'reason':'Current P5 already has quantity-step/depth based approved slices and distinct dispatch identities, monotonic schedule and cappedIOC. Upstream strategy-timestamp map does not close current nativeproducer/factory/physicalreceipt gaps. Neither implementation is proved operational merely by this source comparison.'},
 {'module':'TWAPExecutor maker refresh and dynamicquote reallocation','upstream':anchors(str((Q/'twap_executor.py').relative_to(R)),['evaluate_refresh_orders','create_order','evaluate_max_retries']),
  'native':anchors('src/trader/execution/tools.py',['plan_twap','slice_quantity']),
  'disposition':'RETAINED_RESEARCH_CASES_NO_P5_EXPANSION_OR_COPY',
  'reason':'Native P5 accepted slicing is cappedIOC in SIMULATION/PAPER with original risk/protection/UNKNOWN and noreslice onrestart. Maker refresh/recancel/recreate and dynamic remainingquote constitute a different execution policy, not a dropin speedup. Evaluate only at allocated strategy/execution research scope with actualneed and its original gates.'},
 {'module':'OrderExecutor.control_limit_chaser/control_shutdown_process','upstream':anchors(str((Q/'order_executor.py').relative_to(R)),['control_limit_chaser','control_shutdown_process']),
  'native':anchors('src/trader_domain/exec_machine.py',['apply_evidence','_absence','_terminal_step']),
  'disposition':'REFERENCE_CASE_RETAINED_NO_SECOND_ORDER_AUTHORITY',
  'reason':'Pending cancel confirmation/partialfill and shutdown cases useful for current nativeorder review. Whole class depends on upstream StrategyV2/Connector/ExecutorBase and owns its own lifecycle; direct integration would duplicate the native durable order authority. No novel missing currentnativecase proven in this assessment.'},
 {'module':'PositionExecutor.open_filled_amount/close_position_action','upstream':anchors(str((Q/'position_executor.py').relative_to(R)),['open_filled_amount','close_position_action']),
  'disposition':'PER_FAMILY_FEE_AND_CLOSE_REFERENCE_NOT_COPIED',
  'reason':'Pinned source deducts baseassetfees before quantityquantization and selects PositionAction using connector positionmode. Native allproduct/contractunit/fee associations and reduce-only policy require original pervenue/family validation. These methods are not generic contractquantity/close primitives and no currentgap hasbeenproved by copying them.'},
 {'module':'AsyncThrottler linked weighted pools','upstream':anchors('.cache/external-components-20261107/hummingbot-20261108/current-p5/primary/hummingbot/core/api_throttler/async_throttler.py',['within_capacity','_time','execute_task']),
  'native':anchors('src/trader/execution/rate.py',['admit','refund','record_response','record_throttle']),
  'disposition':'DESIGN_REFERENCE_KEEP_NATIVE_ADMISSION',
  'reason':'Upstream models related weightedpools/FIFO and wallclock time. Native already has sameadmission weight+order+CORE_REDUCE budgets, originalmonotonic Clock/PROTECT route lock and once refund. Arbitrary linkedpool configuration is a candidate only after an actual required missingpool is established; not proven here. No race/performance superiority assertion without measurement.'}
]
report={
 'status':'BOUNDED_CONCRETE_MODULE_ASSESSMENT_DONE_NO_CODE_SELECTED',
 'owner':'Root01a187fc','upstream_pin':pin,
 'initial_reference':'917ce5 14 comparisons/5 rejected alternatives independently reviewed; static reference/control conclusions only, not14features or runtimeadoption',
 'product_code_copied':0,'product_packages_installed':0,'upstream_code_executed':False,'router_files_published':False,
 'decision':'Keep current native financial/order/risk authority. Do not install the whole bot or add duplicate code. None of these five bounded module candidates proved a missing P5 operational capability worth direct adoption. Existing useful reference conclusions are retained; new useful measuredgap reuse remains permitted in its allocatedphase.',
 'candidates':candidates,'native_baseline':native,
 'license':'Pinned root Apache2 bytes retained. No dependency/runtime/SBOM clearance or thirdpartycode incorporation claimed.',
 'verification':'File hashes/actual scoped AST anchors/nativebaseline exact; source inspection only. No test or measured performance benefit invented, no completed gate replay. This is not exhaustive wholeHummingbot audit.',
 'scope':'Current P5/6 source producers and acceptance remainunderexistingowners; later allocated Hummingbot phases10/11/12/13/15/16 remaintheir ownobligations. No newphaseclosure orpermission inferred.'
}
out=Q/'CONCRETE_REUSE_DISPOSITION.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'candidates':len(candidates),'copied':0,'report_sha256':sha(out.read_bytes())}))
