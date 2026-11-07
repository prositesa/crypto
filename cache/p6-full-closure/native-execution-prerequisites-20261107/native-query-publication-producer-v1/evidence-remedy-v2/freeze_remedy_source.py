import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
assert not git('status', '--porcelain')
head = git('rev-parse', 'HEAD').decode().strip()
assert head == 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06'
archive = git('archive', '--format=zip', head)
oids = {}
for row in git('ls-tree', '-r', '-z', head).split(b'\0'):
    if row:
        info, name = row.split(b'\t', 1)
        mode, kind, oid = info.decode().split()
        assert mode in {'100644', '100755'} and kind == 'blob'
        oids[name.decode()] = oid
rows = {}
with zipfile.ZipFile(io.BytesIO(archive)) as z:
    names = [n for n in z.namelist() if not n.endswith('/')]
    assert len(names) == len(set(names))
    expected = git('ls-files').decode().splitlines()
    assert set(names) == set(expected)
    for name in names:
        data = z.read(name)
        physical = root / name
        assert not physical.is_symlink()
        assert physical.stat().st_nlink == 1, name
        assert physical.read_bytes() == data, name
        assert hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest() == oids[name], name
        rows[name] = hashlib.sha256(data).hexdigest()
freeze = {'head': head, 'file_count': len(rows), 'files': rows,
          'archive_sha256': hashlib.sha256(archive).hexdigest(),
          'index_sha256': hashlib.sha256(git('ls-files', '--stage', '-z')).hexdigest(),
          'git_blob_oids': oids,
          'preparation_note': 'Earlier per-file git-show implementation was cancelled before output/native; same exact-set blob checks use one captured ls-tree.'}
(q / 'SOURCE_CHECKPOINT.zip').write_bytes(archive)
raw = (json.dumps(freeze, indent=2) + '\n').encode('utf-8')
(q / 'SOURCE_CHECKPOINT_FREEZE.json').write_bytes(raw)
ready = {'status': 'SOURCE_CHECKPOINT_FOR_INTEGRATED_REVIEW', 'source': head,
         'freeze_sha256': hashlib.sha256(raw).hexdigest(),
         'archive_sha256': freeze['archive_sha256'], 'file_count': len(rows),
         'owned_paths': ['src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py'],
         'pre_move_actual_hardening': 'd6dc actual1325 PASS; original qualification retained',
         'statics': 'whole changed9 Ruff/check+format+strict mypy PASS',
         'new_literal_cases': 18, 'new_native': 'UNRUN; quiet turn held',
         'independent_review': 'PENDING', 'full_source_consumer': 'coherent comparator dependency integrated; P6 actual full publisher binding pending',
         'full_query_system_algo_paper_absence_phase_acceptance': False}
(q / 'SOURCE_READY.json').write_text(json.dumps(ready, indent=2) + '\n', encoding='utf-8')
assert not git('status', '--porcelain')
print(json.dumps(ready, indent=2))
