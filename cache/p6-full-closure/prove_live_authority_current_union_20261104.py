from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/project-status-remaining-dd262f'
out = root / '.cache/p6-full-closure/p5-e17-current-live-authority-20261104/current-main-union'
out.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work)
head = git('rev-parse', 'HEAD').decode().strip()
assert head == '329a2228fbe51b1b17abde99b9b65bda2664fabd'
base = git('merge-base', 'main', head).decode().strip()
native = '5f2b0a5fb2b918b37e4a3fd1a4b9ac96f138b945'
old_entries = {}
current_entries = {}
for rev, entries in ((native, old_entries), (head, current_entries)):
    for row in git('ls-tree', '-rz', rev).split(b'\0'):
        if not row:
            continue
        metadata, name = row.split(b'\t', 1)
        mode, kind, blob = metadata.decode().split()
        entries[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'blob': blob}
all_changes = [name for name in sorted(set(old_entries) | set(current_entries)) if old_entries.get(name) != current_entries.get(name)]
own = ['src/trader/sys/service/admin_reads.py', 'tests/unit/service/test_admin_live_status.py']
for name in own:
    assert old_entries[name] == current_entries[name]
assert not [name for name in all_changes if name.startswith(('src/', 'pyproject', 'requirements', 'docs/spec/')) and name not in {'src/trader/adapters/bybit/key_reads.py', 'docs/spec/readme-answers.md'}]
for label, args in [('own-goal', ('diff', '--numstat', base, head)), ('incoming-names', ('diff', '--name-status', native, head)), ('incoming-quota-doc', ('diff', native, head, '--', 'docs/spec/readme-answers.md')), ('incoming-bybit', ('diff', native, head, '--', 'src/trader/adapters/bybit/key_reads.py')), ('mode-inventory', ('diff', '--summary', native, head))]:
    (out / (label + '.txt')).write_bytes(git(*args))
record = json.loads((root / '.cache/p5-admin-live-authority-current1/P5-LIVE-AUTHORITY-FULL-RETRY1-full-result.json').read_text(encoding='utf-8'))
assert record['qualified'] and record['state'] == 'FULL_GATE_PASS_SOURCE_BOUND'
data = {'head': head, 'actual_main_mergebase': base, 'full_gate_native_source': native, 'own_goal_bytes_modes_exact': {name: current_entries[name] for name in own}, 'all_changed_paths_from_old_full_gate': all_changes, 'no_other_product_configuration_or_core_source_changed': True, 'incoming_main_change': 'Bybit6 product lines, MV11 collected test additions, procedural quota answer and HANDOFF. Current source gate not inferred from old GREEN.', 'full_original_counts': record['summary']['counts'], 'full_original_raw': record['log_sha256'], 'original_RED3_preserved': True, 'current_source_readiness': False, 'next': 'Current affected architecture qualification, independent source/input review, current authoritative gate and final all-file CORE400 before PR merge', 'phase_closed': False}
(out / 'CURRENT-SOURCE-INPUT-PROOF.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
