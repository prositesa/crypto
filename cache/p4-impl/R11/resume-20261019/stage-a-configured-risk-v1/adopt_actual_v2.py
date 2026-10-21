"""Exact-byte adoption only after clean published SAME two-path claim and review."""
from pathlib import Path
import ast,hashlib,json,subprocess,sys
r=Path('C:/Users/NSDAA/CRYPTO');h=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=r).decode().strip()
head=git('rev-parse','HEAD');assert head==git('rev-parse','origin/main')=='59265f7258f009abe86c612685ca4e8ce10148c4'
assert not git('status','--porcelain')
claim=h/'root-before-next-claim.json';assert sha(claim)=='de00ebe8c38e6e884f63922401d23b35f7c8d4cc3e735d00c0d90c1378729363'
review=h/'independent-source-review-01a15df5-v2.json';assert sha(review)==sys.argv[1]
static=h/'candidate-static-review-01a15df5-v2.json';assert sha(static)=='f4345f4d298f75ae2107b572f75bc618a0aa31312a8b74f2a096f5e16c00b280'
items=[('src/trader/admin/ctl/market_source.py','3f6de276a399fd2563637d72e8bcd037c3b36ab8e2a0ef8aa16e5f2bce3793a6','b18469e87e836306a1a36aec369a7127a0b411eed597338294fe9e2b7b84516c'),('tests/unit/ctl/test_stage_a_wiring.py','55bce08d75627e8ccb7a0e8c3a7be7ad0b1be54c3932ec263feced4729f0f90c','186923fa5e51844b60210b7d4f8ffbe9e3554013aab504101b0aa95d76c3139b')]
paths=set(filter(None,git('ls-files','-z').split('\0')));assert len(paths)==966
before={p:sha(r/p) for p in paths}
old=json.loads((h.parent/'risk-config-source-v1/fullgate-before.json').read_text())['pins']
assert {p for p in paths if old[p]!=before[p]}=={'docs/HANDOFF.md'}
for name,previous,new in items:
    assert before[name]==previous and sha(h/'candidates-v2'/name)==new,name
    ast.parse((h/'candidates-v2'/name).read_text())
out=h/'actual-adoption-v2.json';assert not out.exists()
saved=h/'actual-adoption-v2-preimages';saved.mkdir(exist_ok=False)
for name,previous,new in items:
    p=saved/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((r/name).read_bytes());assert sha(p)==previous
for name,previous,new in items:
    (r/name).write_bytes((h/'candidates-v2'/name).read_bytes());assert sha(r/name)==new
assert {p for p,s in before.items() if sha(r/p)!=s}=={n for n,_o,_s in items}
out.write_text(json.dumps({'schema':'same-r11-actual-stage-a-configured-source-exact-adoption-v2','published_claim_head':head,'independent_source_review_sha256':sha(review),'all966_before_paths_pinned':True,'paths':{name:{'before':previous,'after':new} for name,previous,new in items},'only_actual_claimed_two_files_changed':True,'runtime_or_tests_executed':False,'full_R11_complete':False},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'paths':2}))
