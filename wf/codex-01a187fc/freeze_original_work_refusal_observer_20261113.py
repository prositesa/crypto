from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1'
name = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
test = 'test_actual_primary_debts_are_refused_and_synthetic_completion_is_durable_and_reverified'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout

assert git('rev-parse', 'HEAD').decode().strip() == '5268b7ed71bbbf10408cb809ea0e56151d6adabe'
old = ast.parse(git('show', 'HEAD:' + name).decode('utf-8'))
raw = (W / name).read_bytes()
new = ast.parse(raw.decode('utf-8'))
new_nodes = {node.name: node for node in new.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
for node in old.body:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        continue
    current = new_nodes[node.name]
    if node.name == test:
        assert len(current.body) == 1 and isinstance(current.body[0], ast.With)
        current.body = current.body[0].body
    assert ast.dump(current) == ast.dump(node), node.name
assert not B.exists()
B.mkdir()
proof = {'status': 'SOURCE_DIAGNOSTIC_ONLY_RUNTIME_UNRUN', 'parent': git('rev-parse', 'HEAD').decode().strip(), 'test_sha256': hashlib.sha256(raw).hexdigest(), 'old_functions_classes_ast_exact_after_unwrap': True, 'scope': 'One local LINE observer at original Work.check refusal only; eight bounded scalar records, complete original seven-kind census, original failure preserved and masks retired. No product/guard/lifetime changes in this delta.', 'ruff': {'exit': 0, 'chunk': '5830ac'}, 'mypy': {'exit': 0, 'chunk': 'a52977'}, 'format': {'exit': 0, 'chunk': 'b6f63a'}, 'S5': 'Previous source5268 remains WIP/runtime-unqualified; no claim that S5 fixes the preapproval refusal'}
(B / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
(B / 'SELECTORS.json').write_text(json.dumps([name + '::' + test]) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
before = p.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\nANSWER 2026-11-13 TO ROOT: Same enum58e9 actual failure now receives one bounded local LINE observation at the original Work.check rejection, seven original work kinds, <=8 fixed scalar records, no changed guard/root/Task/scenario. Old function/class AST exact after observation unwrap; Ruff/Mypy/format1 PASS. Runtime UNRUN; original predicate/kind UNKNOWN until actual capture. Prior wording ENTRY was too specific: original commit_async creates the generic publication work; complete kind census is retained. Original RED1 and S5 source WIP5268 remain unqualified. Current original PG and one Linux diagnostic next; .3 remains owned by actual deploy96519. Evidence work-lifetime-refusal-v1.\n', 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
rule = '\n2026-11-13 refusal diagnostics: Do not infer the failing work kind from the surrounding scenario. Cover the complete original finite kind census and capture only the actual failed guard branch; keep unknown distinct from a measured failure, preserve the subject exception on observer/output errors, and never relax the lifetime check to reach a downstream control.\n'
for name2 in ['AGENTS.md', 'docs/spec/mistakes-ledger.md']:
    p2 = W / name2
    before2 = p2.read_bytes()
    p2.write_bytes(before2 + rule.encode('utf-8'))
paths = [name, 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md']
assert not git('diff', '--cached', '--name-only')
git('diff', '--check', '--', *paths)
git('add', '--', *paths)
git('commit', '-m', 'Observe actual native publication lifetime refusal without changing its guard')
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
branch = git('branch', '--show-current').decode().strip()
git('push', 'origin', branch)
assert git('ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == head
(B / 'SOURCE_COMMIT.json').write_text(json.dumps({'head': head, 'tree': tree, 'status': 'SOURCE_ONLY_CURRENT_PG_AND_RUNTIME_UNRUN'}, indent=2) + '\n', encoding='utf-8')
print(head, tree, flush=True)
