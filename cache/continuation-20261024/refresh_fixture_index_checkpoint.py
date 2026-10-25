from pathlib import Path
import json,subprocess,hashlib
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024');p6=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/kimi-p6-chatgpt');oldout=base/'l7-arm-green-image-root-preflight';before=oldout/'before';names=sorted(p.relative_to(before).as_posix() for p in before.rglob('*.json'));assert len(names)==55
assert subprocess.run(['git','-c','core.fsmonitor=false','diff','--quiet'],cwd=p6).returncode==0
assert subprocess.run(['git','-c','core.fsmonitor=false','diff','--cached','--quiet'],cwd=p6).returncode==0
subprocess.run(['git','-c','core.fsmonitor=false','add','--renormalize','--',*names],cwd=p6,check=True)
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=p6,text=True).strip()
old=(base/'record_arm_green_image_preflight.py').read_text(encoding='utf-8');s=old.replace("out=base/'l7-arm-green-image-root-preflight'","out=base/'l7-arm-green-image-root-preflight-v2'")
a=s.index("m=json.loads((arch/'manifest.json')");b=s.index("(out/'fixture-transport-receipt.json')",a)
replacement='''m=json.loads((arch/'manifest.json').read_text(encoding='utf-8'));assert not git(p6,'status','--porcelain');fixes=[]
before=base/'l7-arm-green-image-root-preflight/before'
for saved in sorted(before.rglob('*.json')):
 n=saved.relative_to(before).as_posix();old=saved.read_bytes();actual=(p6/n).read_bytes();assert old.replace(b'\\r\\n',b'\\n')==actual and json.loads(old)==json.loads(actual);assert sha(actual)==m['files'][n]
 fixes.append({'path':n,'before_sha256':sha(old),'after_sha256':sha(actual),'change':'LF transport only; Git index stat refreshed with renormalize; HEAD/index blob unchanged; JSONexact; preserved previous bytes'})
assert len(fixes)==55 and all(sha((p6/n).read_bytes())==d for n,d in m['files'].items())
'''
s=s[:a]+replacement+s[b:];v=base/'record_arm_green_image_preflight_v2.py';assert not v.exists();v.write_text(s,encoding='utf-8');exec(compile(s,str(v),'exec'))