"""Qualify the composed Portal inputs and bind first NORMAL actual64; no test execution."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import re
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-runtime-next-v1'
P = Q / 'fixture4-pregate-v1'
E = Q / 'portal-normal64-v1'
H = '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120'
T = 'd38274903e44b1be4c5f08519b595139ab7d41e0'
LABEL = 'PRE-P6-PORTAL-CORE64-A'
WORK_NAME = 'p6-portal-core64-a'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env)


assert not E.exists()
assert git(W, 'rev-parse', 'HEAD').decode().strip() == H
assert not git(W, 'status', '--porcelain').strip()
pgraw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pgraw)
assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['git_metadata_count'] == pg['physical_included_count'] == 2539
afterraw = (P / 'AFTER.json').read_bytes()
assert sha(afterraw) == pg['after_sha256']
after = json.loads(afterraw)
assert json.loads((P / 'BEFORE.json').read_bytes()) == after
assert after['head'] == H and after['tree'] == T
assert 'deploy/router/bootstrap.toml' not in after['files'] and after['protected_physical'] is None
F = Path(pg['worktree'])
assert F.is_relative_to(R / '.claude/worktrees')
assert git(F, 'rev-parse', 'HEAD').decode().strip() == H and git(F, 'rev-parse', 'HEAD^{tree}').decode().strip() == T
stdout = (P / 'PREGATE.stdout.log').read_bytes()
assert sha(stdout) == pg['stdout_sha256']
base_lines = [line for line in stdout.decode('utf-8').splitlines() if line.startswith('base origin/main merge-base ')]
assert len(base_lines) == 1
match = re.fullmatch(r'base origin/main merge-base ([0-9a-f]{9}), HEAD ([0-9a-f]{9}), .*', base_lines[0])
assert match is not None and H.startswith(match.group(2))
base = git(F, 'rev-parse', '--verify', match.group(1) + '^{commit}').decode().strip()
assert git(F, 'merge-base', 'origin/main', 'HEAD').decode().strip() == base
origin_main = git(F, 'rev-parse', 'origin/main').decode().strip()
affected = pg['actual_affected_paths']
assert isinstance(affected, list) and len(affected) == len(set(affected)) == 64
scope_lines = [json.loads(line.split(' ', 1)[1]) for line in stdout.decode('utf-8').splitlines() if line.startswith('PREGATE-AFFECTED ')]
assert scope_lines[-1] == affected
current_pgpath = B / 'root-startup-formal54-v1/failed23-fixture-pregate-v1/RESULT.json'
assert sha(current_pgpath.read_bytes()) == '2937efe322ff7b9917949cbdfc7c92cc2af89a7e86ca9dd113f3bc3d7c4c4ae6'
current_pg = json.loads(current_pgpath.read_bytes())
assert current_pg['exit'] == 0 and len(current_pg['actual_affected_paths']) == 54
assert set(current_pg['actual_affected_paths']) <= set(affected)
joinpath = Q / 'dependency-current193-fixture4-v1/RESULT.json'
join = json.loads(joinpath.read_bytes())
assert join['head'] == H and join['tree'] == T and join['count'] == 2539
assert join['all9_unchanged_vs_prior_qualification'] and join['source37_original_except_declared_brain_factory_hunk']
portal9 = join['source9']
assert len(portal9) == 9
reviewpath = Q / 'integrated-review-v1/FINAL_SOURCE_REVIEW.json'
assert sha(reviewpath.read_bytes()) == '634590cd8ee821ccdeef0a650200624d1f8ffc925ae0c98e063ee70b8b8e62e6'
review = json.loads(reviewpath.read_bytes())
assert review['status'] == 'SOURCE_ONLY_C0' and review['open_source_findings'] == 0
capreviewpath = Q / 'integrated-review-v1/DELTA_CAP_SUBJECT_REVIEW.json'
assert sha(capreviewpath.read_bytes()) == '08c1574e5672ad8dfaddaf11cfbb07ee32ef64320a0f83d4ed10aed94d3363b8'
capreview = json.loads(capreviewpath.read_bytes())
assert capreview['status'] == 'SOURCE_ONLY_C0_STRICT_CAP_SUBJECT_AND_PUBLIC_SANITIZATION'
expected9 = dict(review['source9_after'])
assert expected9['tests/unit/brain/test_adminwire.py'] == capreview['before']
expected9['tests/unit/brain/test_adminwire.py'] = capreview['after']
assert portal9 == expected9
current_preservation = json.loads((B / 'root-startup-formal54-v1/failed23-fixture-preservation-v1/RESULT.json').read_bytes())
current37 = current_preservation['source_pins']
assert len(current37) == 37 and current_preservation['head'] == current_pg['head']
fixture_review = B / 'integrated-review-v1/DELTA_STARTUP_FAILED23_FIXTURE_REVIEW.json'
assert sha(fixture_review.read_bytes()) == current_preservation['Root_review'] == 'f3c6da6637e6cbf636458408cb8b8c5b08836bde73b36f7280d59bfe9f58f6f9'
fixture4 = {name: row['sha256'] for name, row in json.loads(fixture_review.read_bytes())['sources'].items()}
assert set(join['fixture4_exact']) == set(fixture4)
assert all(current37[name] == pin for name, pin in fixture4.items())
qualified37 = dict(current37)
assert qualified37['src/trader/sys/service/brain.py'] == '7b8c9dd1dfa54d8ef9b1fda03b4cae57890bcaf4ac063bf7d8d07677f334ed7a'
qualified37['src/trader/sys/service/brain.py'] = portal9['src/trader/sys/service/brain.py']
pins = dict(qualified37)
pins.update(portal9)
assert len(pins) == 45
assert all(after['files'][name]['sha256'] == pin == sha((F / name).read_bytes()) == sha((W / name).read_bytes()) for name, pin in pins.items())
previous = json.loads((Q / 'cap1-pregate-v1/AFTER.json').read_bytes())
assert set(previous['files']) == set(after['files'])
changed = sorted(name for name in after['files'] if previous['files'][name]['sha256'] != after['files'][name]['sha256'])
allowed = set(fixture4) | {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
assert set(changed) <= allowed
pkg_grant_inputs = {name: row['sha256'] for name, row in after['files'].items()
                    if name.startswith(('tests/architecture/', 'src/trader_safebox/data/', 'deploy/router/brain_root_policy.py'))
                    or name.endswith(('/__init__.py', '.lock'))
                    or name in {'pyproject.toml', 'uv.lock', 'requirements.lock', 'pytest.ini', 'mypy.ini', 'ruff.toml', '.python-version'}}
assert pkg_grant_inputs and all(previous['files'][name]['sha256'] == pin for name, pin in pkg_grant_inputs.items())
effective = review['effective6_before_after_held']
assert len(effective) == 6 and effective['docs/spec/readme-answers.md'] == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
assert {name: sha(((R if name.startswith('.cache/') else F) / name).read_bytes()) for name in effective} == effective
assert sha((B / 'answers-reconciliation-v2/QUALIFICATION.json').read_bytes()) == 'd4cce6873a5d7d48bf9426a8288527439171bf2c05506e31aaab05aeb2fc02fb'
locks = json.loads((B / 'root-manifest-denied-v2/PROOF.json').read_bytes())['all7_locks_exact']
assert len(locks) == 7 and all(after['files'][name]['sha256'] == pin for name, pin in locks.items())
assert pins['src/trader_safebox/data/MANIFEST.toml'] == '86e3a47375fc141a3f00968ac1954b815e15b494018123481e848f47dc6a8c38'
mf = tomllib.loads((F / 'src/trader_safebox/data/MANIFEST.toml').read_text(encoding='utf-8'))
assert len(mf['file']) == 321 and all(row['path'] != 'deploy/router/bootstrap.toml' for row in mf['file'])
assert all(after['files'][row['path']]['sha256'] == row['sha256'] for row in mf['file'])
actual_inputs = {
    'upstream_failed23': (B / 'root-startup-formal54-v1/failed23-diagnostic-actual-v1/DIAG-P6-STARTUP-FIXTURE-FAILED23-A/ROOT_ACTUAL_RESULT.json', '2049e6f84312d1013f8ab304413540fe67618e63b01cab70ed1fb1bb4a969abf', {'passed': 23}),
    'portal_healthy1': (Q / 'healthy-first-v1/DIAG-P6-PORTAL-CORE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json', 'd38c88349e6bcdf7a06e9e2c50cb4b345df5296f593ded002b3bbaef50e2b725', {'passed': 1}),
    'portal_remaining74': (Q / 'remaining74-v1/DIAG-P6-PORTAL-REMAINING74-A/ROOT_ACTUAL_RESULT.json', '95c6e7f3b59e25b629bb9ccb908b3aeedb2dc364651aed924655ee8142a18cd2', {'failed': 1, 'passed': 73}),
    'portal_cap1': (Q / 'cap1-actual-v1/DIAG-P6-PORTAL-CAP1-A/ROOT_ACTUAL_RESULT.json', 'a0ba5e1b0d59941183e3c678e0d88fb4c8a2f717f417f66983ec44927c18d9fe', {'passed': 1}),
}
for name, (path, expected, outcomes) in actual_inputs.items():
    assert sha(path.read_bytes()) == expected
    result = json.loads(path.read_bytes())
    assert result['outcomes'] == outcomes and result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert result['skips'] == {} and result['deselected'] == 0
upstream_before = json.loads((actual_inputs['upstream_failed23'][0].parent / 'BEFORE.json').read_bytes())
assert all(upstream_before['files'][name]['sha256'] == pin for name, pin in fixture4.items())
literal_files = set()
for selector in affected:
    assert isinstance(selector, str) and selector.startswith('tests/') and '::' not in selector and '[' not in selector and '..' not in selector.split('/')
    if selector.endswith('.py'):
        assert selector in after['files']
        literal_files.add(selector)
    else:
        descendants = {name for name in after['files'] if name.startswith(selector + '/') and name.endswith('.py')}
        assert descendants
        literal_files.update(descendants)
for name in sorted(literal_files):
    raw = (F / name).read_bytes()
    assert sha(raw) == after['files'][name]['sha256']
    for call in ast.walk(ast.parse(raw.decode('utf-8'), filename=name)):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize' and call.args:
            names = call.args[0]
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                assert 'request' not in {value.strip() for value in names.value.split(',')}
            elif isinstance(names, (ast.Tuple, ast.List)):
                assert all(not (isinstance(value, ast.Constant) and value.value == 'request') for value in names.elts)
tools = {
    '_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
    '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
    '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py': '8e448238c39ed59ecd76d9c16cf2079ba2aae9bf700d1aa334c19ce4fc884bd5',
    '_wf/codex-01a187fc/run_startup_full_actual54_20261113.py': '3838264024967dda116f0e226f15f1b69f2e4249f3f6ecc47bf1b80df29c82a1',
    '_wf/codex-01a187fc/archive_current_focused_x86.py': 'c48e8985502366b7da5d48c3b82994fcbd52f00d272663dd31cb5e3f2632c148',
    '_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py': '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267',
    '_wf/codex-01a187fc/commit_portal_normal64_handoff_event_20261113.py': '2b27da83e0371a5325ef14f481926f4a816e85d897ef5bbb431ff8f381c2a093',
}
assert all(sha((R / name).read_bytes()) == pin for name, pin in tools.items())
original54 = (R / '_wf/codex-01a187fc/run_startup_full_actual54_20261113.py').read_bytes()
normal64 = (R / '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py').read_bytes()
old_guard = b"assert mode == 'pytest' and selectors == pg['actual_affected_paths'] and len(selectors) == 54"
new_guard = old_guard.replace(b'== 54', b'== 64')
assert normal64.count(new_guard) == 1 and normal64.replace(new_guard, old_guard, 1) == original54
assert git(F, 'merge-base', 'origin/main', 'HEAD').decode().strip() == base
assert not (R / '.claude/worktrees' / WORK_NAME).exists()
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
E.mkdir()
selector_raw = (json.dumps(affected, indent=2) + '\n').encode('utf-8')
(E / 'SELECTORS.json').write_bytes(selector_raw)
preflight = {'status': 'QUALIFIED_SOURCE_INPUTS_ACTUAL_GREEN_PG64_FIRST_NORMAL_A_RELEASED_NO_RUNTIME_RESULT',
             'head': H, 'tree': T, 'tracked_count': 2539, 'pregate_sha256': sha(pgraw), 'pregate_after_sha256': sha(afterraw),
             'actual_affected_paths': affected, 'current54_coverage_exact': current_pg['actual_affected_paths'],
             'added_affected_paths_vs_current54': [name for name in affected if name not in current_pg['actual_affected_paths']],
             'source9_pins': portal9, 'current37_original_pins': current37, 'source45_qualified_pins': pins,
             'one_declared_Current_to_Portal_production_difference': 'brain.py Portalfactory6613 already in reviewedsource9 vsCurrent7b8; no newly claimed product delta',
             'source9_review_sha256': sha(reviewpath.read_bytes()), 'cap_delta_review_sha256': sha(capreviewpath.read_bytes()),
             'fixture4_delta_review_sha256': sha(fixture_review.read_bytes()), 'ordinary_join_receipt_sha256': sha(joinpath.read_bytes()),
             'changed_since_previous_portal_cap_input_capture': changed, 'only_four_caller_fixtures_plus_documents_changed': True,
             'unchanged_package_grant_configuration_pins': pkg_grant_inputs, 'fixture4_pins': fixture4,
             'effective6_pins': effective, 'all7_locks': locks, 'all321_manifest_physical_hashes_match_capture': True,
             'prior_actual_receipts': {name: expected for name, (path, expected, outcomes) in actual_inputs.items()},
             'original_normal54': 'RED23FAIL11764PASSce905 preserved; upstream23 diagnostic does not upgrade it',
             'new75_note': 'Distinct healthy1+oldremaining73+repairedcap1 receipts; not freshwhole75',
             'literal_AST_files': sorted(literal_files), 'no_reserved_literal_request': True,
             'observed_origin_main': origin_main, 'current_default_merge_base': base, 'original_PG_merge_base_resolved': base,
             'normal64_adapter_inverse_to383826_exact': True, 'tool_pins': tools,
             'selectors_sha256': sha(selector_raw), 'label': LABEL, 'work_name': WORK_NAME,
             'scope': 'FIRST_ORIGINAL_NORMAL_COMPLETE_PORTAL_AFFECTED64_LEG_A_ONLY_NO_PHASE_ACCEPTANCE'}
(E / 'PREFLIGHT.json').write_text(json.dumps(preflight, indent=2) + '\n', encoding='utf-8')
state = (f"FIRST ORIGINAL NORMAL completeactual64 legA RELEASED/PENDING originalprocess on composedH{H}/T{T}/2539. "
         f"NeworiginalPG64 actualGREEN/all2539RAWmetadata beforeafter exact RESULT{sha(pgraw)}/AFTER{sha(afterraw)}, defaultbase{base}; current54 exactsubset covered, no handpickedsubset. "
         f"Preflight{sha((E / 'PREFLIGHT.json').read_bytes())}/SELECTORS{sha(selector_raw)}/ownlabel{LABEL}/work{WORK_NAME}, no actualnormal64result yet. "
         "Ordinaryjoin Current37 source8e57 afterexactfailed23 actualPASS2049/CLEAN, allPortal9 unchanged vs7a08/sourceC0634590+capdelta08c157; other36Currentpins andfixture4exact. "
         "Onlydeclared factorybrain6613 vsCurrent7b8 is existing reviewedPortal9 hunk; source45unique qualified, sharedCore/policy/MF86e3/all321/7locks/effective6/currentanswers2b73 fixed. "
         "AllothertrackedinputssinceoldPortalcapPG exactlyheld exceptfourcallerfixturebindings andAGENTS/HF/ledger; package/init/grant/configpins explicitlymeasured unchanged, actualnewPG architecture scan GREEN. "
         "OriginalNORMAL54ce905 remainsRED23FAIL11764PASS/CLEAN/2683.5s; focusedrepaired23 cannot upgradeit and no old3/11764 replay beforethisrequiredwholePortalA. "
         "PriorPortalhealthy1d38c/remaining73of74RED95c6/cap1a0ba are75distinct acrossreceipts, notfreshwhole75; failures/static/preparationrefusals preserved. "
         "Use approvednormal64adapter8e448 sole54→64guard/inverse383826/proof74c389; canonical3da/845normal/no diagnostic/base/delta/scopeoverride, canonicalarchivec48. "
         "Complete64 required bychangedPortalproduction9/importgrants; firstnormal64ever. Authoritative collection/count/verdict willbemeasured, notguessed. "
         "NEXT sameoriginalprocess terminal/strictarchive/fullfailed+skipIDs/2539identity, recordeachterminalsameHFcommit/push; anyRED/refusal/identityissue STOP exactownerdiagnosis, no automaticfix/reruns/additionalgate. "
         "Delegated Gate EXCLUSIVEPortalGit/index/HF recordslease untilcleanrelease; source9HOLD, noCurrentW edits. ParentHTTP2safeoperandrepaircb27 separateW. "
         "ActualUID1001/1002/cohort/defaultTLS/SSE/otherB11reads+writes/Arabicassets/VERSION/history/fullbothlegs/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN regardless thisleg. "
         "Answers2b73/d4cce realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance. Latestoriginalsync7331LOCK_HELD/e03c/cachememorymirrorUNCONFIRMED/no break. PR194OPEN/DRAFT/noautoMerge. No main/source/router/LIVE/paid/productionactions.")
event = {'expected_head': H, 'evidence_leaf': 'dispatch-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / PORTAL OWNERS: PORTALCOREIPC ' + state,
         'row': '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator PortalGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | ' + state + ' |',
         'summary_prefix': '- دُمجت تهيئة الإقلاع المصححة بعد نجاح الحالات٢٣',
         'summary': '- نجح فحص نسخة البوابة المجمعة وثبتت مدخلاتها؛ أُجيز أول فحص كامل لمساراتها المتأثرة٦٤. لا توجد نتيجة تشغيل جديدة بعد؛ الإخفاقات السابقة محفوظة، والتشغيل الأصلي والقبول الكامل للمرحلة٦ باقيان.',
         'commit_message': 'docs: qualify composed Portal inputs and dispatch first complete affected64 legA',
         'scope': preflight['scope']}
eventpath = R / '_wf/codex-01a187fc/portal_normal64_dispatch_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()), 'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()),
                  'pregate_sha256': sha(pgraw), 'selectors_sha256': sha(selector_raw), 'paths': len(affected),
                  'AST_files': len(literal_files), 'source45_count': len(pins), 'label': LABEL, 'work_name': WORK_NAME}))
