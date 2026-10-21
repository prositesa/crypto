"""Freeze actual 966-path claimed source epoch before a Linux launch."""
from pathlib import Path
import hashlib,json,subprocess,sys
r=Path('C:/Users/NSDAA/CRYPTO'); h=Path(__file__).resolve().parent
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=r).decode().strip()
head,origin,status=git('rev-parse','HEAD'),git('rev-parse','origin/main'),git('status','--porcelain')
if '--published' in sys.argv: assert head==origin and not status,(head,origin,status)
paths=set(filter(None,git('ls-files','-z').split('\0'))) | {'tests/unit/ctl/test_native_risk_config_source.py'}
pins={p:hashlib.sha256((r/p).read_bytes()).hexdigest() for p in sorted(paths)}
assert len(pins)==966,len(pins)
assert pins['scripts/linux_ledger.json']=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
p=h/sys.argv[1]; assert not p.exists()
p.write_text(json.dumps({'schema':'same-r11-stage-a-configured-risk-actual-966-source-freeze-v1','head':head,'origin':origin,'status':status,'pins':pins},indent=2)+'\n')
print(json.dumps({'path':str(p),'files':len(pins),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'head':head,'published_clean':not status and head==origin}))
