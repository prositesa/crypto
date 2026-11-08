from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
proof = q / 'ORDERING_REMEDY_SOURCE_PROOF_E11.json'
proof_sha = hashlib.sha256(proof.read_bytes()).hexdigest()
assert proof_sha == 'cc452ab641a3b74a8558421ead06c7fe58607bacd0fcba2581411bcd3a7b3b06'
p = w / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
lines = text.splitlines(keepends=True)
status = ('SOURCE AUTHORED SAME142 after precodeclaimde9df93: EXACT2productnodes remove callerrevoke and call originalruntime.revoke inside existingpreparetry AFTER actualINTENT BEFORE contextcapture/new_pending. ExactwholeAdmin/operationAST inverses prove ONLYcallsite change; HUMANexacttip/prefix/preflight/Clock/scope/publish_fence/catchUNKNOWN/ALLotherproduct/config/deploy/dependency bytes unchanged. Added2 actualoriginalSTATUS/journal/files controls: HUMAN->INTENT->originalstateappend->PUBLISHED/RUN withoutselfcancel and realstatusunlinkIO failure retains INTENT->UNKNOWN/noRUN/pendingempty/debt. ALLoldtestmoduleAST exact afternew2/imports inverse; Rule61 samefix with AGENTSbyteinverse. Ruff/format/strictmypy3 GREEN; proofcc452ab6 pins13 unchanged original runtime/schema/grant/fixture inputs, no blind hash/grant edits. Actualafter NATIVE_UNRUN, ONEintegratedbatchreview/currentdefaultPG/printedall-owner scope/affectednative/full/ARM/merge/release/whole5_6 OPEN. Historical actual6a7 ONLYobserver cleanRED1/6.97s/CID0, 74events/nooverflow/all13sourceAST/nativeCode exact proves oldrevoke actualProviderStateappend thenprepare1191 tiprefusal; packet04dd75c1 preserved. Old3b4b4PASS +73/385 reused, old512overflowUNKNOWN retained. No136/SYSTEM/Source/PAPER edits; normalSync41106 alreadyrunning/no duplicate/override.')
counts = [0, 0, 0]
output = []
for line in lines:
    if line.startswith('- E11:'):
        output.append('- E11: تصحيح ترتيب تسجيل الخروج مكتوب، ومعه اختبار يحفظ تسلسل HUMAN ثم INTENT ثم الإلغاء والنشر، واختبار لفشل حذف STATUS يحفظ UNKNOWN بلا RUN. فحوص المصدر الساكنة ناجحة؛ فحص التشغيل والمراجعة والقبول الكامل باقية، والأربع الناجحة محفوظة.\n')
        counts[0] += 1
    elif line.startswith('- **E11 native78 five-case fixture follow-up CURRENT:**'):
        output.append('- **E11 native78 five-case fixture follow-up CURRENT:** ' + status + '\n')
        counts[1] += 1
    elif line.startswith('| TRAIN7 inherited PR142 RED repair |'):
        output.append('| TRAIN7 inherited PR142 RED repair | Root83 + E11 /root/e11_takeover / win-naji / SAME142 | ' + status + ' |\n')
        counts[2] += 1
    else:
        output.append(line)
assert counts == [1, 1, 1], counts
p.write_text(''.join(output), encoding='utf-8', newline='')
subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(q / 'prove_ordering_remedy_e11.py')], check=True)
assert hashlib.sha256(proof.read_bytes()).hexdigest() == proof_sha
paths = ['src/trader/sys/service/brain_admin.py', 'src/trader/sys/service/brain_account_operation.py', 'tests/unit/service/test_brain_account_status.py', 'AGENTS.md', 'docs/HANDOFF.md']
subprocess.run(['git', '-C', str(w), 'add', '--', *paths], check=True)
subprocess.run(['git', '-C', str(w), 'commit', '-m', 'fix: retain account operation intent before status retirement'], check=True)
head = subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip()
assert not subprocess.check_output(['git', '-C', str(w), 'status', '--porcelain'], encoding='utf-8').strip()
packet = {'status': 'CLEAN_SOURCE_FREEZE_NATIVE_AFTER_UNRUN', 'utc': datetime.now(UTC).isoformat(), 'head': head, 'precode_claim': 'de9df93cd5c0cd48a7f7d50ee9fe3d00df0fed4b', 'proof': str(proof), 'proof_sha256': proof_sha, 'source_sha256': {path: hashlib.sha256((w / path).read_bytes()).hexdigest() for path in paths}, 'current_default_pregate': 'NEXT', 'native_after': 'UNRUN', 'integrated_root_review': 'OPEN', 'sync': '41106 alreadyrunning; no second invocation/override per Root'}
(q / 'ORDERING_REMEDY_FREEZE_E11.json').write_text(json.dumps(packet, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(w), 'push', 'origin', 'HEAD:refs/heads/codex/p6-private-vault-migration-source'], check=True)
print('SOURCE_FREEZE=' + head)
print('FREEZE_SHA256=' + hashlib.sha256((q / 'ORDERING_REMEDY_FREEZE_E11.json').read_bytes()).hexdigest())
