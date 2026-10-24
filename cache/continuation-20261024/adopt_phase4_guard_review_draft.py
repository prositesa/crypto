from pathlib import Path
import ast
import hashlib
import json
import os
import tomllib
root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
cache=root/'.cache/continuation-20261024/phase4-guard-dependency'
claim=json.loads((cache/'claim-before-code.json').read_bytes())
authority=Path(claim['authority'])
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=(authority/'adoption.json').read_bytes();assert sha(raw)==claim['authority_adoption_sha256']
adoption=json.loads(raw)
for name,pin in claim['preimages'].items():
    p=tree/name
    assert (sha(p.read_bytes()) if p.exists() else None)==pin,('Changed claimed preimage',name)
# Restore original ignored authority and evidence in the canonical shared-cache location.
source_cache=authority.parent
destination=root/'.cache/si-impl/SI1'
preserved={}
def fail(error):raise error
for folder,dirs,files in os.walk(source_cache,onerror=fail,followlinks=False):
    for name in dirs+files:assert not (Path(folder)/name).is_symlink()
    for name in files:
        source=Path(folder)/name;rel=source.relative_to(source_cache)
        data=source.read_bytes();target=destination/rel
        if target.exists():assert target.read_bytes()==data,('Preserve conflicting cache bytes',str(rel))
        else:
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
        preserved[rel.as_posix()]=sha(data)
real_kraken=root/'.claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI2/candidate/src/trader_safebox/data/allowlist/kraken.json'
kraken=real_kraken.read_bytes();assert sha(kraken)=='e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511'
assert json.loads(kraken)['constants']['F_V']=='0.0010'
newpins={}
for name in adoption['adopt_paths']:
    if name.endswith('MANIFEST.toml'):continue
    data=(authority/'tree'/name).read_bytes()
    assert sha(data)==adoption['files'][name]['sha256']
    if name.endswith('.py'):compile(data,name,'exec')
    target=tree/name;assert not target.exists()
    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);newpins[name]=sha(data)
name='src/trader_safebox/data/allowlist/kraken.json';target=tree/name
assert not target.exists();target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(kraken);newpins[name]=sha(kraken)
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';original=manifest.read_bytes()
rows=(authority/'manifest-rows.toml').read_text(encoding='utf-8')
stub='ec898e3706b3c11153c55127cc3918438fc95ea4b0328b07e6758f0d3627714e'
assert rows.count(stub)==1;rows=rows.replace(stub,sha(kraken))
old=tomllib.loads(original.decode());add=tomllib.loads(rows)
assert len(add['file'])==15
assert {x['path']:x['sha256'] for x in add['file']}==newpins
merged=original.decode().rstrip()+'\n\n# P4 AMD8 / SI1 original pure guard dependency; real SI2 Kraken data (never stub).\n'+rows
parsed=tomllib.loads(merged)
assert parsed['file'][:len(old['file'])]==old['file']
assert {k:v for k,v in parsed.items() if k!='file'}=={k:v for k,v in old.items() if k!='file'}
manifest.write_text(merged,encoding='utf-8',newline='\n')
gate=tree/'scripts/linux_gate.py';text=gate.read_text(encoding='utf-8')
t=ast.parse(text)
oldspots=next(ast.literal_eval(n.value) for n in t.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ARM64_SPOT_TESTS')
needle='    "tests/unit/risk/test_determinism.py",\n)'
assert text.count(needle)==1
text=text.replace(needle,'    "tests/unit/risk/test_determinism.py",\n    "tests/safebox/test_guard_rules.py",\n    "tests/safebox/frozen/test_guard_properties.py",\n)',1)
newspots=next(ast.literal_eval(n.value) for n in ast.parse(text).body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ARM64_SPOT_TESTS')
assert newspots[:len(oldspots)]==oldspots and len(newspots)==len(oldspots)+2
gate.write_text(text,encoding='utf-8',newline='\n')
receipt={'status':'REVIEW_BRANCH_DRAFT_APPLIED_NOT_ACCEPTED','authority_adoption_sha256':sha(raw),'canonical_cache_restored_files':len(preserved),'canonical_cache_inventory':preserved,'new_exact_source_pins':newpins,'original_manifest_sha256':sha(original),'manifest_sha256':sha(manifest.read_bytes()),'existing_file_rows_preserved':len(old['file']),'existing_lock_rows_unchanged':True,'arm_original_paths_unchanged':oldspots,'arm_appended_paths':newspots[len(oldspots):],'frozen_original_sha256':sha((tree/'tests/safebox/frozen/test_guard_properties.py').read_bytes()),'stub_adopted':False,'native_tests_executed':0,'source_review_acceptance':False,'future_SAFE_BOX_vendor_approvals_claimed':False,'main_merge_or_router_deploy':False}
out=cache/'review-draft-adoption.json';assert not out.exists();out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'restored_cache_files':len(preserved),'new_source_files':len(newpins),'existing_manifest_rows_unchanged':len(old['file']),'ARM_appended':newspots[len(oldspots):],'receipt_sha256':sha(out.read_bytes())}),flush=True)
