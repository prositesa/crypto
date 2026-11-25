"""Reuse verified public artifact bytes by exact immutable Git identities only."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
W = C / '.claude/worktrees/p6-p5-final-union-01a20b61'
O = Path(__file__).resolve().parent
A = O / 'applicability-f810'
HEAD = 'f810e5d87ca8e3f14d69872876eb8dbadb3a2df3'
TREE = '4e41cf716720fcd1f2b01ff0cac50dee145a792e'


def git(*args):
    return subprocess.run(['git', '-C', str(W), *args], check=True, capture_output=True).stdout


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write(name, value):
    raw = (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()
    with (A / name).open('xb') as stream:
        stream.write(raw)
    return digest(raw)


def main():
    assert not A.exists(), 'Preserve existing evidence'
    assert git('rev-parse', 'HEAD').decode().strip() == HEAD
    assert git('rev-parse', 'HEAD^{tree}').decode().strip() == TREE
    assert not git('status', '--porcelain=v1', '--untracked-files=all')
    raw_pins = (O / 'applicability-17bf/CURRENT-BUILD-174-PINS.json').read_bytes()
    assert digest(raw_pins) == '859bbfb657bd68e8b4b8284a07885c618e8719abc7a3ffb58f722c701f3c6d1e'
    verified = json.loads(raw_pins)['selected']
    raw_inventory = (O / 'source-input-inventory.json').read_bytes()
    assert digest(raw_inventory) == 'cebe8654790178f311be595fc49dde23bc784f6e0528b0795b120fd145348c2c'
    inventory = json.loads(raw_inventory)
    assert len(verified) == len(inventory['build_selected']) == 174
    assert verified == inventory['build_selected']
    # Metadata only: no source blob or bootstrap TOML contents are read here.
    current = {}
    for row in git('ls-tree', '-r', '--full-tree', '-z', HEAD).split(b'\0'):
        if row:
            meta, path = row.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split()
            current[path.decode('utf-8')] = (mode, kind, oid)
    def changes(pins):
        return {name: {'expected': [pin['mode'], 'blob', pin['git_blob']],
                       'current': current.get(name)}
                for name, pin in pins.items()
                if current.get(name) != (pin['mode'], 'blob', pin['git_blob'])}
    build_changes = changes(verified)
    provenance_changes = changes(inventory['selected'])
    closure = json.loads((O / 'manifest-closure-proof.json').read_bytes())
    closure_changes = sorted(set(closure['closure']) & set(provenance_changes))
    A.mkdir()
    if build_changes or closure_changes:
        proof = {'status': 'ARTIFACT_REUSE_UNPROVEN_INPUT_CHANGED', 'head': HEAD,
                 'build_changes': build_changes, 'manifest_closure_changes': closure_changes,
                 'no_build_or_native_started': True}
        write('REFUSAL.json', proof)
        raise RuntimeError('Changed artifact inputs; evidence preserved')
    assert len(closure['closure']) == 343 and closure['file_rows'] == 342
    assert git('rev-parse', 'HEAD').decode().strip() == HEAD
    assert not git('status', '--porcelain=v1', '--untracked-files=all')
    proof = {'status': 'BUILD174_AND_MANIFEST343_EXACT_F810_METADATA_REUSE_ONLY',
             'source_head': HEAD, 'source_tree': TREE,
             'original_build_source': inventory['head'],
             'matched_previously_SHA256_verified_git_objects': 174,
             'package170_and_builder_lock_manifest_held': True,
             'original_manifest_closure343_held': True,
             'full348_provenance_changes': provenance_changes,
             'wheel_sha256': '67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647',
             'original_receipt_not_relabelled': True, 'distribution_calls': 0,
             'source_blob_or_bootstrap_toml_content_reads': 0,
             'product_import_tests_Docker_SSH_native_release_deploy': 0,
             'native_courier_and_whole_closure': 'OPEN', 'source_clean_unchanged': True}
    proof_sha = write('APPLICABILITY.json', proof)
    with zipfile.ZipFile(A / 'APPLICABILITY-F810.zip', 'x', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('APPLICABILITY.json', (A / 'APPLICABILITY.json').read_bytes())
    with zipfile.ZipFile(A / 'APPLICABILITY-F810.zip') as archive:
        assert archive.testzip() is None and archive.namelist() == ['APPLICABILITY.json']
        assert archive.read('APPLICABILITY.json') == (A / 'APPLICABILITY.json').read_bytes()
    archive_sha = digest((A / 'APPLICABILITY-F810.zip').read_bytes())
    write('ARCHIVE.json', {'sha256': archive_sha, 'members': 1, 'CRC_bytes_verified': True})
    print(json.dumps({'status': proof['status'], 'proof_sha256': proof_sha,
                      'archive_sha256': archive_sha,
                      'full348_changed_names': sorted(provenance_changes)}))


if __name__ == '__main__':
    main()
