"""Bind Root-authorized first NORMAL B after the exact A receipt and A HF commit."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-runtime-next-v1'
E = Q / 'portal-normal64-v1'
O = E / 'leg-b-v1'
P = Q / 'fixture4-pregate-v1'
LABEL = 'PRE-P6-PORTAL-CORE64-B'
WORK_NAME = 'p6-portal-core64-b'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pfpath = E / 'PREFLIGHT.json'
assert sha(pfpath.read_bytes()) == '4ce1101122d13eb795f776b68288b42ced845c1cfe11dbdff1bc1cfb2770d307'
pf = json.loads(pfpath.read_bytes())
H, T = pf['head'], pf['tree']
A = E / pf['label']
actualpath = A / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == H and actual['tree'] == T and actual['exit'] == 0 and actual['verdict'] == 'GREEN'
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert not actual['failures'] and actual['skips'] == {} and actual['deselected'] == 0
assert isinstance(actual['scope'], dict) and actual['scope']['delta'] is False
assert actual['scope']['required'] == pf['actual_affected_paths'] and len(actual['scope']['required']) == 64
assert actual['scope']['base'] == pf['current_default_merge_base']
disposition = json.loads((E / 'TERMINAL_DISPOSITION.json').read_bytes())
assert disposition['qualified_complete_Portal_affected64_leg_A_only'] and not disposition['input_issues']
assert disposition['actual_result_sha256'] == sha(actualpath.read_bytes())
dispatch = json.loads((E / 'terminal-commit-v1/RESULT.json').read_bytes())
assert dispatch['remote_verified'] and dispatch['source_pins_after_exact']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env)


head = git(W, 'rev-parse', 'HEAD').decode().strip()
assert head == dispatch['head'] and not git(W, 'status', '--porcelain').strip()
pgraw = (P / 'RESULT.json').read_bytes()
assert sha(pgraw) == pf['pregate_sha256'] == '5677b94c295931603200a3f7ca0f782c605e23c6e752f7ffad6a65e6d1360e89'
pg = json.loads(pgraw)
assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['actual_affected_paths'] == pf['actual_affected_paths']
afterraw = (P / 'AFTER.json').read_bytes()
assert sha(afterraw) == pf['pregate_after_sha256'] == pg['after_sha256']
after = json.loads(afterraw)
assert json.loads((A / 'BEFORE.json').read_bytes()) == json.loads((A / 'AFTER.json').read_bytes()) == after
assert after['git_metadata_count'] == after['physical_included_count'] == 2539
assert 'deploy/router/bootstrap.toml' not in after['files']
F = Path(json.loads((A / 'START.json').read_bytes())['worktree'])
assert F.is_relative_to(R / '.claude/worktrees')
assert git(F, 'rev-parse', 'HEAD').decode().strip() == H and git(F, 'rev-parse', 'HEAD^{tree}').decode().strip() == T
base = git(F, 'merge-base', 'origin/main', 'HEAD').decode().strip()
assert base == pf['current_default_merge_base']
pins = pf['source45_qualified_pins']
assert len(pins) == 45 and all(after['files'][name]['sha256'] == pin == sha((F / name).read_bytes()) == sha((W / name).read_bytes()) for name, pin in pins.items())
assert {name: sha(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in pf['effective6_pins']} == pf['effective6_pins']
assert all(sha((R / name).read_bytes()) == pin for name, pin in pf['tool_pins'].items())
adapter = R / '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py'
assert sha(adapter.read_bytes()) == '8e448238c39ed59ecd76d9c16cf2079ba2aae9bf700d1aa334c19ce4fc884bd5'
adapter_tree = ast.parse(adapter.read_text(encoding='utf-8'))
leg_guards = [node for node in ast.walk(adapter_tree) if isinstance(node, ast.Compare)
              and isinstance(node.left, ast.Name) and node.left.id == 'leg'
              and len(node.ops) == 1 and isinstance(node.ops[0], ast.In)]
assert any(ast.literal_eval(node.comparators[0]) == {'A', 'B'} for node in leg_guards)
linux_gate_raw = (F / 'scripts/linux_gate.py').read_bytes()
assert sha(linux_gate_raw) == after['files']['scripts/linux_gate.py']['sha256']
linux_gate_tree = ast.parse(linux_gate_raw.decode('utf-8'))
declared_legs = [node for node in linux_gate_tree.body if isinstance(node, ast.AnnAssign)
                 and isinstance(node.target, ast.Name) and node.target.id == 'LEGS']
assert len(declared_legs) == 1 and ast.literal_eval(declared_legs[0].value) == ('A', 'B')
assert set(pf['current54_coverage_exact']) <= set(pg['actual_affected_paths'])
assert not O.exists() and not (R / '.claude/worktrees' / WORK_NAME).exists()
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
O.mkdir()
selectors_raw = (json.dumps(pg['actual_affected_paths'], indent=2) + '\n').encode('utf-8')
assert sha(selectors_raw) == pf['selectors_sha256']
(O / 'SELECTORS.json').write_bytes(selectors_raw)
bound = {'status': 'ROOT_AUTHORIZED_FIRST_NORMAL_B_SAME_SOURCE_AFTER_A_RESULT_RECORDED_NO_B_RESULT_YET',
         'head': H, 'tree': T, 'count': 2539, 'pregate_sha256': sha(pgraw), 'pregate_after_sha256': sha(afterraw),
         'source45_qualified_pins': pins, 'effective6_pins': pf['effective6_pins'], 'tool_pins': pf['tool_pins'],
         'actual_affected_paths': pg['actual_affected_paths'], 'current54_coverage_exact': pf['current54_coverage_exact'],
         'source_A_result_sha256': sha(actualpath.read_bytes()), 'source_A_outcomes': actual['outcomes'],
         'source_A_HF_commit': head, 'source_A_HF_result_sha256': sha((E / 'terminal-commit-v1/RESULT.json').read_bytes()),
         'source_A_preflight_sha256': sha(pfpath.read_bytes()), 'default_merge_base': base,
         'observed_origin_main': git(F, 'rev-parse', 'origin/main').decode().strip(),
         'original_adapter_literal_leg_B_supported': True, 'original_linux_gate_literal_legs': ['A', 'B'],
         'original_linux_gate_sha256': sha(linux_gate_raw), 'no_A_replay_or_new_scope_or_override': True,
         'selectors_sha256': sha(selectors_raw), 'label': LABEL, 'work_name': WORK_NAME,
         'phase_acceptance': False}
(O / 'PREFLIGHT.json').write_text(json.dumps(bound, indent=2) + '\n', encoding='utf-8')
state = (f"First original NORMAL complete64 legB RELEASED/PENDING after legA result recorded in pushed HF{head}. "
         f"SAME source H{H}/T{T}/2539, A actualGREEN/CLEAN outcomes={json.dumps(actual['outcomes'], sort_keys=True)}/ROOT{sha(actualpath.read_bytes())}; no A replay. "
         f"B preflight{sha((O / 'PREFLIGHT.json').read_bytes())}/SELECTORS{sha(selectors_raw)}/label{LABEL}/work{WORK_NAME}. "
         f"OriginalPG5677/every2539RAWmetadata/A beforeafter exact, source45/effective6/toolpins/defaultbase{base} rechecked; same exact64 includes current54. "
         "Existing 8e448 explicitly supports original legB and normal845 unchanged; no fork/diagnostic/base/delta/scope/timeout override. B count and verdict not yet known. "
         "Portal9 original sourceC0634590+cap08c157 and Current37 fixture deltaC0f3c6/actual23PASS2049 held, except existing reviewed Portalfactory6613 vsCurrent7b8; MF86e3/321/7locks/package/grant/doc/fixture inputs held. "
         "Original normal54ce905 remains RED23FAIL11764PASS; prior75distinct Portal diagnostics/old74RED and source/static/proof refusals remain preserved. A alone is not B/fulltask/Phase6 acceptance. "
         "NEXT same originalB terminal, strict c48 archive/2539 identity, terminalHF samecommit/push then explicit cleanrelease. Any refusal/RED/identity issue stops dependents for exactowner diagnosis; no automatic fix/replay. "
         "PortalW Git/index/HF delegatedGate records only; source9HOLD, no CurrentW edits. ParentHTTP otherW independent. "
         "NativeUID/cohort/defaultTLS/SSE/otherB11/UI/writes/assets/VERSION/history/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 remain OPEN regardless A/B. "
         "Answers2b73/d4cce realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance. Latest sync7331LOCK/e03c/mirrorUNCONFIRMED/no break. PR194OPEN/DRAFT/noautoMerge; no main/source/router/LIVE/paid/production actions.")
event = {'expected_head': head, 'evidence_leaf': 'legB-dispatch-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / PORTAL OWNERS: PORTALCOREIPC ' + state,
         'row': '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator PortalGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | ' + state + ' |',
         'summary_prefix': '- نجح أول فحص كامل لنطاق البوابة المتأثر في الجزءA',
         'summary': '- وُثّق نجاح الجزءA وثبتت مدخلات النسخة نفسها، ثم أُجيز أول تشغيل للجزءB بالنطاق الكامل نفسه دون إعادةA. لا توجد نتيجةB بعد؛ التشغيل الأصلي والقبول الكامل للمرحلة٦ باقيان.',
         'commit_message': 'docs: dispatch first Portal64 legB after recorded clean legA on same source',
         'scope': 'FIRST_ORIGINAL_NORMAL_PORTAL64_LEG_B_DISPATCH_SAME_SOURCE_NO_PHASE_ACCEPTANCE'}
ep = R / '_wf/codex-01a187fc/portal_normal64_legB_dispatch_event_20261113.json'
assert not ep.exists()
ep.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(ep), 'event_sha256': sha(ep.read_bytes()), 'preflight_sha256': sha((O / 'PREFLIGHT.json').read_bytes()),
                  'A_result_sha256': sha(actualpath.read_bytes()), 'A_outcomes': actual['outcomes'], 'label': LABEL, 'work_name': WORK_NAME}))
