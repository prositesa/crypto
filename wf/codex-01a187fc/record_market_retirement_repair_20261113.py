from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-protection'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/r6-receive-market-lifetime-4744/root-repair-v1'
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(*args: str) -> str:
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=ENV, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def ep(name: str) -> Path:
    p = E / name
    assert '..' not in p.parts and p.is_relative_to(R / '.cache')
    return Path('\\\\?\\' + str(p))

assert git('rev-parse', 'HEAD') == '121a0d56ef9928f42bdfde9f5e0d75f647776a5b'
assert not git('diff', '--cached', '--name-only')
pins = {
    'src/trader/sys/service/paper_protection.py': '94dd223ddcb3eff60bac1f671cb3f8be23461331eab1b34ccc84b03243c42742',
    'tests/unit/service/test_native_protection_market_retirement.py': '89686b5dc0a13791ae1444a63ea422499330b3b1ba705ca544fd17cdf7d89c98',
}
for name, expected in pins.items():
    assert digest((W / name).read_bytes()) == expected, name
proof_pins = {
    'SOURCE_REPAIR_REVIEW.json': 'cdb40adabe18c8a90c07f09c47677e499224ce387cb7a11c0a4e388ccf1d81c0',
    'SOURCE_REPAIR_PROOF.json': '179835f993e011f6c3a6dada8bb98d54a48f77d06c1daf79d76d577138e87df1',
    'FROZEN_REPAIR.json': 'c26c90078ad1be9470b11d9bfe3170c17e70a28815179acb31e87fe681e802c0',
}
for name, expected in proof_pins.items():
    assert digest(ep(name).read_bytes()) == expected, name
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
hf = W / 'docs/HANDOFF.md'
agents = W / 'AGENTS.md'
ledger = W / 'docs/spec/mistakes-ledger.md'
originals = {p: p.read_bytes() for p in (hf, agents, ledger)}
texts = {p: data.decode('utf-8') for p, data in originals.items()}
note = (f'ANSWER {stamp} TO ROOT/CLAUDE: SAME PR174 Root disjoint receive_market physical-retirement repair. '
        'Independent source finding919d proved caller cancellation could return while the original retained task still enqueued Writer work. '
        'Exact service94dd223d now revokes original ownership and joins that SAME task through its finally even under repeated observer cancellation; '
        'the original exception and pending/failure debt remain, no new timeout or success/ACK. '
        'Actual-task controls89686b5d are four functions/five cases, all UNRUN. Ruff/format2 and strict Mypy2 with authentic retained1b8 shadows PASS; '
        'source reviewcdb40ada CLOSED0_SOURCE_REVIEW_ONLY, whole-module inverse179835f9, freezec26c9007. '
        'Initial broad-except Ruff refusal remains in RUFF1.json/service.before-typed-revoke.py.txt; typed InvalidCommit fix retains the finally drain. '
        'Old27 source cases and protection29 remain UNRUN separately; no runtime, financial-ACK, full-gate or phase acceptance. '
        'Claude retains actual shared primary/H/failure-attribution leases until explicit HANDOVER EXECUTED; source candidate S0b is cache-only. '
        'NEXT original native preparation on this exact repair after dependency-import qualification, then coordinated shared integration and full acceptance. '
        'Evidence native-protection-v1/r6-receive-market-lifetime-4744/root-repair-v1/.')
t = texts[hf]
old_top = 'ANSWER 2026-11-13 TO ROOT/CLAUDE: SAME PR174 Q2/Q7 honest SOURCE WIP snapshot.'
assert t.count(old_top) == 1
t = t.replace(old_top, 'HISTORICAL prior Q2/Q7 snapshot, superseded by current retirement delta: ' + old_top, 1)
head = '# HANDOFF: where the work stands (read after AGENTS.md)'
assert t.startswith(head)
t = t.replace(head, head + '\n' + note, 1)
old_now = next(x for x in t.splitlines() if x.startswith('- **CURRENT Q2/Q7 source WIP'))
t = t.replace(old_now, '- **CURRENT PR174 protection source WIP:** Retirement source repair94dd/test8968 reviewed CLOSED0 cdb40ada and static2 PASS; five new cases UNRUN. Prior Q2/Q7 supplier121a and its27 unrun cases retained. Actual shared producers, history split, native runtime and full5/6 acceptance OPEN. See current exact entry above.', 1)
old_row = next(x for x in t.splitlines() if x.startswith('| Native PAPER protection producer |'))
t = t.replace(old_row, '| Native PAPER protection producer | Codex Root service/Desk + s9_completion cache-only S0b, win-naji, SAME PR174 | Retirement repair94dd/test8968; static2 PASS and reviewcdb40ada CLOSED0_SOURCE_ONLY. Five new lifetime cases UNRUN; prior27 controls retained UNRUN. Shared primary leases remain Claude. | Native preparation after import qualification; actual producer/history split, coordinated integration and required runtime gates. |', 1)
summary_anchor = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert t.count(summary_anchor) == 1
t = t.replace(summary_anchor, summary_anchor + '- إصلاح الحماية ينتظر انتهاء المهمة الأصلية قبل الرجوع حتى مع تكرار الإلغاء؛ المراجعة والفحص الساكن ناجحان، والخمس حالات الجديدة لم تُشغّل. ربط المنتج والقبول الكامل ل٥ و٦ باقيان.\n\n', 1)
rule = ('- A retained protection receiver returns its loan only after the SAME child has physically finished its finally and Writer work. '
        'Shielding the first await alone does not establish this boundary: on caller cancellation or failure, revoke original ownership, '
        'drain the same child despite repeated cancellation, and preserve the original exception plus pending/failure debt. '
        'Join completion never grants financial success or ACK; exercise real task cancellation, cleanup and failure identities.')
a = texts[agents]
anchor = '## 5. Before you stop (or when a usage limit is near)'
assert a.count(anchor) == 1 and rule not in a
a = a.replace(anchor, rule + '\n\n' + anchor, 1)
l = texts[ledger]
table = '|---|---|---|---|---|---|---|'
assert table in l
row = '| 2026-11-12 | Codex/Root | receive_market revoked then re-raised cancellation before its shielded child retired; later Writer work could cross the lender barrier | R6 source review found the gap before integrated runtime | Initial shield mistaken for physical child-retirement ownership | Revoke and join the exact retained task despite repeated cancellation; keep original exception and debt, no ACK; five real-task controls UNRUN | r6-receive-market-lifetime-4744/SOURCE_REVIEW.json919d; root-repair-v1/SOURCE_REPAIR_REVIEW.jsoncdb40ada and SOURCE_REPAIR_PROOF.json179835f9 |'
l = l.replace(table, table + '\n' + row, 1)
# All anchors, source and evidence were validated before the first shared-file write.
for p, new in ((hf, t), (agents, a), (ledger, l)):
    assert p.read_bytes() == originals[p], f'concurrent edit: {p}'
    newline = '\r\n' if b'\r\n' in originals[p] else '\n'
    p.write_bytes(new.replace('\r\n', '\n').replace('\n', newline).encode('utf-8'))
result = {'status': 'SOURCE_REPAIR_REVIEWED_STATIC_ONLY', 'utc': stamp, 'parent': git('rev-parse', 'HEAD'), 'source_pins': pins, 'evidence_pins': proof_pins, 'runtime_cases': 5, 'runtime': 'UNRUN', 'format_check': {'command': '.venv/Scripts/ruff.exe format --check <service> <new-test>', 'observed_exit': 0, 'observed_stdout': '2 files already formatted'}, 'files_to_commit': list(pins) + ['docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md']}
ep('PRECOMMIT_RESULT.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'utc': stamp, 'status': result['status'], 'precommit_sha256': digest(ep('PRECOMMIT_RESULT.json').read_bytes()), 'files': result['files_to_commit']}, ensure_ascii=False))
