from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/c85-targets-standalone';O=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-current-source-review-v1'
BASE='0a063a6629feb3bd5148e29b2c4b449602d4a766';HEAD='bbeffa526fff2daa0fa624097fb6529c1cdf1573'
names=['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py']
def sha(raw):return hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout
def put(name,value):
    p=O/name;assert not p.exists(),name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8');return {'path':str(p),'sha256':sha(p.read_bytes())}
assert git('rev-parse','HEAD').decode().strip()==HEAD
assert git('status','--porcelain','--untracked-files=no')==b''
commits=[BASE,HEAD,'8a7c494bab','25697bfbb4','0e136f2e1b','796b83292e']
metadata={}
for commit in commits:
    rows={}
    for line in git('ls-tree',commit,'--',*names).decode().splitlines():
        bits,name=line.split('\t',1);mode,kind,oid=bits.split();assert kind=='blob' and not oid.startswith('007735');rows[name]={'mode':mode,'oid':oid}
    assert set(rows)==set(names);metadata[commit]=rows
meta=put('METADATA_BEFORE_READ.json',{'at':datetime.now(timezone.utc).isoformat(),'HEAD':HEAD,'worktree':str(W),'selected_source3':metadata,'status':'CLEAN','scope':'Only named publicpy3; supplier OIDs screened. No protected7/template/full checkout/blob scan.'})
sources={};pins={};tests={};duplicates=[]
def index(raw):
    tree=ast.parse(raw.decode('utf-8'));out={}
    def walk(nodes,prefix=''):
        local=[]
        for node in nodes:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+node.name
                if node.name in local:duplicates.append(key)
                local.append(node.name);out[key]=ast.dump(node,include_attributes=False);walk(node.body,key+'.')
    walk(tree.body);return tree,out
for commit in commits:
    sources[commit]={}
    for name in names:
        raw=(W/name).read_bytes() if commit==HEAD else git('show',commit+':'+name)
        path=O/'selected'/commit/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        sources[commit][name]=raw
        if commit==HEAD:
            pins[name]={'sha256':sha(raw),'bytes':len(raw),'oid':metadata[HEAD][name]['oid']}
            tree,_=index(raw)
            if name.startswith('tests/'):
                direct=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]
                reserved=[]
                for n in ast.walk(tree):
                    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
                        try:value=ast.literal_eval(n.args[0])
                        except (TypeError,ValueError):continue
                        values=value.split(',') if isinstance(value,str) else value
                        if 'request' in [v.strip() for v in values]:reserved.append(n.lineno)
                assert not reserved
                tests[name]={'direct_tests':len(direct),'selectors':[name+'::'+n.name for n in direct],'reserved_request':reserved}
assert not duplicates,duplicates
supplier=[]
for port,original in [('8a7c494bab','0e136f2e1b'),('25697bfbb4','796b83292e')]:
    pairs={}
    for name in names:
        _,p=index(sources[port][name]);_,s=index(sources[original][name]);common=p.keys()&s.keys()
        # Exact shared function/class ASTs, differences reported instead of whole-source claim.
        pairs[name]={'same_AST_definitions':sum(p[n]==s[n] for n in common),'different_common_definitions':[n for n in common if p[n]!=s[n]],'port_only_definitions':sorted(p.keys()-s.keys()),'supplier_only_definitions':sorted(s.keys()-p.keys())}
    supplier.append({'port':port,'supplier':original,'comparison':pairs,'scope':'Selected public3 only. Whole supplier source/history not imported; legacy baseline differences are not target-selector differences.'})
for name in names:assert (W/name).read_bytes()==sources[HEAD][name]
assert git('rev-parse','HEAD').decode().strip()==HEAD
assert git('status','--porcelain','--untracked-files=no')==b''
counts=put('SOURCE_AND_SELECTOR_PROOF.json',{'source3':pins,'tests':tests,'duplicate_definition_names':duplicates,'supplier_selected_comparison':supplier,'before_after_HEAD_clean_source3_exact':True,'method':'Read-only AST/index comparison; no imports/compile/static/test runtime.'})
result={
 'at':datetime.now(timezone.utc).isoformat(),'reviewer':'/root/p6_http_source nonauthor','status':'C0_INTEGRATED_SOURCE3_ONLY','blocking_findings':[],
 'subject':{'worktree':str(W),'HEAD':HEAD,'base':BASE,'source3':pins,'metadata':meta,'proof':counts},
 'findings':[
 {'contract':'Closed CLI and transport destination','source':['scripts/linux_gate.py:367','scripts/linux_gate.py:736','scripts/linux_gate.py:3045','scripts/linux_gate.py:3076','scripts/linux_gate.py:5709'], 'assessment':'Only test/test2/test3; exact root@172.31.0.3/.4/.5 and native int22. Default test stays .3 and default job omits target for compatibility. Manifest test_host/test_port may only assert default literal, never redirect; product host field unused. Host alias/case/port/URL/whitespace/user variations fail before SSH. Existing identity argv stays separate, no new privilege or dynamic target.'},
 {'contract':'Exact same-target propagation','source':['scripts/linux_gate.py:2022','scripts/linux_gate.py:2040','scripts/linux_gate.py:2780','scripts/linux_gate.py:4821','scripts/linux_gate.py:4886','scripts/linux_gate.py:5018','scripts/linux_gate.py:5773'],'assessment':'CLI->RouterJob target->packed job->remote validation. replace(self) preserves target across legs. RouterLink.default(job.target), check_link before work, same link for every SSH/SCP/probe/create/upload/start/fetch/clean. SSH options terminated before literal host; remote SCP addresses assembled from the same link. No target supplied by inner CLI/environment; target marker remains generic router-only detection.'},
 {'contract':'Remote refusal precedes effects','source':['scripts/linux_gate.py:2954','scripts/linux_gate.py:2957','scripts/linux_gate.py:5266','scripts/linux_gate.py:5279','scripts/linux_gate.py:5001'],'assessment':'Router inner loads exact job for expected hostname, then existing protected-path/scratch check before owner file/lock/venv/child. Host check includes root login on host side and expected native UID check on inner path. Root-role inner retains closed root_control validation, process owner/custody checks and bounded original scope; only expected hostname parameter changes. Root-role cleanup re-probes same target.'},
 {'contract':'Isolation/limits and cleanup','source':['scripts/linux_gate.py:2483','scripts/linux_gate.py:3115','scripts/linux_gate.py:4879','scripts/linux_gate.py:5012'],'assessment':'Lock and venv paths remain container-local /data paths. Separate literal destination containers get separate native flock/cache; same container still serializes and refuses live process groups. No host-side global lock introduced. Existing process timeout/ionice/nice/UID broker/cleanup limits unchanged. Physical container separation and memory-max are external deployment prerequisites, not proven by source review or DATA tests.'},
 {'contract':'Tests causal and nonvacuous','source':['tests/unit/scaffold/test_linux_gate_router.py:2749','tests/unit/scaffold/test_linux_gate_router.py:2931','tests/unit/scaffold/test_linux_gate_router.py:3092','tests/unit/scaffold/test_linux_gate.py:1287'],'assessment':'Literal destination/host/port pins independently constrain subject constants. Actual CLI dispatch uses fake transport that records all SSH/SCP actions and refuses cross-target/protected answers before create. Local RouterLock test exercises real native lock isolation by distinct directories; does not prove separate deployed mounts. Wrong-job link and wrong-host remote paths assert zero child/lock/venv work. Root-role test stops at native process boundary with no privileged effect. No duplicate test functions or reserved literal request parameter detected.'}
 ],
 'scope_debt':{'actual_files':names,'lease2_vs3':'Initial supplier task may have named runner+router-test (2), but actual standalone source diff includes test_linux_gate.py arm64 dispatch test/literal pin companion (3). Root/P5 must explicitly claim/adopt source3; not silently count as source2. Nonauthor review covers all3, no author takeover or retrospective lease waiver.','Native201':'Future integration/amendment into Native201 source3 is not contained in this standalone branch. Verify original current inputs and exact source merge separately.','docs_HF_PR':'No PR yet and no own HF claim. Root/P5 owns authoritative task claim/HF/PR and merge; this source C0 does not supply those steps.'},
 'runtime_acceptance':'ALL tests/native/target-container probes/concurrent deployed isolation/full gates UNRUN by reviewer. Earlier bbeff metadata reports prior self-oracle17RED repaired by literalpin tests; it is historical metadata only, no rerun or gate credit.',
 'limitations':['No physical container inventory/hostname/mount/memory configuration inspected. .3/.4/.5 availability stays coordinator-owned.','No source-global allheap mutation or injected RouterLink tamper guarantee claimed. Normal trusted orchestration boundary only.','No change to Root-role allowed cases or privilege accepted; original closed cases remain.'],
 'next':'Root/P5 updates exact source3 lease and records combined review, runs required current affected gates/target checks under coordinator, opens PR and merges verified exactHEAD only when ready. Preserve Native201 integration debt.'
}
receipt=put('SOURCE_REVIEW.json',result);print(json.dumps({'receipt':receipt,'source3':pins,'test_counts':{n:r['direct_tests'] for n,r in tests.items()},'C0':'SOURCE_ONLY'},indent=2))
