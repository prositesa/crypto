from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
executed = 'c7dcde111b50107ad165f474618c384b33471b14'
gh = 'C:/Program Files/GitHub CLI/gh.exe'


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(w), *args], encoding='utf-8').strip()


assert git('rev-parse', 'HEAD') == executed
assert not git('status', '--porcelain')
review_path = q / 'ROOT_INTEGRATED_ORDERING_REVIEW.json'
review = json.loads(review_path.read_text(encoding='utf-8'))
assert review['status'] == 'CLOSED0_INTEGRATED_ORDERING_SOURCE_BATCH'
assert review['source'] == executed and review['findings'] == []
terminal_path = q / 'TERMINAL_ORDERING_40PASS_E11.json'
terminal = json.loads(terminal_path.read_text(encoding='utf-8'))
assert terminal['source'] == executed and terminal['native']['passed'] == 40
assert terminal['native']['own_label_cid'] == 0
pr_before = json.loads(subprocess.check_output([gh, 'pr', 'view', '142', '--repo', 'prositesa/crypto', '--json', 'title,body,headRefOid,isDraft,url'], encoding='utf-8'))
assert pr_before['headRefOid'] == executed and pr_before['isDraft'] is True
(q / 'PR142_BODY_BEFORE_ORDERING_DELIVERY.json').write_text(json.dumps(pr_before, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
status = ('DELIVERED bounded orderingrepair sourcec7dcde111 after precodeclaimde9df93: Root ONEindependent integratedbatchreview CLOSED0 ROOT_INTEGRATED_ORDERING_REVIEW.json/no findings, exactwhole2productinverse+alloldSTATUSnodes held. Official ROOT142-ORDERING-c7dc TERMINAL GREEN40PASS/0FAIL/0SKIP/0DESELECT/24.14s,22literalfunctions expanded40; originalfailedpendingSTATUSfirst+newlineage/no-selfcancel and actualstatusunlinkIO INTENT->UNKNOWN/noRUN/debt controls passed; receiptPROVEN_CLEAN_AND_UNCHANGED/CID0. Exact HUMANtip/prefix/preflight/Clock/scope/publish_fence/catchUNKNOWN preserved; only originalrevoke movedinsideexistingtry AFTER INTENT BEFOREnewpending. Sourceproofcc452ab6/staticsruff-format-mypy3GREEN, currentdefaultPGc7dcGREEN188/toolde21/inputidentityheld. H1-H5 actual51root/736closure+734unchangedbytes/callee+factoryAST/catalogue/grant/schema qualification8f8bc acceptedsourceonly; no1325replay/nativeH1-H5claim. Terminal416a108e/raw098ba4a3/receipte2a56295 saved same native78-attribution-v1. Prior4+73+385 reusedwithinownqualifications; historicalold6a7 cleanRED1/74nooverflow cause04dd retained, old512overflowUNKNOWN unchanged. Rule61 samefix. NEXT Rootexplicit136claim/lease thenordinarycarrierdependency/newcurrentprep/Claude currenttrain/full188authoritative+ARM/integratedfullgate/release. No physicalCLIterminal/default500/oldARMSTOP/full5_6 acceptance; PR142DRAFT/noautomerge. NormalSync41106 terminalLOCK_HELD recorded/no override/duplicate; Rootcanonicalmirror owns.')
p = w / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
counts = [0, 0, 0, 0]
output = []
for line in lines:
    if line.startswith('- E11:'):
        output.append('- E11: تصحيح تسجيل الخروج نجح في ٤٠ اختبارًا فعليًا، ومنها الحالة التي كانت تفشل وفشل حذف STATUS الذي يحفظ UNKNOWN بلا RUN؛ المراجعة بلا ملاحظات. بقي دمجه في حزمة ١٣٦ والقبول الكامل والنشر؛ لم تُغلق ٥ و٦ بعد.\n')
        counts[0] += 1
    elif line.startswith('- **E11 native78 five-case fixture follow-up CURRENT:**'):
        output.append('- **E11 native78 five-case fixture follow-up CURRENT:** ' + status + '\n')
        counts[1] += 1
    elif line.startswith('| TRAIN7 inherited PR142 RED repair |'):
        output.append('| TRAIN7 inherited PR142 RED repair | Root83 + E11 /root/e11_takeover / win-naji / SAME142 | ' + status + ' |\n')
        counts[2] += 1
    elif line.startswith('ANSWER ') and 'TO ROOT: RELEASE received; exact2 productnodes +twoSTATUS controls +Rule61 claimed BEFORECODE.' in line:
        output.append('ANSWER ' + stamp + ' TO ROOT: Actual40PASS/sourcec7dc clean unchanged/CID0, RootintegratedbatchCLOSED0 and sourceonlyH1-H5 input/callee qualification8f8bc received. Result-only SAME142HF/PRbody carrier authorized; product/test/AGENTS unchanged, executedc7dc and old failures retained. NEXT exact136canonicalclaim/lease beforeordinarydependency, no permissionstop/fullphaseclaim.\n')
        counts[3] += 1
    else:
        output.append(line)
assert counts == [1, 1, 1, 1], counts
p.write_text(''.join(output), encoding='utf-8', newline='')
subprocess.run(['git', '-C', str(w), 'add', '--', 'docs/HANDOFF.md'], check=True)
subprocess.run(['git', '-C', str(w), 'commit', '-m', 'docs: record reviewed account ordering native results'], check=True)
carrier = git('rev-parse', 'HEAD')
assert git('diff', '--name-only', executed, carrier) == 'docs/HANDOFF.md'
assert not git('status', '--porcelain')
qualification = {'status': 'DOC_ONLY_CARRIER_EXECUTED_CODE_TEST_AGENTS_EXACT', 'executed': executed, 'carrier': carrier, 'changed_paths': ['docs/HANDOFF.md'], 'native_packet': str(terminal_path), 'native_packet_sha256': hashlib.sha256(terminal_path.read_bytes()).hexdigest(), 'review_path': str(review_path), 'review_sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(), 'all_other_tracked_bytes_exact': True, 'phase_acceptance': 'OPEN', 'sync': '41106 TERMINAL_LOCK_HELD; no newattempt whileknown83556 active; Rootserializedcanonicalmirror'}
qualification_path = q / 'ORDERING_RESULT_DOC_CARRIER_QUALIFICATION_E11.json'
qualification_path.write_text(json.dumps(qualification, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(w), 'push', 'origin', 'HEAD:refs/heads/codex/p6-private-vault-migration-source'], check=True)
body = f'''The legacy Core FileVault retains backup hardlinks, while SI9 import requires a single-link source. Add a guarded Root stop/prepare transition that retains key custody and SSH, fences restart durably, waits for genuine borrowers and owned Core/portal trees to retire, then uses the fixed uid1001 FD3 CLI to authenticate records and detach only unchanged primary ciphertext.

The current repair batch also fixes physical account-operation ordering when STATUS is pending. Cancellation can append a provider-state row, invalidating the exact HUMAN journal-tip check. Validate that original HUMAN and retain its INTENT before local cleanup, then register the new pending operation after previous work is retired. Preserve publication fences, exact lineage and UNKNOWN on cleanup failure; publication still does not certify physical sign-out or removal.

Validation:
- Current default pregate: GREEN static, 188 affected paths printed, exact tool/input/source identity held.
- Official `ROOT142-ORDERING-c7dc`: **40 passed, 0 failed, 0 skipped, 0 deselected**, Linux x86_64/Python 3.14.8. This includes the original pending-STATUS failure, the two new lineage/cleanup-failure controls and affected physical-operation/recovery controls. Executed source: `{executed}`; clean before/after receipt and container retirement verified.
- One independent integrated ordering review: CLOSED0. Whole product-module inverses, unchanged original STATUS test nodes, Ruff/format/strict mypy and H1–H5 import/callee/fixture/grant/schema input qualification are recorded. No fresh 1,325-test hardening pass is claimed from that source qualification.
- Earlier bounded 385, 73 and four passing cases remain separate, source-qualified evidence; earlier failures and the overflowed diagnostic are retained. Result carrier `{carrier}` changes HANDOFF only; executed product/tests/AGENTS bytes remain exact.

This remains a dependency-held draft. Next: ordinary PR136 dependency integration, current train rebuild and full affected/authoritative acceptance, native ARM checks, required deployment/release and whole-phase acceptance. Physical CLI terminal completion, final storage/role provisioning and the original ARM default-500ms STOP failure remain open. No router data, credentials, LIVE or phase acceptance is implied.
'''
body_path = q / 'PR142_BODY_CURRENT.txt'
body_path.write_text(body, encoding='utf-8')
subprocess.run([gh, 'pr', 'edit', '142', '--repo', 'prositesa/crypto', '--body-file', str(body_path)], check=True)
verified = json.loads(subprocess.check_output([gh, 'pr', 'view', '142', '--repo', 'prositesa/crypto', '--json', 'title,body,headRefOid,isDraft,url'], encoding='utf-8'))
assert verified['headRefOid'] == carrier and verified['body'] == body_path.read_bytes().decode('utf-8')
assert verified['isDraft'] is True and verified['title'] == pr_before['title']
verified_path = q / 'PR142_RESULT_BODY_VERIFIED_E11.json'
verified_path.write_text(json.dumps(verified, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'carrier': carrier, 'qualification_sha256': hashlib.sha256(qualification_path.read_bytes()).hexdigest(), 'pr_body_verified_sha256': hashlib.sha256(verified_path.read_bytes()).hexdigest(), 'review_sha256': qualification['review_sha256']}, indent=2))
