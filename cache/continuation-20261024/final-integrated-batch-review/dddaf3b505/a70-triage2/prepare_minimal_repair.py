"""Prepare the released three-file repair in cache, preserving preimages."""
import difflib
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-phase4-integration'
HERE=Path(__file__).parent
def sha(data): return hashlib.sha256(data).hexdigest()
test='tests/unit/risk/test_verify_independence.py'
marker='src/trader_safebox/data/allowlist/__init__.py'
manifest='src/trader_safebox/data/MANIFEST.toml'
old_test=(WT/test).read_text(encoding='utf-8')
old_manifest=(WT/manifest).read_text(encoding='utf-8')
assert not (WT/marker).exists()
anchor='            "RiskInputs",\n        },'
assert old_test.count(anchor)==1
new_test=old_test.replace(anchor,'            "RiskInputs",\n            "SettlementPool",\n        },')
new_marker='"""Static endpoint allowlist data for the independent safe box (SI2)."""\n'
marker_sha=sha(new_marker.encode())
row=f'\n# Regular package marker for the static allowlist data.\n[[file]]\npath = "{marker}"\nkind = "FILE"\nsha256 = "{marker_sha}"\n'
new_manifest=old_manifest+row
pre=HERE/'preimages'
candidate=HERE/'candidate'
pre.mkdir(parents=True,exist_ok=True)
candidate.mkdir(parents=True,exist_ok=True)
for rel,text in {test:old_test,manifest:old_manifest}.items():
    path=pre/rel
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes((WT/rel).read_bytes())
for rel,text in {test:new_test,marker:new_marker,manifest:new_manifest}.items():
    path=candidate/rel
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text,encoding='utf-8',newline='\n')
patch=''.join(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
    for rel,before,after in [(test,old_test,new_test),(marker,'',new_marker),(manifest,old_manifest,new_manifest)])
(HERE/'minimal.patch').write_text(patch,encoding='utf-8',newline='\n')
receipt={'scope':[test,marker,manifest],'claim_PR9':'b6997d368c65e633d2da2dea076e3f763c9d55d5',
 'claim_canonical':'dfcff62fe16716a2de8b23da7a3d8b668ff3499f','sync_release':'98577 EXIT0/state13up0conflicts',
 'preimages':{rel:sha((pre/rel).read_bytes()) for rel in (test,manifest)},
 'candidate_pins':{rel:sha((candidate/rel).read_bytes()) for rel in (test,marker,manifest)},
 'marker_sha256':marker_sha,'patch_sha256':sha(patch.encode()),'native_executions':0}
(HERE/'candidate.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(receipt))
