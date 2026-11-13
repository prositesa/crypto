from pathlib import Path
import ast
import copy
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-test-deploy-manifest'
E = R / '.cache/p6-full-closure/sync-deploy-longpath-20261113'
BASE = 'c1f7d3b88c33e3f9b44fdd9098096838c50406f9'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert git('branch', '--show-current').decode().strip() == 'codex/p6-test-deploy-manifest'
product = 'scripts/sync_state.py'
tests = 'tests/unit/scaffold/test_sync_state.py'
old = git('show', BASE + ':' + product)
new = (W / product).read_bytes()
tree = ast.parse(new.decode('utf-8'))
names = {'router_inventory', 'run_tests', 'deploy_plan', 'deploy_entry'}
changed = []
class Restore(ast.NodeTransformer):
    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == 'io_path':
            assert len(node.args) == 1 and len(node.keywords) == 1
            assert node.keywords[0].arg == 'windows'
            assert ast.dump(node.keywords[0].value) == "Attribute(value=Name(id='ctx', ctx=Load()), attr='windows', ctx=Load())"
            changed.append(node.args[0])
            return node.args[0]
        return self.generic_visit(node)
restored = copy.deepcopy(tree)
for node in restored.body:
    if isinstance(node, ast.FunctionDef) and node.name in names:
        before = len(changed)
        Restore().visit(node)
        assert len(changed) == before + 1, node.name
assert len(changed) == 4
assert ast.dump(restored) == ast.dump(ast.parse(old.decode('utf-8')))
old_tests = git('show', BASE + ':' + tests)
new_tests = (W / tests).read_bytes()
new_test_names = {
    'deploy_io_case', 'test_deploy_plan_reads_deep_source_and_checks_it',
    'test_deploy_test_child_reads_from_deep_working_directory',
    'test_deploy_copy_reads_the_real_deep_source', 'test_inventory_compares_the_real_deep_source',
}
tt = ast.parse(new_tests.decode('utf-8'))
assert {n.name for n in tt.body if isinstance(n, ast.FunctionDef) and n.name in new_test_names} == new_test_names
tt.body = [n for n in tt.body if not isinstance(n, ast.FunctionDef) or n.name not in new_test_names]
assert ast.dump(tt) == ast.dump(ast.parse(old_tests.decode('utf-8')))
selectors = [tests + '::' + n for n in sorted(new_test_names) if n.startswith('test_')]
(E / 'SELECTORS.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
for label, data in [('original_sync_state.py', old), ('original_test_sync_state.py', old_tests), ('repaired_sync_state.py', new), ('repaired_test_sync_state.py', new_tests)]:
    target = E / label
    assert not target.exists()
    target.write_bytes(data)
proof = {'base': BASE, 'scope': sorted(names), 'whole_product_AST_exact_after_four_IO_adapter_inverse': True,
         'whole_old_tests_AST_exact_after_removing_new_fixture_and_four_tests': True,
         'new_tests': 4, 'fixture_parameters': ['short', 'long'], 'runtime': 'UNRUN',
         'source_sha256': sha(new), 'tests_sha256': sha(new_tests), 'selectors': selectors,
         'static': {'ruff_check': '15403b PASS', 'ruff_format': '15403b PASS', 'mypy_2_files': 'c2316c PASS'},
         'no_real_router_calls_in_new_tests': True, 'guards_lock_schema_remote_paths_unchanged': True}
(E / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
rule = ('\n\nDeployment IO on Windows: a successful extended-path asset proof does not qualify a separate '
        'plain-path deployment reader. After the original src_path lexical and resolved containment '
        'checks, use the existing io_path adapter at every local hash, test working-directory and '
        'copy working-directory consumer, including inventory comparison. Keep logical manifest '
        'names and remote destinations unchanged. Cover both short and deep real local files, '
        'child-process cwd and copy reads; retain any no-copy refusal and require a fresh qualified '
        'attempt before claiming transfer.\n')
ledger = ('\n\n## 2026-11-13: original deployment could not open existing deep Windows inputs\n\n'
          'Actual ten-file native preparation deploy d56b1879 refused before copying any file, '
          'despite a successful fresh native preflight. All ten original normal-path readers '
          '(287-296 characters) failed; the same files through extended Windows paths matched '
          'the pinned bytes. The asset proof and deploy reader had different IO spelling. '
          'PR170 now applies the already-existing io_path adapter after unchanged src_path '
          'validation in the four original consumers. Original lock, tests, after-check, rollback, '
          'manifest selection and remote paths are unchanged. Four new tests with short/deep '
          'real files and a real Python child cover the failure; transport is injected and '
          'never contacts a router. Static checks and exact AST inverse pass; runtime remains '
          'UNRUN at this commit. Original failure and directory ownership are preserved in '
          '.cache/p6-full-closure/sync-deploy-longpath-20261113 and native-transport-v3-6c8.\n')
ap = W / 'AGENTS.md'
lp = W / 'docs/spec/mistakes-ledger.md'
assert 'Deployment IO on Windows:' not in ap.read_text(encoding='utf-8')
assert '## 2026-11-13: original deployment could not open' not in lp.read_text(encoding='utf-8')
hp = W / 'docs/HANDOFF.md'
h = hp.read_text(encoding='utf-8')
assert h.count('## Now (current entries only)') == 1
rows = h.splitlines()
matches = [i for i,s in enumerate(rows) if s.startswith('| P6 governed SI9 test fixture deploy manifest |')]
assert len(matches) == 1
rows[matches[0]] = '| P6 governed SI9 test fixture deploy manifest | SoleRoot01a187fc / win-naji; SAME PR170 | Four original local IO consumers repaired using existing adapter after unchanged containment. Whole-source inverse/old-tests exact; Ruff+format+Mypy2 PASS. New4 tests x short/deep paths UNRUN, source proof sync-deploy-longpath-20261113. Old actual deploy refused before copies, original owned dirs retained; no retry/rebootstrap/resolver. NEXT current qualification and real Windows IO/affected native checks before a newly bound deploy. Full5/6 OPEN. |'
h = '\n'.join(rows) + '\n'
old_summary = next(s for s in h.splitlines() if s.startswith('- المرحلة٦:'))
h = h.replace(old_summary, '- المرحلة٦: صُححت قراءة المسارات الطويلة في أداة النقل الأصلية، ونجح الفحص الساكن مع إثبات أن بقية الأداة لم تتغير. الاختبارات الجديدة والتأهيل التشغيلي باقية؛ محاولة النقل السابقة رفضت الملفات قبل نسخ أي منها. المرحلتان٥ و٦ غير مغلقتين.', 1)
note = ('ANSWER 2026-11-13 TO ROOT: SAME PR170 long-path SOURCE prepared, not deployed: four original '
        'IO consumers use existing adapter after original containment, whole inverse and old-tests exact. '
        'Ruff/format/Mypy2 PASS; four new tests with short/deep fixture (eight cases) UNRUN. '
        'Evidence sync-deploy-longpath-20261113/SOURCE_PROOF.json. Original actual deploy d56b1879 '
        'refused before copies, owned dirs retained; prior release consumed. NEXT current frozen '
        'qualification, genuine Windows long-path IO and affected/native checks, then new bound '
        'release only if qualified. No guard/manifest/lock/remote schema change or phase closure.\n\n')
h = h.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + note, 1)
h = h.replace('- **P6 governed test deploy manifest CURRENT (Root qualification / E11 SAME PR170 remedy / win-naji; 2026-11-10):**', '- **P6 governed test deploy manifest HISTORICAL qualification checkpoint (2026-11-10; current IO repair above):**', 1)
ap.write_text(ap.read_text(encoding='utf-8') + rule, encoding='utf-8')
lp.write_text(lp.read_text(encoding='utf-8') + ledger, encoding='utf-8')
hp.write_text(h, encoding='utf-8')
git('diff', '--check')
git('add', '--', product, tests, 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md')
git('commit', '-m', 'Fix governed deployment IO for deep Windows source paths')
head = git('rev-parse', 'HEAD').decode().strip()
tree_id = git('rev-parse', 'HEAD^{tree}').decode().strip()
count = len([x for x in git('ls-tree', '-r', '-z', '--name-only', 'HEAD').split(b'\0') if x])
git('push', 'origin', 'codex/p6-test-deploy-manifest')
remote = git('ls-remote', 'origin', 'refs/heads/codex/p6-test-deploy-manifest').decode().split()[0]
assert remote == head
result = {'head': head, 'tree': tree_id, 'count': count, 'push_verified': True, 'source_proof_sha256': sha((E / 'SOURCE_PROOF.json').read_bytes())}
(E / 'SOURCE_COMMIT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result))
