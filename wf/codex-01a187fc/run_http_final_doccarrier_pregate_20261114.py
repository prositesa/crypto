"""Root-released exact-head original PG; no runtime fall-through or source edits."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-http-runtime-next-v1'
E = Q / 'final-doccarrier-run-control-v1'
P = Q / 'final-doccarrier-pregate-v1'
H = 'eac16910fcc11937737b91b04b05c3be77bc7161'
T = '02de727b1d2d6037ed7565a31139b5a19edb4be9'
F = R / '.claude/worktrees/p6-http-final-doccarrier-pg'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert not E.exists() and not P.exists() and not F.exists()
E.mkdir()


def put(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


def call(label, args, root=R):
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        proc = subprocess.Popen(args, cwd=root, env=ENV, stdout=out, stderr=err)
        put(E / (label + '.PROCESS.json'), {'command': args, 'cwd': str(root), 'pid': proc.pid, 'workflow_pid': os.getpid()})
        print('HTTP_FINAL_DOC_PG_PROCESS', label, proc.pid, flush=True)
        code = proc.wait()
    raw = (E / (label + '.stdout.log')).read_bytes()
    put(E / (label + '.EXIT.json'), {'exit': code, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA((E / (label + '.stderr.log')).read_bytes())})
    assert code == 0, (label, code)
    return raw


def git(label, *args, root=W):
    return call(label, ['git', '-c', 'core.fsmonitor=false', *args], root)


def parse(raw):
    answer = {}
    for row in raw.split(b'\0'):
        if row:
            meta, name = row.split(b'\t', 1)
            mode, kind, oid = meta.decode().split()
            answer[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return answer


try:
    releasepath = B / 'root-doc-carrier-194-195-v1/CLEAN_RELEASE.json'
    assert SHA(releasepath.read_bytes()) == '0189e8fa83b67cf779922a986dc3f173c4171920f5b0a2e60feedb665c602a7a'
    release = json.loads(releasepath.read_bytes())
    pf = json.loads((releasepath.parent / 'PREFLIGHT.json').read_bytes())
    before = pf['http_before']
    assert release['results']['http']['head'] == H and release['results']['http']['tree'] == T and release['results']['http']['count'] == 2542
    assert git('head', 'rev-parse', 'HEAD').decode().strip() == H
    assert git('tree', 'rev-parse', 'HEAD^{tree}').decode().strip() == T
    assert git('branch', 'branch', '--show-current').decode().strip() == 'codex/p6-portal-http-runtime'
    assert not git('clean', 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
    assert not git('index', 'diff', '--cached', '--name-only', '-z')
    tools = {
        '_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
        '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
        '_wf/codex-01a187fc/run_p6_actual_source_count_http2542_20261114.py': '42be51e831aecac9c7c8766914643bb8bc997a100de23f0522918c366b7c077b',
        '_wf/codex-01a187fc/run_portal_http_full_actual66_20261114.py': '2c570697c8d0811ce0988aff22ccc95b76acc062a5236522c6378e48e13aa6c9',
        '_wf/codex-01a187fc/archive_current_focused_x86.py': 'c48e8985502366b7da5d48c3b82994fcbd52f00d272663dd31cb5e3f2632c148',
        '_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py': '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267',
    }
    for name, pin in tools.items():
        raw = (R / name).read_bytes()
        assert SHA(raw) == pin, name
        ast.parse(raw.decode('utf-8'), filename=name)
    pins = before['named_pins']
    assert len(pins) == 50 and 'deploy/router/bootstrap.toml' not in pins
    assert {name: SHA((W / name).read_bytes()) for name in pins} == pins
    effective = {name: SHA(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in before['effective6']}
    assert effective == before['effective6'] == release['effective6_before_after_fixed']
    authority_names = ['docs/spec/master-prompt.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/dev-error-protection.md']
    authority = {name: SHA((W / name).read_bytes()) for name in authority_names}
    assert authority == json.loads((releasepath.parent / 'HTTP_DOC_IDENTITY_BEFORE_COMMIT.json').read_bytes())['authority_docs']
    rows = parse(git('metadata', 'ls-tree', '-r', '-z', H))
    assert len(rows) == 2542 and 'deploy/router/bootstrap.toml' not in rows
    nd = {name: row for name, row in rows.items() if not (name.startswith('docs/') or name.endswith(('.md', '.rst')))}
    assert nd == before['non_document_tree']
    origin_main = git('origin-main', 'rev-parse', 'origin/main').decode().strip()
    mainrows = parse(git('origin-main-metadata', 'ls-tree', '-r', '-z', origin_main))
    selectedrows = parse(git('selected-main-metadata', 'ls-tree', '-r', '-z', pf['selected_main']))
    main_delta = {name: {'before': selectedrows.get(name), 'after': mainrows.get(name)}
                  for name in sorted(set(selectedrows) | set(mainrows)) if selectedrows.get(name) != mainrows.get(name)}
    assert set(main_delta) <= {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-5/report.md'}, main_delta.keys()
    assert all(mainrows[name] == selectedrows[name] for name in authority_names)
    put(E / 'PRE_PG_PREFLIGHT.json', {'head': H, 'tree': T, 'count': 2542, 'source50': pins, 'source7': release['http_source7_before_after_fixed'],
         'effective6': effective, 'authority_docs': authority, 'tool_pins': tools,
         'observed_origin_main': origin_main, 'qualified_doc_main': pf['selected_main'], 'main_delta_only_workflow_docs': main_delta,
         'doc_carrier_release_sha256': SHA(releasepath.read_bytes()), 'complete_nonDoc_metadata_exact': True,
         'Root_release': 'actual exact-head PG then only if GREEN66/source held first NORMAL66 A, archive/record then fresh inputs and B; no source/native/sync/paid/main/PR merge',
         'earlier_read_preparation_refusal': 'Initial rg used relative canonical-cache paths from HTTPW and reported missing paths; corrected to canonical R, no tracked write or product inference.',
         'original_http_passes': 'cf1ff healthy1 and b015 uncollected73 are already actualPASS, not UNRUN; no replay/synthetic74',
         'protected_access': 'metadata only; path absent in actual2542, no stat/read/hash', 'utc': datetime.now(timezone.utc).isoformat()})
    command = [str(Path('C:/Python314/python.exe')), '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/run_p6_actual_source_count_http2542_20261114.py'),
               H, T, '2542', P.relative_to(R).as_posix(), F.name]
    call('original-pregate-wrapper', command)
    pgraw = (P / 'RESULT.json').read_bytes()
    pg = json.loads(pgraw)
    assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
    assert pg['git_metadata_count'] == pg['physical_included_count'] == 2542
    assert len(pg['actual_affected_paths']) == len(set(pg['actual_affected_paths'])) == 66
    old_prep = json.loads((Q / 'normal66-preparation-v1/attempt-002/PREPARATION.json').read_bytes())
    assert pg['actual_affected_paths'] == old_prep['actual66'], 'actual scope differs from previously qualified66; stop for Root qualification'
    assert SHA((P / 'AFTER.json').read_bytes()) == pg['after_sha256']
    capture = json.loads((P / 'AFTER.json').read_bytes())
    assert json.loads((P / 'BEFORE.json').read_bytes()) == capture
    assert all(capture['files'][name]['sha256'] == pin for name, pin in pins.items())
    assert {name: SHA((W / name).read_bytes()) for name in pins} == pins
    assert all(SHA((R / name).read_bytes()) == pin for name, pin in tools.items())
    put(E / 'PG_QUALIFIED.json', {'status': 'ORIGINAL_EXACT_HEAD_PG_GREEN66_SOURCE2542_HELD_NO_RUNTIME_DISPATCH_YET',
         'head': H, 'tree': T, 'count': 2542, 'actual_paths': pg['actual_affected_paths'], 'pg_result_sha256': SHA(pgraw),
         'pg_after_sha256': pg['after_sha256'], 'preflight_sha256': SHA((E / 'PRE_PG_PREFLIGHT.json').read_bytes()),
         'source50': pins, 'effective6': effective, 'original_tools_held': True})
    print('HTTP_FINAL_PG_QUALIFIED', json.dumps({'head': H, 'tree': T, 'count': 2542, 'actual_paths': 66, 'PG_SHA256': SHA(pgraw), 'qualification_sha256': SHA((E / 'PG_QUALIFIED.json').read_bytes())}), flush=True)
except BaseException as exc:
    put(E / 'FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'status': 'STOP_ALL_DEPENDENTS_PRESERVE_ACTUAL_OUTPUTS_NO_OVERRIDE'})
    raise
