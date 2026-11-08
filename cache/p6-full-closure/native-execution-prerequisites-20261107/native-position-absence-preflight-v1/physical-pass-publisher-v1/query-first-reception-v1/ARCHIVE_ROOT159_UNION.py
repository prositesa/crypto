import hashlib
import json
import subprocess
from pathlib import Path
ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
P = Path(__file__).parent.parent
def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args])
before = json.loads((P / 'ROOT159_UNION_BEFORE.json').read_text(encoding='utf-8'))
assert git('rev-parse', 'HEAD').decode().strip() == before['head']
assert git('rev-parse', 'MERGE_HEAD').decode().strip() == before['incoming']
conflicts = git('diff', '--name-only', '--diff-filter=U').decode().splitlines()
assert sorted(conflicts) == ['AGENTS.md', 'docs/HANDOFF.md'], conflicts
rows = {}
for name in conflicts:
    tag = 'HF' if name.startswith('docs/') else 'AGENTS'
    for stage in range(1, 4):
        data = git('show', f':{stage}:{name}')
        path = P / f'ROOT159_{tag}_STAGE{stage}.md'
        path.write_bytes(data)
        rows[path.name] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    data = (WT / name).read_bytes()
    path = P / f'ROOT159_{tag}_CONFLICT.md'
    path.write_bytes(data)
    rows[path.name] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
for name, digest in before['source3_must_preserve'].items():
    assert hashlib.sha256((WT / name).read_bytes()).hexdigest() == digest, name
packet = {'grade': 'ACTUAL_ALL_METADATA_CONFLICT_STAGES_PRESERVED_SOURCE3_BYTES_EXACT', 'before': before, 'conflicts': rows, 'source3_unchanged': True, 'source_conflict_resolution': 'NONE; onlyAGENTS/HF conflicts, ProtectionwriterUID unaffected'}
(P / 'ROOT159_UNION_CONFLICTS.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256((P / 'ROOT159_UNION_CONFLICTS.json').read_bytes()).hexdigest())
