"""Bind the reviewed finite failed23 diagnostic to Root's completed original pregate."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
P = B / 'root-startup-formal54-v1/failed23-fixture-pregate-v1'
Q = B / 'root-startup-formal54-v1/failed23-diagnostic-preparation-v1'
E = B / 'root-startup-formal54-v1/failed23-diagnostic-actual-v1'
H = '8e5724b430cd221eed8c7db43f830cd283858dfd'
T = '72c2069c12d402828d654561d4201af02d5da94f'
LABEL = 'DIAG-P6-STARTUP-FIXTURE-FAILED23-A'
WORK_NAME = 'p6-startup-fixture-failed23-a'
sha = lambda raw: hashlib.sha256(raw).hexdigest()

raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(raw)
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['head'] == H and pg['tree'] == T and pg['git_metadata_count'] == 2513
before = json.loads((P / 'BEFORE.json').read_bytes())
after_raw = (P / 'AFTER.json').read_bytes()
assert sha(after_raw) == pg['after_sha256']
after = json.loads(after_raw)
assert before == after and after['head'] == H and after['tree'] == T
assert after['git_metadata_count'] == after['physical_included_count'] == 2513
assert 'deploy/router/bootstrap.toml' not in after['files']
old_preflight = B / 'root-startup-formal54-v1/PREFLIGHT.json'
assert sha(old_preflight.read_bytes()) == 'e0f34bc81586e841ac36c10c149757d5aa8c9f3dc8d8f7e761f00fba00972aa1'
old = json.loads(old_preflight.read_bytes())
assert pg['actual_affected_paths'] == old['actual_affected_paths'] and len(pg['actual_affected_paths']) == 54
preservation_path = B / 'root-startup-formal54-v1/failed23-fixture-preservation-v1/RESULT.json'
preservation = json.loads(preservation_path.read_bytes())
assert preservation['head'] == H and preservation['tree'] == T and preservation['count'] == 2513
pins = preservation['source_pins']
assert len(pins) == 37 and preservation['all321physical'] and preservation['original_normal54_RED_preserved']
assert all(after['files'][name]['sha256'] == value and sha((W / name).read_bytes()) == value for name, value in pins.items())
review = B / 'integrated-review-v1/DELTA_STARTUP_FAILED23_FIXTURE_REVIEW.json'
review_sha = sha(review.read_bytes())
assert review_sha == preservation['Root_review'] == 'f3c6da6637e6cbf636458408cb8b8c5b08836bde73b36f7280d59bfe9f58f6f9'
reviewed = json.loads(review.read_bytes())
assert reviewed['status'] == 'SOURCE_ONLY_C0_EXISTING_OPT_IN_STATUS_PREREQUISITE'
assert reviewed['no_product_or_shared_fixture_or_MF_change'] and reviewed['business_AST_and_all_parameterization_preserved']
assert all(pins[name] == row['sha256'] for name, row in reviewed['sources'].items())
assert sha((Q / 'PREFLIGHT.json').read_bytes()) == '470db90ef58692e061e0dcf533fcd5f969cf9b8f1538fa9ecbbbd48bd3c16242'
scope = json.loads((Q / 'SOURCE_SCOPE_PROOF.json').read_bytes())
assert sha((Q / 'SOURCE_SCOPE_PROOF.json').read_bytes()) == 'e60435fe8675ea343606253c9eff8c6bb34f992e990f260b56318dbb51ddacdd'
assert sha((Q / 'WORKFLOW_BYTE_INVERSE_PROOF.json').read_bytes()) == '2aa3fed0034ff8ff8a17145db7e97aca8535e767815d2e1944ee69830bbb07f1'
assert scope['affected_functions'] == 11 and scope['affected_literal_cases'] == 26
assert scope['selector_strings'] == 15 and scope['selected_literal_cases'] == 23
assert len(scope['excluded_already_passing_cases']) == 3 and scope['original_before_after_case_lists_exact']
assert scope['selected_cases'] == scope['exact_failed_cases']
assert all(after['files'][name]['sha256'] == value for name, value in scope['source33_and_dependency_pins_held'].items())
tool = R / '_wf/codex-01a187fc/run_startup_failed23_exact_params_20261113.py'
assert sha(tool.read_bytes()) == '70355ade76e7bc7b56fabc4ecee70eba9fc8023ddbd2d574ff00fac53fd08aa1'
assert all(sha((R / name).read_bytes()) == value for name, value in scope['canonical_tool_pins'].items())
selectors_raw = (Q / 'SELECTORS.json').read_bytes()
assert sha(selectors_raw) == 'bffc16559f0fd4439f0e14dccc972542fe0956929796753193e3db8ca883faed'
selectors = json.loads(selectors_raw)
assert len(selectors) == 15
effective = {name: sha(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in old['effective6_pins']}
assert effective == old['effective6_pins']
assert effective['docs/spec/readme-answers.md'] == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == H
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
assert not E.exists() and not (R / '.claude/worktrees' / WORK_NAME).exists()
E.mkdir()
(E / 'SELECTORS.json').write_bytes(selectors_raw)
bound = {'status': 'BOUND_TO_ROOT_SOURCE37_AND_ACTUAL_GREEN_ORIGINAL_PG_DIAGNOSTIC23_RELEASED_ONLY',
         'head': H, 'tree': T, 'count': 2513, 'pregate_result_sha256': sha(raw), 'pregate_after_sha256': sha(after_raw),
         'pregate_actual54_exact_original': True, 'source37_pins': pins, 'preservation_result_sha256': sha(preservation_path.read_bytes()),
         'Root_source_review_sha256': review_sha, 'effective6_pins': effective,
         'source_scope_proof_sha256': sha((Q / 'SOURCE_SCOPE_PROOF.json').read_bytes()),
         'workflow_inverse_proof_sha256': sha((Q / 'WORKFLOW_BYTE_INVERSE_PROOF.json').read_bytes()),
         'wrapper_relative': str(tool.relative_to(R)).replace('\\', '/'), 'wrapper_sha256': sha(tool.read_bytes()),
         'selectors_sha256': sha(selectors_raw), 'selectors': selectors, 'selected_actual_case_ids': scope['selected_cases'],
         'excluded_prior_pass3': scope['excluded_already_passing_cases'], 'label': LABEL, 'work_name': WORK_NAME,
         'parent_original_normal54': 'RED23FAIL11764PASS/CLEANce905 remains unchanged; focused23 cannot upgrade it',
         'no_runtime_result_yet': True, 'no_normal64_or_additional_scope_release': True}
(E / 'BINDING.json').write_text(json.dumps(bound, indent=2) + '\n', encoding='utf-8')
state = (f"Exact failed23 DIAGNOSTIC ONLY RELEASED/PENDING originalprocess on source H{H}/T{T}/count2513. "
         f"Root current originalPG actualGREEN/all2513exact RESULT{sha(raw)}/AFTER{sha(after_raw)}, actual54paths exact historical normal54 selection; "
         f"source37=unchanged33+callerfixture4/RootSOURCE_C0{review_sha}/CP715d/static4PASScd94/proof21fa/MF86e3/all321physical held. "
         f"Binding{sha((E / 'BINDING.json').read_bytes())}; frozenAST11fn26cases, exact15strings→23 actualce905failedIDs, excludedPackTrue/ctorReader/Publisher3PASS and no11764 replay. "
         "Finite reviewedwrapper70355 inserts only exacttwo nativebool/string parameterprofiles/sourcepins/actualIDs; wholebyteinverse2aa3 tooriginal4ce1, originalriskguard/3da/845/diagnosticflags/capture/cleanup/da27archive unchanged. "
         f"Prepared preflight470db/scopee604/SELECTORSbffc; upcominglabel{LABEL}/work{WORK_NAME}; no actualdiagnosticresult yet. "
         "OriginalNORMAL54 on8fb/T112b staysRED23FAIL11764PASS/CLEAN2683.5s/ROOTce905/raw452861c9/receipt8c6e23; this focusedleg cannot upgradewholegate or infer11764 positiveIDs not emitted. "
         "Safe refusals and originalsourceRuffimportsort/proofhelperfreezeattempts preserved in sourcepacket; workflow changes do not relabel them. "
         "No production/policy/sharedfixture/RootABI/UID/grant/budget/deadline/productoraclerelaxation. Old243interrupted strictsummaryABSENT and all earlierRED/scopedPASS retained. "
         "NEXT original845diagnosticexact23; archiveactualPASSorFAIL, STOP onfailure/identityissue and notifyRoot+owner; recordterminalsameHFcommit/pushverifythenexplicitcleanrelease. "
         "ParentzeroCurrentW while delegatedp6_gate ownsGit/index/HF dispatch/results only; source4HOLD. ParentPortalW/HTTP5 separate; normal64/sharedinputjoin held pendingactual23+Rootdisposition. "
         "Effective6/answers2b73 qualifiedd4cce fixed, realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance. "
         "Native/default/cohort/VERSION/fullwholegates/HTTPS/SSE/fullB11UI/writes/readers/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. "
         "Latestoriginalsync7331LOCK_HELD/e03c/no lockbreak/cachememorymirrorUNCONFIRMED; source/docs ordinarypushed. PR193 OPEN/DRAFT/noautoMerge. No main/router/LIVE/paid/productionactions.")
prefix = '- اجتاز استكمال تهيئةSTATUS في ملفات الاختبار الأربعة'
event = {'expected_head': H, 'evidence_leaf': 'current-failed23-dispatch-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP OWNERS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator CurrentWGitHF / win-naji; Draft193 | ' + state + ' |',
         'summary_prefix': prefix,
         'summary': '- نجح فحص النسخة الجديدة وثبتت ملفاتها؛ أُجيز تشخيص الحالات٢٣ الفاشلة فقط دون إعادة الحالات الناجحة. لا توجد نتيجة تشغيل جديدة بعد، ونتيجة النطاق الكامل السابقة تبقى غير ناجحة؛ القبول الكامل للمرحلة٦ مفتوح.',
         'commit_message': 'docs: bind exact failed23 diagnostic to preserved fixture source and original pregate',
         'scope': 'SOURCE37_EXACT_FAILED23_DIAGNOSTIC_DISPATCH_ONLY_NO_WHOLE_GATE_UPGRADE'}
eventpath = R / '_wf/codex-01a187fc/startup_failed23_dispatch_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()),
                  'binding_sha256': sha((E / 'BINDING.json').read_bytes()), 'pregate_result_sha256': sha(raw),
                  'head': H, 'tree': T, 'label': LABEL, 'work_name': WORK_NAME}))
