from pathlib import Path
import ast
import hashlib
import json
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO')
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/uid/retained-lookup-v4'
v2,v3=P/'v2',P/'v3'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(v3/'SOURCE_READY.json')=='126ffa816f5268b5aa3ff43d7a9086e9f77d62132adb2308273a86629e7a41bd'
assert sha(v3/'FREEZE.json')=='8eb164cdce4aed19785e57146bc244e12f7cd81534bc8741b330bae50835e0d5'
f=json.loads((v3/'FREEZE.json').read_text(encoding='utf-8'))
assert sha(v3/'candidate-uid12-v3.zip')==f['zip_sha256']
def nodes(tree):
    result={}
    def walk(items,prefix=''):
        for n in items:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+n.name;result[key]=ast.dump(n,include_attributes=False)
                if isinstance(n,ast.ClassDef):walk(n.body,key+'.')
    walk(tree.body);return result
with zipfile.ZipFile(next(v2.glob('*.zip'))) as old,zipfile.ZipFile(v3/'candidate-uid12-v3.zip') as new:
    assert set(old.namelist())==set(new.namelist())==set(f['files'])
    changed=[];details={}
    for name,digest in f['files'].items():
        a,b=old.read(name),new.read(name)
        assert hashlib.sha256(a).hexdigest()==f['parent12pins'][name]
        assert hashlib.sha256(b).hexdigest()==digest
        if a==b:continue
        changed.append(name);na,nb=nodes(ast.parse(a.decode('utf-8'))),nodes(ast.parse(b.decode('utf-8')))
        diff=[n for n in na if na[n]!=nb[n]]
        expected=['HelperClient','HelperClient._lookup_clock'] if name.endswith('/helper_client.py') else []
        assert diff==expected,(name,diff)
        details[name]={'sha256':digest,'changed_prior_named_nodes':diff,
            'new_named_nodes':sorted(set(nb)-set(na))}
    assert changed==['src/trader_safebox/attestd/helper_client.py','tests/safebox/attestd/test_helper_client.py']
report={
 'reviewer':'Root01a187fc NONAUTHOR UID12 V3',
 'status':'CLOSED_ZERO_SOURCE_DELTA_FINDINGS_NATIVE_PENDING',
 'source_ready_sha256':sha(v3/'SOURCE_READY.json'),'freeze_sha256':sha(v3/'FREEZE.json'),
 'reused_integrated_review':'d5c1247e64dcc0ba06a73df7e3b3fcebfb2fb262801ceedf67d7cbf385e5761e',
 'reused_crossboot_review':'922c7e9225cc7b53c10fc9e55afdba0e7ff3796ed48ef3f7373c39c151658d09',
 'finding_disposition':{'UID-LOOKUP-DEADLINE-01':'SOURCE_REMEDIED_PENDING_NATIVE'},
 'review':[
  '_lookup_clock reads sending from the SAME Clock after awaited connect and native peer authentication, then refuses rollback or spent original deadline BEFORE request I/O. asyncio timeout receives deadline-sending; original before correlation and absolute _clock_frame deadline remain unchanged.',
  'No cap/default/budget/generation/current clock domain or metadata/native authority waiver. Historical request clock remains DATA, fresh transport clock/native peer checks unchanged from the prior integrated review.',
  'All normal helper/run/status/clock APIs and old named tests/helpers exact; only metadata _lookup_clock changed. Other10/12 files byte exact, crossboot guards and cancellation/cleanup ownership retained.',
  'New positive causal schedule uses a real filled native socket and genuine asyncio timeout under an explicitly declared Clock/event-loop timeline. It observes original100ms expiry after80ms spent connect; no wall-speed or actual kernel-clock/factory proof claimed. Expired/rollback controls assert zero request writes and owned FD/view closure.',
  'All three new cases are UNRUN and no native success is inferred. Original packet versions and original review findings preserved.'
 ],
 'delta':details,'new_cases_UNRUN':3,'whole_new_cases_declared_UNRUN':55,
 'execution':'No tests/imports/native/source edits; source/AST/cache-only review',
 'phase_accepted':False}
dest=v3/'INDEPENDENT_DELTA_REVIEW_ROOT.json';assert not dest.exists()
dest.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'sha256':sha(dest),'status':report['status']}),flush=True)
