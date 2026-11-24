"""Byte-bind the CACHE-only proposal; never execute/import product code."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-scaffold-reconcile-01a20b61'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/portal-single-owner-v2'
H = '094bb59116130a7d53c606bc67415e689aac84be'
P = 'scripts/linux_default_ca_control.py'
sha = lambda b: hashlib.sha256(b).hexdigest()
assert subprocess.check_output(['git', '-C', str(R), 'rev-parse', 'HEAD']).decode().strip() == H
assert not subprocess.check_output(['git', '-C', str(R), 'status', '--porcelain', '--untracked-files=no']).strip()
before = (O / 'before.py').read_bytes()
after = (O / 'source' / P).read_bytes()
assert before == subprocess.check_output(['git', '-C', str(R), 'show', H + ':' + P])
t, u = ast.parse(before), ast.parse(after)
owner = next(node for node in t.body if isinstance(node, ast.ClassDef) and node.name == 'NativeDefaultLayout')
create = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == 'create')
loop = next(node for node in create.body if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple) and [getattr(name, 'id', None) for name in node.target.elts] == ['name', 'source_name'])
assert isinstance(loop.iter, ast.Tuple)
assert ast.literal_eval(loop.iter) == (('portal_tls.py', 'deploy/router/portal_tls.py'), ('native_default_ca.py', 'scripts/native_default_ca.py'))
loop.iter.elts = loop.iter.elts[1:]
assert ast.dump(t) == ast.dump(u)
guard = {'source_head': H, 'tracked_source_clean': True, 'tracked_fifth_or_sixth_path_writes': False, 'entire_module_AST_matches_after_deleting_exact_redundant_portal_tuple': True, 'native_default_ca_extra_held': True, 'all_remaining_functions_guards_deadlines_AST_held': True, 'library_table_source_head': H, 'product_tests_DIAG_Docker_native_SSH_or_product_imports_executed': False, 'same_integrated_review_status': 'PENDING_ACTUAL_ADOPTION_ROOT_ASSIGNMENT_ONLY', 'full_phase_or_Root_authority_acceptance': False, 'start_sync_42032': {'exit': 1, 'result': 'LOCK_HELD_PRESERVED'}, 'prior_finish_sync_33215': {'exit': 1, 'result': 'LOCK_HELD_PRESERVED'}}
(O / 'SOURCE-GUARD.json').write_bytes((json.dumps(guard, indent=2, sort_keys=True) + '\n').encode())
members = ['PROPOSAL.json', 'SOURCE-GUARD.json', 'PORTAL_SINGLE_OWNER.patch', 'before.py', 'RUFF.json', 'MYPY.json', 'source/' + P, 'source/tests/unit/scaffold/test_default_ca_library_copy.py']
manifest = {'format': 'p6-scaffold-portal-single-owner-cache-v2', 'source_head': H, 'files': {name: {'sha256': sha((O / name).read_bytes()), 'size': (O / name).stat().st_size} for name in members}, 'adoption': 'Fifth path only after Root claim+sync+grant; optional sixth test path requires explicit separate scope', 'runtime': 'UNRUN'}
(O / 'MANIFEST.json').write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode())
with zipfile.ZipFile(O / 'PROPOSAL.zip', 'w', compression=zipfile.ZIP_DEFLATED) as z:
    for name in [*members, 'MANIFEST.json']:
        z.write(O / name, name)
with zipfile.ZipFile(O / 'PROPOSAL.zip') as z:
    assert z.testzip() is None
    assert len(z.namelist()) == 9
    for name in z.namelist():
        assert z.read(name) == (O / name).read_bytes()
result = {'manifest_sha256': sha((O / 'MANIFEST.json').read_bytes()), 'source_guard_sha256': sha((O / 'SOURCE-GUARD.json').read_bytes()), 'zip_sha256': sha((O / 'PROPOSAL.zip').read_bytes()), 'zip_members': 9, 'zip_CRC_and_every_member_bytes_verified': True, 'tracked_source_writes': False, 'runtime': 'UNRUN'}
(O / 'PACKAGE-PROOF.json').write_bytes((json.dumps(result, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(result))
