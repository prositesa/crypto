"""Ordinary adoption of the reviewed three-literal artifact-reference correction."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-phase-join-01a20b61'
O = C / '.cache/integration/p6-phase-join-01a20b61/current-bootstrap-reference-adoption-v1'
PRIOR = 'db9e41f1069d01ceff521371e576b1c3812fd2fa'
INCOMING = 'c5933442f8b356c61652927e8dc1d6df5204de99'
DOCS = {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
ROW = b'- **P6 CURRENT BOOTSTRAP REFERENCES ADOPTED, 2026-11-25:** Ordinary returned c593 source adoption changes only default helper wheel/source pins and fixed cache root to existing verified5f05 artifacts. SAME actual scoped context review85860e4d closes this dependency with zero findings; literal inverse/source guard d54af95b and actual static1 GREEN6ee418ca hold every artifact/source/hash/lock guard. Original build174/MF343 applicability b4f1c399 remains component reuse only, no rebuild or receipt relabel. Current source includes measured f810 full static GREEN0/B180/A141 selection; runtime and native qualification remain pending. HYG/keys11 owner action, Source17 production budgets, PAPER restart/recovery, all exit obligations and final release/deploy remain OPEN.\n\n'


def git(*args):
    return subprocess.run(['git', '-C', str(R), *args], check=True, capture_output=True).stdout


def tree(rev):
    result = {}
    for raw in git('ls-tree', '-r', '-z', rev).split(b'\0'):
        if raw:
            meta, name = raw.split(b'\t', 1)
            if not name.startswith(b'docs/'):
                result[name] = meta
    return result


def verify():
    assert git('rev-parse', 'HEAD').decode().strip() == PRIOR
    assert git('rev-parse', 'MERGE_HEAD').decode().strip() == INCOMING
    assert not git('diff', '--name-only', '--diff-filter=U')
    staged = git('write-tree').decode().strip()
    assert tree(staged) == tree(INCOMING), 'Preserve unexpected non-document delta'
    assert (R / 'docs/HANDOFF.md').read_bytes().startswith(ROW)
    return {'prior': PRIOR, 'incoming': INCOMING, 'staged_tree': staged,
            'all_non_doc_objects_and_modes_exact_reviewed_c593': True,
            'same_scoped_review_sha256': '85860e4da35a17abff45a3796133b8e802f0545482200f9d53d1313f00ab973b',
            'all_source_identity_checks_used_Git_metadata_only': True,
            'runtime_native_phase_release_deploy': False}


def main():
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser()
        parser.add_argument('--repo', required=True)
        parser.add_argument('--head', required=True)
        args = parser.parse_args()
        assert Path(args.repo).resolve() == R.resolve() and args.head == PRIOR
        print(json.dumps(verify()))
        return
    assert not O.exists(), 'Preserve existing adoption evidence'
    assert git('rev-parse', 'HEAD').decode().strip() == PRIOR
    assert git('rev-parse', 'MERGE_HEAD').decode().strip() == INCOMING
    conflicts = git('diff', '--name-only', '--diff-filter=U').decode().splitlines()
    assert set(conflicts) == DOCS, 'Preserve unexpected conflict'
    O.mkdir(parents=True)
    tool = ast.parse((C / '_wf/codex-01a20b61/join_returned_b6_32.py').read_bytes())
    function = next(node for node in tool.body if isinstance(node, ast.FunctionDef) and node.name == 'both')
    namespace = {}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<existing-document-union>', 'exec'), namespace)
    with zipfile.ZipFile(O / 'RAW-DOC-STAGES.zip', 'x', zipfile.ZIP_DEFLATED) as archive:
        for name in conflicts:
            for stage in (1, 2, 3):
                archive.writestr(name + f'.stage{stage}', git('show', f':{stage}:{name}'))
            path = R / name
            raw = path.read_bytes()
            archive.writestr(name + '.conflicted', raw)
            path.write_bytes((ROW if name == 'docs/HANDOFF.md' else b'') + namespace['both'](raw))
    with zipfile.ZipFile(O / 'RAW-DOC-STAGES.zip') as archive:
        assert archive.testzip() is None
    git('add', '--', *sorted(DOCS))
    proof = verify()
    raw = (json.dumps(proof, indent=2, sort_keys=True) + '\n').encode()
    (O / 'SOURCE-GUARD.json').write_bytes(raw)
    files = git('diff', '--cached', '--name-only', '-z').decode().strip('\0').split('\0')
    subprocess.run([sys.executable, '-I', str(C / '_wf/codex-01a20b61/checked_commit.py'),
                    '--repo', str(R), '--expected-head', PRIOR, '--preflight', __file__,
                    '--message', 'Merge reviewed current bootstrap artifact references',
                    '--push', 'HEAD:codex/p6-phase-join-01a20b61', *files], check=True)
    print(json.dumps({'head': git('rev-parse', 'HEAD').decode().strip(),
                      'guard_sha256': hashlib.sha256(raw).hexdigest()}))


if __name__ == '__main__':
    main()
