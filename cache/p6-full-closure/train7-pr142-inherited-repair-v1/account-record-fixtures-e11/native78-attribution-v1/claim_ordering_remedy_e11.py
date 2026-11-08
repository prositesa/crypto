from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
head = subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip()
assert head == '6a7b771bcb8ac91d0c642a925f8c6f17a7b59189'
assert not subprocess.check_output(['git', '-C', str(w), 'status', '--porcelain'], encoding='utf-8').strip()
plans = {p: hashlib.sha256((r / p).read_bytes()).hexdigest() for p in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')}
assert list(plans.values()) == ['d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2', '0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216']
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
status = ('Measured actual ONLYobserver ROOT142-OBS-6a7b cleanRED1/6.97s/CID0; 74events/nooverflow, all13 original sourceAST/nativeCode maps exact, proof04dd75c1. Original revoke appends actual ProviderStateRecord before prepare1191 exactHUMANtip guard, yielding PENDING_OR_BROKEN. Prior3b4b fourPASS and original73+385 retained/reused; historical512overflow remainsUNKNOWN. Root READ/RELEASED measuredproposal1cae462: E11 /root/e11_takeover / win-naji CLAIM BEFORECODE SAME142 exact BrainAdmin._action remove pre-prepare revoke +AccountOperationOwner.prepare originalrevoke INSIDE existingtry AFTER durableINTENT BEFORE contextcapture/new_pending. Original HUMANtip/prefix/preflight/Clock/scope/publish_fence/catchUNKNOWN unchanged; no suffixallowlist/skipflag/newAPI/owner/selfcancel. Lease adds two genuine pendingSTATUS lineage-positive and realstatusunlinkfailure UNKNOWN/noRUN controls; old3foreignHUMAN +directvalidmissingrunner/replay and affectedphysical controls held. Rule61 samefix. Currentplans d89bdc11/brain0b990ed qualified, samecurrentP6 B7/STATUS/account lifecycle; no independent expansion. Source/nativeafterUNRUN, currentstatics/defaultPG/ONEintegratedbatchreview/currentaffectednative/full/ARM/merge/release/whole5_6 OPEN. No136/SYSTEM/Source/PAPER edits. Normal sync41106 alreadyrunning while Recon83556 known; no duplicate/kill/override, Roothandlescanonical serialization.')
p = w / 'docs/HANDOFF.md'
old = p.read_text(encoding='utf-8')
lines = old.splitlines(keepends=True)
counts = {'summary': 0, 'now': 0, 'row': 0}
out = []
for line in lines:
    if line.startswith('- E11:'):
        out.append('- E11: سبب رفض تسجيل الخروج ثبت فعليًا دون امتلاء الرصد: إلغاء STATUS يضيف سجل حالة قبل تجهيز العملية. استلمت إصلاح ترتيب HUMAN ثم INTENT ثم الإلغاء قبل تسجيل العملية الجديدة، مع اختبار نجاح وفشل حذف حقيقي؛ الأربع الناجحة محفوظة.\n')
        counts['summary'] += 1
    elif line.startswith('- **E11 native78 five-case fixture follow-up CURRENT:**'):
        out.append('- **E11 native78 five-case fixture follow-up CURRENT:** ' + status + '\n')
        out.append('\nANSWER ' + stamp + ' TO ROOT: RELEASE received; exact2 productnodes +twoSTATUS controls +Rule61 claimed BEFORECODE. Actual6a7 diagnostic74events identifies prepare1191 after realstateappend; measured04dd/proposal1cae preserved. No productedit yet; claim/push then source/statics/currentPG, Root ONEintegratedbatch review beforemerge.\n')
        counts['now'] += 1
    elif line.startswith('| TRAIN7 inherited PR142 RED repair |'):
        out.append('| TRAIN7 inherited PR142 RED repair | Root83 + E11 /root/e11_takeover / win-naji / SAME142 | ' + status + ' |\n')
        counts['row'] += 1
    else:
        out.append(line)
assert counts == {'summary': 1, 'now': 1, 'row': 1}, counts
p.write_text(''.join(out), encoding='utf-8', newline='')
subprocess.run(['git', '-C', str(w), 'add', '--', 'docs/HANDOFF.md'], check=True)
subprocess.run(['git', '-C', str(w), 'commit', '-m', 'docs: claim measured account operation ordering remedy'], check=True)
new_head = subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip()
assert subprocess.check_output(['git', '-C', str(w), 'diff', '--name-only', head, new_head], encoding='utf-8').strip() == 'docs/HANDOFF.md'
(q / 'ORDERING_REMEDY_PRE_CODE_CLAIM_E11.json').write_text(json.dumps({'head': new_head, 'before': head, 'owner': '/root/e11_takeover', 'machine': 'win-naji', 'plans': plans, 'status': 'CLAIMED_BEFORE_CODE', 'source_lease': ['BrainAdmin._action', 'AccountOperationOwner.prepare', 'two new tests in test_brain_account_status.py', 'Rule61 + current HANDOFF'], 'sync': '41106 running known, no new launch per Root'}, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(w), 'push', 'origin', 'HEAD:refs/heads/codex/p6-private-vault-migration-source'], check=True)
print('PRE_CODE_CLAIM=' + new_head)
