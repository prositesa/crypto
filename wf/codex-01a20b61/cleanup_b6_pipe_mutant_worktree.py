"""Ordinary non-force removal of the exact verified task worktree, or retain refusal."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
PARENT = (C / '.claude/worktrees').resolve(strict=True)
EXPECTED = PARENT / 'p6-b6-pipe-mutant-01a20b61-never-merge'
R = EXPECTED.resolve(strict=True)
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
H = '9a5cb3cc6c121f662f8e18557aeef7fccbdcc612'
BR = 'codex/p6-b6-pipe-mutant-01a20b61-never-merge'
LABEL = 'DIAG-P6-B6-PIPE-MUTANT-20261125'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(C), *args])
g = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert R == EXPECTED and R.parent == PARENT and R != C and R.is_relative_to(C)
assert not R.is_symlink() and not R.is_junction()
assert Path.cwd().resolve() != R and R not in Path.cwd().resolve().parents
proof = json.loads((O / 'FINAL-SOURCE-PROOF.json').read_bytes())
assert proof['final_documentation_head'] == H and proof['remote_exact_final_head_verified']
sync = json.loads((O / 'POST-RESULT-SYNC.json').read_bytes())
assert sync['terminal'] is True and sync['result_commit_already_pushed'] == H
assert g('rev-parse', 'HEAD').decode().strip() == H and not g('status', '--porcelain').strip()
assert git('ls-remote', 'origin', 'refs/heads/' + BR).decode().split()[0] == H
assert g('symbolic-ref', 'HEAD').decode().strip() == 'refs/heads/' + BR
result = json.loads((O / 'ACTUAL-CAUSAL-RESULT.json').read_bytes())
archive = Path(result['archive'])
assert sha(archive.read_bytes()) == result['archive_sha256'] == '6a37a43d291ed00c16ef7f84a6ef14f181efc98f858470bef3108151253c3bb0'
process = json.loads((C / '.cache/integration/diagnostics' / LABEL / 'diagnostic.process.json').read_bytes())
assert process['terminal'] is True and process['exit'] == 1
registration_before = git('worktree', 'list', '--porcelain').decode()
registered = [Path(line[9:]).resolve() for line in registration_before.splitlines() if line.startswith('worktree ')]
nested_registered = [str(path) for path in registered if path != R and R in path.parents]
assert R in registered
gitdir = Path(g('rev-parse', '--absolute-git-dir').decode().strip()).resolve(strict=True)
assert gitdir.parent == (C / '.git/worktrees').resolve(strict=True)
markers = [str(path) for path in [gitdir / 'locked', *gitdir.glob('*.lock')] if path.exists()]
receipts = gitdir / 'receipt-runs'
if receipts.exists():
    markers += [str(path) for path in receipts.iterdir()]
nested_physical, linked_entries = [], []
for directory, names, files in os.walk(R, followlinks=False):
    base = Path(directory)
    for name in [*names, *files]:
        item = base / name
        if item.name == '.git' and item != R / '.git':
            nested_physical.append(str(item))
        if item.is_symlink() or item.is_junction():
            linked_entries.append(str(item))
gate = R / '.cache/linux-gate'
unexpected_gate_runs = [str(path) for path in gate.iterdir() if path.name != LABEL] if gate.exists() else []
containers = subprocess.check_output(['docker', 'ps', '-a', '--filter', 'label=trader.linux-gate.label=' + LABEL, '--format', '{{.ID}}']).decode().splitlines()
# Observe only own exact path/known PID; never print command lines or alter any process.
ps = "$taskTarget='" + str(R).replace("'", "''") + "'; $taskKnown=" + str(process['pid']) + "; $taskOwned=@(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and $_.CommandLine.IndexOf($taskTarget,[System.StringComparison]::OrdinalIgnoreCase) -ge 0 } | ForEach-Object { [pscustomobject]@{pid=$_.ProcessId;name=$_.Name} }); $taskKnownProcess=Get-CimInstance Win32_Process -Filter ('ProcessId='+$taskKnown); [pscustomobject]@{owned=$taskOwned;known_pid_exists=[bool]$taskKnownProcess;known_pid=$taskKnown} | ConvertTo-Json -Compress -Depth 4"
observed = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True)
assert observed.returncode == 0, 'Own-process observation failed; retain worktree'
processes = json.loads(observed.stdout.decode('utf-8-sig'))
reasons = []
for name, value in [('nested_registered_worktrees', nested_registered), ('nested_physical_git', nested_physical), ('linked_entries', linked_entries), ('active_git_or_receipt_markers', markers), ('unexpected_gate_run_directories', unexpected_gate_runs), ('owned_containers', containers), ('owned_live_processes', processes['owned'])]:
    if value:
        reasons.append(name)
if processes['known_pid_exists']:
    reasons.append('known_own_process_pid_still_exists_uncertain_reuse')
record = {'target_absolute_resolved': str(R), 'intended_parent_absolute_resolved': str(PARENT), 'target_within_canonical_worktrees_checked_before_removal': True, 'source_head': H, 'runtime_head': result['runtime_source_head'], 'source_clean_remote_exact': True, 'canonical_archive_sha256_verified': result['archive_sha256'], 'post_result_sync': sync, 'nested_registered': nested_registered, 'nested_physical_git': nested_physical, 'linked_entries': linked_entries, 'git_or_receipt_markers': markers, 'unexpected_gate_runs': unexpected_gate_runs, 'owned_containers': containers, 'own_process_observation': processes, 'no_process_or_FD_kill_used': True, 'no_force_or_policy_bypass': True, 'remote_branch_must_be_preserved': BR, 'retention_reasons': reasons}
if reasons:
    record.update(status='RETAINED_SAFETY_UNCERTAINTY_NO_REMOVAL_ATTEMPT', source_retained=R.exists())
else:
    operation = subprocess.run(['git', '-C', str(C), 'worktree', 'remove', str(R)], capture_output=True)
    after = git('worktree', 'list', '--porcelain').decode()
    record.update(operation=['git', 'worktree', 'remove', str(R)], exit=operation.returncode, stdout=operation.stdout.decode(errors='replace'), stderr=operation.stderr.decode(errors='replace'), target_exists_after=R.exists(), registered_after=('worktree ' + R.as_posix()) in after)
    if operation.returncode == 0 and not R.exists() and not record['registered_after']:
        record.update(status='OWNED_WORKTREE_REMOVED_ORDINARY_GIT_NO_FORCE', source_retained=False)
    else:
        record.update(status='OFFICIAL_REFUSAL_OR_UNCERTAINTY_RETAINED_NO_RETRY', source_retained=R.exists())
record['local_never_merge_branch_head_after'] = git('rev-parse', 'refs/heads/' + BR).decode().strip()
record['remote_never_merge_branch_head_after'] = git('ls-remote', 'origin', 'refs/heads/' + BR).decode().split()[0]
assert record['local_never_merge_branch_head_after'] == record['remote_never_merge_branch_head_after'] == H
p = O / 'OWNED-WORKTREE-CLEANUP.json'
assert not p.exists()
p.write_bytes((json.dumps(record, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'status': record['status'], 'source_retained': record['source_retained'], 'proof_sha256': sha(p.read_bytes()), 'retention_reasons': reasons, 'source_head': H}))
