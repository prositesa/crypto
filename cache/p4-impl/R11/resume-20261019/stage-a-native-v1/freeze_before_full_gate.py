import hashlib,json,subprocess
from datetime import datetime,timezone
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root).decode().strip()
assert git('status','--porcelain=v1')==''
head=git('rev-parse','HEAD'); assert head==git('rev-parse','origin/main')
assert head=='86a845385bd8ae880177871253dd498651e5259b'
files=git('ls-files','-z').split('\0')
pins={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in files if p}
assert len(pins)==960
assert pins['scripts/linux_ledger.json']=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
out=root/'.cache/p4-impl/R11/resume-20261019/stage-a-native-v1/whole-gate-BEFORE-launch-v1.json'
assert not out.exists()
out.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'head':head,'status':'clean HEAD==origin/main; verified BEFORE gate launch','pins':pins},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'beforeLaunchReceipt':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'all960':True,'ledgerUnchanged':True}))
