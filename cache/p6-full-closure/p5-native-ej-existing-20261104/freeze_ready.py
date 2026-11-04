from pathlib import Path
import ast
import difflib
import hashlib
import json

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
names = ['src/trader/execution/ejournal.py', 'tests/unit/execution/test_ejournal_existing.py']
source = out / 'files' / names[0]
before = (work / names[0]).read_text(encoding='utf-8')
after = source.read_text(encoding='utf-8')
def functions(text: str) -> dict[str, str]:
    result = {}
    def walk(nodes: list[ast.stmt], prefix: str) -> None:
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                walk(node.body, prefix + node.name + '.')
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[prefix + node.name] = ast.dump(node)
    walk(ast.parse(text).body, '')
    return result
old_funcs, new_funcs = functions(before), functions(after)
changed = sorted(name for name, value in old_funcs.items() if new_funcs.get(name) != value)
assert changed == ['EmergencyJournal.__init__', 'StateDirectory.acquire']
added = sorted(set(new_funcs) - set(old_funcs))
assert added == ['EmergencyJournal._verify_spares']
assert ast.dump(ast.parse(before).body[0]) == ast.dump(ast.parse(after).body[0])
diff = list(difflib.unified_diff(before.splitlines(), after.splitlines(), fromfile='a/' + names[0], tofile='b/' + names[0], lineterm=''))
count = sum(line[:1] in ('+', '-') for line in diff if not line.startswith(('+++', '---')))
test = (out / 'files' / names[1]).read_text(encoding='utf-8')
tree = ast.parse(test)
selectors, cases = [], 0
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
        selectors.append(names[1] + '::' + node.name)
        number = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                assert ast.literal_eval(decorator.args[0]) != 'request'
                number *= len(ast.literal_eval(decorator.args[1]))
        cases += number
test_lines = len(test.splitlines())
proof = {'old_functions_unchanged_except': changed, 'added_functions': added, 'original_unchanged_function_count': len(old_funcs) - len(changed), 'old_methods_prepare_spares_open_active_take_spare_reload_unchanged': all(old_funcs[name] == new_funcs[name] for name in ('EmergencyJournal._prepare_spares', 'EmergencyJournal._open_active', 'EmergencyJournal._take_spare', 'EmergencyJournal._reload')), 'original_tests_not_edited': True, 'new_source_diff_add_delete': count, 'new_test_lines': test_lines, 'actual_goal_source_test_diff': count + test_lines, 'plus_four_coordination_lines': count + test_lines + 4, 'final_actual_metadata_SIZE': 'ROOT must count actual final PR; no minify/assertion cuts or metadata exclusion'}
(out / 'source-proof.json').write_bytes((json.dumps(proof, indent=2) + '\n').encode('utf-8'))
(out / 'selectors.json').write_bytes((json.dumps({'selectors': selectors, 'cases': cases, 'literal_AST_preflight': True, 'reserved_request_absent': True}, indent=2) + '\n').encode('utf-8'))
patch = '\n'.join(diff) + '\n' + '\n'.join(difflib.unified_diff([], test.splitlines(), fromfile='/dev/null', tofile='b/' + names[1], lineterm='')) + '\n'
(out / 'candidate.patch').write_bytes(patch.encode('utf-8'))
companion = before_safety = (work / 'src/trader/sys/service/safety_runtime.py').read_text(encoding='utf-8')
old = '                spare_files=limits[1],\n'
assert companion.count(old) == 1
companion = companion.replace(old, old + '                existing_only=not fresh,\n')
caller = out / 'caller-companion/src/trader/sys/service/safety_runtime.py'
caller.parent.mkdir(parents=True)
caller.write_bytes(companion.encode('utf-8'))
assert sha(work / 'src/trader/execution/ejournal.py') == '4ae5784d4c84fda6d8e4aec4bc1b4661fecea34e65880e1e7f566e14636a4239'
checks = json.loads((out / 'ruff-completed-green.json').read_text(encoding='utf-8'))
mypy = json.loads((out / 'mypy-completed-green.json').read_text(encoding='utf-8'))
assert all(item['exit'] == 0 for item in checks) and mypy['exit'] == 0
ready = {'state': 'SOURCE_READY_STATIC_ONLY', 'claim': '01da253b9 / ROOT01a187fc/native_ej_existing/win-naji', 'files': {name: {'before_sha256': sha(work / name) if (work / name).exists() else None, 'after_sha256': sha(out / 'files' / name)} for name in names}, 'API': 'EmergencyJournal(..., existing_only: bool = False); StateDirectory.acquire(name, *, existing_only: bool = False). True opens same native owner lock/active/spares without O_CREAT/fallocate/fsync/spare promotion; old default creation path preserved.', 'actual_goal_source_test_diff': count + test_lines, 'plus_four_coordination_lines': count + test_lines + 4, 'new_tests': {'functions': len(selectors), 'literal_cases': cases, 'selector_receipt': 'selectors.json', 'sha256': sha(out / 'selectors.json')}, 'proof': {'path': 'source-proof.json', 'sha256': sha(out / 'source-proof.json')}, 'inputs': {'path': 'readonly-input-pins.json', 'sha256': sha(out / 'readonly-input-pins.json')}, 'statics': {'ruff': {'path': 'ruff-completed-green.json', 'sha256': sha(out / 'ruff-completed-green.json'), 'all4_exit0': True}, 'strict_mypy': {'path': 'mypy-completed-green.json', 'sha256': sha(out / 'mypy-completed-green.json'), 'log_sha256': sha(out / 'mypy-completed-green.log'), 'files': 3, 'exit': 0}, 'preserved_stops': ['mypy-first.log inventory dict invariance', 'ruff-final.json CRLF format stop', 'mypy-final.log baseline implicit reexport stop']}, 'baseline': {'path': 'baseline-v4/SOURCE_READY.json', 'sha256': sha(out / 'baseline-v4/SOURCE_READY.json'), 'test_sha256': sha(out / 'baseline-v4/test_safety_existing_race.py'), 'native': 'UNRUN; Root must preserve actual old-source race witness before adopting fix'}, 'caller_companion_separate_Safety_goal': {'path': str(caller.relative_to(out)), 'before_sha256': sha(work / 'src/trader/sys/service/safety_runtime.py'), 'after_sha256': sha(caller), 'only_keyword_added': 'existing_only=not fresh', 'native': 'UNRUN / ROOT integration after original baseline witness', 'original_Safety_test_functions_untouched': True}, 'patch_sha256': sha(out / 'candidate.patch'), 'debt': ['No pytest/native/gate/ARM run by author; Root first14 cases and concrete old E5 default callers required.', 'No automatic bootstrap creation/rotation/replay/permission or LIVE authorization added.', 'Caller preflight snapshots are not retained across unrelated same-UID replacement or privileged rollback; new EJ mode guarantees no creation/reallocation/promotion when opening, existing native path/inode checks remain. Do not claim kernel CAS or hostile writer exclusion.', 'ControlFiles existing constructor already opens LOCK/LOG/HEAD O_RDWR without O_CREAT; explicit create() remains separate.', 'Actual kernel boot parent custody on ARM remains an independent OPEN prerequisite; do not mask that failure with fake kernel metadata.', 'Final actual source+tests+coordination SIZE/full-gates/SAME independent review/verified merge and phase acceptance remain Root-owned.']}
(out / 'SOURCE_READY.json').write_bytes((json.dumps(ready, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'ready_sha256': sha(out / 'SOURCE_READY.json'), 'size': proof, 'files': ready['files'], 'test_cases': cases, 'baseline_sha': ready['baseline']['test_sha256']}))
