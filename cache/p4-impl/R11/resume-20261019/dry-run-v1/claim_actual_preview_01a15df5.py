"""Record bounded map acceptance and the next SAME R11 scope before code."""
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
resume = root/'.cache/p4-impl/R11/resume-20261019'
mapped = resume/'mapped-economics-v1'
for filename, expected in (
    ('full-gate-root-audit.json', 'b61579375d02947f83782599829dce9166708598db3290f1dbeceb54df880ac5'),
    ('independent-fullgate-review-01a15df5.json', '1154ef45a0769bebd94a196111a4d17929610cc808380c8fcb646d77d956ef57'),
):
    assert hashlib.sha256((mapped/filename).read_bytes()).hexdigest() == expected
freeze = json.loads((mapped/'fullgate-before.json').read_text())
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest() == h for p,h in freeze['pins'].items())
paths = (
    'src/trader/risk/engine.py',
    'tests/unit/risk/test_engine_app.py',
    'tests/architecture/rules/scope.py',
    'tests/architecture/test_tripwires.py',
)
here = resume/'dry-run-v1'
receipt = here/'actual-fourpath-claim-before-code.json'
assert not receipt.exists()
receipt.write_text(json.dumps({
    'schema':'same-r11-preview-exact-before-code-claim-v1',
    'paths':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() if (root/p).exists() else None for p in paths},
    'map_gate_root':'b61579375d02947f83782599829dce9166708598db3290f1dbeceb54df880ac5',
    'map_gate_peer':'1154ef45a0769bebd94a196111a4d17929610cc808380c8fcb646d77d956ef57',
    'candidate_engine':'50f7c4771c974e4131a4e24765c16999e1822b55705b07d53e6b56c447f6e419',
    'candidate_tests':'d2c58ca87d2f845ad73b542ef46755998b46425591ad20ced1c93d7b99934d33',
    'same_task':True,
},indent=2)+'\n')
hf = root/'docs/HANDOFF.md'
text = hf.read_text(encoding='utf-8')
marker = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
entry = '''

- SAME R11 mapped economics COMPLETE / preview four-path CLAIM before code, 2026-10-21
  Codex session 01a15df5-6257-7fc3-afe6-b80353d44d12, win-naji/main, SAME chunk-B and original shared memory. Authoritative R11-MAPPED-ECONOMICS/run-0004 at published 442ea3c9 is GREEN: 23,866 PASS in EACH unfiltered leg, zero deselected, exactly the unchanged 5 failures/3 collection errors/115 skips per leg and 6 mypy diagnostics. Root full-gate-root-audit.json b6157937 and peer independent-fullgate-review-01a15df5.json 1154ef45 pin all 961 tracked files against the BEFORE-launch freeze e785e0bf, complete raw reports, all 16 original failure fingerprints and unchanged ledger. Ledger local CRLF bytes remain 0e2b8548; canonical Git LF is separately proved equivalent, no remote raw-byte equality claim. Source review v3/test review v1 CLOSED. Original RED 9/1 and risk-group RED 2980/1 remain preserved; the sole missing-map fixture was repaired without altering its 74 assertions and passed the whole 14-case verifier module before the full gate.
  Confirmed mapping now controls shared coin exposure/stress/clusters/CVaR and per-coin index prices, with native quantity/price/notional unchanged. Raw gate consumes original mapping time for working/reservation instruments and the actually selected nonstable pool price. Standalone no-map book compatibility remains; unproven inverse multiplier settlement refuses. This completes this map component, not full R11 or ENTRY authority.
  BEFORE-CODE claim extends this SAME task by exactly FOUR paths: NEW src/trader/risk/engine.py, NEW tests/unit/risk/test_engine_app.py, tests/architecture/rules/scope.py and tests/architecture/test_tripwires.py. Root owns edits; peers read/review only. Existing architecture files receive ONLY the present RiskEngine SCOPE-LATER grant and its exact pinned row, citing Phase 4 / ARCHITECTURE AR-P-04; no absent Portfolio grant or other capability. Preimages: dry-run-v1/actual-fourpath-claim-before-code.json. Adopt the reviewed cache engine 50f7c477 and tests d2c58ca8 only AFTER this claim commit+ordinarysync; engine module adds its phase-owner docstring. The read-only dry_run facade captures original request/stamp, calls a declared detached provider, preserves minimal reductions before full H1/state traversal, checks the private increasing book view and exact retained H1, and forces dry output with no approval/reservation or writes. It is historical preview math, not a native collector/currentness or executable admission grant.
  Cache prototype evidence is explicitly bounded: Windows 30 PASS; Linux prototype-0001 failed BEFORE pytest because Hypothesis was imported before rewrite setup, preserved unchanged. Moving ONLY runner storage setup into pytest_configure produced Linux prototype-0002 30 PASS/zero fail/error/skip/deselect on pinned image b04f/Python 3.14.8. Both runs held all 961 source bytes; independent audit CLOSED; candidate source/tests remained frozen. No prototype credit for adopted imports, architecture or whole gate. NEXT commit+sync claim, adopt exact four paths, actual statics and meaningful focused Linux/architecture checks, then one full gate after planned changes at a clean published freeze. Reuse completed map gate and original failures. Full RiskGate evaluate/recheck/feasibility, native FeeSource/effective18P/nonflat account, durable orders/protection, Linux vault/email delivery and economic evidence remain INCOMPLETE. No router/account/mail/LIVE action.
'''
assert text.count(marker) == 1
text = text.replace(marker, marker+entry, 1)
old = '''- 2026-10-21، استكمال Codex على اللابتوب: اكتمل ربط Stage A بمصادره الأصلية
  وخريطة العملات، مع حفظ تقلب المرجع وATR الخاص بكل أداة. بوابة Linux الشاملة GREEN:
  نجح 23,837 اختبارًا في كل مسار، والديون المعروفة بقيت كما هي بلا إخفاق جديد.
  بقية R11 وربط التنفيذ والتخزين الدائم والبريد ما زالت قيد العمل.'''
new = '''- 2026-10-21، استكمال Codex على اللابتوب: اكتمل ربط Stage A وخريطة العملات، ثم
  توحيد حساب مخاطر العملة الأساسية والعقود المضاعفة. بوابة Linux الشاملة GREEN:
  نجح 23,866 اختبارًا في كل مسار، والديون المعروفة بقيت كما هي بلا إخفاق جديد.
  التالي واجهة المعاينة؛ بقية R11 والتنفيذ والتخزين الدائم والبريد ما زالت قيد العمل.'''
assert text.count(old) == 1
text = text.replace(old,new,1)
lines = text.splitlines(keepends=True)
found = 0
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B '):
        cols = line.split('|')
        cols[3] = ' ACTIVE SAME R11. Mapped economics component COMPLETE: full Linux run0004 GREEN 23866/leg, exact unchanged known debt; root b6157937 + peer 1154ef45 and all961 stable. NEXT four-path preview facade CLAIMED before code: new engine.py/test_engine_app.py, single present RiskEngine grant in scope.py and exact pinned row in test_tripwires.py. Commit+sync BEFORE adoption, then actual statics/Linux/architecture and final gate. FullR11/native FeeSource/effective18P/nonflat account/durability/Linuxvault/email delivery incomplete. '
        lines[i] = '|'.join(cols)
        found += 1
assert found == 1
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
note = memory/'project_ai-trader-desktop.md'
text = note.read_text(encoding='utf-8')
old_status = 'CURRENT 2026-10-21 SAME R11/Codex01a15d74:'
assert text.count(old_status) == 1
status = '''CURRENT 2026-10-21 SAME R11/Codex01a15df5: mapped economics component COMPLETE. Authoritative R11-MAPPED-ECONOMICS/run0004 at442ea3c9 GREEN 23866PASS/EACHleg,0deselected; unchanged5failed/3collect/115skip+6mypy ledger. Root b6157937 and peer1154ef45 prove all961 tracked bytes/pathset unchanged from BEFORE-launch e785e0bf and exact original16 failure fingerprints. Original RED9/1 and2980/1 retained; fixture mapping-only repair preserves74assertions and whole14verifier pass. Canonical CoinKey controls exposure/stress/CVaR and per-coin index; native notional unchanged, original mapping-age gates include consumed H1/working/index source. StageA23837 epoch remains accepted; this is not fullR11/ENTRY. SAME task next exact4path preview claim in newest existing HANDOFF; commit+sync BEFORE newengine/newtest and two narrow architecture row edits. Cached engine50f7/tests d2c frozen, genuine Linux30pass prototype+independent audit; actual import/architecture/fullgate still pending. Remaining native FeeSource/effective18P/nonflat account/fullRiskGate/durability/Linuxvault/emaildelivery/economic evidence incomplete. Read newest HANDOFF, preserve shared main/checkout/memory, no routine repeated gate or permission question. Router unreachable; no deploy/account/mail/LIVE action.

HISTORICAL preceding completed StageA checkpoint follows; newer CURRENT/HANDOFF wins:
'''
text = text.replace(old_status,status+old_status,1)
note.write_text(text,encoding='utf-8',newline='\n')
index = memory/'MEMORY.md'
text = index.read_text(encoding='utf-8')
old_index = '- [AI trader desktop app](project_ai-trader-desktop.md) — current project: status, Arabic-only, code-only working rules, decision files, workflow gotchas'
new_index = old_index+'; latest SAME R11 mapped economics 23,866/leg GREEN, preview four-path claim next (2026-10-21)'
assert text.count(old_index) == 1
index.write_text(text.replace(old_index,new_index,1),encoding='utf-8',newline='\n')
print(json.dumps({'claim':str(receipt),'tracked_scope':paths,'same_memory_updated':True}))
