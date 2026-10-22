"""Adopt only the already published exact3 claim after two closed cache reviews."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze=json.loads((here/'before-repair2.json').read_bytes())
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head'] and git('status','--porcelain')==''
reviews={'root-cache-closed-review.json':'1d2d570f9bc56e0682c2f317774fd9b749782da4e199c6ba3bd84b7bed170dfe',
    'runtime-binding-v21-final-cache-peer-r11-v1.json':'b0bc36aad581a5d3e1a7d186f265eb1f61a8de7e668ccc30c5f119285f485bc3'}
assert all(sha(here/name)==digest for name,digest in reviews.items())
candidate=json.loads((here/'candidate.json').read_bytes())
assert sha(here/'candidate.json')=='da46278d4aff1aeeb3c5255ecf9838afcdac753c281dab37bf990b1b4c7a6591'
assert len(candidate['paths'])==3
pins=freeze['pins'];assert len(pins)==969
assert all(sha(root/n)==d for n,d in pins.items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert all(sha(root/n)==d for n,d in extras.items())
meta=runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')
assert meta['inventory']()==set(pins)|set(extras)
payloads={n:(here/'source'/n).read_bytes() for n in candidate['paths']}
assert all(hashlib.sha256(v).hexdigest()==candidate['paths'][n]['candidate_sha256'] for n,v in payloads.items())
assert all(sha(root/n)==candidate['paths'][n]['old_sha256'] for n in payloads)
backup=here/'actual3-preimages';backup.mkdir(exist_ok=False)
for n in payloads:
    path=backup/n;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes((root/n).read_bytes())
for n,data in payloads.items():
    assert (root/n).read_bytes()==(backup/n).read_bytes()
    (root/n).write_bytes(data)
expected=dict(pins)
for n in payloads:
    expected[n]=candidate['paths'][n]['candidate_sha256']
assert all(sha(root/n)==d for n,d in expected.items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
assert meta['inventory']()==set(expected)|set(extras)
assert set(git('diff','--name-only').splitlines())==set(payloads)
out=here/'actual3-adoption.json';assert not out.exists()
out.write_text(json.dumps({'published_claim_head':freeze['head'],'candidate_sha256':sha(here/'candidate.json'),
    'review_pins':reviews,'adopted_paths':list(payloads),'actual_expected969_pins':expected,
    'shared_memory_pins':freeze['shared_memory_pins'],'ignored_extra_file_pins_hash_only_no_config_content':extras,
    'status':git('status','--porcelain'),'all_other966_raw_bytes_unchanged':True,
    'actual_statics_runtime_whole_acceptance':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'adopted3':True,'whole_acceptance':False}))
