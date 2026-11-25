"""Adopt one returned test expectation, retaining all current production objects."""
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
O = C / '.cache/integration/p6-phase-join-01a20b61/current-r11-reader-adoption-v1'
PRIOR = 'b5468c58f74320b3dc783ea0b87954c84f479781'
INCOMING = '545a809099f421c4051b9385b1c6bdb32b3a41ab'
BASE = '18f92bba19c5e41ef5e85a999b8754b4837258db'
TEST = 'tests/unit/brain/test_admin_accounts.py'
DOCS = {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
ROW = b'- **P6 R11 HEALTH-READER TEST RETURN ADOPTED, 2026-11-25:** Ordinary returned545a/CODE23d09 changes only the expected V2 reader set to include existing health.py. Exact test8c7 and208 other assertions held; current production and every other non-doc object/mode remain priorb546. Original P7 frozen B12 qualifies263PASS/zero skips/A[] at23d09/base18f9, archive83ca2b74; retained original B19 remains RED501/1. This current-context adoption does not relabel that receipt or replace whole current B180/A141. Bootstrap repair bounded original pre-gate onb546/base db9 is GREEN0, selects architecture/A[]; known HYG source-owner action remains open, no known-bad architecture replay. SAME scoped c593 review85860e4d/build174 proofb4f1 remain at unchanged inputs. Whole native/default/PAPER recovery/Source17 production budgets/all exits/final train/release/deploy remain OPEN.\n\n'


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
    before, incoming = tree(PRIOR), tree(INCOMING)
    expected = dict(before)
    expected[TEST.encode()] = incoming[TEST.encode()]
    staged = git('write-tree').decode().strip()
    assert tree(staged) == expected, 'Preserve unexpected production or test delta'
    assert before[TEST.encode()] == tree(BASE)[TEST.encode()]
    assert hashlib.sha256((R / TEST).read_bytes()).hexdigest() == '8c7a65f7b805a5898f0de61213848d92e09610183252270cbafa6f4e15ca8c4f'
    assert (R / 'docs/HANDOFF.md').read_bytes().startswith(ROW)
    return {'prior': PRIOR, 'incoming': INCOMING, 'staged_tree': staged,
            'only_non_doc_delta': TEST, 'all_current_production_and_other_objects_modes_held': True,
            'all_identity_comparisons_use_Git_metadata_except_approved_test_hash': True,
            'qualified_receipt_keeps_original_source_23d09': True,
            'whole_phase_native_release_deploy': False}


def main():
    if len(sys.argv) > 1:
        p = argparse.ArgumentParser()
        p.add_argument('--repo', required=True)
        p.add_argument('--head', required=True)
        args = p.parse_args()
        assert Path(args.repo).resolve() == R.resolve() and args.head == PRIOR
        print(json.dumps(verify()))
        return
    assert not O.exists(), 'Preserve existing adoption evidence'
    assert git('rev-parse', 'HEAD').decode().strip() == PRIOR
    assert git('rev-parse', 'MERGE_HEAD').decode().strip() == INCOMING
    conflicts = git('diff', '--name-only', '--diff-filter=U').decode().splitlines()
    assert set(conflicts) == DOCS
    incoming_delta = set(git('diff', '--name-only', BASE, INCOMING).decode().splitlines())
    assert incoming_delta - DOCS == {TEST}
    O.mkdir(parents=True)
    tool = ast.parse((C / '_wf/codex-01a20b61/join_returned_b6_32.py').read_bytes())
    function = next(n for n in tool.body if isinstance(n, ast.FunctionDef) and n.name == 'both')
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
    proposal = (C / '.cache/integration/p6-p5-final-integration-01a20b61/actual-v1/BOOTSTRAP-GUARD-HF-LEDGER-PROPOSAL.md').read_text(encoding='utf-8')
    hf, rest = proposal.split('Measured lesson:\n\n', 1)
    lesson, ledger = rest.split('Ledger line:\n\n', 1)
    hf = hf.removeprefix("HF row for Root's next source/result commit:\n\n").strip()
    for name, text in [('docs/HANDOFF.md', '\n' + hf + '\n'),
                       ('docs/spec/lessons.md', '\n\n2026-11-25: protected bootstrap names before workflow hash reads.\n\n' + lesson.strip() + '\n'),
                       ('docs/spec/mistakes-ledger.md', '\n\n' + ledger.strip() + '\n')]:
        with (R / name).open('a', encoding='utf-8', newline='') as stream:
            stream.write(text)
    git('add', '--', *sorted(DOCS))
    proof = verify()
    raw = (json.dumps(proof, indent=2, sort_keys=True) + '\n').encode()
    (O / 'SOURCE-GUARD.json').write_bytes(raw)
    files = git('diff', '--cached', '--name-only', '-z').decode().strip('\0').split('\0')
    subprocess.run([sys.executable, '-I', str(C / '_wf/codex-01a20b61/checked_commit.py'),
                    '--repo', str(R), '--expected-head', PRIOR, '--preflight', __file__,
                    '--message', 'Merge qualified R11 health reader expectation and workflow correction record',
                    '--push', 'HEAD:codex/p6-phase-join-01a20b61', *files], check=True)
    print(json.dumps({'head': git('rev-parse', 'HEAD').decode().strip(),
                      'guard_sha256': hashlib.sha256(raw).hexdigest()}))


if __name__ == '__main__':
    main()
