import hashlib
import json
import subprocess
from pathlib import Path
ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
P = Path(__file__).parent.parent
def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()
assert not git('status', '--porcelain')
files = ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/execution/protection.py']
data = {'grade': 'BEFORE_ROOT_RELEASED_ORDINARY_DEVELOPMENT_DEPENDENCY_UNION', 'head': git('rev-parse', 'HEAD'), 'tree': git('rev-parse', 'HEAD^{tree}'), 'incoming': 'b6d936ca1a0e0df0522c9c27cf280b6715684252', 'source3_must_preserve': {name: hashlib.sha256((WT / name).read_bytes()).hexdigest() for name in files}, 'native': 'ALLHOLD ClaudeTRAIN8Bexclusive; no source/gate acceptance or oldGREENreplay', 'ownership': 'ProtectionwriterUID134, no sourceconflictresolution there byrecon. Root runtime_inputs source imported byordinarymerge only, no reimplementation.'}
(P / 'ROOT159_UNION_BEFORE.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
print(data['head'])
