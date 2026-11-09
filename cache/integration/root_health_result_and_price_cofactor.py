from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
W = R / '.claude/worktrees/p5-store-health'
GH = 'C:/Program Files/GitHub CLI/gh.exe'
SOURCE = 'a1178a6c3fcac0d6257eaba312c39afad5c2bc77'

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

result = Q / 'operating-consumer-v1/store-health-preflight-v1/ROOT_NATIVE38_RESULT.json'
assert json.loads(result.read_text(encoding='utf-8'))['grade'] == 'ACTUAL_NATIVE_REMAINING21_PASS_DISTINCT38_QUALIFIED'
assert git(W, 'rev-parse', 'HEAD') == SOURCE and not git(W, 'status', '--porcelain')
h = W / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
current = f'ROOT / win-naji CURRENT STORE_HEALTH DISTINCT38_NATIVE_QUALIFIED_SOURCE_A117_FULLGATES_OPEN. Actual17PASS at4da plus21remainingPASS at a117/CLEAN qualify38distinct, NOT fresh38. Result ROOT_NATIVE38_RESULT SHA{sha(result)}; Root integratedproductreview245c4691 and boundedgeneratorcofactorreview3ed4dc75 CLOSED0_SOURCE_ONLY, currentPG171GREEN/CLEAN. Sevenproductfiles exact4da. Retain whole38originalfixtureRED, unsupportedCLIpreflight and separate originalS1defectwitness1PASS NEVERMERGE. This commit is HANDOFF-only; no source/test/budget/guard change. PR165 remains DRAFT: dependency0d6, genuinelyaffected architecture/H1-H5/x86A-B, coherentunion/default/verifiedmerge/deploy/full5/6 OPEN. Next Root integrates actual PAPER producers and schedules affected gates; never replay38 without newcause.'
lines = old.splitlines()
for i, line in enumerate(lines):
    if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '):
        lines[i] = current
    if line.startswith('| P5 native Store integrity and audit operating facts |'):
        lines[i] = '| P5 native Store integrity and audit operating facts | E11source / Rootresult+review+native / win-naji; PR165DRAFT | Native38distinct qualified:17PASS4da+21PASSa117/CLEAN; all7product exact4da, currentPG171GREEN/CLEAN, integratedproduct+boundedfixture reviewCLOSED0. Original38RED/originalS1defectwitness retained. HF-only carrier; affectedgates/union/default/merge/deploy/full5/6 OPEN. |'
    if line.startswith('- ٥ و٦ ما زالتا مفتوحتين:'):
        lines[i] = '- ٥ و٦ ما زالتا مفتوحتين: صحةالمتجر٣٨حالة مؤهلة فعليًا علىالراوتر عبر١٧+٢١، معحفظالإخفاقالأصلي. لايعنيذلكاكتمالالمرحلتين؛أوامرPAPERوالتعبئةوالاسترجاع والتشغيلالافتراضي والخزنةوالبواباتالشاملة والدمجوالنشر والقبول باقية.'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(W, 'add', 'docs/HANDOFF.md')
print(git(W, 'commit', '-m', 'Record native qualification of all distinct Store health controls'), flush=True)
carrier = git(W, 'rev-parse', 'HEAD')
assert git(W, 'diff', '--name-only', SOURCE, carrier) == 'docs/HANDOFF.md'
print(git(W, 'push', 'origin', 'HEAD'), flush=True)
body = R / '.cache/integration/PR165_CURRENT_BODY.md'
body.write_text('''Native Store startup did not run SQLite logical `quick_check`, and operating facts had no producer for known database integrity or committed audit-write outcomes. Run S1 on the actual Writer before migration, retain native failure/recovery facts, and bind the reader to the same Runtime, Clock, Core and opened Paper writer.

Audit success requires the original fixed audit INSERT plus its actual autocommit or successful COMMIT. Pending inserts, rollback, unrelated queries and caller values do not grant writability. Known integrity or verified-chain failure clears only through actual repair, close/reopen, S1 and the original audit/startup path. The metadata reader performs no SQL or Writer wait on Core. Existing schema, financial behavior, SQL, authorizer, runtime budgets and early unknown behavior remain intact.

Validation:

- Actual router ARM/Python 3.14.8: **38 distinct controls qualified**, comprising 17 PASS on `4da330f45` and the failed/uncollected 21 PASS on `a1178a6c3`, with clean unchanged-source receipts. This is not a fresh 38-case run. All seven product files are byte-exact to 4da.
- The first whole run remains recorded RED (17 PASS, one generator-kind fixture failure, 20 uncollected). The test-only correction uses a matching generator donor with closure/kind preflight, preserving payloads, assertions, warning policy and budgets. The failed case plus remaining 20 then passed; passing cases were not replayed.
- Ruff, formatting, strict mypy and current default pre-gate 171 are GREEN/CLEAN. Root integrated product review and the bounded fixture review are closed on these exact inputs. The separate original S1 defect witness is one actual native PASS on a NEVERMERGE control, not correction acceptance.
- Native receipts/raw logs and the precise 17+21 qualification are retained in canonical `store-health-preflight-v1/ROOT_NATIVE38_RESULT.json`. This PR head adds only the result HANDOFF carrier to source a117.

Dependency base: `0d6b66a5c39aee231b3f3df851f42fee72a95a8c`. Draft remains open for dependency integration, genuinely affected architecture/hardening and authoritative x86 A/B gates, coherent PAPER composition, verified merge and release. This bounded native qualification does not close Phase 5/6, default PAPER, ENTRY, AI availability or malformed-response production facts.
''', encoding='utf-8', newline='\n')
pr = json.loads(subprocess.run([GH, 'pr', 'view', '165', '--repo', 'prositesa/crypto', '--json', 'headRefOid,isDraft'], cwd=R, check=True, capture_output=True, text=True, encoding='utf-8').stdout)
assert pr['headRefOid'] == carrier and pr['isDraft']
subprocess.run([GH, 'pr', 'edit', '165', '--repo', 'prositesa/crypto', '--body-file', str(body)], cwd=R, check=True)
lease = Q / 'native-contract-price-v1/ROOT_INGEST_COFACTOR.json'
lease.write_text(json.dumps({'grade': 'BOUNDED_ADDITIVE_SOURCE_LEASE', 'utc': datetime.now(UTC).isoformat(), 'parent_lease': '22daa538462cd5ac2f3f9b7a61fc876ab1944b99c117c78541d705120f3c9d3e', 'owner': 'E11/e11_takeover', 'exact_file_nodes': {'src/trader/marketdata/ingest.py': ['FrameIngest.__init__', 'FrameIngest.handle original KlineEvent branch only', 'EOF finite defining-reference constants only']}, 'reason': 'Read actual ingest: original Receipt.from_frame drops original StreamFrame and IngestSource when passing to apply_kline; APPLIED or matching DTO is not source custody.', 'allowed': 'Private ephemeral tuple of SAME original decoded event, Receipt, StreamFrame and actual IngestSource only around original apply_kline inside try/finally, reset on every exit; no public setter/API or dispatch/decoder/order/error semantics change. Source bridge must check actual current serving connection source identity and generation, actual frame/receipt lineage and original defining functions before publication.', 'limits': 'Nested/reentrant context must refuse or preserve outer scope without caller fabrication. No retained source grant, generic family/map/registration, new feed/age waiver/restamp/history repair. Add actual negative controls; original handler behavior outside this branch byte/AST inverse. Non-author integrated review, currentPG and native required; no author router.'}, indent=2) + '\n', encoding='utf-8', newline='\n')
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
line = f'ANSWER {stamp} TO E11/CLAUDE/ROOT: Health PR165 result-only carrier {carrier} pushed/body updated: native38distinct17+21 qualified, currentPG171GREEN/RootSAMEreviewCLOSED0; product/testa117 unchanged, fullaffected gates/union/default/merge/deploy OPEN. Exact ingest cofactor SOURCE RELEASED to E11 ROOT_INGEST_COFACTOR SHA{sha(lease)} under22daa: only FrameIngest.__init__/handle KlineEvent/finiteEOFrefs. Actualsource read confirms originalapply dropsframe/source; ephemeral SAMEevent/Receipt/frame/IngestSource around originalapply try/finally, no decoder/dispatch/reorder/exception change/publicsetter/retainedgrant. Originalactualconnection/generation+receipt joins before scalarpublication; forming neverrepairshistory. Nativecontrolled9e2a currentlyrunning; N1lexical8eb next. Claude FD7/minimalbenchleaf/fulltrain unchangedownership; full5/6OPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Record Store health delivery and release exact raw-ingest cofactor'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
print(json.dumps({'health_carrier': carrier, 'ingest_cofactor_sha256': sha(lease)}), flush=True)
