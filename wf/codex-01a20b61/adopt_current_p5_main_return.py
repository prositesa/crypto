"""Ordinary returned-source adoption; preserve both document streams and exact code."""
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
O = C / '.cache/integration/p6-phase-join-01a20b61/current-p5-main-adoption-v1'
PRIOR = 'd577ed7abdcf6f93e2c6db9241b5083ca5346f77'
INCOMING = '70412c545b71c19cf0272bb61c0d331d5b5034bb'
ROW = b'- **P6 CURRENT P5/MAIN SOURCE ADOPTED, 2026-11-25:** Ordinary join of returned70412c54/CODEf810 into PR217 preserves every non-doc Git object and mode. Original full normal-main static GREEN0:721 files/670 Python, Mypy670/fence0, selected B180/A141; archive dbb4855b/6 verified members. No runtime qualification or phase acceptance. SAME review retains its prior reads; bounded default bootstrap-reference repair c593 is returned separately and will join after review. Protected HYG/keys11 remains UNADOPTED with exact current owner proposal fac9/ba75; P7 R11 B12 is GREEN263 pending explicit shared-file RETURN. Whole B/required A/native/PAPER recovery/default/source17 budgets/final train/release/deploy remain OPEN.\n\n'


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
    staged_tree = git('write-tree').decode().strip()
    assert tree(staged_tree) == tree(INCOMING), 'Preserve unexpected source delta'
    assert (R / 'docs/HANDOFF.md').read_bytes().startswith(ROW)
    return {'prior': PRIOR, 'incoming': INCOMING, 'staged_tree': staged_tree,
            'all_non_doc_Git_objects_and_modes_exact_incoming': True,
            'source_paths': len(tree(INCOMING)), 'ordinary_source_integration_only': True,
            'whole_qualification_native_phase_main_release_deploy': False}


def main():
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser()
        parser.add_argument('--repo', required=True)
        parser.add_argument('--head', required=True)
        args = parser.parse_args()
        assert Path(args.repo).resolve() == R.resolve() and args.head == PRIOR
        print(json.dumps(verify()))
        return
    assert not O.exists(), 'Preserve previous adoption evidence'
    assert git('rev-parse', 'HEAD').decode().strip() == PRIOR
    assert git('rev-parse', 'MERGE_HEAD').decode().strip() == INCOMING
    assert git('diff', '--name-only', '--diff-filter=U').decode().splitlines() == ['docs/HANDOFF.md']
    O.mkdir(parents=True)
    with zipfile.ZipFile(O / 'RAW-HANDOFF-STAGES.zip', 'x', zipfile.ZIP_DEFLATED) as archive:
        for stage in (1, 2, 3):
            archive.writestr(f'HANDOFF.stage{stage}', git('show', f':{stage}:docs/HANDOFF.md'))
    # Reuse the existing documentation union function without running its source-adoption CLI.
    tool = ast.parse((C / '_wf/codex-01a20b61/join_returned_b6_32.py').read_bytes())
    function = next(node for node in tool.body if isinstance(node, ast.FunctionDef) and node.name == 'both')
    namespace = {}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<existing-document-union>', 'exec'), namespace)
    path = R / 'docs/HANDOFF.md'
    original = path.read_bytes()
    (O / 'HANDOFF.conflicted').write_bytes(original)
    path.write_bytes(ROW + namespace['both'](original))
    git('add', '--', 'docs/HANDOFF.md')
    proof = verify()
    proof_raw = (json.dumps(proof, indent=2, sort_keys=True) + '\n').encode()
    (O / 'SOURCE-GUARD.json').write_bytes(proof_raw)
    files = git('diff', '--cached', '--name-only', '-z').decode().strip('\0').split('\0')
    subprocess.run([sys.executable, '-I', str(C / '_wf/codex-01a20b61/checked_commit.py'),
                    '--repo', str(R), '--expected-head', PRIOR, '--preflight', __file__,
                    '--message', 'Merge verified current P5 and main source into Phase 6',
                    '--push', 'HEAD:codex/p6-phase-join-01a20b61', *files], check=True)
    print(json.dumps({'head': git('rev-parse', 'HEAD').decode().strip(),
                      'guard_sha256': hashlib.sha256(proof_raw).hexdigest()}))


if __name__ == '__main__':
    main()
