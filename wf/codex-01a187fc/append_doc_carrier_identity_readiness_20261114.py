"""Incremental doc-carrier identity/merge forecast only; never changes a Git tree or worktree."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-http-runtime-next-v1/normal66-preparation-v1/attempt-002'
O = E / 'doc-carrier-756-v1'
assert not O.exists()
O.mkdir()
MAIN = '756dd08c6bfcb93578c7469053a86b55d64f2dfa'
OLD_MAIN = '5b585d7cad0d5ac69c9a16b0faa67d06387d0e26'
H = '0e5f8f011fe9b928d407eece3c63c8229194c742'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def run(name, command, allowed=(0,)):
    with (O / (name + '.stdout.log')).open('xb') as out, (O / (name + '.stderr.log')).open('xb') as err:
        p = subprocess.Popen(command, cwd=R, env=env, stdout=out, stderr=err)
        (O / (name + '.PROCESS.json')).write_text(json.dumps({'command': command, 'pid': p.pid, 'workflow_pid': os.getpid()}) + '\n', encoding='utf-8')
        code = p.wait()
    raw = (O / (name + '.stdout.log')).read_bytes()
    (O / (name + '.RESULT.json')).write_text(json.dumps({'exit': code, 'stdout_sha256': sha(raw), 'stderr_sha256': sha((O / (name + '.stderr.log')).read_bytes())}) + '\n', encoding='utf-8')
    assert code in allowed, (name, code)
    return code, raw


def git(name, *args, allowed=(0,)):
    return run(name, ['git', '-c', 'core.fsmonitor=false', *args], allowed)


def parse_tree(raw):
    result = {}
    for row in raw.split(b'\0'):
        if row:
            before, path = row.split(b'\t', 1)
            mode, kind, oid = before.decode().split()
            result[path.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return result


def tree(label, commit):
    return parse_tree(git('tree-' + label, 'ls-tree', '-r', '-z', commit)[1])


def delta(a, b):
    return {path: {'before': a.get(path), 'after': b.get(path)} for path in sorted(set(a) | set(b)) if a.get(path) != b.get(path)}


meta = json.loads((E / 'MAIN_AND_PR_IDENTITY.json').read_bytes())
old_main_tree = parse_tree((E / 'tree-main.stdout.log').read_bytes())
main_tree = tree('main756', MAIN)
d = delta(old_main_tree, main_tree)
assert set(d) == {'docs/HANDOFF.md'}
parents = git('parents-main756', 'show', '-s', '--format=%P', MAIN)[1].decode().split()
assert parents == [OLD_MAIN]
pr195 = json.loads(run('github-pr195', ['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'view', '195', '--repo', 'prositesa/crypto', '--json', 'number,state,isDraft,headRefName,headRefOid,baseRefName,url'])[1])
assert pr195['headRefOid'].startswith('eedd226')
heads = {'193': meta['relationships']['pr193']['head'], '194': meta['relationships']['pr194']['head'], '195': pr195['headRefOid']}
trees = {'193': parse_tree((E / 'tree193.stdout.log').read_bytes()), '194': parse_tree((E / 'tree194.stdout.log').read_bytes()),
         '195': tree('pr195', heads['195'])}
http_old = parse_tree((E / 'tree-http.stdout.log').read_bytes())
http_record_delta = delta(http_old, trees['195'])
assert set(http_record_delta) == {'docs/HANDOFF.md'}
authority = ['docs/spec/master-prompt.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/dev-error-protection.md']
assert all(main_tree[path] == old_main_tree[path] and all(rows[path] == main_tree[path] for rows in trees.values()) for path in authority)
doc_paths = ['AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md', 'docs/evidence/phase-5/report.md']
forecasts = {}


def get_doc(label, commit, path, present):
    assert path in doc_paths and path != 'deploy/router/bootstrap.toml'
    target = O / (label + '-' + path.replace('/', '_'))
    raw = git('blob-' + label + '-' + path.replace('/', '_'), 'show', commit + ':' + path)[1] if present else b''
    assert not target.exists()
    target.write_bytes(raw)
    return target


for number, head in heads.items():
    base = git('base-' + number, 'merge-base', MAIN, head)[1].decode().strip()
    base_tree = tree('base-' + number, base)
    rows = []
    for path in doc_paths:
        ours, old, theirs = trees[number].get(path), base_tree.get(path), main_tree.get(path)
        if ours == theirs:
            rows.append({'path': path, 'status': 'IDENTICAL_NO_CONFLICT'})
            continue
        if ours == old or theirs == old:
            rows.append({'path': path, 'status': 'ONE_SIDED_CHANGE_NO_CONFLICT', 'candidate_changed': ours != old, 'main_changed': theirs != old})
            continue
        a = get_doc(number + '-ours', head, path, ours is not None)
        b = get_doc(number + '-base', base, path, old is not None)
        c = get_doc(number + '-main', MAIN, path, theirs is not None)
        code, output = run('forecast-' + number + '-' + path.replace('/', '_'),
                           ['git', 'merge-file', '--stdout', '--diff3', '-L', 'PR' + number, '-L', 'BASE', '-L', 'MAIN756', str(a), str(b), str(c)], tuple(range(128)))
        decoded = output.decode('utf-8')
        markers = [index for index, line in enumerate(decoded.splitlines(), 1) if line.startswith('<<<<<<<')]
        rows.append({'path': path, 'status': 'TEXTUAL_CONFLICT_FORECAST' if code else 'TEXTUAL_CLEAN_FORECAST',
                     'exit_conflict_count': code, 'start_marker_lines_in_forecast_output': markers,
                     'forecast_stdout_sha256': sha(output),
                     'note': 'Read-only git merge-file --stdout on ignored evidence copies only, not a Git merge/index/worktree change or authoritative merge result.'})
    forecasts[number] = {'head': head, 'merge_base': base, 'docs': rows}

identity = {'utc': datetime.now(timezone.utc).isoformat(), 'previous_observed_main': OLD_MAIN, 'current_main': MAIN,
            'main_parent_exact': parents, 'main_incremental_delta': d, 'main_advance_kind': 'HANDOFF_ONLY_MEASURED_NOT_ASSUMED_BY_EXTENSION',
            'product_authority_doc_blobs_same': authority,
            'runtime_package_grant_config_inputs_changed': False,
            'head195': heads['195'], 'HTTP_codefreeze_to_recorded195_delta': http_record_delta,
            'normal64_tested_source': '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120',
            'normal64_actual_A_B': ['6b5b311a5006e0f12791860a65ddf561fa1d05006a88cdbfa8798ac28f07b791', '0aa7052b12d192011c617fab5b4535a24a5021e8e4e7413bb33a43c2032c794f'],
            'HTTP_codefreeze': H, 'HTTP_actual_PG66': '9a802-prefix actualfull hash in prior PREPARATION.json',
            'carry_reuse': 'Reuse actual original PG and receipts as evidence on THEIR recorded heads, linked by explicit runtime+authority input IdentityDelta to document-only carriers. Never relabel or rewrite a previous receipt/PG as an execution on a new HEAD/tree.',
            'source_adapter_mechanics': 'Unmodified normal66 reads HEAD/TREE from P/RESULT and demands before-capture == P/AFTER (includes HEAD/tree/all RAW docs). A new final Git HEAD needs an ACTUAL new original PG to drive this same adapter on that HEAD. Logical/static evidence can be reused; a fabricated PG with edited IDs cannot. Alternatively Root may retain actual0e5f as its final runtime freeze and apply the documented doc-carrier identity bridge without claiming the carrier was itself tested.',
            'no_green_test_replay_due_only_to_docs': True,
            'recommendation': 'Do not replay64 A/B, healthy1, or73 merely for these verified doc-only changes. Root reconcile current-main/stack docs once, verify runtime+package/grant/config+authority identity and final actual scope; if final target is a new Git HEAD, obtain its cheap canonical preGate exactly once, then first NORMAL66 only on that final selected source. If actual PG scope is no longer66, do not bypass the fixed guard; Root qualifies the changed scope first.',
            'minimal_dependency_order': ['If193 is not required on main alone, use194 as the combined current-main carrier of already-ancestral193; ordinary merge MAIN756→194, then resulting194→195.193 remains an explicitly included dependency with its exact bbe head, not falsely standalone-green.',
                                         'If Root explicitly wants all three branches independently refreshed, MAIN756→193, then updated193→194, then updated194→195. Avoid three unrelated main merges of the same shared docs; keep193 standalone identity/debt separate.'],
            'merge_forecast': forecasts, 'no_source_Git_index_HF_merge_or_test_action': True,
            'Root_dispatch_only': True}
(O / 'IDENTITY_DELTA_AND_MERGE_FORECAST.json').write_text(json.dumps(identity, indent=2) + '\n', encoding='utf-8')
status = {
 '193': 'Source37 held on bbe/8e57. Exact repaired23 diagnostic PASS2049; earlier original normal54 remains RED23FAIL11764PASSce905. Composed194 source0ab, which includes193 plus Portal/dependencies and factory6613 instead of7b8, passed normal64A/B12536 each/CLEAN. Do not label standalone193 normal54GREEN. Task-specific native/conditional-default/source-scope and current-main train/review obligations remain explicit; full Phase6 remains OPEN.',
 '194': 'Runtime source0ab/Td382/2539 and recorded94e6 differ only by HANDOFF; first original normal64A/B each12536PASS/CLEAN (6b5b/0aa7). Source45, effective6/locks/MF321 and source reviews634590+08c157+f3c6 held. MAIN756 adds documentation only with unchanged product/authority inputs; link by measured identity, no repeat64 just for docs. Native/task-required router/default/cohort/train/integrated acceptance and fullPhase6 remain separate/open.',
 '195': 'Runtime source0e5f/T162ea/2542 and recordedeedd226 differ only by HANDOFF. Source7 role-data fixture held; healthy1cf1ff and remaining73b015 PASS/CLEAN are separate actual receipts, not fresh74whole or pristine native-role production closure. Original PG66 on0e5f valid; finite normal66 adapter2c570 prepared/HOLD, first normal66 not run. Root chooses final source/current-main doc bridge or obtains actual PG for a new final HEAD; no source/role/grant expansion or passed-test replay solely for these docs. Full native/default/Phase6 acceptance stays OPEN.'}
(O / 'PROPOSED_STATUS_TEXT.json').write_text(json.dumps(status, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'identity_delta_sha256': sha((O / 'IDENTITY_DELTA_AND_MERGE_FORECAST.json').read_bytes()),
                  'proposed_status_sha256': sha((O / 'PROPOSED_STATUS_TEXT.json').read_bytes()),
                  'current_main': MAIN, 'head195': heads['195'],
                  'conflicts': {number: [row['path'] for row in f['docs'] if row['status'] == 'TEXTUAL_CONFLICT_FORECAST'] for number, f in forecasts.items()},
                  'status': 'READ_ONLY_HOLD_NO_DISPATCH_OR_MERGE'}))
