from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/project-status-remaining-dd262f'
Q = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
paths = ['scripts/linux_si9_root_control.py', 'tests/unit/deploy/test_si9_route_b_controls.py', 'tests/unit/scaffold/test_linux_si9_root_control.py']
claim = json.loads((Q / 'CLAIM.json').read_bytes())
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == '109c815a5d62ab74c8db68665c3bb4479a2bee8b'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env)
old = {name: (W / name).read_bytes() for name in paths}
assert all(sha(raw) == claim['baseline'][name]['sha256'] for name, raw in old.items())
source = {name: raw.decode('utf-8') for name, raw in old.items()}
old_trees = {name: ast.parse(text) for name, text in source.items()}
old_pin = 'da70b272791527374912b3661323a2d2b118e1e801da5c1c1b6d73d0451660f5'
removed = {'sbox.db-shm', 'sbox.db-wal'}

def target_dict(tree, function=None, constant=None):
    if function:
        [fn] = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function]
        [node] = [item.value for item in fn.body if isinstance(item, ast.Return)]
    else:
        [node] = [item.value for item in tree.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == constant]
    assert isinstance(node, ast.Dict)
    [value] = [value for key, value in zip(node.keys, node.values, strict=True) if isinstance(key, ast.Constant) and key.value == 'post_serve_state']
    assert isinstance(value, ast.List)
    return value

def replace_list(text, node):
    values = ast.literal_eval(node)
    assert len(values) == 11 and removed <= set(values)
    assert [value for value in values if value not in removed] == claim['measured_postserve']
    lines = text.splitlines(keepends=True)
    begin = sum(len(line) for line in lines[:node.lineno - 1]) + node.col_offset
    end = sum(len(line) for line in lines[:node.end_lineno - 1]) + node.end_col_offset
    original = text[begin:end]
    new_lines = [line for line in original.splitlines(keepends=True) if line.strip() not in {'"sbox.db-shm",', '"sbox.db-wal",'}]
    replacement = ''.join(new_lines)
    assert ast.literal_eval(replacement) == claim['measured_postserve']
    return text[:begin] + replacement + text[end:]

source[paths[0]] = replace_list(source[paths[0]], target_dict(old_trees[paths[0]], constant='ROUTE_B_DATA_PINS'))
source[paths[1]] = replace_list(source[paths[1]], target_dict(old_trees[paths[1]], function='_si9b_tables'))
[test_fn] = [node for node in old_trees[paths[2]].body if isinstance(node, ast.FunctionDef) and node.name == 'test_route_b_tables_equal_every_harness_pin_and_refuse_each_change']
[expected] = [node.comparators[0] for statement in test_fn.body if isinstance(statement, ast.Assert) for node in [statement.test] if isinstance(node, ast.Compare) and ast.unparse(node.left) == "control.ROUTE_B_DATA_PINS['post_serve_state']"]
source[paths[2]] = replace_list(source[paths[2]], expected)
declaration = 'ROUTE_B_DATA_PINS: dict[str, object] = {'
assert source[paths[0]].count(declaration) == 1
source[paths[0]] = source[paths[0]].replace(declaration, 'ROUTE_B_DATA_PINS = {  # type: dict[str, object]', 1)
# Preserve the strict definitions-only oracle; this changes the data declaration, not its whitelist.
before = '    served = _step4_exec_serve(world, tmp_path)\n    measured = {"post_init_state": world["post_init"], "post_serve_state": served["post_serve"]}\n'
after = '    served = _step4_exec_serve(world, tmp_path)\n    assert served["first_status"] is True\n    assert served["exit"] == 0\n    assert "killed" not in served\n    sys.stdout.write(\n        "SI9B-STEP4-CURRENT-STATE "\n        + json.dumps(\n            {"serving": served["state_serving"], "stopped": served["post_serve"]},\n            sort_keys=True,\n        )\n        + "\\n"\n    )\n    measured = {"post_init_state": world["post_init"], "post_serve_state": served["post_serve"]}\n'
assert source[paths[1]].count(before) == 1
source[paths[1]] = source[paths[1]].replace(before, after, 1)
control_tree = old_trees[paths[0]]
[names_node] = [node.value for node in control_tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'ROUTE_B_ORACLE_NAMES' for target in node.targets)]
assert isinstance(names_node, ast.Call)
native_names = ast.literal_eval(names_node.args[0])
assert len(native_names) == 27
def native_nodes(text):
    return [node for node in ast.parse(text).body if isinstance(node, ast.FunctionDef) and node.name in native_names]
old_native = native_nodes(old[paths[1]].decode('utf-8'))
new_native = native_nodes(source[paths[1]])
def digest(nodes):
    return sha(ast.dump(ast.Module(body=nodes, type_ignores=[]), include_attributes=False).encode('utf-8'))
assert digest(old_native) == old_pin
assert len(old_native) == len(new_native) == 27
assert sum(isinstance(node, ast.Assert) for fn in old_native for node in ast.walk(fn)) == 135
assert sum(isinstance(node, ast.Assert) for fn in new_native for node in ast.walk(fn)) == 135
old_by_name = {fn.name: fn for fn in old_native}
new_by_name = {fn.name: fn for fn in new_native}
assert all(ast.dump(old_by_name[name], include_attributes=False) == ast.dump(new_by_name[name], include_attributes=False) for name in native_names if name != '_si9b_tables')
inverse_table = copy.deepcopy(new_by_name['_si9b_tables'])
return_dict = next(node.value for node in inverse_table.body if isinstance(node, ast.Return))
old_return = next(node.value for node in old_by_name['_si9b_tables'].body if isinstance(node, ast.Return))
assert isinstance(return_dict, ast.Dict) and isinstance(old_return, ast.Dict)
[index] = [i for i, key in enumerate(return_dict.keys) if isinstance(key, ast.Constant) and key.value == 'post_serve_state']
return_dict.values[index] = copy.deepcopy(old_return.values[index])
assert ast.dump(inverse_table, include_attributes=False) == ast.dump(old_by_name['_si9b_tables'], include_attributes=False)
new_pin = digest(new_native)
assert source[paths[0]].count(old_pin) == 1
source[paths[0]] = source[paths[0]].replace(old_pin, new_pin, 1)
# Both executable control functions and all native assertion bodies stay exact.
old_control_functions = {node.name: ast.dump(node, include_attributes=False) for node in old_trees[paths[0]].body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_control_functions = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(source[paths[0]]).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert old_control_functions == new_control_functions
definition_test = (W / 'tests/unit/scaffold/test_linux_gate_precondition.py').read_bytes()
sbx = (W / 'src/trader_safebox/sbx.py').read_bytes()
kernel = (W / 'deploy/router/supervisor.py').read_bytes()
assert sha(kernel) == '8aa667ea63997e556461d40c191d53646afc5cff0b50d46108b363f0d3a4db53'
for name in paths:
    assert (W / name).read_bytes() == old[name]
    (W / name).write_text(source[name], encoding='utf-8', newline='\n')
proof = {'source_base': '6a24ad4ec53d908c5345bc4bbd90e0e052621267', 'old_native_AST': old_pin, 'new_native_AST': new_pin, 'native_functions': 27, 'native_assertions': 135, 'other26_native_functions_exact': True, 'table_inverse_except_two_stopped_WAL_names_exact': True, 'all_control_functions_and_classes_AST_exact': True, 'definitions_only_oracle_source_unchanged': sha(definition_test), 'sbx_source_unchanged': sha(sbx), 'kernel_source_unchanged': sha(kernel), 'postserve_data': claim['measured_postserve'], 'causal_phase': 'actual post_serve after graceful SIGTERM/waitpid, matching stopped U8 S-sbox -> O6 contract; live serving names remain a separately reported observation, never a live readiness grant', 'changed_files': {name: {'before': sha(old[name]), 'after': sha((W / name).read_bytes())} for name in paths}, 'runtime': 'UNRUN; no current image/KIT/acceptance'}
(Q / 'SOURCE_PROOF_BEFORE_STATIC.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
commands = [
    [str(R / '.venv/Scripts/ruff.exe'), 'check', *paths],
    [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *paths],
    [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', '--strict', *paths],
]
results = []
for index, command in enumerate(commands, 1):
    done = subprocess.run(command, cwd=W, env=env, capture_output=True)
    (Q / f'STATIC{index}.stdout.log').write_bytes(done.stdout)
    (Q / f'STATIC{index}.stderr.log').write_bytes(done.stderr)
    results.append({'command': command, 'exit': done.returncode, 'stdout_sha256': sha(done.stdout), 'stderr_sha256': sha(done.stderr)})
    (Q / 'STATIC_RESULTS.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    if done.returncode:
        print('CURRENT_POSTSERVE_STATIC_FAILED', index, done.returncode, done.stdout.decode('utf-8')[-2000:], done.stderr.decode('utf-8')[-1000:])
        raise SystemExit(done.returncode)
assert (W / 'tests/unit/scaffold/test_linux_gate_precondition.py').read_bytes() == definition_test
assert (W / 'src/trader_safebox/sbx.py').read_bytes() == sbx and (W / 'deploy/router/supervisor.py').read_bytes() == kernel
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT: Currentpostserve repair SOURCESTATIC3GREEN/newNativeAST{new_pin}/27functions135asserts, other26exact+tableinverse ONLYtwoDATALiteralremovals. Currentstoppedpostserve9names derivedactualA13fc5974 +newSI8ownedWebStoresclose; U8renderedShellcallsS-sbox BEFORE O6, soNOTa live-serving pin/readiness claim. Originalmeasurementnowalsoassertsgenuinefirststatus/gracefulexit0/nokill andemitsseparateboundedserving/stoppednames; oldstrictpinnamesassertionsremain. BothRootcontrol+table+companionpostserve9 updatedtogether; strictdefinitions-onlyoracle unchanged, typedconstant nowliteralAssign+typecomment; allcontrolfunction/classASTexact/SBX+kernel8aa/product/timers/FD/oraclelogic untouched. Sourceproofpostserve-repair/SOURCE_PROOF_BEFORE_STATIC.json/staticlogs saved, actualfailed/changedcontrols+currentPGpending, no7386replay/wholepromotion/build/KIT/roleacceptance. OldA3REDretained/Bindependentongoing.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P6 SI9 authenticated initialization and recovery |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = f'| P6 SI9 authenticated initialization and recovery | Root01a187fc personal repair / win-naji | SOURCESTATIC3GREEN stoppedpostserve9pins+literaltypedAssign, newNativeAST{new_pin}/27/135; other26nativefunctions/tableinverse/prodSBX/kernelheld. CurrentU8stop→O6 phase read, serving/stopped separatelyobserved; actualfailed+affected/currentPGpending. OldA7386P3F1skipRED13fc retained/Bongoing. No wholeacceptance/build/newimage/KIT/nativeRootroles/deploy/full6. |\n'
prefix = '- '
summary_anchor = '## ملخص للمستخدم (Arabic summary for the user)\n'
assert ''.join(lines).count(summary_anchor) == 1
text = ''.join(lines).replace(summary_anchor, summary_anchor + '\n- تصحيح إخفاقات أسماء ملفات الخزنة وتصريح الثابت مكتوب واجتاز فحوص الملفات الثلاثة؛ المصدر الفعلي وKernel لم يتغيرا. التحقق التنفيذي من التصحيح ما زال باقيًا، والفحص السابق محفوظ بفشله.\n', 1)
assert hf.read_bytes() == raw
hf.write_text(text, encoding='utf-8', newline='\n')
agents = W / 'AGENTS.md'
raw = agents.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
text += '\n- A lifecycle dependency change can remove legitimate SQLite WAL sidecars at graceful close. Before repinning state-name DATA, join the exact current source owners and observation phase (live versus stopped), the real graceful exit and the operator census order; keep one exact measured set and unknown-name refusal, never optional-name widening. Change native-table AST companion pins only through the original algorithm with an inverse proving unrelated functions/assertions held. Keep test-only control modules definitions-only by using an existing literal assignment/type comment when the strict AST contract forbids annotated assignments; do not relax that oracle.\n'
assert agents.read_bytes() == raw
agents.write_text(text, encoding='utf-8', newline='\n')
ledger = W / 'docs/spec/mistakes-ledger.md'
raw = ledger.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
text += '\n### Current SI8 shutdown versus old Route B DATA pins (2026-11-10)\n\nRoot current63-path A completed7386PASS/3FAIL/1approvedskip, CLEAN13fc5974. Two failures compared graceful-stop state with old sbox.db-wal/shm names retained from the older source. Current SI8 explicitly owns/closes Pairing and Devices; the helper measures after waitpid, and the current rendered U8 also stops sbox before O6. Root updated only the exact stopped DATA set in table/control/companion, preserved unknown-name refusal, strengthened genuine status/graceful-exit assertions and separated live/stopped observations. Native27 checksum is recomputed by the original algorithm, only table two literals differ, other26 functions/135assertions and all product/SBX/kernel bytes remain held. No runtime pass or whole RED upgrade is inferred before actual changed checks. The third failure was a typed AnnAssign outside the existing definitions-only AST contract: a literal Assign with the same type comment preserves typing and leaves the strict oracle unchanged. OriginalA failures/evidence remain.\n'
assert ledger.read_bytes() == raw
ledger.write_text(text, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', *paths, 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Match stopped SafeBox state pins to the current owned store lifetime'], ['push', 'origin', 'claude/p6-si9-init']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True)
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
(Q / 'SOURCE_COMMITTED.json').write_text(json.dumps({'head': head, 'new_native_AST': new_pin, 'static3': 'GREEN', 'source_proof_sha256': sha((Q / 'SOURCE_PROOF_BEFORE_STATIC.json').read_bytes()), 'actual_runtime': 'UNRUN; oldA remainsRED'}, indent=2) + '\n', encoding='utf-8')
print('CURRENT_POSTSERVE_SOURCE_FROZEN', head, new_pin)
