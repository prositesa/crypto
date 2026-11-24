"""Expected-head exact-function-only mutation proof; no product imports/runtime."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
I = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-v1'
O = I.parent / 'b6-partial-pipe-mutant-actual-v1'
parser = argparse.ArgumentParser()
parser.add_argument('--repo', required=True, type=Path)
parser.add_argument('--head', required=True)
a = parser.parse_args()
R = a.repo
H = '5a6b36d204b3b9393d946b786c92ecef643c0031'
B = 'e191dd12a31089c465ce56c54016e378a58c9b56'
P = 'tests/unit/deploy/test_brain_spawn_helper.py'
T = 'tests/unit/scaffold/test_linux_gate_brain_composed.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert R.resolve() == (C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge').resolve()
assert a.head == H and git('rev-parse', 'HEAD').decode().strip() == H
mutation = json.loads((O / 'MUTATION.json').read_bytes())
assert (R / P).read_bytes() == (I / 'source' / P).read_bytes()
assert (R / T).read_bytes() == git('show', B + ':' + T) == (I / 'source' / T).read_bytes()
assert set(git('diff', '--name-only', H).decode().splitlines()) == {P, 'docs/HANDOFF.md'}
assert set(git('diff', '--name-only', B).decode().splitlines()) == {P, 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
assert not git('ls-files', '--others', '--exclude-standard').strip()
old_HF = git('show', H + ':docs/HANDOFF.md')
new_HF = (R / 'docs/HANDOFF.md').read_bytes()
assert new_HF == mutation['HF_entry'].encode() + old_HF
guard = json.loads((I / 'SOURCE-GUARD.json').read_bytes())
assert guard['mutant_sha256'] == sha((R / P).read_bytes()) and guard['exact_byte_inverse_to_fixed'] is True
script = git('show', B + ':scripts/linux_si9_root_control.py')
assert (R / 'scripts/linux_si9_root_control.py').read_bytes() == script
pin = next(node.value for node in ast.parse(script).body if isinstance(node, ast.Assign) and any(isinstance(name, ast.Name) and name.id == 'B6_FIXTURE_SHA256' for name in node.targets))
assert ast.literal_eval(pin) == 'a3e4e3c91d3b8215c5f0a1ac91ded90f35477cece1f39fb8068663e55142ada2'
assert ast.literal_eval(pin) != sha((R / P).read_bytes())
record = {'status': 'ACTUAL_NEVER_MERGE_MUTANT_EXACT_FUNCTION_ONLY', 'expected_head': H, 'source_base': B, 'root_claim': 'a175cf06a1ff80b498b13eb3f48ba39403c6755c', 'claim_sync': mutation['claim_sync'], 'fixture_sha256': sha((R / P).read_bytes()), 'oracle_entire_file_byteheld_sha256': sha((R / T).read_bytes()), 'prepared_function_AST_inverse_guard_sha256': sha((I / 'SOURCE-GUARD.json').read_bytes()), 'all_other_code_source_paths_byteheld': True, 'native_fixture_pin_unmodified': ast.literal_eval(pin), 'native_eligible': False, 'selector': guard['selector'], 'expected_cause': guard['expected_first_failure'], 'runtime': 'UNRUN_BEFORE_THIS_COMMIT', 'never_merge': True}
raw = (json.dumps(record, indent=2, sort_keys=True) + '\n').encode()
p = O / 'ACTUAL-SOURCE-GUARD.json'
if p.exists():
    assert p.read_bytes() == raw
else:
    p.write_bytes(raw)
print(json.dumps({'source_guard_sha256': sha(raw), 'never_merge': True, 'native_eligible': False}))
