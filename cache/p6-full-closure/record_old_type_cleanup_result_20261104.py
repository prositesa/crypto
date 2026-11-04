from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
folder = root / '.cache/p6-full-closure'
local = json.loads((folder / 'old-type-cache-cleanup-20261104.json').read_text(encoding='utf-8'))
remote = json.loads((folder / 'remote-old-type-cache-cleanup-20261104.json').read_text(encoding='utf-8'))
assert local['local_deleted'] and remote['remote_deleted']
assert local['files'] == 1648 and local['bytes'] == 1864885637
assert remote['files'] == 192 and remote['bytes'] == 157061
path = root / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
for i, line in enumerate(lines):
    if line.startswith('- **Generated cache cleanup CURRENT'):
        lines[i] = '- **Generated cache cleanup CURRENT (ROOT01a187fc / win-naji; user2026-11-04):** Verified totals:8549 old cache files/2356354921B locally removed,6244 current remote paths/98632724B removed. Batches:270 type-cache files373366123B;6117 redundant frozen tracked copies102343177B with original ZIPs retained;514 old .pyc15759984B; latest92 old generated type-cache directories1648 files1864885637B. Latest selection required standard CACHEDIR.TAG, only generated JSON/DB/markers, old mtime, every path/type/size/hash checked twice;368 unclassified/recent folders KEPT. Latest matching remote192 files157061B verified D-only ordinary sync-state commit c7ef92712587b3490a932585f8b710c2dac444f9;1456 already absent,0 differing versions. Earlier remote e9fed2f08/9189f735 retained. Local pyc514 already absent remotely. Proofs old-type-cache-cleanup-20261104.json and remote-old-type-cache-cleanup-20261104.json. Separately603 Root-created failed-pruner synthetic fixture files468336B were removed after preserving first15FAIL evidence; these fresh test scratch files are not included in old-cache totals. Frozen-source planner first attempt safely STOPPED on Windows lstat/fstat ctime incompatibility, no deletion; actual15 tests failed and v2 precise identity repair pending. Unique evidence/plans/archives/unfinished work preserved; no full-cache completion claim/history rewrite/lock break.'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i] = line.replace('6901 local files/491469284B', '8549 local files/2356354921B').replace('6052 remote current paths/98475663B', '6244 remote current paths/98632724B').replace('changed ARM2 running', 'changed ARM2 PASS3ee6e937 (qualified policy projection only)')
    elif line.startswith('| Generated cache cleanup'):
        lines[i] = '| Generated cache cleanup | ROOT01a187fc / p6_helper_runtime / win-naji | Verified8549 old local files/2356354921B and6244 current remote paths/98632724B removed; unique source/evidence preserved.368 unclassified folders retained. Planner identity repair pending; no whole-cache completion claim. |'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: record verified 1.86 GB old type-cache retirement'], cwd=root, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=root, check=True)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
raw = memory.read_bytes()
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('CURRENT2026-10-30 user transfer:')]
assert len(old) == 1
new = old[0].replace('verified6901 local files491469284B', 'verified8549 old local files2356354921B').replace('remote6052 paths98475663B', 'remote6244 current paths98632724B').replace('ARM2 running', 'ARM2 PASS3ee6e937 qualified policy projection only')
new += ' Latest old-type batch92 directories/1648 files1.86GB;368 unclassified folders retained. Remote192 exact D-only paths verified c7ef92712. Frozen-source pruner firstplan STOP/15FAIL on Windows stat/fstat ctime representation; v2 only precise repair, no deletion by unqualified planner.'
assert memory.read_bytes() == raw
memory.write_text(text.replace(old[0], new), encoding='utf-8')
print(json.dumps({'local_old_files': 8549, 'local_old_bytes': 2356354921, 'remote_files': 6244, 'remote_bytes': 98632724, 'memory_updated': True}))
