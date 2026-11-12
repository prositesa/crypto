from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-operating-recovery'
N = Path('\\\\?\\' + str(R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/eae-supplier-integration-20261112'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
EAE = 'eae54604ba0a76d98cd2897780d19307d8a01311'
S9 = '24abad459'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
DOCS = {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

def tree(ref):
    rows = {}
    for record in git('ls-tree', '-r', '-z', ref).split(b'\0'):
        if not record:
            continue
        info, name = record.split(b'\t')
        mode, kind, oid = info.decode('ascii').split()
        assert kind == 'blob'
        rows[name.decode('utf-8')] = {'mode': mode, 'git_oid': oid}
    return rows

assert not git('ls-files', '-u')
index = {}
for record in git('ls-files', '-s', '-z').split(b'\0'):
    if not record:
        continue
    info, name = record.split(b'\t')
    mode, oid, stage = info.decode('ascii').split()
    assert stage == '0'
    index[name.decode('utf-8')] = {'mode': mode, 'git_oid': oid}
base = git('merge-base', S9, EAE).decode('ascii').strip()
old, supplier, ancestor = tree(S9), tree(EAE), tree(base)
supplier_changed = {name for name in supplier if supplier[name] != ancestor.get(name)}
own_changed = {name for name in old if old[name] != ancestor.get(name)}
assert supplier_changed & own_changed <= DOCS
assert set(index) == set(old) | set(supplier)
supplier_exact = sorted(supplier_changed - DOCS)
own_exact = sorted(own_changed - DOCS)
assert all(index[name] == supplier[name] for name in supplier_exact)
assert all(index[name] == old[name] for name in own_exact)
assert all(index[name] == old[name] for name in index if name not in supplier_changed | DOCS)
assert index[PROTECTED]['git_oid'] == OID
extra = ['src/trader/store/repos/paper_risk.py', 'src/trader/sys/service/paper_order_records.py']
assert all(index[name] == old[name] == supplier[name] for name in extra)
assert index['tests/unit/service/test_native_paper_operating_recovery.py'] == old['tests/unit/service/test_native_paper_operating_recovery.py']

physical = {}
for name, metadata in sorted(index.items()):
    if name == PROTECTED:
        # No Path construction/stat/read/hash for this literal protected NAME.
        continue
    assert '..' not in name.split('/') and not name.startswith(('/', '\\'))
    path = W / name
    assert stat.S_ISREG(path.lstat().st_mode), name
    raw = path.read_bytes()
    assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == metadata['git_oid'], name
    physical[name] = {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
assert len(index) == 2566 and len(physical) == 2565
manifest = {'index': index, 'public': physical, 'protected': {'name': PROTECTED, 'mode': index[PROTECTED]['mode'], 'git_oid': OID, 'physical': 'UNREAD_UNQUALIFIED'}}
(N / 'PUBLIC_MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')

compile_paths = sorted((supplier_changed | own_changed) - DOCS)
for name in compile_paths:
    if name.endswith('.py'):
        ast.parse((W / name).read_text(encoding='utf-8'), filename=name)

proof = {
    'status': 'ORDINARY_UNION_SOURCE_PROVEN_CURRENT_PG_AND_RUNTIME_PENDING',
    'source_parent': git('rev-parse', S9).decode('ascii').strip(),
    'supplier_parent': EAE,
    'merge_base': base,
    'supplier_non_document_blobs_exact': {name: index[name] for name in supplier_exact},
    'own_non_document_blobs_exact': {name: index[name] for name in own_exact},
    'all_other_modes_oids_held': True,
    'claude_extra_lease_unchanged': {name: index[name] for name in extra},
    'original_38_plus_new_2_test_file_exact': index['tests/unit/service/test_native_paper_operating_recovery.py'],
    'public_physical_match_index': len(physical),
    'git_metadata': len(index),
    'protected': manifest['protected'],
    'public_manifest_sha256': hashlib.sha256((N / 'PUBLIC_MANIFEST.json').read_bytes()).hexdigest(),
    'changed_python_AST_parsed': [name for name in compile_paths if name.endswith('.py')],
    'review_reuse': 'eae original104a + snapshot integration3d9/currentPG0 source-bound only; S9 original59b/38 native local29+9 retained',
    'current_changed_inputs': 'Domain parent/market_source clone completion, Admin/Risk quality producers, candle contract value-role witnesses, original PAGE observers and contract/quality tests, qualified local snapshot refusal. These supplier inputs now coexist with S9 operating Source/runtime/prepared/recovery/Store declarations and new cancellation/O2 controls.',
    'runtime': 'No author tests, PG, gates or native dispatch; Root current qualification and first new controls required. No integrated runtime/financial/phase acceptance.',
}
(N / 'INTEGRATION_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'supplier_files': len(supplier_exact), 'own_files': len(own_exact), 'public': len(physical), 'metadata': len(index), 'proof_sha256': hashlib.sha256((N / 'INTEGRATION_PROOF.json').read_bytes()).hexdigest()}, indent=2))
