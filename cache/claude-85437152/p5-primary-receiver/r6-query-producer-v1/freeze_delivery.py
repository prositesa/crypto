"""Freeze reviewable current-source QUERY hunks and honest action evidence."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

E=Path(__file__).parent
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
integration=E/'current-integration-6c8-closed'
receipt=json.loads((E/'QUERY_6C8_CLOSED_MYPY_RESULT.json').read_text(encoding='utf-8'))
if receipt['exit'] or not receipt['identity_qualified']:
    raise SystemExit('REFUSE: final exact Mypy is not qualified PASS')
out=E/'delivery-6c8-closed'
out.mkdir(exist_ok=False)
sources={p.relative_to(integration/'candidate').as_posix():p for p in (integration/'candidate').rglob('*.py')}
tests={
    'tests/unit/service/test_native_paper_receiver_reads.py':E/'pps-receiver-candidate/tests/unit/service/test_native_paper_receiver_reads.py',
    'tests/unit/service/test_native_paper_query_journal.py':E/'tests-candidate/tests/unit/service/test_native_paper_query_journal.py',
    'tests/unit/service/test_native_paper_query_lifecycle.py':E/'tests-candidate/tests/unit/service/test_native_paper_query_lifecycle.py',
}
def sha(data): return hashlib.sha256(data).hexdigest()

rows=[]
patch=[]
for name,p in {**sources,**tests}.items():
    data=p.read_bytes()
    ast.parse(data.decode('utf-8'))
    if name in sources:
        before=(integration/'original'/name).read_bytes()
        if (W/name).read_bytes()!=before:
            raise SystemExit('REFUSE: actual Root source changed '+name)
    else:
        if (W/name).exists():
            raise SystemExit('REFUSE: new test already physically exists '+name)
        before=b''
    dest=out/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(data)
    rows.append({'path':name,'baseline_sha256':sha(before) if before else None,'candidate_sha256':sha(data),'bytes':len(data),'candidate':str(dest),'runtime':'UNRUN-PENDING-LINUX'})
    old=before.decode('utf-8').replace('\r\n','\n').splitlines(keepends=True)
    new=data.decode('utf-8').replace('\r\n','\n').splitlines(keepends=True)
    patch.extend(difflib.unified_diff(old,new,fromfile='a/'+name if before else '/dev/null',tofile='b/'+name))
patch_data=''.join(patch).encode('utf-8')
(E/'QUERY_CURRENT_CANDIDATE.patch').write_bytes(patch_data)
selectors=[]
for name,p in tests.items():
    tree=ast.parse(p.read_text(encoding='utf-8'))
    selectors.extend(name+'::'+node.name for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_'))
reports=[]
for pattern in ('STATIC_*.json','ASSEMBLY_STATIC_*.json','QUERY_*STATIC*.json'):
    for p in sorted(E.glob(pattern)):
        value=json.loads(p.read_text(encoding='utf-8'))
        if not isinstance(value,list): continue
        reports.append({'receipt':p.name,'sha256':sha(p.read_bytes()),'exit':int(any(row.get('format_exit',0) or row.get('check_exit',row.get('ruff_exit',0)) for row in value)),'scope':[row.get('path') for row in value],'qualification':'STATIC_ONLY; historical scope/pins retained, not runtime acceptance'})
typing=[]
for p in sorted(E.glob('*MYPY*_RESULT.json')):
    value=json.loads(p.read_text(encoding='utf-8'))
    start=p.with_name(p.name.replace('_RESULT','_START'))
    typing.append({'receipt':p.name,'sha256':sha(p.read_bytes()),'exit':value.get('exit',value.get('exit_code')),'identity_qualified':value.get('identity_qualified'),'exact_command_receipt':start.name if start.exists() else None,'qualification':'STATIC_ONLY; preserve RED/unqualified identity, no pytest executed'})
authority={}
for name in ('STAGE2_DESIGN_R6.md','STAGE2_REVISION6_RESULT.json','root-takeover-20261113/ROOT_R6_IMPLEMENTATION_DECISIONS.json'):
    p=E.parent/name
    if p.exists(): authority[name]=sha(p.read_bytes())
manifest={
    'status':'CACHE_ONLY_STATIC_PASS_RUNTIME_UNQUALIFIED',
    'source_commit':'6c8f72aba09a31599db24141aa701f6645e18515',
    'root_test_only_commit_preserved':'3771fce5cac236f64bce5473a70b20f835ba06e9',
    'patch':'QUERY_CURRENT_CANDIDATE.patch','patch_sha256':sha(patch_data),
    'paths':rows,'authority':authority,'selectors':selectors,
    'static_receipts':['QUERY_6C8_CLOSED_STATIC.json','QUERY_CONTROLS_STATIC_NINTH.json','QUERY_6C8_CLOSED_MYPY_START.json','QUERY_6C8_CLOSED_MYPY_RESULT.json'],
    'implemented':['Source-owned query lifecycle and one authentic PPS RECEIVER read loan','Actual original records/engine boot plus additional actual runtime kernel observation','Closed Q13 original E2/H1 calculation and same-Writer FULL','Actual physical entered/body/commit/receipt/rollback markers and original-error classification','Qualified T0/F0 incremental replay or bounded fallback before source/index trust','Replay-position-derived verified_queries, strict origin variant and current Saved joins','Closed original final UNKNOWN-reservation census supplier and per-key resource closure custody'],
    'remaining':['All new product/pytest/cold-import/causal controls UNRUN-PENDING-LINUX','Independent final Source review disposition recorded separately by reviewer','V2 E2/protection completion producer/decoder/hook not delivered; VERIFY/protection debts remain pending','No working-order S9 eligibility bypass; no Service ACTIVE/phase acceptance claim','Root original real fixture RED cause/diagnostics remain owned by Root'],
    'no_physical_source_mutation':True,'no_git_or_runtime_calls_by_this_agent':True,
}
(E/'DELIVERY_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
ledger={
    'owner':'/root/recovery_source; Root sole Git/HANDOFF/decision/native-gate owner',
    'scope':'Cache-only accepted R6 QUERY prerequisite, inherited original evidence; no financial limit changes',
    'source_freezes':['CLAIM.json','BOOT_CUSTODY_SOURCE.json','ORD_BOOT_CUSTODY_SOURCE.json','current-integration-6c8-closed/OVERLAY.json'],
    'substantive_actions':manifest['implemented'],
    'preserved_failures':['Initial core static/Mypy failures and every expanded static receipt remain in E','ASSEMBLY_MYPY_FIRST:17 errors and changed PPS identity; UNQUALIFIED','ASSEMBLY_MYPY_THIRD:10 errors, including missing old990 S5 context; identity-qualified RED','QUERY_CURRENT_MYPY_FIRST:2 narrow type-comment errors; identity-qualified RED','QUERY_6C8_MYPY_FINAL:1 test ModuleType target error; identity-qualified RED','BUILD_MARKERS_REFUSAL exact command/stderr/pins retained','current-integration/OVERLAY refused ambiguous twelve-line S9 context; no fuzzy merge','Some early ad hoc preparation/failed apply_patch command outputs were not independently persisted; their static/result receipts remain historical, never acceptance'],
    'static_history':reports,'typing_history':typing,
    'actual_verification':'AST + repository Ruff + repository Mypy only; no product imports, pytest, cold import, Docker or router call executed here',
    'cache_script_pins':{p.name:sha(p.read_bytes()) for p in sorted(E.glob('*.py'))},
    'delivery_manifest_sha256':sha((E/'DELIVERY_MANIFEST.json').read_bytes()),
    'exact_next':'Root consumes reviewed normalized hunks above exact6c8 while preserving377 diagnostic changes; after real original RED is repaired, run new frozen Linux selectors/required gates. Reuse prior39native+6history evidence; do not infer completion from static PASS.',
}
(E/'ACTION_LEDGER.json').write_text(json.dumps(ledger,indent=2)+'\n',encoding='utf-8')
(E/'SOURCE_WIP.json').write_text(json.dumps({'status':manifest['status'],'current':'DELIVERY_MANIFEST.json','candidate_root':str(out),'supersedes':'Raw old990 proposal manifests are historical preparation only','remaining':manifest['remaining'],'runtime':'UNRUN-PENDING-LINUX','no_physical_source_edit':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_paths':len(sources),'test_paths':len(tests),'patch_sha256':sha(patch_data),'manifest_sha256':sha((E/'DELIVERY_MANIFEST.json').read_bytes()),'ledger_sha256':sha((E/'ACTION_LEDGER.json').read_bytes())}))
