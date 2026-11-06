"""Independent delta review of the frozen Core14 V3 packet; source-only."""
from pathlib import Path
import ast
import hashlib
import json
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO')
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/e11/retained-lookup-v4'
v2,v3=P/'v2',P/'v3'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(v3/'SOURCE_READY.json')=='35c6e205633eaa0459518f1ddcaafed8e29a6f17f4133ec1a90b66392a560f3d'
assert sha(v3/'FREEZE.json')=='4ef28372eb6b06f9af22fdf30d8e5807c2cd307d3ea3057d934182214c036720'
f=json.loads((v3/'FREEZE.json').read_text(encoding='utf-8'))
assert sha(v3/'candidate14.zip')==f['zip_sha256']
def named(tree):
    out={}
    def walk(items,prefix=''):
        for n in items:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+n.name;out[key]=ast.dump(n,include_attributes=False)
                if isinstance(n,ast.ClassDef):walk(n.body,key+'.')
    walk(tree.body)
    return out
details={}
with zipfile.ZipFile(v2/'candidate14.zip') as a,zipfile.ZipFile(v3/'candidate14.zip') as b:
    assert a.namelist()==b.namelist()==list(f['pins'])
    changed=[]
    for n,pins in f['pins'].items():
        old,new=a.read(n),b.read(n)
        assert hashlib.sha256(new).hexdigest()==pins['candidate']
        if old==new:continue
        changed.append(n);na=named(ast.parse(old.decode('utf-8')));nb=named(ast.parse(new.decode('utf-8')))
        diff=[key for key in na if na[key]!=nb[key]]
        if n.startswith('tests/'):
            assert not diff
        else:
            assert diff==['AccountOperationOwner','AccountOperationOwner._retained_lookup_action']
        details[n]={'prior_changed_named_nodes':diff,'new_named_nodes':sorted(set(nb)-set(na)),
                    'sha256':pins['candidate']}
    assert changed==f['changed_vs_V2']==['src/trader/sys/service/brain_account_operation.py','tests/unit/brain/test_admin.py']
report={
 'reviewer':'Root01a187fc NONAUTHOR Core14 V3',
 'status':'CLOSED_ZERO_SOURCE_DELTA_FINDINGS_NATIVE_PENDING',
 'source_ready_sha256':sha(v3/'SOURCE_READY.json'),'freeze_sha256':sha(v3/'FREEZE.json'),
 'reused_integrated_review':'c2e060ba4456125ffee7a20232d2149e5cff0d136e3892995e57fe3ad709ae45',
 'finding_disposition':{'CORE-LOOKUP-RETAINED-PREFIX-01':'SOURCE_REMEDIED_PENDING_NATIVE'},
 'findings':[],
 'review':[
  'Every new bounded retained HUMAN branch now passes _retained_semantic_prefix before scheduling or returning DEFERRED/APPLIED. Full actual operation rows, per-op predecessor/stage grammar, immutable account/request/HUMAN anchors and computed operation_id are checked from the same globally validated entries under the same check/deadline.',
  'Known claimed UNKNOWN/result and TERMINAL also invoke original strong lookup history, exact request/publication/claim/result bindings and native operation retirement/absence. TERMINAL requires existing clean_terminal; empty UNKNOWN never becomes APPLIED/TERMINAL or clears debt.',
  'Genuine early INTENT->UNKNOWN without session/publication/claim remains retained DEFERRED without Root lookup, queue or native authority. PUBLISHED and REVOKED incomplete histories retain explicit staged grammar; no blind requirement for a nonexistent dispatch claim.',
  'All V2 prior named test/helper AST exact. Three new source helpers only plus one changed retained branch; original legacy retained_action/recover and all other methods exact, unchanged12/14 bytes reused from the integrated review.',
  'New six sealed-journal positive/negative lineage controls and one genuine public prepare earlyUNKNOWN case are meaningful but UNRUN. Test DATA results are not native Root/UID/factory acceptance.',
  'Existing REVOKED->UNKNOWN recover field-copy/schema concern is preserved separately as unresolved source observation, no hidden old producer repair or native proof claimed.'
 ],
 'delta':details,'new_cases_declared_UNRUN':7,'total_declared_new_cases_UNRUN':57,
 'execution':'No tests/imports/native/source edits; read-only ZIP/AST review and cache report',
 'phase_accepted':False}
dest=v3/'INDEPENDENT_DELTA_REVIEW_ROOT.json';assert not dest.exists()
dest.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'sha256':sha(dest),'status':report['status']}),flush=True)
