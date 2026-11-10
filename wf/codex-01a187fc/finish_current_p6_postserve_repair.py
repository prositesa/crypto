from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import datetime

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/project-status-remaining-dd262f'
parent = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair'
Q = parent / 'r2'
assert not Q.exists()
Q.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
paths = ['scripts/linux_si9_root_control.py', 'tests/unit/deploy/test_si9_route_b_controls.py', 'tests/unit/scaffold/test_linux_si9_root_control.py']
original_workflow = R / '_wf/codex-01a187fc/fix_current_p6_postserve_pins.py'
workflow_raw = original_workflow.read_bytes()
(Q / 'WORKFLOW_R1.py').write_bytes(workflow_raw)
old_results = json.loads((parent / 'STATIC_RESULTS.json').read_bytes())
assert len(old_results) == 1 and old_results[0]['exit'] == 1
assert b'legacy-type-comment' in (parent / 'STATIC1.stdout.log').read_bytes()
script = W / paths[0]
raw = script.read_bytes()
text = raw.decode('utf-8')
needle = 'ROUTE_B_DATA_PINS = {  # type: dict[str, object]'
assert text.count(needle) == 1
candidate = text.replace(needle, 'ROUTE_B_DATA_PINS = {', 1)
# The actual configured rule, not an inferred style exception, judges the proposed declaration first.
preview = subprocess.run([str(R / '.venv/Scripts/ruff.exe'), 'check', '--stdin-filename', paths[0], '-'], cwd=W, env=env, input=candidate.encode('utf-8'), capture_output=True)
(Q / 'DECLARATION_PREFLIGHT.stdout.log').write_bytes(preview.stdout)
(Q / 'DECLARATION_PREFLIGHT.stderr.log').write_bytes(preview.stderr)
assert preview.returncode == 0, preview.stdout.decode('utf-8')
assert script.read_bytes() == raw
script.write_text(candidate, encoding='utf-8', newline='\n')
proof = json.loads((parent / 'SOURCE_PROOF_BEFORE_STATIC.json').read_bytes())
new_pin = proof['new_native_AST']
proof['changed_files'][paths[0]]['after'] = sha(script.read_bytes())
proof['declaration'] = 'plain literal Assign; full strict Mypy must qualify inferred types; strict top-level oracle and Ruff rules unchanged'
proof['preserved_preparation_refusal'] = {'original_static_exit': 1, 'rule': 'legacy-type-comment', 'original_workflow_sha256': sha(workflow_raw), 'raw_static1_sha256': sha((parent / 'STATIC1.stdout.log').read_bytes()), 'effect': 'Stopped before commit or dependent gate; corrected declaration only, no type/style/oracle waiver'}
(Q / 'SOURCE_PROOF_BEFORE_STATIC.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
commands = [[str(R / '.venv/Scripts/ruff.exe'), 'check', *paths], [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *paths], [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', '--strict', *paths]]
results = []
for index, command in enumerate(commands, 1):
    done = subprocess.run(command, cwd=W, env=env, capture_output=True)
    (Q / f'STATIC{index}.stdout.log').write_bytes(done.stdout)
    (Q / f'STATIC{index}.stderr.log').write_bytes(done.stderr)
    results.append({'command': command, 'exit': done.returncode, 'stdout_sha256': sha(done.stdout), 'stderr_sha256': sha(done.stderr)})
    (Q / 'STATIC_RESULTS.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    if done.returncode:
        print('CURRENT_POSTSERVE_R2_STATIC_FAILED', index, done.returncode, done.stdout.decode('utf-8')[-2000:], done.stderr.decode('utf-8')[-1000:])
        raise SystemExit(done.returncode)
tree = ast.parse(workflow_raw.decode('utf-8'))
[start] = [index for index, node in enumerate(tree.body) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'stamp' for target in node.targets)]
tail = ast.unparse(ast.Module(body=tree.body[start:], type_ignores=[]))
tail = tail.replace('literalAssign+typecomment', 'literalAssign/inferredtyping').replace('literaltypedAssign', 'literalAssign/inferredtyping').replace('literal assignment/type comment', 'plain literal assignment whose inferred types pass strict Mypy').replace('a literal Assign with the same type comment preserves typing', 'a plain literal Assign passes strict Mypy without a type comment')
# Preserve the caught style failure in the very same fix journal; no source/gate fall-through.
tail = tail.replace('OriginalA failures/evidence remain.', 'OriginalA failures/evidence remain. The first declaration used a type comment without qualifying the configured legacy-type-comment rule; Ruff refused it before commit or any gate. Original STATIC1/workflow bytes are retained in the parent evidence, and R2 uses a plain literal whose inferred typing passed strict Mypy. The definitions-only oracle and lint rules were not relaxed.')
assert 'typecomment' not in tail
exec(compile(tail, '<same-checked-source-fix-journal-finalization>', 'exec'), globals())
