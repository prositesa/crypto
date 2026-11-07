from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
head = 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06'
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1'
ready = json.loads((Q / 'evidence-remedy-v2/SOURCE_READY.json').read_text(encoding='utf-8'))
assert ready['source'] == head and ready['new_literal_cases'] == 18 and ready['new_native'].startswith('UNRUN')
paths = ['src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py', 'src/trader_domain/recon_model.py', 'tests/unit/recon/test_compare.py']
pins = {}
for path in paths:
    raw = subprocess.check_output(['git', 'show', head + ':' + path], cwd=R)
    assert raw == (W / path).read_bytes()
    ast.parse(raw.decode('utf-8'))
    pins[path] = hashlib.sha256(raw).hexdigest()
review = {
    'reviewer': 'Root01a187fc, nonauthor of E11 OMS and P6 comparator', 'source': head,
    'source_sha256': pins, 'disposition': 'CLOSED0_SOURCE_REVIEW_NATIVE_UNRUN',
    'original_review': 'ROOT_QUERY_INTEGRATED_SOURCE_REVIEW.json retained OPEN1 on facd, not a native failure',
    'fixed_finding': 'QUERY-EVIDENCE-01',
    'reviewed': ['Read complete original facd OMS/query controls and exact d7 full-evidence remedy plus cb7 comparator/test supplement.',
        'Original selection priority and evidence construction remain single-source; optional exact empty builtin-list sink adds no callback/DTO/wire/authority.',
        'OMS compares complete selected before/after/evidence tuples and original verdicts before any machine/SQL effect, including fields absent from OrderRecord such as average price.',
        'Negative varies average only while proving same after/effects; preparation must refuse before DB/fill change. New helper uses original selected outcome rather than constructing a merely equivalent classification.',
        'Original writer/clock/native Store/ledger/order anchors and one existing FULL/financial-before-machine ordering retained; Source private pass custody is independent and still unfinished.'],
    'controls': 'New OMS18 and comparator9 UNRUN; source statics reported GREEN9, frozen2480/ZIP541c7d4c preserved. No behavioral/native/full acceptance inferred.',
    'release': 'Ordinary development integration only to SAME P6 Source branch; one later coordinated current-union scope, no old17 dispatch/replay.',
    'remaining': ['Actual Source captured pass/full publisher/account and physical postCOMMIT receipt.', 'Genuine AbsenceFacts producer, SYSTEM/ALGO and PAPER/TWAP paths.', 'Current native/whole gates/MAIN/release/phase acceptance.'],
}
out = Q / 'ROOT_QUERY_INTEGRATED_SOURCE_REVIEW_CLOSED_SOURCE_ONLY.json'
out.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
status = ('Reviewed source d7cbc1f704ffb8eec262ffd9b3822f509f669a06 (ordinary comparator cb7 dependency), Root nonauthor integrated SOURCE review CLOSED0_SOURCE/NATIVE_UNRUN. Original facd OPEN1 QUERY-EVIDENCE-01 preserved; complete selected original evidence now bound before effects, avg-only same-after negative authored, no copied selector/DTO/wire/permission. Current OMS18 +comparator9 UNRUN, statics9 GREEN, frozen2480/ZIP541c7d4c; original pre-move1325 retained, not post-change wholeGREEN. RELEASE ordinary development integration to P6, one later current-union control scope; old facd17/caller explicitly never dispatched. E11 next same-task READONLY ABSENT frontier claimed6a7: current comparator no-match is RC-D09 UNKNOWN, no production AbsenceFacts constructor found; private E2 _absence route is not a production producer. Propose exact missing typed native receipt/consumer before new source, never fabricate VenueOrder/STREAM or conflate POSITION_ABSENT. Full SYSTEM/ALGO/PAPER/TWAP/absence, Source/factory/current native/whole gates/MAIN/5/6 remain OPEN. No Docker/native until TRAIN6E release.')
for i, line in enumerate(lines):
    if line.startswith('- **ROOT/E11 genuine QUERY producer CURRENT:**'):
        lines[i] = '- **ROOT/E11 genuine QUERY producer CURRENT:** ' + status
    if line.startswith('| Native QUERY order/fill pending producer |'):
        lines[i] = '| Native QUERY order/fill pending producer | E11 author / Root reviewer / P6 consumer / win-naji | ' + status + ' |'
summary = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
for i in range(summary + 1, next(i for i, x in enumerate(lines[summary + 1:], summary + 1) if x.startswith('## '))):
    if lines[i].startswith('- فحص التقوية السابق لتعديل QUERY'):
        lines[i] = '- فحص التقوية السابق لتعديل QUERY نجح١٣٢٥؛ ملاحظة ربط الدليل الكامل صُلّحت بالمقارن الأصلي، ومراجعة مصدرها دون ملاحظات. ضوابط QUERY١٨ والمقارنة٩ ما زالت غير مشغلة؛ الربط الكامل ومصدر غياب الأوامر وPAPER الفعلي مستمرة.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
a = R / 'AGENTS.md'
old_a = a.read_bytes()
s = old_a.decode('utf-8')
marker = '- Live coordination between assistants '
assert s.count(marker) == 1 and '(31) Equal derived state' not in s
s = s.replace(marker, '  (31) Equal derived state or verdicts do not authenticate the full original observation. Bind complete originally selected evidence (prices, classification and read metadata included), reusing the original selector rather than copying its priority. A field omitted from a reduced state can still affect durable rows. Fixtures consume the actual original selected evidence, not a separately reconstructed equivalent outcome.\n' + marker, 1)
assert a.read_bytes() == old_a
a.write_text(s, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'AGENTS.md', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: close QUERY evidence source finding and preserve native debt'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
print(out)
