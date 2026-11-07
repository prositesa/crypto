from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
STATUS = ROOT / '.cache/p6-full-closure/p5-native-authority-status-20261107'
WORK = ROOT / '.claude/worktrees/p5-status-native-verification'

def git(work, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=work, encoding='utf-8').strip()

def finish(work, branch, message):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check'], cwd=work, check=True)
    subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=work, check=True)
    subprocess.run(['git', 'commit', '-m', message], cwd=work, check=True)
    subprocess.run(['git', 'push', 'origin', branch], cwd=work, check=True)
    head = git(work, 'rev-parse', 'HEAD')
    assert git(work, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
    return head

def replace_status(text, body):
    text, n = re.subn(r'^- \*\*P5 native authority status verification CURRENT:\*\* .*$', '- **P5 native authority status verification CURRENT:** ' + body, text, flags=re.M)
    assert n == 1
    lines = text.splitlines()
    ids = [i for i, line in enumerate(lines) if line.startswith('| P5 native authority status verification |')]
    assert len(ids) == 1
    lines[ids[0]] = '| P5 native authority status verification | Root check owner / UID source author / win-naji | ' + body + ' |'
    return '\n'.join(lines) + '\n'

assert git(ROOT, 'status', '--porcelain') == git(WORK, 'status', '--porcelain') == ''
result = json.loads((STATUS / 'RESULT.json').read_text(encoding='utf-8'))
assert result['actual_report']['outcomes'] == {'failed': 1, 'passed': 25}
assert result['after'] == result['own_remaining_containers'] == []
failure = ('FIRST exact status4 native Linux B on d1358632 (all non-HANDOFF bytes equal UID8abdfc8c1) is retained RED: 25 PASS / 1 FAIL, '
           'raw449853045aed4fde04ac02819cfdadfffa978a51b02b2e677e708859c625c669, full2475/ZIP6f10252c. '
           'The new real-SystemClock20k fixture failed before target: AuditLog.append opens a nested transaction inside its existing Writer transaction. '
           'All source/index/physical/archive/caller/image guards held and ownCID0; no product failure or fresh26-pass claim. '
           'UID authored the exact one-attribute append_pending remedy on d1049ed64f3799e889939aceb0d453f802ecf9f4; corrected whole test SHA d7f0785b258b81c5c27153c4f3199aa1630a271af300cfc7ef97c0c8df3ba334. '
           'Root verification lease now allows ONLY mirroring that exact test blob, with inverse one-attribute proof and every other non-HANDOFF input held8ab. '
           'Next: commit the exact remedy, freeze current source and run ONLY the failed case; do not replay25 or import unfinished PR134 factory. '
           'Evidence .cache/p6-full-closure/p5-native-authority-status-20261107; full runtime and phase acceptance OPEN.')

path = WORK / 'docs/HANDOFF.md'
before = path.read_bytes()
text = replace_status(before.decode('utf-8'), failure)
text = text.replace('## Summary for the user\n\n', '## Summary for the user\n\n- فحص قراءة الصلاحيات: ٢٥ نجحت وحالة تجهيز واحدة فشلت قبل المنتج؛ الإصلاح الأصلي بسطر واحد جاهز، وإعادة الفاشلة وحدها لم تبدأ.\n', 1)
assert path.read_bytes() == before
path.write_text(text, encoding='utf-8', newline='\n')
failure_head = finish(WORK, 'codex/p5-status-native-verification', 'docs: retain native status 25-pass one-fixture-failure before exact remedy')

claim = {
    'owner': 'E11 author / Root integrated review / win-naji',
    'branch': 'codex/p6-private-vault-migration-source',
    'base': 'ac03504caa881d1709216d774099db4f3b02fd06',
    'incoming': 'claude/train-20261107b delivered carrier; verify exact current head before merge',
    'reviewed_incoming': 'ffcb3e0c89c7d14be942ecf421ab47bfcbc2e3e7',
    'gated_incoming': '8b29963be962e7557c78dcead42bf28420b16feb',
    'resolution_proposal': '.cache/p6-foundation-3588/train6-readonly-proposal/CURRENT_TRAIN6_FOUNDATION_INTEGRATION_PROPOSAL.json',
    'ordinary_integration': 'Preserve every merge stage and actual parent. Keep actual delivered train read/codec algorithms, current Root Safety/Brain lifetimes and every parent assertion; no whole unready PR134 import or app transplant.',
    'status4_port': 'Only exact 8ab four-file delta with d1049 one-attribute fixture remedy. Preserve original Root RLock and train read algorithms. Root owns failed1 verification; no duplicate run.',
    'new_source_lease': ['src/trader/sys/control/authority.py', 'tests/unit/control/test_authority.py', 'tests/unit/service/test_control_runtime.py'],
    'guard': 'Before ID/since filtering in _durable_void, one real owned Clock UTC observation: unreadable/invalid current time or timestamp-bearing history row outside 0..now means HELD. Preserve note bytes and original missing-time grant semantics. Preserve status_nowait, RLock, LIVE/lifetime rules. No global reduce/mint_venue gate.',
    'evidence': 'Retain old strict decoder and new-decoder/old-authority causal controls; actual stored note, Store/EJ/fallback reopen, restore/go_live refusal plus ordinary nonfuture control. No host time change or budget relaxation.',
    'load': 'No full gate released. Train6 full gate has priority; Root total <=2 Docker slots. Notify Root before new native dispatch.',
    'phase_accepted': False,
}
(Q / 'CURRENT_TRAIN6_FOUNDATION_RESOLUTION_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
body = ('CLAIM BEFORE SOURCE: E11 continues SAME PR142 on ac03504c, ordinary integration of exact delivered current Claude train6 carrier after verifying its head, saving all merge stages. '
        'Apply reviewed proposal649f1157: actual train read/codec algorithms + current Root Safety/Brain lifetimes and every parent assertion; no whole unfinished PR134/app transplant. '
        'Port ONLY completed status4 plus exact d1049 fixture remedy; Root owns failed1 verification, no duplicate run. '
        'Additional narrow three-file lease authority.py / whole test_authority.py / whole test_control_runtime.py preserves real permission refusal for future stored history before ID/since filters using ONE actual owned Clock observation. '
        'Keep history readable/bytes exact, missing-time grant semantics, actual status_nowait and all RLock/lifetime/global LIVE rules; no new global reduction or mint_venue gate. '
        'Actual old/new decoder and old/new authority causal controls required. Root read-only proposal documents prospective composition blocker, not a proven standalone train exploit. '
        'Train6 running gate has priority; no foundation full gate released. Current dependency/static/import/architecture/source controls then ONE integrated review and full-gate release. '
        'Exact claim: native-execution-prerequisites-20261107/CURRENT_TRAIN6_FOUNDATION_RESOLUTION_CLAIM.json. Phase5/6 OPEN.')
path = ROOT / 'docs/HANDOFF.md'
before = path.read_bytes()
text = replace_status(before.decode('utf-8'), failure)
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **P6 current train6 foundation resolution CURRENT:** ' + body + '\n', 1)
text = text.replace(table, table + '| P6 current train6 foundation resolution | E11 author / Root review / win-naji | ' + body + ' |\n', 1)
text = text.replace('Current train5R3 full gate is still running; Root source review remains CLOSED0, not merge ACK.', 'Actual train5R3 is terminal INFRA at original3h; source review remains CLOSED0, not merge ACK. Claude current train6 full gate on8b29963be includes train5 and has priority; exact native source bridge still requested.')
text = text.replace('The R3 source supplement', 'The R3 source supplement')
text = text.replace('actual original full gate/router delta remain RUNNING.', 'actual R3 full gate is terminal INFRA and native delta passes still need exact-source bridge.')
text = text.replace('First: train5R3 on4fcbadb36 (966bbe112 plus exact PR1466abc1f5f0) for PR92/94/101/95/127/130/100/103.', 'First: actual TRAIN5R3 on4fcbadb36 is terminal INFRA at3h. Claude current TRAIN6C on8b29963be is running and contains exact train5 plus PR98/read/MV changes; qualify this superset before PR92/94/101/95/127/130/100/103 ACKs.')
text = text.replace('الفحص الثالث4fcbadb36 شغّال، وبعده موافقة كوديكس والدمج.', 'الفحص الثالث4fcbadb36 انتهى بمهلة الثلاث ساعات عند٨٧٪؛ اختبار التعليق السابق نجح. الفحص الكامل الجاري للدفعة٦ على8b29963be يشمل الخامسة أيضًا، وبعد نجاحه وتوثيق المصدر تأتي الموافقات والدمج.')
text = text.replace('مع تخفيف حمل الفحوص', 'مع تخفيف حمل الفحوص')
summary = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert text.count(summary) == 1
text = text.replace(summary, summary + '- آخر تسليم كلاودي مُستلم: المسودات والمراجعة منجزة؛ فحص الدفعة٥ انتهى بمهلة والفحص٦ الشامل لها جارٍ. Root يخفف حمل Docker إلى خانتين إجمالًا ويكمل الربط والمراجعة؛ فحص قراءة الصلاحيات٢٥ نجاحًا وفشل تجهيز واحد سيعاد وحده. ٥ و٦ ما زالتا مفتوحتين.\n', 1)
assert path.read_bytes() == before
path.write_text(text, encoding='utf-8', newline='\n')
head = finish(ROOT, 'main', 'docs: receive current train6 handback and claim exact foundation dependency resolution')
(STATUS / 'FAILURE_RECORDED.json').write_text(json.dumps({'verification_failure_head': failure_head, 'main': head, 'preserved_result_sha256': hashlib.sha256((STATUS / 'RESULT.json').read_bytes()).hexdigest(), 'source_remedy_not_yet_applied': True}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'main': head, 'verification_failure_head': failure_head, 'foundation_resolution_claim_before_source': True}))
