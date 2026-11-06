import ast
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
HOST=BASE/'windows-host-artifact-capture-20261106'
HEAD='01370addf1f429fca363a1f84f0ae55e0e580594'

def git(name,head):
    return subprocess.check_output(['git','show',head+':'+name],cwd=ROOT).decode('utf-8')

ready=(HOST/'SOURCE_READY.json').read_bytes()
assert hashlib.sha256(ready).hexdigest()=='2a8317dd15de6a770042341511bec09193b75313533c462ca255f31edbc80f0a'
value=json.loads(ready)
name='tests/unit/scaffold/test_linux_gate_router.py'
old=ast.parse(git(name,'deebee378c372cc6f317874796f52d4805d04061'))
new=ast.parse(git(name,HEAD))
def nodes(tree):
    return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
a,b=nodes(old),nodes(new)
assert set(b)-set(a)=={'_host_reader_git_data'}
changes=[]
for key,node in a.items():
    actual=b[key]
    if ast.dump(node,include_attributes=False)!=ast.dump(actual,include_attributes=False):
        additions=[d for d in actual.decorator_list if d not in node.decorator_list]
        actual.decorator_list=[d for d in actual.decorator_list if not (
            isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='usefixtures'
            and [ast.literal_eval(x) for x in d.args]==['_host_reader_git_data'])]
        assert ast.dump(node,include_attributes=False)==ast.dump(actual,include_attributes=False),key
        changes.append(key)
assert len(a)==127 and len(changes)==4
assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for n in a.values())==122
assert sum(isinstance(n,ast.ClassDef) for n in a.values())==5
assert git('scripts/linux_gate.py',HEAD)==git('scripts/linux_gate.py','deebee378c372cc6f317874796f52d4805d04061')
review={
    'status':'CLOSED','blocking_findings':[],
    'reviewer':'Root01a187fc / win-naji','source_head':HEAD,
    'source_ready_sha256':hashlib.sha256(ready).hexdigest(),
    'closed_finding':'HOST-UNIT-GIT-CONTEXT-01: explicit four-new-functions-only DATA fixture. Real native Git/Windows admission remains separate.',
    'whole_production_delta_review_reused':'INDEPENDENT_HOST_SOURCE_REVIEW_ROOT_OPEN.json; gate exact1c9fec34, B10/builder/verifier exact captured closure.',
    'independent_fixture_proof':{'old_named_nodes':127,'old_functions':122,'old_classes':5,'all_exact_except_four_fixture_decorators':True,'new_private_fixture_only':True,'all_old_and_new_assertions_exact':True},
    'no_privilege_or_linux_budget_change':True,
    'ordinary_new8':'UNRUN','actual_host_admission':'UNRUN','native_arm_or_phase_accepted':False,
}
(HOST/'INDEPENDENT_HOST_SOURCE_REVIEW_ROOT.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
reservation={
    'status':'ROOT_NATIVE_TARGET_PRIORITY_RESERVATION_BEFORE_DISPATCH',
    'owner':'Root01a187fc / P6 native coordinator / win-naji',
    'after':'Current Claude train5-arm releases actual original .runner.lock',
    'before':'Claude train6-arm or another new target train',
    'first_scope':'One combined first ordinary ARM19 on exact013: the still-unrun eleven captured-exec cases plus eight new host-reader controls. The helper changed its package/import dependency behavior, so these eleven are genuinely affected on current source. No31 passing result is replayed.',
    'next_scope':'Closed installed-role native purpose only after actual Windows admission and ordinary controls pass; original180/shared2 budgets and strict identity/judge/cleanup.',
    'lock':'Original shared lock only. No force/cancel/sweep override, no product container or RouterOS change. Do not infer FREE from test GREEN; the actual runner decides.',
    'source':HEAD,
    'reason':'Two BUSY receipts have already deferred previously-unrun Root Phase6 prerequisites, and all six Docker slots are occupied by train4/5/6 full gates. Split work fairly without interrupting any active owner.',
}
(BASE/'ROOT_NEXT_TARGET_RESERVATION.json').write_text(json.dumps(reservation,indent=2)+'\n',encoding='utf-8')
status=(
    'Host repair source01370addf is reviewed with zero blocking findings. Explicit unit-only Git DATA fixtures preserve every assertion; production gate remains exactdeebee1c9fec34 and its native B10 read guards are intact. New8 controls and real Windows admission are still unrun. '
    'The second ordinary ARM attempt also ended BUSY before tests because Claude train5-arm acquired the original lock. Both BUSY receipts, full2380/filtered2379 pack and only bootstrap omission are preserved; no cleanup/pass claim. '
    'Root reserves the next free native target after train5, before train6, for combined current-source ordinary19: eleven still-unrun captured-exec cases plus new8 host controls. The shared helper changed, so current nineteen must be qualified together. '
    'P6 original x86 old4/new11 and Root peer5 remain queued. Root next qualifies new013 source metadata with exact164-input/seven-artifact reuse, then executes genuine Windows admission. '
    'Installed-role native ARM, full IMAGE/init/slot/phase acceptance remain held until those facts close. Evidence: windows-host-artifact-capture-20261106/INDEPENDENT_HOST_SOURCE_REVIEW_ROOT.json and ROOT_NEXT_TARGET_RESERVATION.json.'
)
path=ROOT/'docs/HANDOFF.md'
lines=path.read_text(encoding='utf-8').splitlines()
queue=next(x for x in lines if x.startswith('- **ROOT priority merge queue CURRENT'))
queue_new=queue+' TO CLAUDE85437152: after your current train5-arm releases the actual target lock, reserve the next native turn for Root Phase6 current ordinary19 and then its closed role purpose if ready, before starting train6-arm. Two prior attempts were BUSY, all six Docker slots are occupied. No active run is cancelled; original shared locks and budgets stay unchanged. See ROOT_NEXT_TARGET_RESERVATION.json. PR98 source-resolution release on claude/* remains active.'
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
result=helper['update'](ROOT,head,'docs: close host source review and reserve next native prerequisite turn',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 native coordinator / UID host author frozen / win-naji):** '+status),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / P6 native coordinator / UID frozen013 / win-naji | Host source review closed. Two ARM attempts BUSY, zero tests; next target turn reserved for current ordinary19 after train5. Packet metadata/actual host admission next; native role and full acceptance held. |'),
    ('- **ROOT priority merge queue CURRENT',queue_new),
],'- ROOT مراجعة إصلاح ويندوز اكتملت. الراوتر انتقل لفحص دفعة كلاودي الخامسة، لذلك حجزنا الدور التالي لفحوصنا الجديدة بدل التنافس على نفس الحاوية. التحقق الفعلي من الحزمة على اللابتوب هو الخطوة الجارية الآن.',cleanup_root_summaries=True)
(HOST/'CLOSED_REVIEW_AND_TARGET_RESERVATION_RECORD.json').write_text(json.dumps({'main':result,'review':review,'reservation':reservation},indent=2)+'\n',encoding='utf-8')
