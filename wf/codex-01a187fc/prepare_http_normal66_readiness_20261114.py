"""Root READ-ONLY Git/source readiness plus one-literal normal66 workflow preparation."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-http-runtime-next-v1'
E = Q / 'normal66-preparation-v1/attempt-002'
P = Q / 'role-data-fixture-pregate-v1'
H = '0e5f8f011fe9b928d407eece3c63c8229194c742'
T = '162ea0da5a208a85695d59c3875e4d3de800d389'
ROOT_MAIN_SNAPSHOT = 'f58dfd40532bda430848a3a757aec820f4733079'
PR193 = 'bbe787f1ffe384455d391f2b46cf012115073607'
PR194 = '94e6bcb54421a9e720f9e3d3863fec1cd3ecb44e'
TESTED194 = '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120'
PROTECTED = 'deploy/router/bootstrap.toml'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
E.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def run(name, command, allowed=(0,)):
    with (E / (name + '.stdout.log')).open('xb') as out, (E / (name + '.stderr.log')).open('xb') as err:
        child = subprocess.Popen(command, cwd=R, env=env, stdout=out, stderr=err)
        (E / (name + '.PROCESS.json')).write_text(json.dumps({'command': command, 'pid': child.pid, 'workflow_pid': os.getpid()}) + '\n', encoding='utf-8')
        code = child.wait()
    raw = (E / (name + '.stdout.log')).read_bytes()
    (E / (name + '.RESULT.json')).write_text(json.dumps({'exit': code, 'stdout_sha256': sha(raw), 'stderr_sha256': sha((E / (name + '.stderr.log')).read_bytes())}) + '\n', encoding='utf-8')
    assert code in allowed, (name, code)
    return code, raw


def git(name, *args, allowed=(0,)):
    return run(name, ['git', '-c', 'core.fsmonitor=false', *args], allowed)[1]


def tree(name, commit):
    raw = git(name, 'ls-tree', '-r', '-z', commit)
    rows = {}
    for row in raw.split(b'\0'):
        if not row:
            continue
        metadata, path = row.split(b'\t', 1)
        mode, kind, oid = metadata.decode('ascii').split()
        rows[path.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return rows


def delta(left, right):
    return {name: {'before': left.get(name), 'after': right.get(name)}
            for name in sorted(set(left) | set(right)) if left.get(name) != right.get(name)}


def document(name):
    return name.startswith('docs/') or name.endswith(('.md', '.rst'))


try:
    remotes = git('remote-heads', 'ls-remote', 'origin', 'refs/heads/main', 'refs/heads/codex/p6-current-status-startup', 'refs/heads/codex/p6-portal-core-ipc').decode('utf-8').splitlines()
    refs = {line.split()[1]: line.split()[0] for line in remotes}
    MAIN = refs['refs/heads/main']
    assert re.fullmatch(r'[0-9a-f]{40}', MAIN)
    assert refs['refs/heads/codex/p6-current-status-startup'] == PR193
    assert refs['refs/heads/codex/p6-portal-core-ipc'] == PR194
    prdata = {}
    for number in (193, 194):
        raw = run('github-pr' + str(number), ['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'view', str(number), '--repo', 'prositesa/crypto', '--json',
                  'number,title,state,isDraft,headRefName,headRefOid,baseRefName,mergeStateStatus,autoMergeRequest,statusCheckRollup,reviewDecision,url,body'])[1]
        prdata[str(number)] = json.loads(raw)
    trees = {'main': tree('tree-main', MAIN), 'pr193': tree('tree193', PR193), 'pr194': tree('tree194', PR194),
             'tested194': tree('tree-tested194', TESTED194), 'http': tree('tree-http', H)}
    metadata = {'utc': datetime.now(timezone.utc).isoformat(), 'remote_refs': refs, 'github_prs': prdata,
                'root_prior_main_snapshot': ROOT_MAIN_SNAPSHOT, 'observed_main_advanced_since_Root_snapshot': MAIN != ROOT_MAIN_SNAPSHOT,
                'tree_counts': {name: len(rows) for name, rows in trees.items()}, 'protected_access': 'NAME/MODE/OID metadata only; no protected path constructed/stat/read/blob hash',
                'relationships': {}, 'main_input_deltas': {}}
    for name, commit in [('pr193', PR193), ('pr194', PR194), ('http', H)]:
        base = git('base-' + name, 'merge-base', MAIN, commit).decode().strip()
        base_tree = tree('tree-base-' + name, base)
        changed = delta(base_tree, trees['main'])
        non_doc = {path: row for path, row in changed.items() if not document(path)}
        absent_or_different = {path: {'main': trees['main'].get(path), 'candidate': trees[name].get(path)}
                               for path in non_doc if trees['main'].get(path) != trees[name].get(path)}
        code, _ = run('main-ancestor-' + name, ['git', '-c', 'core.fsmonitor=false', 'merge-base', '--is-ancestor', MAIN, commit], (0, 1))
        metadata['relationships'][name] = {'head': commit, 'merge_base_with_latest_main': base, 'latest_main_is_ancestor': code == 0}
        metadata['main_input_deltas'][name] = {'all_paths_changed_on_main_since_base': changed,
                                             'non_document_paths_changed_on_main': non_doc,
                                             'main_non_document_blobs_not_equal_in_candidate': absent_or_different,
                                             'non_document_changed_count': len(non_doc), 'unequal_main_input_count': len(absent_or_different)}
    code, _ = run('193-ancestor-tested194', ['git', '-c', 'core.fsmonitor=false', 'merge-base', '--is-ancestor', PR193, TESTED194], (0, 1))
    metadata['193_is_ancestor_of_tested194'] = code == 0
    metadata['tested194_to_current194_changes'] = delta(trees['tested194'], trees['pr194'])
    assert set(metadata['tested194_to_current194_changes']) == {'docs/HANDOFF.md'}
    metadata['193_to_tested194_non_document_differences'] = {path: row for path, row in delta(trees['pr193'], trees['tested194']).items() if not document(path)}
    (E / 'MAIN_AND_PR_IDENTITY.json').write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    pgraw = (P / 'RESULT.json').read_bytes()
    pg = json.loads(pgraw)
    assert pg['head'] == H and pg['tree'] == T and pg['git_metadata_count'] == pg['physical_included_count'] == 2542
    assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
    assert pg['tool_sha256'] == '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
    assert sha((P / 'AFTER.json').read_bytes()) == pg['after_sha256']
    after = json.loads((P / 'AFTER.json').read_bytes())
    assert after == json.loads((P / 'BEFORE.json').read_bytes()) and PROTECTED not in after['files'] and after['protected_physical'] is None
    affected = pg['actual_affected_paths']
    assert isinstance(affected, list) and len(affected) == len(set(affected)) == 66
    stdout = (P / 'PREGATE.stdout.log').read_bytes()
    assert sha(stdout) == pg['stdout_sha256']
    assert [json.loads(line.split(' ', 1)[1]) for line in stdout.decode('utf-8').splitlines() if line.startswith('PREGATE-AFFECTED ')][-1] == affected
    base_line = [line for line in stdout.decode('utf-8').splitlines() if line.startswith('base origin/main merge-base ')]
    assert len(base_line) == 1
    match = re.fullmatch(r'base origin/main merge-base ([0-9a-f]{9}), HEAD ([0-9a-f]{9}), .*', base_line[0])
    assert match and H.startswith(match.group(2))
    current_base = metadata['relationships']['http']['merge_base_with_latest_main']
    assert current_base.startswith(match.group(1))
    sourcep = Q / 'role-data-fixture-preservation-v1/RESULT.json'
    source = json.loads(sourcep.read_bytes())
    source7 = source['source7']
    assert source['head'] == H and source['tree'] == T and source['count'] == 2542 and len(source7) == 7
    F = Path(pg['worktree'])
    assert F.is_relative_to(R / '.claude/worktrees')
    assert all(after['files'][path]['sha256'] == pin == sha((F / path).read_bytes()) for path, pin in source7.items())
    prior64 = json.loads((B / 'portal-runtime-next-v1/portal-normal64-v1/PREFLIGHT.json').read_bytes())
    assert set(prior64['actual_affected_paths']) <= set(affected) and len(prior64['actual_affected_paths']) == 64
    effective6 = prior64['effective6_pins']
    effective_observed = {path: sha(((R if path.startswith('.cache/') else F) / path).read_bytes()) for path in effective6}
    assert effective_observed == effective6
    literal_files = set()
    for selector in affected:
        assert isinstance(selector, str) and selector.startswith('tests/') and '::' not in selector and '[' not in selector and '..' not in selector.split('/')
        if selector.endswith('.py'):
            assert selector in after['files']
            literal_files.add(selector)
        else:
            descendants = {path for path in after['files'] if path.startswith(selector + '/') and path.endswith('.py')}
            assert descendants
            literal_files.update(descendants)
    for path in sorted(literal_files):
        raw = (F / path).read_bytes()
        assert sha(raw) == after['files'][path]['sha256']
        for call in ast.walk(ast.parse(raw.decode('utf-8'), filename=path)):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize' and call.args:
                names = call.args[0]
                if isinstance(names, ast.Constant) and isinstance(names.value, str):
                    assert 'request' not in {value.strip() for value in names.value.split(',')}
                elif isinstance(names, (ast.Tuple, ast.List)):
                    assert all(not (isinstance(value, ast.Constant) and value.value == 'request') for value in names.elts)
    tools = {'_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
             '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
             '_wf/codex-01a187fc/archive_current_focused_x86.py': 'c48e8985502366b7da5d48c3b82994fcbd52f00d272663dd31cb5e3f2632c148',
             '_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py': '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267',
             '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py': '8e448238c39ed59ecd76d9c16cf2079ba2aae9bf700d1aa334c19ce4fc884bd5'}
    assert all(sha((R / path).read_bytes()) == pin for path, pin in tools.items())
    oldraw = (R / '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py').read_bytes()
    old = b"assert mode == 'pytest' and selectors == pg['actual_affected_paths'] and len(selectors) == 64"
    new = old.replace(b'== 64', b'== 66')
    assert oldraw.count(old) == 1
    candidate = oldraw.replace(old, new, 1)
    assert candidate.replace(new, old, 1) == oldraw
    target = R / '_wf/codex-01a187fc/run_portal_http_full_actual66_20261114.py'
    assert not target.exists()
    compile(ast.parse(candidate.decode('utf-8')), str(target), 'exec')
    target.write_bytes(candidate)
    (E / 'ORIGINAL64_ADAPTER.py').write_bytes(oldraw)
    selectors_raw = (json.dumps(affected, indent=2) + '\n').encode('utf-8')
    (E / 'SELECTORS.json').write_bytes(selectors_raw)
    (E / 'SOURCE7_BINDING.json').write_text(json.dumps({'head': H, 'tree': T, 'count': 2542, 'source7': source7,
          'source_preservation_sha256': sha(sourcep.read_bytes()), 'checkpoint_sha256': source['checkpoint'], 'source_delta_review_sha256': source['source_delta_review'],
          'current_pg_sha256': sha(pgraw), 'current_pg_base': current_base, 'latest_observed_main': MAIN,
          'old64_exact_subset': prior64['actual_affected_paths'], 'added_paths': [path for path in affected if path not in prior64['actual_affected_paths']],
          'effective6_pins': effective6, 'canonical_tool_pins': tools, 'AST_test_files': sorted(literal_files), 'reserved_request': False,
          'main_input_changes': metadata['main_input_deltas']['http'],
          'barrier': 'PREPARATION ONLY. Latest main/current dependency/source identity and changed inputs require Root disposition before expensive normal gate. Parent reported73CLEAN b015 separately, not dispatch authority. After any integration, bind then-current H/T/count/new actualPG; scope may no longer be66.'}, indent=2) + '\n', encoding='utf-8')
    proof = {'status': 'PREPARED_ONLY_NOT_EXECUTED_NO_GATE_OR_SOURCE_MUTATION', 'old_adapter_sha256': sha(oldraw), 'new_adapter_sha256': sha(candidate),
             'sole_byte_change': {'old': old.decode('ascii'), 'new': new.decode('ascii')}, 'entire_byte_inverse_exact': True,
             'canonical3da_845_c48_14b8_unchanged': True, 'no_other_line_or_flag_or_mode_change': True,
             'head': H, 'tree': T, 'count': 2542, 'current_PG_sha256': sha(pgraw), 'actual66': affected,
             'selectors_sha256': sha(selectors_raw), 'literal_AST_files': len(literal_files),
             'main_identity_evidence_sha256': sha((E / 'MAIN_AND_PR_IDENTITY.json').read_bytes()),
             'source7_binding_sha256': sha((E / 'SOURCE7_BINDING.json').read_bytes()),
             'dispatch': 'HOLD; Root review + final qualified source/current-main/dependency inputs + actual73CLEAN required. No native/paid/router/root-role expansion or base/scope override.'}
    (E / 'PREPARATION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'adapter': str(target), 'adapter_sha256': sha(candidate), 'preparation_sha256': sha((E / 'PREPARATION.json').read_bytes()),
                      'source_binding_sha256': sha((E / 'SOURCE7_BINDING.json').read_bytes()), 'metadata_sha256': sha((E / 'MAIN_AND_PR_IDENTITY.json').read_bytes()),
                      'selectors_sha256': sha(selectors_raw), 'AST_test_files': len(literal_files),
                      'main_changed_non_docs': metadata['main_input_deltas']['http']['non_document_changed_count'],
                      'main_unequal_in_HTTP': metadata['main_input_deltas']['http']['unequal_main_input_count'],
                      'main_unequal_paths': list(metadata['main_input_deltas']['http']['main_non_document_blobs_not_equal_in_candidate']), 'status': 'HOLD_PREPARATION_ONLY'}))
except BaseException as error:
    (E / 'PREPARATION_FAILURE.json').write_text(json.dumps({'type': type(error).__name__, 'message': str(error), 'status': 'STOP_DEPENDENTS_NO_GATE_SOURCE_OR_GIT_MUTATION'}) + '\n', encoding='utf-8')
    raise
