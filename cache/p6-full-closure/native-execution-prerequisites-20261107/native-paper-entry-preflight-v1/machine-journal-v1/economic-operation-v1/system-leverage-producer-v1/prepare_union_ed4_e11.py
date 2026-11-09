from pathlib import Path
import subprocess,json,hashlib
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings');Q=Path(__file__).parent/'merge-ed4-fixed-v1';Q.mkdir(exist_ok=True)
def run(*a):return subprocess.run(a,cwd=W,capture_output=True,check=True).stdout
assert run('git','rev-parse','HEAD').decode().strip()=='c330f8a85008a7374af9b96e9f249873f9ff4139'
files=run('git','diff','--name-only').decode().splitlines();assert len(files)==7,files
proof={'base':run('git','rev-parse','HEAD').decode().strip(),'incoming':run('git','rev-parse','ed4df34b8').decode().strip(),'own_before':{}}
for i,rel in enumerate(files):
 raw=(W/rel).read_bytes();(Q/f'own-{i}.source').write_bytes(raw);proof['own_before'][rel]=hashlib.sha256(raw).hexdigest()
(Q/'OWN_UNCOMMITTED.patch').write_bytes(run('git','diff','--binary'))
(Q/'BEFORE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(proof['incoming'])
