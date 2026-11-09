import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
p = Q / 'SOURCE_PROOF_E11.json'
proof = json.loads(p.read_text(encoding='utf-8'))
sha = hashlib.sha256(p.read_bytes()).hexdigest()
assert sha == '7dc63843b9bf452f653f7106194098152b43d589d81d3a929ecb676e70467a88'
assert proof['new_native_cases'] == 34
for name, item in proof['modules'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == item['after_sha256']
for name, digest in proof['new_tests'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == digest
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == '922ebbc315f8f5276f469561a50b365ca830747e'
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
prior = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now = (
    'E11 / e11_takeover / win-naji CURRENT STORE_HEALTH OPEN2_REMEDY_SOURCE_FROZEN_STATIC_GREEN_NATIVE34_UNRUN. '
    f'Exact source proof {sha}, original base0d6b66a5 / source lease314e925f and old-test cofactor de0eff3c. '
    'Root922 integrated review OPEN2 preserved BEFOREnative: native BEGIN/ROLLBACK error observation placement and original-function-address without defining Code/globals. '
    'Both remedied under same lease: exactly2native-error wrappers preserve whole922 transaction SQL/order/propagation; finite original Code/globals guard3snapshot seams/private binding and fixed SQL/startup/error/chain/receiver/transaction wrapper+underlying generator/closure before trusted calls. '
    'No broad framework/cache/caller healthy flag or generic callback/model-error corruption inference. Original fixed audit INSERT/20params/whole append_pending inverse and shared verifier callbacks/query/hash/scan/anchor inverse EXACT to0d6. '
    'Actual S1 before migration, native physical INSERT/COMMIT latches, short metadata-only same Store/Clock/Core/openedPaper snapshot; no loop SQL/newpool/probe/in-process integrity clear, AAL/malformed stay unknown. '
    'New34 genuine native controls +1affected old postclock assertion UNRUN; allprior22 tests/helper AST exact. New4snapshot/binding +7producer/observer Code donor0/restored cases and actual30s BEGIN_BUSY inner-consumed original-error observer authored, not runtime proof. Real ROLLBACK I/O failure unmeasured. '
    'Currentaffected7 Ruff/format/strictmypy GREEN with other3 inputs byteexact922; all2527 other original files exact including Risk.inputs/Engine/UID/JOURNAL/READ/finance/clock. Existing lessons29/59 extended, no new rule numbering. '
    '609/922 PG GREEN171/CLEAN retained historical SOURCE_ONLY; next current defaultPG/SAME Root integrated remedy review closure then Root serial native. '
    'Separate ORIGINAL_S1 witness2f7332aa/product0d6 is frozen/currentPGGREEN and Root-native1UNRUN; PASS there means original defect only/NEVERMERGE, not health acceptance. '
    'READ7 actualPASS separately retained/resultRootcarrier; no old20/44/104/107 replay, no authornative. Normal precode sync46192 LOCK_HELD/no override. FullPAPER/default/approvedENTRY/5/6/currentgates/merge/deploy remain OPEN.'
)
assert text.count(prior) == 1
text = text.replace(prior, now, 1)
row_before = next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row = '| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | OPEN2_REMEDY_SOURCE_FROZEN ' + sha[:8] + '; native34+old1 UNRUN, current7 staticsGREEN/other3 exact922, other2527 original files exact. BEGIN/ROLLBACK wrappers + finite defining Code/globals producers/observers/snapshot guards authored; whole SQL/transaction/append/verifier/prior22 test inverses exact. 922 sourceOPEN2/PG preserved; currentPG/SAME Root review/original1 then health native next. No phase/default/ENTRY/deploy acceptance. |'
assert text.count(row_before) == 1
text = text.replace(row_before, row, 1)
summary_old = next(line for line in text.splitlines() if line.startswith('- اكتمل مصدر فحص التخزين وصحة كتابة التدقيق'))
summary_new = '- أصلحت ملاحظتي مراجعة مصدر صحة التخزين في الدفعة نفسها، مع ضوابط تغيير الدوال واستعادتها؛ فحوص التنسيق والأنواع ناجحة، وأربعة وثلاثون ضابطًا فعليًا لم تُنفذ بعد. شاهد العيب الأصلي جاهز ليُفحص أولًا. ضوابط إصلاح القراءة السبعة ناجحة على الراوتر، وقبول الإعداد الافتراضي والأوامر والمرحلتين بالكامل ما زال مفتوحًا.'
assert text.count(summary_old) == 1
text = text.replace(summary_old, summary_new, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'source_proof_sha256': sha, 'new34': 'UNRUN', 'review': 'ROOT_SAME_BATCH_PENDING'}))
