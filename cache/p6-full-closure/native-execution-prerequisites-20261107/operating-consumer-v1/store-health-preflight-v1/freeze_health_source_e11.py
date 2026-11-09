import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
proof_path = Q / 'SOURCE_PROOF_E11.json'
prior = proof_path.read_bytes()
proof = json.loads(prior)
for name, detail in proof['modules'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == detail['after_sha256']
for name, digest in proof['new_tests'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == digest
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == proof['claim_head']
(Q / 'SOURCE_PROOF_PRE_FINAL_STATIC_STATE.json').write_bytes(prior)
proof['checks']['mypy10'] = 'GREEN_CURRENT_EXACT_BYTES'
proof_path.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(proof_path.read_bytes()).hexdigest()
checks = {'grade': 'STATIC_ONLY_NATIVE20_AND_1_AFFECTED_OLD_UNRUN', 'files': {name: detail['after_sha256'] for name, detail in proof['modules'].items()}, 'new_test_sha256': proof['new_tests'], 'ruff10': {'exit': 0, 'output': 'All checks passed!'}, 'format10': {'exit': 0, 'output': '10 files already formatted'}, 'strict_mypy10': {'exit': 0, 'output': 'Success: no issues found in 10 source files', 'MYPYPATH': str(W / 'src')}, 'source_proof_sha256': sha, 'no_product_or_test_import_or_native_execution': True}
(Q / 'SOURCE_STATIC_CHECKS_E11.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
old_now = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now = (
    'E11 / e11_takeover / win-naji CURRENT STORE_HEALTH SOURCE_FROZEN_STATIC10_GREEN_NATIVE20_UNRUN. '
    f'Exact lease314e925f + old-test cofactor de0eff3c, source proof {sha}, original base0d6b66a5c39aee231b3f3df851f42fee72a95a8c / precode claim266983bd. '
    'S1 performs actual same-Writer quick_check exact-ok BEFORE migration/exposure; original file/lock/pragma cleanup unchanged. '
    'Original fixed audit INSERT SQL/20params and WHOLE append_pending inverse EXACT; success is only actual autocommit or successful original COMMIT, never pending/rollback/prefix/counter/caller flag. '
    'Native SQL CORRUPT/NOTADB and original checked-row/anchor failures retained; no generic callback/model/abort error interpreted as corruption. Known integrity/chain failure clears only actual close/reopen+S1+verify+committed startup grade. '
    'Metadata-only short Store/Clock/Core/opened-Paper snapshot, no loop SQL/Writer wait/pool/probe; actual Bootstrap store= keyword + original per-use guard retained. Prior no-store/unknown-clock stays unknown; only actual partial db/audit facts, AAL HO9/malformed remain None. '
    'New20 genuine controls across NEW2whole modules plus one affected old postclock assertion/import; all native UNRUN. Existing event_cursor CHECK violation has original schema/foreign-key/audit validators unchanged; actual ORIGINAL reopen causal baseline still UNRUN, no invented RED. '
    'Ruff/format/strict mypy10 GREEN; all2527 other original files byteexact including Risk.inputs/Engine/UID/JOURNAL/READ/finance/clock. Exact changed-node/SQL/one-keyword/old-one-assert inverses saved. '
    'Prep lint/type/slotted-dict mistakes corrected before native, existing lessons29/58 extended in same fix; normal sync46192 LOCK_HELD/no override or mirror success. '
    'Next current default PG on clean frozen source, ONE Root integrated review, Root actual original S1 causal/new20+affectedold/affected-gates. Root READ7 actual PASS separately, its W/result carrier untouched. '
    'Core/opened-Paper health DATA is not full PAPER Runtime/default/approved ENTRY/4health/phase acceptance; full5/6/review/native/gates/merge/deploy remain OPEN.'
)
assert text.count(old_now) == 1
text = text.replace(old_now, now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row = (
    '| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | '
    f'SOURCE_FROZEN {sha[:8]}; exact7leasedfiles + one postclock oldassert/import + NEW20native cases UNRUN. '
    'Ruff/format/strict mypy10 GREEN; original audit SQL/params and append inverse EXACT, other2527files byteexact. '
    'Actual S1/fixed INSERT/physical COMMIT facts + same Store/Clock/Core reader; no pending/rollback/prefix/abort grant or in-process corruption clear. '
    'Current PG/ONEreview/Root native next; original S1 causal reopen unrun, fullPAPER/AAL/default/ENTRY/5/6 OPEN. |'
)
assert text.count(old_row) == 1
text = text.replace(old_row, row, 1)
old_summary = next(line for line in text.splitlines() if line.startswith('- E11 يستلم مصدر صحة التخزين:'))
text = text.replace(old_summary, '- اكتمل مصدر فحص التخزين وصحة كتابة التدقيق في نطاقه المحدد، ونجحت فحوص التنسيق والأنواع؛ عشرون ضابطًا فعليًا جاهزة للمراجعة والفحص المنسّق ولم تُنفذ بعد. ضوابط إصلاح القراءة السبعة نجحت فعليًا على الراوتر؛ الإعداد الافتراضي وصلاحية الأوامر وإغلاق المرحلتين بالكامل ما زالت مفتوحة.', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'source_proof_sha256': sha, 'native': '20NEW+1AFFECTED_OLD_UNRUN', 'all_other_files_exact': proof['other_original_files_byte_exact']}))
