"""Preserve SAME next two source preimages; no actual claim/edit authorization yet."""
from pathlib import Path
import hashlib,json,subprocess
r=Path('C:/Users/NSDAA/CRYPTO'); h=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
freeze=h.parent/'risk-config-source-v1/fullgate-before.json'; f=json.loads(freeze.read_text())
assert sha(freeze)=='bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859'
assert len(f['pins'])==966 and all(sha(r/p)==s for p,s in f['pins'].items())
paths=['src/trader/admin/ctl/market_source.py','tests/unit/ctl/test_stage_a_wiring.py']
saved=h/'root-preclaim-preimages'; saved.mkdir(exist_ok=False); rows=[]
for name in paths:
    p=saved/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes((r/name).read_bytes()); assert sha(p)==f['pins'][name]
    rows.append({'path':name,'sha256':sha(p),'preserved':str(p)})
out=h/'root-before-next-claim.json'; assert not out.exists()
out.write_text(json.dumps({'schema':'same-r11-stage-a-configured-risk-next-two-preimages-v1','head':f['head'],'machine':'win-naji','session':'01a15df5-6257-7fc3-afe6-b80353d44d12','scope':rows,'actual_edit_authority':'NONE YET; full0006 must finish plus both raw/source audits, then existingHF exact2path claim commit+ordinarysync BEFORE actual source edits','all966_current_bytes_exact_at_capture':True,'same_original_checkout_main_and_Claude_memory':True},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'preimages':2}))
