"""Current54 formal scope/input qualification and dispatch claim; no tests/source edits."""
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
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-startup-formal54-v1'
P = B / 'root-remaining235-v1/failed3-mapping-pregate-v1'
H = '8fb909673c07d0307fdc737ac0e1b7f829c3f4c5'
T = '112b93c81300ecf6ed35425dfb44ea42fcd4ebe5'
LABEL = 'PRE-P6-STARTUP-CURRENT54-A'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env)
assert not E.exists()
assert git(W, 'rev-parse', 'HEAD').decode().strip() == 'd0c012ea26e7cfab77dd3ddec6bfd8d3f7a41103'
assert not git(W, 'status', '--porcelain').strip()
pgraw = (P / 'RESULT.json').read_bytes()
assert sha(pgraw) == 'a27ba76c525de46c556c6d1a1cc2381628b1b9828c2cc7b8ca259f60c349e49d'
pg = json.loads(pgraw)
assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['git_metadata_count'] == pg['physical_included_count'] == 2513
afterraw = (P / 'AFTER.json').read_bytes()
assert sha(afterraw) == pg['after_sha256']
after = json.loads(afterraw)
assert 'deploy/router/bootstrap.toml' not in after['files'] and after['protected_physical'] is None
F = Path(pg['worktree'])
assert git(F, 'rev-parse', 'HEAD').decode().strip() == H and git(F, 'rev-parse', 'HEAD^{tree}').decode().strip() == T
stdout = (P / 'PREGATE.stdout.log').read_bytes()
assert sha(stdout) == pg['stdout_sha256']
base_rows = [line for line in stdout.decode('utf-8').splitlines() if line.startswith('base origin/main merge-base ')]
assert len(base_rows) == 1
match = re.fullmatch(r'base origin/main merge-base ([0-9a-f]{9}), HEAD ([0-9a-f]{9}), .*', base_rows[0])
assert match is not None and H.startswith(match.group(2))
pg_base = git(F, 'rev-parse', '--verify', match.group(1) + '^{commit}').decode().strip()
current_base = git(F, 'merge-base', 'origin/main', 'HEAD').decode().strip()
assert current_base == pg_base
current_main = git(F, 'rev-parse', 'origin/main').decode().strip()
affected = pg['actual_affected_paths']
assert isinstance(affected, list) and len(affected) == len(set(affected)) == 54
actual_lines = [json.loads(line.split(' ', 1)[1]) for line in stdout.decode('utf-8').splitlines() if line.startswith('PREGATE-AFFECTED ')]
assert actual_lines[-1] == affected
pfpath = B / 'root-remaining235-v1/failed3-mapping-actual-v1/PREFLIGHT.json'
assert sha(pfpath.read_bytes()) == 'd3b8b7cf3a8d71e9f74e2f090a6fee64165bc8ef0a9af1128e49ef3cd670955a'
pf = json.loads(pfpath.read_bytes())
pins = pf['source_pins']
assert pf['head'] == H and pf['tree'] == T and len(pins) == 33
assert all(sha((F / name).read_bytes()) == value == after['files'][name]['sha256'] == sha((W / name).read_bytes()) for name, value in pins.items())
fixedpath = B / 'root-remaining235-v1/failed3-mapping-actual-v1/DIAG-P6-STARTUP-FAILED3-MAPPING-A/ROOT_ACTUAL_RESULT.json'
assert sha(fixedpath.read_bytes()) == '289e2e9ae1168baeb7613994cbb561197ebf9759cda52a45cd197558bb15092f'
fixed = json.loads(fixedpath.read_bytes())
assert fixed['head'] == H and fixed['tree'] == T and fixed['exit'] == 0 and fixed['outcomes'] == {'passed': 3}
assert fixed['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and fixed['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert fixed['failures'] == [] and fixed['skips'] == {} and fixed['deselected'] == 0
assert json.loads((fixedpath.parent / 'BEFORE.json').read_bytes()) == after == json.loads((fixedpath.parent / 'AFTER.json').read_bytes())
reviewpath = B / 'integrated-review-v1/DELTA_NATIVE_FAILED3_MAPPING_REVIEW.json'
assert sha(reviewpath.read_bytes()) == pf['Root_review'] == 'e0e2a0f5583ee3cf63cff69342c69b93903aaf44dd4ec525074c696fb7c3312e'
assert json.loads(reviewpath.read_bytes())['status'] == 'SOURCE_ONLY_C0_EXACT_FAILED3_FIXTURE_MAPPING'
old_after = json.loads((B / 'root-native-subject-qualification-v1/pregate/AFTER.json').read_bytes())
assert set(old_after['files']) == set(after['files'])
changed = sorted(name for name in after['files'] if after['files'][name]['sha256'] != old_after['files'][name]['sha256'])
allowed_changes = {'tests/unit/service/test_brain_current_status.py', 'tests/safebox/attestd/test_current_status_native_execution.py',
                   'src/trader_safebox/data/MANIFEST.toml', 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'}
assert set(changed) <= allowed_changes
scope_review = json.loads((B / 'portal-runtime-next-v1/integrated-review-v1/FINAL_SOURCE_REVIEW.json').read_bytes())
effective = scope_review['effective6_before_after_held']
assert len(effective) == 6 and effective['docs/spec/readme-answers.md'] == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
qualification = B / 'answers-reconciliation-v2/QUALIFICATION.json'
assert sha(qualification.read_bytes()) == 'd4cce6873a5d7d48bf9426a8288527439171bf2c05506e31aaab05aeb2fc02fb'
def effective_pins():
    return {name: sha(((R if name.startswith('.cache/') else F) / name).read_bytes()) for name in effective}
assert effective_pins() == effective
locks = json.loads((B / 'root-manifest-denied-v2/PROOF.json').read_bytes())['all7_locks_exact']
assert len(locks) == 7 and all(sha((F / name).read_bytes()) == value == after['files'][name]['sha256'] for name, value in locks.items())
mf = tomllib.loads((F / 'src/trader_safebox/data/MANIFEST.toml').read_text(encoding='utf-8'))
assert len(mf['file']) == 321 and all(row['path'] != 'deploy/router/bootstrap.toml' for row in mf['file'])
assert all(after['files'][row['path']]['sha256'] == row['sha256'] for row in mf['file'])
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
    for node in ast.walk(ast.parse(raw.decode('utf-8'), filename=name)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
            names = node.args[0]
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                assert 'request' not in {value.strip() for value in names.value.split(',')}
            elif isinstance(names, (ast.Tuple, ast.List)):
                assert all(not (isinstance(value, ast.Constant) and value.value == 'request') for value in names.elts)
tools = {'_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
         '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
         '_wf/codex-01a187fc/run_startup_full_actual54_20261113.py': '3838264024967dda116f0e226f15f1b69f2e4249f3f6ecc47bf1b80df29c82a1',
         '_wf/codex-01a187fc/archive_current_focused_x86.py': 'c48e8985502366b7da5d48c3b82994fcbd52f00d272663dd31cb5e3f2632c148'}
assert all(sha((R / name).read_bytes()) == value for name, value in tools.items())
assert git(F, 'merge-base', 'origin/main', 'HEAD').decode().strip() == pg_base
assert effective_pins() == effective
assert not (R / '.claude/worktrees/p6-startup-current54-a').exists()
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps(affected, indent=2) + '\n', encoding='utf-8')
preflight = {'head': H, 'tree': T, 'tracked_count': 2513, 'pregate_sha256': sha(pgraw),
             'source33_pins': pins, 'effective6_pins': effective, 'all7_locks': locks, 'all321_manifest_hashes_match': True,
             'repaired3_actual_result_sha256': sha(fixedpath.read_bytes()), 'repaired3_source_review_sha256': sha(reviewpath.read_bytes()),
             'old232_pass_membership_sha256': sha((B / 'root-remaining235-v1/PASSING232_SCOPE_MEMBERSHIP.json').read_bytes()),
             'changed_tracked_inputs_since_source0c6': changed, 'all_other_package_policy_grant_config_inputs_held': True,
             'default_origin_main_observed': current_main, 'original_PG_merge_base_resolved': pg_base,
             'current_default_merge_base': current_base, 'unchanged_default_base_and_same_source_imply_same54_graph': current_base == pg_base,
             'actual_affected_paths': affected, 'literal_AST_input_files': sorted(literal_files), 'reserved_literal_request_absent': True,
             'tool_pins': tools, 'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()),
             'label': LABEL, 'mode': 'ORIGINAL_NORMAL_COMPLETE_ACTUAL_AFFECTED54_LEG_A_NO_DIAGNOSTIC_BASE_DELTA_SCOPE_OVERRIDE',
             'scope': 'PREPARATION_ONLY_NO_FORMAL_TEST_RESULT_OR_PHASE_ACCEPTANCE'}
(E / 'PREFLIGHT.json').write_text(json.dumps(preflight, indent=2) + '\n', encoding='utf-8')
state = (f"Root RELEASES first NORMAL complete current affected54 legA on exact source H{H}/T{T}/2513. Original nooverride PG54 GREENa27ba76c/all2513held and repaired actualfailed3 PASS289e2e9a/CLEAN10.1s are qualified; latestd0c docs-only. "
         'Source33 Coretest3a59/Native46118/MF86e3 and policycd702, original integratedsource7fd4/pin71fa/Core2cbc plus latestRootSOURCE_C0e0e2 held; no product change. All effective6/answers2b73 qualifiedd4cce/7locks/321manifest physical hashes exact; all package/config/grant inputs outside explicit two fixtures+MF/docs unchanged since0c6. '
         'Current default origin/main mergebase equals originalPG exactresolved' + pg_base + '; immutable source+base retain exact actual54 graph, not a handpicked subset. PREFLIGHT' + sha((E / 'PREFLIGHT.json').read_bytes()) + '/selectors' + preflight['selectors_sha256'] + '. '
         'NEXT unchanged Rootnormaladapter383826 and original845 NORMAL pytest legA exact54; no diagnostic/base/delta/scope override, original tool rechecks defaultscope. Formal collection/pass count is measured, not guessed. Source/metadata before+after and canonical focusedarchive c48 required. Each actualterminal gets sameHF/ownerreport; any RED/refusal/identityfailure stops, no automatic repair or passed-scope replay. '
         'Newcontrol prerequisite is distinct current-qualified healthy/failed4/newpipe/subject2/remaining235232PASS+repaired3PASS; no uninterrupted243GREEN or freshwhole250 claimed. All original4F2P/cdfed/88fca/remaining2353FAIL232PASS and interrupted243 INFRA3/137/strictsummaryABSENT/receipt2a4a preserved historically, not relabeled. '
         'This is required whole affected task legA, NOT phase acceptance. Native ARM, default/cohort, portal HTTP/TLS/SSE/custody, VERSION/history/release/finaltrain/verifiedmerge/deploy/full6 remain OPEN. Real-account sign-ins/Kimi/captures/canaries/L0L1 probes BLOCKED P7/P8, no early signin/auth credit. '
         'Delegated p6_gate_orchestrator exclusiveCurrentW Git/index/HF for dispatch/results only; Root zeroCurrentW/Portal remains Parent, sourceauthors HOLD. No source/Main/router/production actions. PR193 OPEN/DRAFT/noautoMerge, sync99892LOCK_HELD/cache mirror UNCONFIRMED/no break.')
prefix = '- نجحت الحالات الثلاث المصححة فعلًا مع ثبات المصدر واكتمال التنظيف'
assert sum(line.startswith(prefix) for line in (W / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()) == 1
event = {'expected_head': 'd0c012ea26e7cfab77dd3ddec6bfd8d3f7a41103', 'evidence_leaf': 'current-formal54-dispatch-commit-v1',
         'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix, 'summary': '- تأهل المصدر الحالي ومدخلاته بعد نجاح الحالات الثلاث المصححة، وحُجز أول تشغيل كامل للنطاق المتأثر ذي٥٤ مسارًا بالأداة الأصلية دون تجاوزات. النتيجة الكاملة لم تصدر بعد؛ الإخفاقات السابقة محفوظة، والراوتر والتشغيل الافتراضي والبوابة والإصدار والقبول النهائي للمرحلة٦ باقية.',
         'commit_message': 'docs: qualify current source and release original complete54 legA',
         'scope': 'FORMAL54_DISPATCH_CLAIM_ONLY_NO_TEST_RESULT_OR_PHASE_ACCEPTANCE'}
eventpath = R / '_wf/codex-01a187fc/startup_current_formal54_dispatch_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()), 'selectors_sha256': preflight['selectors_sha256'],
                  'event_sha256': sha(eventpath.read_bytes()), 'affected_paths': len(affected), 'AST_files': len(literal_files), 'merge_base': current_base}))
