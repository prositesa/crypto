"""Root-authorized doc-only ordinary carrier join; preserve everything before first mutation."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
WP = R / '.claude/worktrees/p6-portal-core-ipc'
WH = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-doc-carrier-194-195-v1'
assert not E.exists()
E.mkdir()
MAIN = 'b2af3ff87de14566a87128d914b9a77aefd6b35a'
REFERENCE_MAIN = '756dd08c6bfcb93578c7469053a86b55d64f2dfa'
PORTAL_HEAD = '94e6bcb54421a9e720f9e3d3863fec1cd3ecb44e'
HTTP_HEAD = 'eedd226091e307f01ac47713afe1e9f21b06a004'
PROTECTED = 'deploy/router/bootstrap.toml'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_MERGE_AUTOEDIT='no')


def put(path, value):
    assert not path.exists()
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def run(name, command, root=R, allowed=(0,)):
    with (E / (name + '.stdout.log')).open('xb') as out, (E / (name + '.stderr.log')).open('xb') as err:
        p = subprocess.Popen(command, cwd=root, env=env, stdout=out, stderr=err)
        put(E / (name + '.PROCESS.json'), {'command': command, 'cwd': str(root), 'pid': p.pid, 'workflow_pid': os.getpid()})
        code = p.wait()
    raw = (E / (name + '.stdout.log')).read_bytes()
    put(E / (name + '.RESULT.json'), {'exit': code, 'stdout_sha256': sha(raw), 'stderr_sha256': sha((E / (name + '.stderr.log')).read_bytes())})
    assert code in allowed, (name, code)
    return code, raw


def git(name, *args, root=R, allowed=(0,)):
    return run(name, ['git', '-c', 'core.fsmonitor=false', *args], root, allowed)


def parse(raw):
    rows = {}
    for row in raw.split(b'\0'):
        if row:
            fields, name = row.split(b'\t', 1)
            mode, kind, oid = fields.decode('ascii').split()
            rows[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return rows


def document(name):
    return name.startswith('docs/') or name.endswith(('.md', '.rst'))


try:
    # All target heads were observed read-only once before this script; use that immutable main.
    trees = {}
    for label, head in [('main', MAIN), ('reference-main', REFERENCE_MAIN), ('portal', PORTAL_HEAD), ('http', HTTP_HEAD)]:
        trees[label] = parse(git('tree-' + label, 'ls-tree', '-r', '-z', head)[1])
    delta_main = {name: {'before': trees['reference-main'].get(name), 'after': trees['main'].get(name)}
                  for name in sorted(set(trees['reference-main']) | set(trees['main'])) if trees['reference-main'].get(name) != trees['main'].get(name)}
    assert not [name for name in delta_main if not document(name)], delta_main
    for name in ['docs/spec/master-prompt.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/dev-error-protection.md']:
        assert trees['main'][name] == trees['reference-main'][name]
    pf = json.loads((B / 'portal-runtime-next-v1/portal-normal64-v1/PREFLIGHT.json').read_bytes())
    effective = pf['effective6_pins']
    source45 = pf['source45_qualified_pins']
    source7 = json.loads((B / 'portal-http-runtime-next-v1/role-data-fixture-preservation-v1/RESULT.json').read_bytes())['source7']
    http_pins = dict(source45)
    http_pins.update(source7)
    docs = ['AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md',
            'docs/spec/master-prompt.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/dev-error-protection.md', 'docs/evidence/phase-5/report.md']
    snapshots = {}
    for label, root, head, branch, pins in [('portal', WP, PORTAL_HEAD, 'codex/p6-portal-core-ipc', source45),
                                          ('http', WH, HTTP_HEAD, 'codex/p6-portal-http-runtime', http_pins)]:
        assert git(label + '-head', 'rev-parse', 'HEAD', root=root)[1].decode().strip() == head
        assert git(label + '-branch', 'branch', '--show-current', root=root)[1].decode().strip() == branch
        assert not git(label + '-status', 'status', '--porcelain', root=root)[1].strip()
        assert not git(label + '-index', 'diff', '--cached', '--name-only', root=root)[1].strip()
        assert PROTECTED not in pins
        rawpins = {}
        for name, expected in pins.items():
            raw = (root / name).read_bytes()
            assert sha(raw) == expected, name
            target = E / 'BEFORE' / label / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            rawpins[name] = sha(raw)
        for name in docs:
            if name not in trees[label]:
                continue
            raw = (root / name).read_bytes()
            target = E / 'BEFORE' / label / name
            target.parent.mkdir(parents=True, exist_ok=True)
            assert not target.exists()
            target.write_bytes(raw)
        observed = {name: sha(((R if name.startswith('.cache/') else root) / name).read_bytes()) for name in effective}
        assert observed == effective
        snapshots[label] = {'head': head, 'tree_count': len(trees[label]), 'non_document_tree': {name: row for name, row in trees[label].items() if not document(name)},
                            'named_pins': rawpins, 'effective6': observed}
    for name in docs:
        if name in trees['main']:
            raw = git('main-blob-' + name.replace('/', '_'), 'show', MAIN + ':' + name)[1]
            target = E / 'BEFORE/main' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    put(E / 'PREFLIGHT.json', {'utc': datetime.now(timezone.utc).isoformat(), 'selected_main': MAIN, 'previous_root_main': REFERENCE_MAIN,
                              'selected_main_delta': delta_main, 'main_no_product_or_authority_delta': True,
                              'portal_before': snapshots['portal'], 'http_before': snapshots['http'],
                              'source7_before': source7, 'protected_access': 'metadata name/mode/OID only; no stat/read/hash',
                              'Root_authorized': 'ordinary MAIN→194 then194→195 docs only; no PR merge/main edit/source/test/native/autoMerge'})
    code, _ = git('portal-ordinary-merge-start', 'merge', '--no-ff', '--no-commit', MAIN, root=WP, allowed=(0, 1))
    unmerged = git('portal-unmerged-index', 'ls-files', '-u', '-z', root=WP)[1]
    paths = sorted({row.split(b'\t', 1)[1].decode('utf-8') for row in unmerged.split(b'\0') if row})
    assert set(paths) <= {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}, paths
    for name in paths:
        for stage in (1, 2, 3):
            raw = git('portal-conflict-' + str(stage) + '-' + name.replace('/', '_'), 'show', ':' + str(stage) + ':' + name, root=WP)[1]
            target = E / 'CONFLICTS/portal' / (str(stage) + '/' + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        raw = (WP / name).read_bytes()
        target = E / 'CONFLICTS/portal/worktree' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    put(E / 'PORTAL_MERGE_PENDING.json', {'ordinary_merge_exit': code, 'unmerged_docs': paths, 'source_before_preserved': True,
                                       'next': 'Resolve preserved documentation only, verify full non-document blob identity and owned HF status, then ordinary merge commit/push; no tests.'})
    print(json.dumps({'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()), 'selected_main': MAIN,
                      'main_delta_paths': list(delta_main), 'portal_unmerged': paths, 'status': 'ORDINARY_MERGE_PENDING_DOC_RESOLUTION'}))
except BaseException as error:
    put(E / 'FAILURE.json', {'type': type(error).__name__, 'message': str(error), 'status': 'STOP_DEPENDENTS_PRESERVE_PENDING_STATE_NO_RESET_REBASE_OR_FORCE'})
    raise
