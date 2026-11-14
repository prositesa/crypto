"""Checked ordinary docs-only merge commit/push; no runtime or source operations."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-doc-carrier-194-195-v1'
PF = json.loads((E / 'PREFLIGHT.json').read_bytes())
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_MERGE_AUTOEDIT='no')
LABEL = sys.argv[1]
assert LABEL in ('portal', 'http')
ROOT = R / ('.claude/worktrees/p6-portal-core-ipc' if LABEL == 'portal' else '.claude/worktrees/p6-portal-http-runtime')
BRANCH = 'codex/p6-portal-core-ipc' if LABEL == 'portal' else 'codex/p6-portal-http-runtime'
BEFORE = PF[LABEL + '_before']
OTHER = PF['selected_main'] if LABEL == 'portal' else json.loads((E / 'PORTAL_COMMITTED_RESULT.json').read_bytes())['head']
ALLOWED = {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-5/report.md'}
PROTECTED = 'deploy/router/bootstrap.toml'


def put(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))


def run(suffix, args, allowed=(0,)):
    label = LABEL + '-final-' + suffix
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        proc = subprocess.Popen(args, cwd=ROOT, env=ENV, stdout=out, stderr=err)
        put(E / (label + '.PROCESS.json'), {'command': args, 'cwd': str(ROOT), 'pid': proc.pid, 'workflow_pid': os.getpid()})
        code = proc.wait()
    raw = (E / (label + '.stdout.log')).read_bytes()
    put(E / (label + '.RESULT.json'), {'exit': code, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA((E / (label + '.stderr.log')).read_bytes())})
    assert code in allowed, (label, code)
    return raw


def git(suffix, *args):
    return run(suffix, ['git', '-c', 'core.fsmonitor=false', *args])


def parse_tree(raw):
    result = {}
    for row in raw.split(b'\0'):
        if row:
            meta, name = row.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split()
            result[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return result


def isdoc(name):
    return name.startswith('docs/') or name.endswith(('.md', '.rst'))


def source_check():
    assert PROTECTED not in BEFORE['named_pins']
    actual = {name: SHA((ROOT / name).read_bytes()) for name in BEFORE['named_pins']}
    assert actual == BEFORE['named_pins'], 'named source/input pins changed'
    effective = {name: SHA(((R if name.startswith('.cache/') else ROOT) / name).read_bytes()) for name in BEFORE['effective6']}
    assert effective == BEFORE['effective6'], 'effective authority changed'
    for name in ['docs/spec/master-prompt.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/dev-error-protection.md']:
        assert (ROOT / name).read_bytes() == (E / 'BEFORE' / LABEL / name).read_bytes(), name
    return actual, effective


try:
    assert git('head-before', 'rev-parse', 'HEAD').decode().strip() == BEFORE['head']
    assert git('merge-head', 'rev-parse', 'MERGE_HEAD').decode().strip() == OTHER
    assert git('branch', 'branch', '--show-current').decode().strip() == BRANCH
    named, effective = source_check()
    paths = {row[3:].decode('utf-8') for row in git('status-before', 'status', '--porcelain=v1', '-z').split(b'\0') if row}
    assert paths <= ALLOWED and 'docs/HANDOFF.md' in paths, paths
    for name in paths:
        raw = (ROOT / name).read_bytes()
        assert b'\r' not in raw, name
        assert not any(token in raw for token in [b'<<<<<<< ', b'=======\n', b'>>>>>>> ']), name
    assert (ROOT / 'docs/evidence/phase-5/report.md').read_bytes() == (E / 'BEFORE/main/docs/evidence/phase-5/report.md').read_bytes()
    git('stage-docs', 'add', '--', *sorted(paths))
    assert not git('remaining-unmerged', 'ls-files', '-u', '-z')
    staged = {x.decode('utf-8') for x in git('staged-paths', 'diff', '--cached', '--name-only', '-z', 'HEAD').split(b'\0') if x}
    assert staged <= ALLOWED and staged == paths, (staged, paths)
    candidate = git('candidate-tree', 'write-tree').decode().strip()
    allrows = parse_tree(git('candidate-tree-metadata', 'ls-tree', '-r', '-z', candidate))
    nondoc = {name: row for name, row in allrows.items() if not isdoc(name)}
    assert nondoc == BEFORE['non_document_tree'], 'complete non-document tree changed'
    base = parse_tree(git('old-tree-metadata', 'ls-tree', '-r', '-z', BEFORE['head']))
    changed = {name: {'before': base.get(name), 'after': allrows.get(name)} for name in sorted(set(base) | set(allrows)) if base.get(name) != allrows.get(name)}
    assert set(changed) == staged
    authority = {name: SHA((ROOT / name).read_bytes()) for name in ['docs/spec/master-prompt.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/dev-error-protection.md']}
    proof = {'utc': datetime.now(timezone.utc).isoformat(), 'status': 'DOC_CARRIER_EXACT_SOURCE_NO_RUNTIME_REPLAY',
             'parents': [BEFORE['head'], OTHER], 'candidate_tree': candidate, 'actual_tracked_count': len(allrows),
             'before_tracked_count': BEFORE['tree_count'], 'complete_non_document_names_modes_oids_before_after_exact': True,
             'complete_non_document_tree': nondoc, 'document_delta': changed, 'named_source_input_pins': named,
             'effective6': effective, 'authority_docs': authority, 'phase5_report_latest_main_exact': True,
             'source7': PF['source7_before'] if LABEL == 'http' else None,
             'protected_access': 'name/mode/kind/OID metadata only; no stat/read/hash',
             'original_receipt_identity': 'Portal A/B remain on 0ab/2539; HTTP1+73 remain on0e5f/2542; no retag, replay or automatic acceptance transfer',
             'no_tests_pg_normal66_native_pr_merge_or_main_edit': True}
    put(E / (LABEL.upper() + '_DOC_IDENTITY_BEFORE_COMMIT.json'), proof)
    message = ('Merge current Main documentation into Portal Core carrier\n\n' if LABEL == 'portal' else 'Merge refreshed Portal documentation into HTTP carrier\n\n')
    message += 'Preserve both lesson sets and current canonical HANDOFF. All product blobs, named inputs and effective authority remain exact; retain original gate source identities.\n'
    msgpath = E / (LABEL + '-merge-message.txt')
    assert not msgpath.exists()
    msgpath.write_bytes(message.encode('utf-8'))
    git('commit', 'commit', '--file', str(msgpath))
    head = git('head-after', 'rev-parse', 'HEAD').decode().strip()
    actual_tree = git('tree-after', 'rev-parse', 'HEAD^{tree}').decode().strip()
    assert actual_tree == candidate
    parents = git('parents-after', 'show', '-s', '--format=%P', 'HEAD').decode().split()
    assert parents == [BEFORE['head'], OTHER], parents
    assert source_check() == (named, effective)
    assert not git('status-after-commit', 'status', '--porcelain=v1', '-z')
    git('push', 'push', 'origin', 'HEAD:refs/heads/' + BRANCH)
    remote = git('remote-verify', 'ls-remote', '--heads', 'origin', 'refs/heads/' + BRANCH).decode().split()
    assert remote == [head, 'refs/heads/' + BRANCH], remote
    assert not git('status-after-push', 'status', '--porcelain=v1', '-z')
    result = {'status': 'ORDINARY_DOC_MERGE_PUSHED_REMOTE_VERIFIED_CLEAN', 'head': head, 'tree': candidate,
              'count': len(allrows), 'parents': parents, 'source_pins': named, 'source7': PF['source7_before'] if LABEL == 'http' else None,
              'identity_proof_sha256': SHA((E / (LABEL.upper() + '_DOC_IDENTITY_BEFORE_COMMIT.json')).read_bytes()),
              'changed_documents': sorted(changed), 'runtime_or_gate_credit': False,
              'lease': 'retained by gate orchestrator until explicit both-tree clean release'}
    put(E / (LABEL.upper() + '_COMMITTED_RESULT.json'), result)
    print(json.dumps({k: result[k] for k in ['status', 'head', 'tree', 'count', 'parents', 'identity_proof_sha256', 'changed_documents']}))
except BaseException as exc:
    put(E / (LABEL.upper() + '_FINALIZE_FAILURE.json'), {'type': type(exc).__name__, 'message': str(exc), 'dependent_actions_stopped': True})
    raise
