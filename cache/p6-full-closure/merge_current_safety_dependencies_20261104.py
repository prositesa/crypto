from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
out = root / '.cache/p6-full-closure/p5-owned-safety-runtime-20261104/current-dependency-union'
out.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work)
def finish_merge(label):
    head = git('rev-parse', 'HEAD').decode().strip()
    incoming = git('rev-parse', 'MERGE_HEAD').decode().strip()
    unmerged = git('diff', '--name-only', '--diff-filter=U').decode().splitlines()
    assert unmerged == ['docs/HANDOFF.md'], unmerged
    folder = out / label
    folder.mkdir()
    (folder / 'conflicted-HANDOFF.txt').write_bytes((work / 'docs/HANDOFF.md').read_bytes())
    for stage in (1, 2, 3):
        (folder / f'HANDOFF-stage-{stage}.txt').write_bytes(git('show', f':{stage}:docs/HANDOFF.md'))
    canonical_head = subprocess.check_output(['git', 'rev-parse', 'main'], cwd=root, text=True).strip()
    latest = subprocess.check_output(['git', 'show', canonical_head + ':docs/HANDOFF.md'], cwd=root)
    (work / 'docs/HANDOFF.md').write_bytes(latest)
    subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=work, check=True)
    subprocess.run(['git', 'commit', '--no-edit'], cwd=work, check=True)
    after = git('rev-parse', 'HEAD').decode().strip()
    assert git('rev-list', '--parents', '-n', '1', after).decode().split()[1:] == [head, incoming]
    return {'head_before': head, 'incoming': incoming, 'merge': after, 'coordination_resolution': 'current committed canonical HANDOFF with both complete original sides preserved; superseded historical statuses retained in Git/cache', 'canonical_coordination_source': canonical_head}
first = finish_merge('existing-only-EJ')
result = subprocess.run(['git', 'merge', '--no-edit', '29b4734e5d91f045979284836481c21622a1f90a'], cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'kernel-merge.log').write_text(result.stdout + result.stderr, encoding='utf-8')
if result.returncode:
    second = finish_merge('native-kernel-producer')
else:
    second = {'merge': git('rev-parse', 'HEAD').decode().strip(), 'clean': True}
assert hashlib.sha256((work / 'src/trader/execution/ejournal.py').read_bytes()).hexdigest() == '103cf261851d0c50c35bf98b1c215d55f82f954f52b8aec379b26b61de740220'
assert hashlib.sha256((work / 'src/trader/sys/service/kernel_boot.py').read_bytes()).hexdigest() == 'a8677e727ff617d03a0815b10e4cfc7fab055edf31ff7aaaa4892e8c282e5646'
assert hashlib.sha256((work / 'src/trader/sys/service/safety_runtime.py').read_bytes()).hexdigest() == 'efdc457f7d5f734777be277ac1362b56bd4c094a4f5a934128f82f1110cbcde0'
proof = {'first': first, 'second': second, 'existing_source_and_kernel_pins_exact': True, 'Safety_before_caller_update_still_exact34e': True, 'native_current_caller_qualification': 'NEXT; dependency passes not transferred to Safety', 'phase_closed': False}
(out / 'UNION-PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
