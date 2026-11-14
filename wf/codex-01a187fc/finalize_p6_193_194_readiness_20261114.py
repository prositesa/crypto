"""Finish a Root readiness sheet from measured metadata; no source/Git/HF/test mutation."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-http-runtime-next-v1/normal66-preparation-v1/attempt-002'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
m = json.loads((E / 'MAIN_AND_PR_IDENTITY.json').read_bytes())
MAIN = m['remote_refs']['refs/heads/main']
H = '0e5f8f011fe9b928d407eece3c63c8229194c742'
commits = {'main': MAIN, 'pr193': m['relationships']['pr193']['head'], 'pr194': m['relationships']['pr194']['head'],
           'http': H, 'tested194': '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120'}
tree_files = {'main': 'tree-main', 'pr193': 'tree193', 'pr194': 'tree194', 'http': 'tree-http', 'tested194': 'tree-tested194'}


def parse_tree(raw):
    result = {}
    for row in raw.split(b'\0'):
        if row:
            before, name = row.split(b'\t', 1)
            mode, kind, oid = before.decode('ascii').split()
            result[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return result


trees = {name: parse_tree((E / (leaf + '.stdout.log')).read_bytes()) for name, leaf in tree_files.items()}
docs = ['AGENTS.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/master-prompt.md',
        'docs/spec/dev-error-protection.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
doc_identity = {path: {name: rows.get(path) for name, rows in trees.items()} for path in docs}
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def read_doc(name):
    assert name in docs and name != 'deploy/router/bootstrap.toml'
    safe = name.replace('/', '_')
    cmd = ['git', '-c', 'core.fsmonitor=false', 'show', MAIN + ':' + name]
    with (E / (safe + '.main.stdout.log')).open('xb') as out, (E / (safe + '.main.stderr.log')).open('xb') as err:
        p = subprocess.Popen(cmd, cwd=R, env=env, stdout=out, stderr=err)
        (E / (safe + '.main.PROCESS.json')).write_text(json.dumps({'command': cmd, 'pid': p.pid, 'workflow_pid': os.getpid()}) + '\n', encoding='utf-8')
        code = p.wait()
    raw = (E / (safe + '.main.stdout.log')).read_bytes()
    assert code == 0
    (E / (safe + '.main.RESULT.json')).write_text(json.dumps({'exit': code, 'sha256': sha(raw)}) + '\n', encoding='utf-8')
    return raw


authority = ['docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/master-prompt.md', 'docs/spec/dev-error-protection.md']
main_authority_hashes = {name: sha(read_doc(name)) for name in authority}
authority_equal = {name: {candidate: trees['main'].get(name) == trees[candidate].get(name)
                          for candidate in ('pr193', 'pr194', 'http', 'tested194')} for name in authority}
assert all(all(row.values()) for row in authority_equal.values())
assert main_authority_hashes['docs/spec/readme-answers.md'] == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
ag = read_doc('AGENTS.md').decode('utf-8')
ledger = read_doc('docs/spec/mistakes-ledger.md').decode('utf-8')
assert 'FINAL TRAIN' in ag and 'ONE final carrier train' in ag
assert 'Integration only through trains' in ag
current37 = json.loads((B / 'root-startup-formal54-v1/failed23-fixture-preservation-v1/RESULT.json').read_bytes())['source_pins']
named37_difference = [path for path in current37 if trees['pr193'][path] != trees['tested194'][path]]
assert named37_difference == ['src/trader/sys/service/brain.py']
prior = json.loads((B / 'portal-runtime-next-v1/portal-normal64-v1/PREFLIGHT.json').read_bytes())
joint = B / 'portal-runtime-next-v1/portal-normal64-v1/A_B_SOURCE_BOUND_RESULTS.json'
assert sha(joint.read_bytes()) == '4040fa84af037146e345612fde06cf0b032d19008ae7f584e6875d5b503992ee'
j = json.loads(joint.read_bytes())
assert j['both_original_NORMAL_affected64_pytest_legs_GREEN_only'] and j['A_outcomes'] == j['B_outcomes'] == {'passed': 12536}
assert j['head'] == commits['tested194'] and j['tree'] == 'd38274903e44b1be4c5f08519b595139ab7d41e0'
assert set(m['tested194_to_current194_changes']) == {'docs/HANDOFF.md'}
assert all(row['non_document_changed_count'] == row['unequal_main_input_count'] == 0 for row in m['main_input_deltas'].values())
qualification = {'observed_main': MAIN, 'root_previous_main_snapshot': m['root_prior_main_snapshot'],
                 'main_new_runtime_package_grant_config_delta_since_candidate_bases': 'ZERO: measured Git path/mode/blob metadata, not assumed from commit subjects',
                 'main_changed_document_paths': list(m['main_input_deltas']['http']['all_paths_changed_on_main_since_base']),
                 'document_identity': doc_identity, 'authority_document_same_blob_all_candidates': authority_equal,
                 'main_authority_doc_sha256': main_authority_hashes,
                 'process_document_note': 'AGENTS/HANDOFF/ledger/phase5 report have coordination/process changes to reconcile, not additional src/package/grant/config deltas. Effective product answers/master/precedence/error-protection are exact same blobs.',
                 'component193_named37_difference_from_tested_composition': named37_difference,
                 'gate194_head_to_PR194_difference': 'HANDOFF only, no actual source change',
                 'need_new_runtime_main_dependency_ingestion': False,
                 'recommended_next_before_expensive_HTTP_gate': 'Root ordinary current-main/document-only join into the selected carrier/candidate, resolve shared docs with ownership, verify all runtime/package/grant/config blobs plus source7/effective6 unchanged, then freeze final H/T and original PG once. Do not dispatch old-H66 then replay solely because of a later known doc join.',
                 'reuse': 'Existing194 A/B64, corrected73 and healthy1 stay source-qualified component evidence. A proven process-doc-only join does not by itself require replaying them. If actual inputs/scope differ after integration, qualify that changed scope; do not assume old PG66 remains the final scope.'}
(E / 'DOCUMENT_AND_INPUT_QUALIFICATION.json').write_text(json.dumps(qualification, indent=2) + '\n', encoding='utf-8')
rules = {
    'component_merge': ['AGENTS.md:234-252', 'docs/spec/dev-error-protection.md:4-before-merge', 'docs/spec/readme-answers.md:2026-10-24-Automatically-merge-completed-verified-PRs'],
    'one_final_train': ['AGENTS.md:439', 'AGENTS.md:465-466', 'docs/spec/readme-answers.md:ONE-FINAL-TRAIN-20261109'],
    'scope_and_inputs': ['AGENTS.md:39-41', 'AGENTS.md:254-257', 'AGENTS.md:657-659', 'AGENTS.md:705'],
    'phase_vs_component': ['docs/spec/master-prompt.md:M84-M85', 'AGENTS.md:2-current-full-phase-definition', 'docs/spec/dev-error-protection.md:2-item3'],
    'router_and_native': ['AGENTS.md:router-test-rules', 'docs/spec/readme-answers.md:ONE-FINAL-TRAIN-20261109-until-then-focused-x86-router'],
}
readiness = {'utc': datetime.now(timezone.utc).isoformat(), 'status': 'READINESS_AUDIT_ONLY_NO_MERGE_AUTOMERGE_SOURCE_GIT_HF_OR_TEST_ACTION',
             'metadata_sha256': sha((E / 'MAIN_AND_PR_IDENTITY.json').read_bytes()), 'input_qualification_sha256': sha((E / 'DOCUMENT_AND_INPUT_QUALIFICATION.json').read_bytes()),
             'actual_qualified_scope': {'tested_head': j['head'], 'tested_tree': j['tree'], 'count': 2539,
                    'A': {'passed': 12536, 'root_result': j['A_result_sha256'], 'seconds': j['A_seconds']},
                    'B': {'passed': 12536, 'root_result': j['B_result_sha256'], 'seconds': j['B_seconds']},
                    'kind': 'NORMAL scope-enforcing focused import-graph pytest A/B, complete actual64 inclCurrent54/architecture/hardening/frozen. Not --diagnostic, not a linux_gate gate/tools/full-repo receipt, not ARM/router/native UID/cohort/default/deploy proof.'},
             'pr193': {'actual_head': commits['pr193'], 'draft': m['github_prs']['193']['isDraft'], 'merge_base_latest_main': m['relationships']['pr193']['merge_base_with_latest_main'],
                    '193_is_in_tested194_ancestry': m['193_is_ancestor_of_tested194'],
                    'source_identity_limit': 'Gate0ab is a later combined implementation containing Portal and its dependencies. It cannot be relabeled as a GREEN standalone bbe/8e57 normal54; branch193 factory7b8 differs from reviewed Portal6613, other36 namedpins equal. Original standalone whole54ce905 remains RED historical.',
                    'practical_route': 'Preserve/integrate exact193 in the chosen current-main train with194, whose combined scope was tested. If193 must merge alone, qualify its exact standalone/current-main candidate and own actual affected/native scope instead of borrowing0ab gate identity.',
                    'claim_native_debt': 'Initial CLAIM selected_contract.component.FinalCore explicitly conditions hooks/default on paired Homes/provision/cohort prerequisites; x86 DATA source checks do not prove those physical prerequisites. Root must close the task-specific native/conditional-default acceptance or reconcile the precise final component scope without a waiver; unrelated full B11/UI/VERSION/deploy completion is not automatically a pre-component-merge condition.'},
             'pr194': {'actual_head': commits['pr194'], 'draft': m['github_prs']['194']['isDraft'], 'merge_base_latest_main': m['relationships']['pr194']['merge_base_with_latest_main'],
                    'runtime_source_exact_tested194': True, 'only_post_test_delta': ['docs/HANDOFF.md'],
                    'component_x86_scope_qualification': 'NORMAL64 A+B and preGate5677 complete on combined0ab; source9 reviews634590+08c157, fixture4 deltaf3c6 and unchanged source33 reviews reusable on exact held inputs.',
                    'not_automatic_merge_ready': 'Dependencies/owner exact-head ACKs/current-main carrier/doc reconciliation, task-required focused router/native evidence, final-train authoritative gate and ONE closed integrated review still need evidence. Empty GitHub checks/reviewDecision and isDraft are not acceptance.'},
             'before_merge_both': ['Confirm narrow actual component scope is complete; preserve explicit native/default obligations that belong to this component, not infer source-only or x86 DATA as native approval.',
                                  'Resolve actual dependency order/inclusion and ordinary current-main carrier identity. PR193 is not identical to the tested combined194;94e6 is code-identical to0ab with HF only.',
                                  'Default remaining5/6 route is ONE final carrier: per-piece preGate and affected focused x86/router legs, then ONE serial whole x86 gate, ONE routerA/B and ONE integrated batch review, exact expected-head ACK and verified ordinary merges. No intermediate whole gates without the stated measured exception.',
                                  'If another owner truly cannot proceed without a piece on main or an urgent defect requires early merge, document that measured exception before its merge-supporting gate; existing gates/review/source/verified-merge rules still apply. No such exception is established merely by these passes.',
                                  'Refresh stale PR descriptions to final source/actual results/remaining scope under Root; do not leave old UNRUN/WIP descriptions as current facts.',
                                  'Do not require the ENTIRE Phase6 acceptance/UI/assets/VERSION/default/deployment to finish before any bounded component merge merely because phase remains open; apply the actual component/train merge conditions. Full phase closure remains a separate explicit acceptance decision.'],
             'http66_gate_decision': qualification['recommended_next_before_expensive_HTTP_gate'],
             'native_cohort_boundary': 'Focused native/router legs required by piece/train rules are not interchangeable with physical1001/1002/1003/1120/113x cohort/installed-release/default proof. Actual task-native obligations remain open when unmeasured; whole-phase-wide cohort/default gates are not silently imposed on unrelated component merges. No router run, real sign-in/paid/probe or role expansion authorized by this audit.',
             'full_phase_acceptance': 'Still OPEN: actual end-to-end/native/default/cohort/remaining B11/TLS-SSE/writes/assets/VERSION/history/full phase gates/integrated acceptance/final train/verified merges/release/deploy/current shared memory. Component merge or these A/B receipts alone does not close Phase6.',
             'rules': rules, 'dispatch': 'Normal66 wrapper prepared only; Root review/final qualified source/new originalPG scope/actual73CLEAN required. NO dispatch authority from this artifact.'}
(E / 'READINESS.json').write_text(json.dumps(readiness, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
text = (
    'ورقة جاهزية Root لطلبَي193/194 وتحضير66 — قراءة فقط، لا تفويض دمج أو تشغيل.\n\n'
    '1. ما ثبت: مصدر0ab339b/tree d382/2539 اجتاز المسارات64 الفعلية كاملة في NORMAL pytest-A وB،12536 نجاحًا لكل جزء،CLEAN، بلا تجاوز أو deselection. يشمل النطاق الحالي54 والمعمارية والحماية وfrozen. ليست هذه إيصال linux_gate gate الكامل/خطوةtools ولا إثباتARM أوUID أوcohort أوdefault/deploy.\n\n'
    '2. الهوية:193=bbe787، وهو سلف النسخة المجمعة المختبرة؛ ليس هو0ab. منSource37 يختلفbrain.py وحده7b8 مقابل6613 المعلن للبوابة؛ توجد كذلك إضافات البوابة واعتمادياتها. لا تنقل12536A/B إلى قبول193 منفردًا، ولا ترقّ23 diagnostic إلى whole54GREEN.194=94e6 يختلف عن0ab فيHANDOFF وحده؛ مصدر تشغيله هو نفسه، فلا مبرر لإعادةA/B بسبب هذا التوثيق.\n\n'
    '3. main المقاس وصل5b585 بعدf58. لا أي تغييرمسار/بصمةغيرتوثيقي منقاعدةكلcandidate إلىmain؛ لاP5source/package/grant/config جديد مفقود. تغيرتAGENTS/HANDOFF/phase5report/ledger/readme، لكنreadme والmaster والprecedence وdev-error هي نفسblobs تمامًا فيكلالنسخ، وreadme2b73. بقيت مصالحةتنسيق/قواعدعمل ووثائقومرجعيةcarrierالحالي، لا ديندمجمصدرتشغيل جديد. القرارالعملي: Root يدمجmainالتوثيقي العادي الآن فيcandidate/carrierقبلبوابة66المكلفة، يتحققالمدخلاتودونتغيرRuntime ثم يجمدH/T ويأخذactualPGالنهائي مرةواحدة. لايعيدالفحوصالمقبولة لمجردهذاdocjoin.\n\n'
    '4. قبلالدمج: AGENTS234-252 تشترط اكتمالنطاقالمكوّن، مراجعةمتكاملةمغلقة وبواباتمطلوبةGREENللمصدرالمدمج، وتحققexpectedhead/ordinarymerge/inclusion. قاعدةFINALTRAIN439 و465 وقرار20261109 تجعلالمسارالعادي قطارًاواحدًاعلىmainالحالي، بفحوصالمكوناتالمتأثرةx86/router ثمبوابةx86شاملةواحدة وrouterA/B ومراجعةواحدة. الاستثناءمحدودلحاجةموثقةلـmain أوعيبعاجل، ويُكتبسببهقبلبوابته؛ ليساستثناءًمنالفحوص.\n\n'
    '5. native والمرحلة: لايصحاعتبارDataUIDللـx86 قبولًاللـnativecohort. وثيقةclaim193 الأصلية تقيدhooks/defaultبـHomes/provision/cohort؛ يجبإغلاقماينتمي فعلًا لنطاقالمكوّن أوتحديدscopeنهائيصحيحبلامصادرةللالتزام. بالمقابل لايفرضغيابUI/VERSION/TLS/default/deployالخاصبإقفالالمرحلةكلها شرطًا جديدًاعلىكلcomponentmerge. يجبفصلfocusedrouter/task-nativeعنfullphaseacceptance.\n\n'
    '6. الحالة:193/194OPEN/DRAFT، بلاautoMerge وبلاCIchecks؛ الوصفانقديمانويحتاجانتصحيحRoot قبلالجاهزية. لاmergeولاautoMergeولاtestsأوnativeأوpaidأوتعديلGit/HF/sourceبهذهالورقة.66 تغيرguardواحد64→66 وعكسالبايتكامل؛H0e5f/PG66 الحالي تحضيرفقطحتىfreezeالنهائيومراجعةRoot.\n'
)
(E / 'READINESS.txt').write_text(text, encoding='utf-8')
print(json.dumps({'readiness_sha256': sha((E / 'READINESS.json').read_bytes()), 'text_sha256': sha((E / 'READINESS.txt').read_bytes()),
                  'doc_input_qualification_sha256': sha((E / 'DOCUMENT_AND_INPUT_QUALIFICATION.json').read_bytes()),
                  'main': MAIN, 'authority_documents_all_same': True, 'main_new_non_doc_inputs': 0,
                  '193_named37_differences': named37_difference, 'status': 'HOLD_READINESS_ONLY_NO_DISPATCH'}))
