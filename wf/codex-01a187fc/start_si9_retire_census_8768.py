from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
head = '8768c2ca34ae0a523248902c43343dc42617b263'
base = 'dfdd0edb40c5809fb7b613ca46ab4dc2d584970c'
F = R / '.claude/worktrees/run-si9-retire-8768'
run = 'ROOT-SI9-ADV12-D856-R2-ARM-A--role-b9a7bf04603a4c8d4fe0b20efac2b0cb'
label = 'ROOT-SI9-RETIRE-CENSUS-8768'

def git(*args: str, cwd: Path = R) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)

def source(revision: str, path: str) -> str:
    return git('show', revision + ':' + path).decode('utf-8')

tool = 'scripts/linux_gate.py'
old, new = source(base, tool), source(head, tool)
old_tree, new_tree = ast.parse(old), ast.parse(new)
old_nodes = {n.name: n for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_nodes = {n.name: n for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
assert old_nodes.keys() == new_nodes.keys()
changed = [name for name in old_nodes if ast.dump(old_nodes[name], include_attributes=False) != ast.dump(new_nodes[name], include_attributes=False)]
assert changed == ['_retire_link'], changed
assert set(git('diff', '--name-only', base, head).decode().splitlines()) == {tool, 'tests/unit/scaffold/test_linux_gate_retire.py'}
def assigned(tree: ast.Module, name: str) -> ast.expr:
    return next(n.value for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name)
for name in ('_ROOT_ROLE_RETIRE', '_ROOT_ROLE_CLEAN', '_ROOT_NATIVE_NAMESPACE_SOURCE'):
    assert ast.dump(assigned(old_tree, name), include_attributes=False) == ast.dump(assigned(new_tree, name), include_attributes=False)
namespace = ast.literal_eval(assigned(new_tree, '_ROOT_NATIVE_NAMESPACE_SOURCE'))
program_node = assigned(new_tree, '_ROOT_ROLE_RETIRE')
assert isinstance(program_node, ast.BinOp)
program = namespace + ast.literal_eval(program_node.right)
program_sha = hashlib.sha256(program.encode('utf-8')).hexdigest()
assert program_sha == '17666eed056c4324048963bd8c91c6a0f3311dc1ebf2220403e9d9db9bed9921'
assert not (B / 'native-adv12-d856-retire').exists()
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True)
assert git('rev-parse', 'HEAD', cwd=F).decode().strip() == head
assert not git('status', '--porcelain', cwd=F)
assert (F / tool).read_bytes() == new.encode('utf-8')
proof = {'grade': 'SOURCE_OPEN1_CLOSED_READONLY_CENSUS_ONLY', 'head': head, 'base': base,
         'worktree': str(F), 'old_source_reviews_reused': ['RECON_RETIRE_DFDD_REVIEW_OPEN1.json', 'RECON_RETIRE_DFDD_SOURCE_PROOF.json'],
         'only_changed_old_node': changed, 'port_boundary': 'literal .3 and real int22 before check_target',
         'no_contact_negative_controls': [2222, 23, 0, True], 'positive_control': '.3/int22 reaches probe',
         'retire_program_sha256': program_sha, 'retire_program_CLEAN_namespace_exact': True,
         'physical_tool_matches_HEAD_LF_blob': True, 'source_sha256': hashlib.sha256(new.encode('utf-8')).hexdigest(),
         'prior_full60_x86_legs': 'dfdd 6820 passed plus one approved router-only skip each, actual summaries/receipts verified',
         'new_delta_x86_legs': 'Claude PRE-rport-8768-A/B running; no completion claim',
         'scope': 'Governed readonly census disposition only; no test/phase acceptance or phase2 deletion ACK.'}
(B / 'ROOT_8768_RETIRE_CENSUS_SOURCE_ACK.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
assert not git('diff', '--cached', '--name-only').strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT: Full 18:40 target-fix packet READ. Exact8768c2ca34ae0a523248902c43343dc42617b263 delta independently read: ONLY _retire_link old node changed plus additive realint22/no-contact tests; program17666eed, CLEAN and namespace byte/AST exact. OPEN1 SOURCE CLOSED for readonly census only; actual full60 dfdd6820+approvedskip each reused, new9-path delta legs still RUNNING/not claimed. STARTONLY {label} from OWN clean detached {str(F).replace(chr(92), "/")} frozen8768; official governed router-role-retire phase census, fixed .3/int22, exact retained nonce/evidence5. No phase2 ACK, key reads, manual cleanup or runtime authority. Root will read actual census/report/source-held then author separate exact-census/program ACK before retire. SourceACK saved ROOT_8768_RETIRE_CENSUS_SOURCE_ACK.json.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i] = '| P6 SI9 authenticated initialization and recovery | Root native/release coordinator / Claude source+x86; PR166 DRAFT | Port finding fixed8768, exact program/CLEAN unchanged; Root starts governed readonly census from OWN frozen detached8768. No actual census or phase2 ACK yet. Original d856 EACCES refusal/retained layout preserved; delta x86 legs running. Image/mount/init/default/final gates/review/merge/deploy/full5/6 OPEN. |'
s = '\n'.join(lines) + '\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify fixed retirement target and start readonly census'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
raise SystemExit(subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', 'router-role-retire', '--phase', 'census', '--run', run, '--evidence', str(B / 'native-adv12-d856-failure')], cwd=R).returncode)
