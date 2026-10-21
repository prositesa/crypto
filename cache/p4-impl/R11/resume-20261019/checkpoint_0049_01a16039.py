"""Update the existing shared handoff/memory after both frozen-epoch audits closed."""
import hashlib
import json
from pathlib import Path
import re

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
freeze = json.loads((here / 'minimum-feasibility-v1/combined-before-01a16039.json').read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
hf = root / 'docs/HANDOFF.md'
answers = root / 'docs/spec/readme-answers.md'
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'
note = memory / 'project_ai-trader-desktop.md'
for p in (hf, answers):
    assert sha(p) == freeze['pins'][p.relative_to(root).as_posix()]
for p in (index, note):
    assert sha(p) == freeze['shared_memory_pins'][str(p)]
for name, digest in [('combined-root-audit-01a16039-v1.json', '7ee9fa89f2c7066a9f323946fb8bcdad4680fc5a659c6ee7a0ad3bfdd1cce767'),
                     ('combined-independent-full-audit-01a16039.json', '1f56acb20ae84fbd104d4f626a59063a9acc9cd2626abf4eec65fdcbade3ba96')]:
    assert sha(here / 'minimum-feasibility-v1' / name) == digest
before = {str(p): sha(p) for p in (hf, answers, index, note)}
text = hf.read_bytes().decode('utf-8')
start = text.index('  تحديث2026-10-22: DeepSeek')
end = text.index('\n\n- 2026-10-21، استكمال Codex', start)
text = text[:start] + '''  تحديث2026-10-22: بوابة R11-STAGEA-MINIMUM أصبحت GREEN: نجح24071 اختبارًا في كل
  تشغيل مع الديون الأصلية فقط؛ أغلق التدقيقان مع ثبات967 ملفًا والذاكرة. بقية R11 مستمرة.
  ثبت فشل محاولة DeepSeek على الراوتر بمهلة فحص الإصدار/المساعدة، وسبب المهلة غير محسوم.
  مرشح تشخيصي اجتاز76 اختبارًا وتثبيتًا فعليًا معزولًا على ARM64؛ المراجعة الثانية جارية.
  يستمر العمل بالتوازي؛ نموذج خزنة Linux داخل cache فقط، دون حساب أو استهلاك نموذج.''' + text[end:]
marker = re.search(r'(?m)^## Now .*\n', text)
assert marker
checkpoint = '''
- 2026-10-22 00:49 Riyadh SAME win-naji/Codex01a16039: USER reaffirms every possible
  task in parallel until usage exhaustion, SAME checkout/main/shared memory.
  COMBINED FULL R11-STAGEA-MINIMUM/run-0001 GREEN at clean main12f47ec5,
  host1949.418s, exact24071PASS/leg, original5failed+3collect+115skip/leg, zero
  deselect,6mypy errors exact. Root audit7ee9fa89 + independent1f56acb2 close
  all16 RAW failure fingerprints/IDs, tools/image/locks/baseline and all967/SAME2
  against freezeee7781d0 BEFORE these edits. No ledger/limit/skip/timeout change.
  Component label is not roadmap L<n>; no owner-order inference. Accept ONLY combined
  native StageA/loopback batch correction/minimum feasibility component at this epoch.
  Original fullRED/focusedRED/INFRA/68comparison/3100risk retained; no repeated checks.
  FullR11/ENTRY/FullRiskGate/evaluate/recheck/effective18P/nonflat/durability/economic
  acceptance remains incomplete. No account/provider/mail/LIVE calls.
  NEXT exact5 actual-path CLAIM, SAME R11 helper r11_feasibility under root:
  src/trader/risk/paper_config.py; src/trader/risk/memory_store.py;
  src/trader/admin/ctl/virtual_account.py; tests/unit/ctl/test_paper_fee_wiring.py;
  NEW tests/unit/ctl/test_native_risk_policy_binding.py. Bind checked configured
  limits/status/families/RiskMethod/funding intervals/eight known controls to original
  configuration; preserve fee/T/financial verifier/audit/cash/CAS behavior. Cache-only
  native-configured-binding-v1 first runtime SIGKILL retained: pytest dataclass failure
  repr consumed memory; --tb=line exposed actual context Decimal scale mismatch.
  Read-only finite probe finds equal numerical values/financialapproval TRUE; repair
  only exact numeric context comparison, no tolerance, native source shape/identity
  guards unchanged. Candidate repair/focus/review before adoption after claim sync.
  PROVIDER actual v1 terminal proved by successful SSH: JOB_FAILED/TimeoutExpired at
  vendor-version-help, install/verification null. router-v1-terminal-identity-01a16039
  fb475df1 proves exact public source/job/worker/result bytes, free oldlock, absent
  prefix/launcher. Sourcefe6ef143/job51bc48a6232e4cc1b2776b5346326a0e/result485d134f.
  SSH transport timeouts and actual vendor timeout distinct; cause unknown. Pure
  resources e9dbf385 is not causal proof. No oldjob retry/deletion/PID signal.
  v5 CACHE diagnostic source7188ab71/tests09f92109/fixturea1fe5dbe checks exact old
  source/records/modes/currentUID/freeoldlock/absentpublications before allocation AND
  inside worker; historical v5 never relaunches, direct install CLI refused. Same
  900/90/15/20/2/5seconds/16KiBstreams/32KiBmetadata limits. Probe version/help records
  closed classes/counts/hashes/resource counters, distinguishes spawn/drain/wait/
  cleanup without output/env/account text. Packetbb574f58/rootreview2b7e9f2a preserve
  old58test AST/assertions plus one explicit previous-fixture setUp call and18new.
  Linux76/0skip, Windows40/skip36. Real sterile ARM64 missingwheel refusal/no-relaunch
  PASS; officialwheel actualCLI install+independentcheck JOB_SUCCEEDED74.672s,
  terminal11270bytes. Oldrecords unchanged, no HOMEoverride/injection/accounts/model.
  This is not router success. Inactive additive15manifest4aecec18 preserves14/settings,
  rootproposalreview4a78466c; peer2/precopy/normaldeploy/actualterminal still pending.
  SECURITY CACHE ONLY: key269d011a/385 A/B x64+ARM64 reviewed. Secret/Masker packet
  de8b92c6/125 A/B x64+ARM64/finalstatics0, root1299f27f proves candidate9/raw12 and
  allproduction4 AST namespace/docs only. KeyIntake packet9cc5d4e0/source22f2c4e0,
  peerbe4fa02c: owned FIFO1KiB/closederrors/alwaysclose/payload+partialkey held-reference
  wipe/register raw+tvk1 without publicrenderer.553unique perleg =548unchanged AST+
  5strengthened in final9cases;3statics0;7behavioralmutants killed. No final whole553
  rerun or ARM64 extension claimed. Previous125/385 packets unchanged.
  No actual safebox source/MANIFEST/root/crypto/storage/mail/outage-heartbeat adoption.
  NominalSI3 afterP4-V plus frozenAR-SB-02/Pydantic closure design conflicts remain
  explicit, no shim/invariant waiver. NEXT native5 cache focus+review then actual,
  provider peer/precopy/normaldeploy+read-only terminal, KeyIntake ARM64 evidence.

- Historical 00:12 checkpoint below is superseded by the completed full gate and
  actual failed router terminal above; retained for failure/provenance chronology.
'''
text = text[:marker.end()] + checkpoint + text[marker.end():]
lines = text.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('| Official provider account/subscription login'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME install follow-up. v4f router JOB_FAILED/TimeoutExpired proved, cause unknown; old bytes preserved. v5 cache7188 Linux76/realCLI PASS+rootreview, peer2/precopy/additive15 normaldeploy pending. Exact cache/tests/evidence/manifest/docs claimed. Preserve Grok; FREE-ONLY/no paid use, human login later. No account/model/forwarding/LIVE. '
        lines[i] = '|'.join(cells)
    if line.startswith('| P4 chunk B (R8-R14'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME R11 parallel. Combined StageA/loopback/minimum GREEN R11-STAGEA-MINIMUM/run0001 exact24071/leg; root7ee9+peer1f56/source967/SAME2 closed. NEW exact5path claim paper_config.py/memory_store.py/virtual_account.py/test_paper_fee_wiring.py +NEWtest_native_risk_policy_binding.py, detailed Now; candidate repair/focus/review before adoption after claim sync. OriginalRED retained. FullR11/ENTRY/nonflat/durability/economic incomplete. '
        lines[i] = '|'.join(cells)
new_hf = ''.join(lines).encode('utf-8')
new_answers = answers.read_bytes() + '''

## Continue all possible work in parallel until usage exhaustion (2026-10-22)

المستخدم: «كمل كل شي تقدر بالتوازي الى ان ينتهي الرصيد».
Reaffirms the existing parallel continuation and persistence instruction. Continue
disjoint unfinished work in the SAME checkout/main/shared memory, publish bounded
results and exact handoffs, and reuse completed checks. This changes scheduling and
persistence only; original financial limits, dependency gates, credential protection,
FREE-ONLY DeepSeek account use and existing LIVE authorization stay binding.
'''.encode('utf-8')
new_index = index.read_bytes().decode('utf-8')
old_first = new_index.splitlines()[0]
new_index = new_index.replace(old_first, '- [AI trader desktop app](project_ai-trader-desktop.md) - SAME parallel: combined R11 gate24071/leg GREEN/root+peer closed; native policy5 next; router DeepSeek FAILED/v5 local proof; vault cache foundations reviewed (2026-10-22)', 1)
new_note = note.read_bytes().decode('utf-8')
boundaries = list(re.finditer(r'(?m)^---\r*$', new_note))
assert len(boundaries) >= 2
at = boundaries[1].end()
memory_checkpoint = '''

CURRENT 2026-10-22 00:49 SAME win-naji/Codex01a16039: user reaffirms every possible
task in parallel until usage exhaustion. Combined R11-STAGEA-MINIMUM/run0001 GREEN
at12f47ec5,24071PASS eachleg/original5failed3collect115skip+6mypy exact,zero deselect.
Root7ee9fa89+peer1f56acb2 close all16raw fingerprints/source967/SAME2 before docs.
Accept bounded combined nativeStageA/loopback/minimum only, not fullR11/ENTRY.
NEXT exact5CLAIM in existingHF: paper_config.py,memory_store.py,virtual_account.py,
test_paper_fee_wiring.py,NEWtest_native_risk_policy_binding.py. Candidate cache only;
canonical Decimal scale mismatch caused firstRED/pytest repr OOM, financial values
equal. Repair exactnumeric context comparison only/no tolerance/sourceguard change,
focus/review then adopt after publishedclaim. Keep originalRED and no repeated checks.
DeepSeek actual router v1 FAILED/TimeoutExpired during vendor-version-help, null
install/verify, cause unknown. Pure exact records/source+oldlockfree+prefix/launcher
absent receiptfb475df1; never relaunch/delete oldjob. v5 cache7188/tests09f9 packet
bb574f58/root2b7e9f2a, Linux76+realARM64CLI missing/fullPASS74.672s, same budgets,
oldbytes preserved, guarded newone-shot diagnostics. Inactive additive15manifest
4aecec18 retains14/settings. Peer2/precopy/normaldeploy/read-onlyterminal NEXT.
No routerv5 success/account/model/LIVE claim. FREEONLY official humanlogin later.
SI3/L6 cache foundations: key385 A/B x64+ARM64 reviewed; SecretMasker125 A/B both
architectures,root1299f27f. KeyIntake packet9cc5d4e0/source22f2c4e0/peerbe4fa02c,
ownedFIFO1024/alwaysclose/closederrors/heldreferencewipe/raw+tvk1 registration.
Unique553/leg by548unchanged+5strengthened in final9;statics0,7mutants killed.
ARM64 extension debt; no actualsource/MANIFEST/roots/crypto/storage/mail/outage runtime.
SI3 afterP4-V/frozenAR-SB-02+Pydantic design conflicts remain, no waiver.
Latest details/pins/exact nextsteps in existing HF; below CURRENT notes historical.
'''
new_note = new_note[:at] + memory_checkpoint + new_note[at:]
updates = {hf: new_hf, answers: new_answers, index: new_index.encode(), note: new_note.encode()}
assert all(sha(p) == before[str(p)] for p in updates)
for p, data in updates.items():
    p.write_bytes(data)
receipt = {'before': before, 'after': {str(p): sha(p) for p in updates},
           'gate_root_and_peer_closed_before_edits': True, 'same_existing_files_in_place': True}
out = here / 'checkpoint-0049-01a16039.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
