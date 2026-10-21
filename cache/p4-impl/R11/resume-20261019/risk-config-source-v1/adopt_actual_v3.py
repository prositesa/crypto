"""Exact-byte root adoption after published4-path claim and independent reviews."""
from pathlib import Path
import ast,hashlib,json,subprocess

r=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent; base=here.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=r).decode().strip()
head=git('rev-parse','HEAD')
assert head==git('rev-parse','origin/main')=='59102fc13db2772943494c5bbc68a9fc8b31324a'
assert not git('status','--porcelain')
manifest=base/'fee-model-v1/r10-compat-test-before-code-claim.json'
assert sha(manifest)=='9e0d800cee7cd0649f3162c72326e9e09cae04627bf1fb60f9b250add826b9fa'
r10_before=json.loads(manifest.read_text())['sha256']
items=[
 ('src/trader/risk/paper_config.py',here/'candidates-v3/src/trader/risk/paper_config.py',
  'fae25a644cef441c57561c1aecdace00f945b90941eba3c54b9936edf2525f95',
  '216e886dc2d2f8dcfa1c9324e9f296869b7f70a43a9ce3feb5c7a517d22720a9'),
 ('src/trader/admin/ctl/virtual_account.py',here/'candidates-v3/src/trader/admin/ctl/virtual_account.py',
  '0a62fb9016956d16fd309556ff5e905ee95d546d6c43936a4261e3cb57e55b8c',
  '0537228eebd88143ab0e1ead58fa3ee7c955b4245b2cb383dfbabd6a4ceaf3c3'),
 ('tests/unit/risk/test_r10_replay_context.py',base/'fee-model-v1/red-run4-test-migration-peer-v1/candidates/tests/unit/risk/test_r10_replay_context.py',
  r10_before,'0d1cff5aa08c8bdecc49cfcb52bf2a685a6c632953fdd7ab5d19746dedfc63e0'),
 ('tests/unit/ctl/test_native_risk_config_source.py',base/'native-risk-config-source-v1/test-candidates-v3/tests/unit/ctl/test_native_risk_config_source.py',
  None,'d116f0adbee50582c49560266491e4b4773d0a33fced05729e2840452b5ddb65'),
]
tracked=set(filter(None,git('ls-files','-z').split('\0'))); assert len(tracked)==965
before={p:sha(r/p) for p in tracked}
for name,candidate,old,new in items:
    assert sha(candidate)==new,name
    assert (not (r/name).exists()) if old is None else sha(r/name)==old,name
    ast.parse(candidate.read_text())
admin=ast.parse(items[1][1].read_text())
global_inventory=next(n.value for n in admin.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_NATIVE_GLOBAL_NAMES' for t in n.targets))
modules=[]
for row in global_inventory.elts:
    if isinstance(row,ast.Tuple) and len(row.elts)==2 and isinstance(row.elts[1],ast.Tuple):
        if any(isinstance(v,ast.Constant) and v.value=='_risk_read_model_storage' for v in row.elts[1].elts):
            modules.append(ast.unparse(row.elts[0]))
assert modules==['_paper_config_module.__dict__'],modules
out=here/'actual-adoption-v3.json'; assert not out.exists()
saved=here/'actual-adoption-v3-preimages'; saved.mkdir(exist_ok=False)
for name,candidate,old,new in items:
    if old is not None:
        dest=saved/name; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes((r/name).read_bytes()); assert sha(dest)==old
for name,candidate,old,new in items:
    (r/name).write_bytes(candidate.read_bytes()); assert sha(r/name)==new,name
changed={p:sha(r/p) for p,s in before.items() if sha(r/p)!=s}
assert set(changed)=={name for name,_c,old,_new in items if old is not None}
record={'schema':'same-r11-root-configured-risk-reader-r10-exact-adoption-v3',
 'published_claim_head':head,'all965_preimages_exact':True,
 'paths':{name:{'before':old,'after':new} for name,_c,old,new in items},
 'only_three_existing_files_and_one_new_test_changed':True,
 'native_helper_module':modules,'no_product_import_or_test_execution':True,
 'full_fee_run0004_remains_RED':True}
out.write_text(json.dumps(record,indent=2)+'\n'); print(json.dumps({'receipt':str(out),'sha256':sha(out),'paths':len(items)}))
