from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tomllib

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-e11-config-controls-20261104'
folder = packet / 'root-adoption'
folder.mkdir(exist_ok=True)
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
assert hashlib.sha256((root / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest() == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
assert subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=work, text=True).splitlines() == ['docs/HANDOFF.md']
handoff = work / 'docs/HANDOFF.md'
(folder / 'handoff-conflicted.txt').write_bytes(handoff.read_bytes())
for stage in (1, 2, 3):
    data = subprocess.check_output(['git', 'show', f':{stage}:docs/HANDOFF.md'], cwd=work)
    (folder / f'handoff-stage-{stage}.md').write_bytes(data)
handoff.write_bytes((folder / 'handoff-stage-3.md').read_bytes())
for name, pin in ready['files'].items():
    current, authored = work / name, packet / 'files' / name
    assert hashlib.sha256(authored.read_bytes()).hexdigest() == pin['sha256'], name
    if pin['before_sha256'] == 'ABSENT':
        assert not current.exists(), name
    else:
        before = current.read_bytes()
        assert hashlib.sha256(before).hexdigest() == pin['before_sha256'], name
        saved = folder / 'before' / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes(before)
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_bytes(authored.read_bytes())
sys.path[:0] = [str(work / 'src'), str(root / '.venv/Lib/site-packages')]
from trader.config import export, keys
assert Path(keys.__file__).resolve() == (work / 'src/trader/config/keys.py').resolve()
target = work / 'config/settings/defaults.export.toml'
before = target.read_bytes()
after = export.render_defaults_toml().encode('utf-8')
old_defaults = tomllib.loads(before.decode('utf-8'))['config']
new_defaults = tomllib.loads(after.decode('utf-8'))['config']
delta = {'exec.intent.max_revisions': 3, 'exec.settle_window_ms': 5000, 'exec.indeterminate.recheck_ms': 1000, 'exec.indeterminate.max_wait_s': 60, 'exec.retry.entry_attempts': 0, 'exec.retry.reduce_only_attempts': 3, 'exec.retry.backoff_ms': [200, 400, 800], 'exec.fault.unknown_trip_count': 3, 'exec.fault.unknown_trip_window_s': 3600, 'exec.manual.symbol_lock': True}
assert not set(delta).intersection(old_defaults)
assert old_defaults['exec.report_wait_ms'] == 8000
assert new_defaults == {**old_defaults, **delta}
(folder / 'before-defaults.export.toml').write_bytes(before)
target.write_bytes(after)
text = handoff.read_text(encoding='utf-8')
text = text.replace('Root leases9 exact candidate paths plus generated defaults and current coordination; original key predicates/assertions/fixtures preserved.', 'Root ADOPTED9 exact candidate paths plus actual registry generated defaults after preserving all three HANDOFF conflict stages and all original bytes. Exact10-key export delta only, report8000/all other defaults held; original key predicates/assertions/fixtures preserved. Scoped static/native checks now pending.')
handoff.write_text(text, encoding='utf-8')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=work, check=True)
main = subprocess.check_output(['git', 'rev-parse', 'origin/main'], cwd=work, text=True).strip()
stats = subprocess.check_output(['git', 'diff', '--numstat', main], cwd=work, text=True).splitlines()
# The new test is still untracked until static checks finish; include its exact full lines.
new_test = 'tests/unit/config/test_e11_control_keys.py'
count = sum(int(value) for row in stats for value in row.split('\t')[:2]) + len((work / new_test).read_text(encoding='utf-8').splitlines())
assert count <= 400, count
proof = {'state': 'ADOPTED_NATIVE_AND_STATIC_PENDING', 'actual_main': main, 'files': ready['files'], 'generated_export_delta': delta, 'other_export_defaults_unchanged': True, 'all_tracked_prospective_added_deleted_lines_including_new_test': count, 'conflicting_handoff_three_stages_preserved': True, 'phase_closed': False}
(folder / 'ADOPTION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: proof[key] for key in ('state', 'actual_main', 'all_tracked_prospective_added_deleted_lines_including_new_test')}))
