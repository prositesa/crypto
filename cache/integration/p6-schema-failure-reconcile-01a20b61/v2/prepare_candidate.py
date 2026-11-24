"""Prepare one test-only contract correction, without writing the shared source tree."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-phase-join-01a20b61'
O = Path(__file__).resolve().parent
H = '4c2399027f0b965601146b8a547e6bbeddbb40fd'
P = 'tests/unit/service/test_admin_composition.py'
OLD_NAME = 'test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime'
NEW_NAME = 'test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-C', str(R), *args])


before = git('show', H + ':' + P)
text = before.decode('utf-8')
old_doc = '    """The real integrity observer withdraws this lifetime; direct UID input is policy DATA."""'
new_doc = '    """Schema metadata stays readable; the actual order read detects financial corruption."""'
old = '''            reply = await lifetime.handle(0, _release_command())
            assert type(reply) is RefusedReply
            assert reply.code is RefusalCode.UNAVAILABLE
            assert lifetime._integrity_failed
'''
new = '''            # Release metadata stays readable; it does not claim the financial rows are valid.
            assert type(await lifetime.handle(0, _release_command())) is ReadReply
            assert (lifetime._integrity_failed, lifetime._withdrawn, halted.is_set()) == (
                False,
                False,
                False,
            )
            # The actual order read joins the materialized row to its verified financial audit.
            reply = await lifetime.handle(1002, orders())
            assert type(reply) is RefusedReply
            assert reply.code is RefusalCode.UNAVAILABLE
            assert lifetime._integrity_failed
'''
assert text.count('def ' + OLD_NAME + '(') == text.count(old_doc) == text.count(old) == 1
candidate = text.replace('def ' + OLD_NAME + '(', 'def ' + NEW_NAME + '(', 1)
candidate = candidate.replace(old_doc, new_doc, 1).replace(old, new, 1)
inverse = candidate.replace(new, old, 1).replace(new_doc, old_doc, 1)
inverse = inverse.replace('def ' + NEW_NAME + '(', 'def ' + OLD_NAME + '(', 1)
assert inverse.encode('utf-8') == before

old_tree, new_tree = ast.parse(before), ast.parse(candidate)
old_function = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == OLD_NAME)
new_function = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == NEW_NAME)
old_assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(old_function) if isinstance(n, ast.Assert)]
new_assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(new_function) if isinstance(n, ast.Assert)]
assert all(new_assertions.count(node) >= old_assertions.count(node) for node in old_assertions)
old_other = ast.Module(body=[n for n in old_tree.body if n is not old_function], type_ignores=[])
new_other = ast.Module(body=[n for n in new_tree.body if n is not new_function], type_ignores=[])
assert ast.dump(old_other) == ast.dump(new_other)

path = O / 'source' / P
assert not path.exists()
path.parent.mkdir(parents=True)
path.write_bytes(candidate.encode('utf-8'))
patch = ''.join(difflib.unified_diff(text.splitlines(True), candidate.splitlines(True),
                                  fromfile='a/' + P, tofile='b/' + P)).encode('utf-8')
(O / 'SCHEMA_METADATA_FINANCIAL_READ.patch').write_bytes(patch)

raw_progress = C / '.cache/integration/receipts/P6-DEFAULT-H3-4C23-B-20261124.stdout.txt'
rows = [json.loads(line.split('LINUX-GATE-FAILURE-PROGRESS ', 1)[1])
        for line in raw_progress.read_text(encoding='utf-8', errors='replace').splitlines()
        if line.startswith('LINUX-GATE-FAILURE-PROGRESS ')]
failed = next(row for row in rows if row['id'] == P + '::' + OLD_NAME)
assert failed['fingerprint'] == 'cb87f996842f9b91223fffeaef78c6aec1963c36b2cce10529d099770bbc6e0d'
(O / 'ORIGINAL-FAILURE-PROGRESS.json').write_bytes((json.dumps(failed, sort_keys=True, indent=2) + '\n').encode())

source_paths = (
    'src/trader/sys/service/admin_composition.py',
    'src/trader/sys/service/admin_reads.py',
    'src/trader/store/runtime.py',
    'src/trader/store/reader_thread.py',
    'src/trader/store/writer_thread.py',
    'src/trader/store/repos/admin.py',
    'src/trader/store/repos/base.py',
)
source_pins = {p: sha(git('show', H + ':' + p)) for p in source_paths}
proof = {
    'status': 'CACHE_TEST_ONLY_CONTRACT_CORRECTION_RUNTIME_UNRUN',
    'head': H, 'path': P,
    'before_sha256': sha(before), 'after_sha256': sha(candidate.encode()),
    'patch_sha256': sha(patch),
    'old_test': OLD_NAME, 'new_test': NEW_NAME,
    'whole_module_raw_inverse_exact': True,
    'every_other_definition_AST_held': True,
    'original_assertions': len(old_assertions),
    'all_original_assertion_ASTs_held': True,
    'new_assertions': len(new_assertions) - len(old_assertions),
    'old_failure': failed,
    'unchanged_production_source_pins': source_pins,
    'cause': 'The fixture corrupts an order materialization but asks metadata-only release.schemas to perform a financial integrity replay. SchemaReads reads actual schema facts; actual orders.list verifies row effect_hash against its audit and notifies this same lifetime.',
    'repair': 'Keep the explicit market-schema/absent-Safety native lifecycle setup. Assert schema metadata remains readable without financial claims; then request actual orders.list and retain every original withdrawal/halted/schema-close/owner-open assertion.',
    'forbidden_changes_absent': ['production Store/Admin/Safety/financial changes', 'new audit replay on schema reads', 'own-Code/DATA authority/census fence', 'native or phase acceptance'],
    'runtime': 'UNRUN; Root current full B remains sole active job, later failed-subset run needs Root grant',
}
(O / 'SOURCE-PROOF.json').write_bytes((json.dumps(proof, sort_keys=True, indent=2) + '\n').encode())
print(json.dumps({k: proof[k] for k in ('status', 'before_sha256', 'after_sha256', 'patch_sha256', 'original_assertions', 'new_assertions')}))
