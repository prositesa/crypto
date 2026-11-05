"""Source-identity, original-AST and selector proof; never imports project code."""
import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
def sha(data):
    return hashlib.sha256(data).hexdigest()
def tree(folder, rel):
    return ast.parse((out / folder / rel).read_text(encoding='utf-8'))
def named(module):
    return {node.name: node for node in module.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
def dump(node):
    return ast.dump(node, include_attributes=False)
rel = 'src/trader_safebox/ledger.py'
old, new = named(tree('originals', rel)), named(tree('files', rel))
old_methods, new_methods = named(old['Ledger']), named(new['Ledger'])
assert all(dump(old_methods[name]) == dump(new_methods[name]) for name in old_methods if name != 'verify')
assert all(dump(node) == dump(new[name]) for name, node in old.items() if name != 'Ledger')
class RestoreOriginal(ast.NodeTransformer):
    def visit_Assign(self, node):
        if any(isinstance(target, ast.Name) and target.id in {'first', 'sequence'} for target in node.targets):
            return None
        return self.generic_visit(node)
    def visit_If(self, node):
        if dump(node.test) == dump(ast.parse('first is None', mode='eval').body):
            return None
        return self.generic_visit(node)
    def visit_Name(self, node):
        if node.id == 'db':
            return ast.Attribute(value=ast.Name(id='self', ctx=ast.Load()), attr='_db', ctx=node.ctx)
        return node
    def visit_Return(self, node):
        return None
restored = RestoreOriginal().visit(copy.deepcopy(new['_verify_connection']))
assert [dump(node) for node in restored.body] == [dump(node) for node in old_methods['verify'].body[1:]]
rel = 'src/trader_safebox/sbx.py'
before, after = named(tree('originals', rel)), named(tree('files', rel))
assert all(dump(node) == dump(after[name]) for name, node in before.items() if name != 'main')
main = copy.deepcopy(after['main'])
guards = [node for node in main.body if isinstance(node, ast.Try) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Call) and isinstance(node.body[0].value.func, ast.Name) and node.body[0].value.func.id == 'observe_existing_ledger']
assert len(guards) == 1
main.body.remove(guards[0])
assert dump(main) == dump(before['main'])
test_rel = 'tests/safebox/test_existing_state_startup.py'
tests = tree('files', test_rel)
child = next(node for node in tests.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'CHILD' for target in node.targets))
ast.parse(ast.literal_eval(child.value))
inventory, count = [], 0
for node in tests.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    cases = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            assert ast.literal_eval(dec.args[0]) != 'request'
            cases *= len(ast.literal_eval(dec.args[1]))
    inventory.append({'selector': test_rel + '::' + node.name, 'cases': cases})
    count += cases
assert count == 15
pins, total, patch = {}, 0, []
for path in sorted(p for p in (out / 'files').rglob('*') if p.is_file()):
    rel = path.relative_to(out / 'files').as_posix()
    old_path = out / 'originals' / rel
    raw = path.read_bytes()
    original = old_path.read_bytes() if old_path.exists() else b''
    if old_path.exists():
        assert (root / rel).read_bytes() == original
        result = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', str(old_path), str(path)], capture_output=True, text=True, encoding='utf-8')
        assert result.returncode == 1
        a, d = map(int, result.stdout.split('\t')[:2])
    else:
        assert not (root / rel).exists()
        a, d = len(raw.decode('utf-8').splitlines()), 0
    total += a + d
    pins[rel] = {'before_sha256': sha(original) if original else None, 'candidate_sha256': sha(raw), 'added': a, 'deleted': d}
    patch.extend(difflib.unified_diff(original.decode('utf-8').splitlines(keepends=True), raw.decode('utf-8').splitlines(keepends=True), fromfile='a/' + rel, tofile='b/' + rel))
assert len(pins) == 4
assert json.loads((out / 'mypy-final.json').read_text(encoding='utf-8'))['exit'] == 0
assert all(row['exit'] == 0 for row in json.loads((out / 'ruff-final.json').read_text(encoding='utf-8')))
proof = {
    'Ledger_all_methods_except_verify_AST': 'EXACT',
    'Ledger_original_top_level_functions_sha_fields_canonical_enums': 'EXACT',
    'Ledger_verify_shared_loop': 'EXACT original full verification AST after only self._db→db parameterization and stripping added first/last observation bookkeeping. No original condition/order/row/hash check dropped.',
    'original_Ledger_empty_verify': 'Still returns None without refusing empty; ONLY new existing observer rejects empty observation.',
    'sbx_all_other_nodes_AST': 'EXACT',
    'sbx_main': 'EXACT after removing ONLY single new serve precondition; original explicit selftest branch and resource/signal/serve argument code unchanged.',
    'CHILD_literal_AST': 'VALID; original Ledger+selftest executed, no newAPI import/annotation required for negative3 collection',
    'selectors': inventory,
    'new_total_cases': count
}
(out / 'AST-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
(out / 'candidate.patch').write_text(''.join(patch), encoding='utf-8')
packet = {
    'status': 'SOURCE_STATIC_READY_NATIVE_UNRUN; FINAL_ALLTRACKED_COORDINATION_PENDING',
    'claim': 'e3e33dba0f8619e1ff4dbf00e2322ce1fe62961c verified contained in published origin/main f33f38c6354677931dd9cb3210e46d5dab2a0334 before source authoring; ordinary Claude merge preserved',
    'contract_sha256': sha((out.parent / 'ROOT-FIRST-EXISTING-LEDGER-CONTRACT.json').read_bytes()),
    'current_CAS_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
    'pins': pins,
    'whole_source_test_added_deleted': total,
    'whole_new_test_lines': len((out / 'files' / test_rel).read_text(encoding='utf-8').splitlines()),
    'coordination_allowance_to400': 400 - total,
    'size_truth': 'All4 files include mandatoryTW1 manifest and WHOLE189newtest; actual finaltrackedcoord not authored by child, must be counted by Root before adoption/readiness. No cuts/minification or otherproposal partition.',
    'static': 'First Ruff/check+format3 and strictmypy3 GREEN, intendedcanonicalpaths/sourceShadow, existing.venv. No native/imports/tests/Docker/router.',
    'original_AST': proof,
    'TW1': json.loads((out / 'TW1_MANIFEST_PROOF.json').read_text(encoding='utf-8')),
    'manifest_amendment_claim': '7295f1cb8c97bc9baeb772b21cd27d6a5f07a37b verified published origin/main before manifest edit; only2SHA refresh+newFILErow, all other row metadata/kinds/dependency rows unchanged',
    'baseline_manifest': 'baseline-variant/src/trader_safebox/data/MANIFEST.toml: old original ledger/sbx hashes + SAMEwhole new test FILErow; exact232set/allSHA verified against baseline projection. Remedy manifest exact232set/allSHA verified against candidate projection; stdlib AST/hash/tomllib only, no frozen test execution.',
    'effective_hashes': {rel: sha((root / rel).read_bytes()) for rel in ['.cache/si-design/PLAN.md', '.cache/linux-design/PLAN.md', '.cache/brain-design/PLAN.md', '.cache/p5-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']},
    'goal': 'Actual sbx.main serve refuses missing/empty/corrupt existing ledger with fixed SBOX_STARTUP_UNRESTORED/78 before resource/selftest/Ledger/listener mutation; observes real firstrowsha/head/lastsequence through original shared full checks using mode=ro/query_only/BEGIN and currentWAL.',
    'native_plan': {
        'baseline_selector': inventory[0],
        'baseline_source': 'Exact original main ledger.py/sbx.py from originals plus SAMEwhole new test file. Negative3 collect without newAPI import. Run ONLY actualmain negative3 first: isolated -I -B child uses actual original sbx.main/selftest and real Ledger; fixture Layout onlyDATA. Stop after actual runtime Ledger constructor (closed before raise99) or ordinary real selftestfailure, BEFORE listener/network path. Always childbounded subprocess15s. Old missing/empty may actually mutate; corrupt may refuse later1, classify exact observed originalfailure, not guaranteed allcases changedbytes.',
        'repair': 'After precise adopted frozen3files identity and Root slot, baseline failed3 remedy first, remaining12 currentnewAPI cases, affected original tests/safebox/gate/test_ledger_sbx.py and tests/safebox/consent/test_sbx_si7.py. Native x86+ARM, source before/after, architecture/gates/integratedreview/verifiedmerge remain required.',
        'new_count': count,
        'child_safety': 'No fork/key/account/profile/Root authority fabricated. Existing actual production_seams reads manifest hash/defaultlocked seams only; child stop_after_real_ledger runs real nativeconstructor+close thenraises before any listener/IO, even on oldmain. subprocess timeout bounds test orchestration, not product kernelIO.',
        'execution': 'UNRUN'
    },
    'IO_truth': 'Metadata lstat/resolve/prepostdevice-inode-mode-size-mtime/nlink guard; no atomicfd binding. mode=ro/query_only does not create/migrate primary; SQLite can create or update WAL/SHM operational files. Negative missing/zero verifies complete unchangeddirectory; corrupt existingSQLite allows ONLY knownoperational sidecars and requires primarybytes unchanged. No immutable=1 ignoringcommittedWAL.',
    'boundaries': 'DATA prerequisite only. Foreignvalidledger still unauthenticated until AEADvault/pins/STATE binding. Core Linuxvault remains untilSI9; no crossimport/credentials/TMP-SB-L6/LOCKED changes. keysNone/activation/permissionbooks unchanged. FullSF0/STUCK/rootrepair/FD3 separateimage/P0/deployment/currentruntime probes remain OPEN.',
    'limits': 'Existing ledger verification has no hard kernelIO/rowhash deadline; observer may conservatively refuse concurrent primarymetadata changes. Successful observation is not a current immutablehandle/OS authority or signing readiness. Existing serve/runtime may mutate after positiveguard; this is intentionally existinglocked path, not new key activation.',
    'next': 'Root independently reviews exact source/test pins then adopts/freezes baseline/remedy and finalactualALLtracked<=400. No native or deployment until actual owner release.'
}
(out / 'SOURCE_READY.json').write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'source_test': total, 'cases': count, 'packet_sha256': sha((out / 'SOURCE_READY.json').read_bytes()), 'test_sha256': pins[test_rel]['candidate_sha256']}))
