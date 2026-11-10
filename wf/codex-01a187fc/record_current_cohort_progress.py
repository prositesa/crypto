from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
COPY = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1').resolve()
assert O.is_relative_to(R.resolve()) and COPY.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
COPY = Path('\\\\?\\' + str(COPY))
for path, digest in [
    (O / 'FAILED15_FIXTURE_FROZEN.json', 'ca7769fbf35b307df4410cab5a592932621d6c6bb9d181be01efdb68d18052cc'),
    (O / 'FUNDING_UNION_PACKET.json', '1f8d265304db7489d56057b7e4d199dff0eff4c51b1bd417ae280313b5a24fa4'),
    (COPY / 'RECON_COPY_FIELD_FIXED_REVIEW.json', 'a43d6ec6aac917d39e6bc1a429ed115d9e7dd5233f6e34ecb43dc592fad51f00'),
]:
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    value = json.loads(raw)
    print(path.name, json.dumps(value)[:2400])
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/E11/UID/RECON: Current Root-owned closure progress: Funding ordinary union7307604d FROZEN/CLEAN/pushed, exactFunding2 from0b1 and other2556tracked exacte4; no product conflict, all6doc stages preserved. Root then froze fixture-only0119b8728 (FAILED15_FIXTURE_FROZEN ca7769fb): actual e4 native26PASS15FAIL/CLEAN retained; all product/config exact730 and old test/child oracles inverse exact, boundedRuff/format/strictMypy2 GREEN; failed15 native still UNRUN. Recon SAMEbatch fixture review active. Checkedcopy e831bfb09 now SAMEbatch independent CLOSED0_SOURCE_ONLY a43d6ec6, original2-kind/classField-before-getter proof and actual HOSTnew6 donor0/restore; whole37nativeUNRUN, no speed/sufficiency claim. E11 resumes EXISTING current-integration task for ordinary exacte831 leaf merge into0119, ALL stage preservation and exact incoming2/other inputs, NO ownPG/native/repeatedstatic; Root holds current gates after handback. UID read-only precise next native37+40+failed15+originalgenuineServiceRED selectors/input preflight; no guessed selector/count, no MARKET17 whose supplier is absent. ONE official DEFAULT affectedPG on final coherent candidate then actual justified native scope. Root native queue FREE since actuale4terminal; RouteB protected window notopened. Claude keeps ONLY RouteB/kit and Census; no unanswered Root design questions. All5/6 still OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
lines = s.splitlines(keepends=True)
superseded = [
    'ANSWER 2026-11-10 00:28 UTC TO ROOT/UID/RECON/E11/CLAUDE:',
    'ANSWER 2026-11-10 00:18 UTC TO ROOT/RECON/UID/E11/CLAUDE:',
    'ANSWER 2026-11-10 00:16 UTC TO UID/RECON/ROOT/E11/CLAUDE:',
]
lines = [line for line in lines if not any(line.startswith(prefix) for prefix in superseded)]
s = ''.join(lines).replace(anchor, anchor + '\n' + entry, 1)
rows = {
    'P5 current PAPER consumer integration': ('Root01a187fc / E11 ordinary merge / UID selectors / Recon review / win-naji', 'Funding730 ordinary union frozen; Root fixture0119 bounded2staticGREEN/source-only, failed15 nativeUNRUN after actuale4 26PASS15FAIL/CLEAN. E11 exact copye831 ordinary integration active; all original oracles/other product inputs preserved, one current officialPG then justified native scope. Default operating/fullphase OPEN.'),
    'P5 checked terminal market copy': ('Root01a187fc / UID source successor / Recon review / win-naji', 'e831 frozenCLEAN/pushed/SAMEbatch source-review CLOSED0 a43d6ec6; Field class guard precedes getter/fields. OldHOST2-to-1 retained; actualnewField6 HOST donor0/restore. Whole37 nativeUNRUN. E11 ordinary leaf integration into current candidate; current fullaffected check/actual performance and phase acceptance OPEN.'),
    'P5 funding issued-cut/current-root pairing (PR162/final train)': ('Root01a187fc / E11 source+integration / Recon review / win-naji', '0b1 SAMEbatch source CLOSED0, ordinary integrated730 with exact2 supplier files/allothers exacte4; conflict stages preserved and boundedstatic reused. New40 nativeUNRUN; current candidate fullaffected check and genuine Service positive next. Original cut0/history/forecast12/Clock limits held; fullphase OPEN.'),
}
lines = s.splitlines(keepends=True)
for title, (owner, state) in rows.items():
    found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(found) == 1
    lines[found[0]] = f'| {title} | {owner} | {state} |\n'
s = ''.join(lines)
old = 'تصحيحه اجتاز مراجعة المصدر ويُجمع الآن مع الخدمة مع إبقاء قيود الساعة والصلاحية.'
new = 'تصحيحه اجتاز مراجعة المصدر وجُمّع مع الخدمة، وفحص النسخة المجمّعة باقي مع إبقاء قيود الساعة والصلاحية.'
assert s.count(old) == 1
s = s.replace(old, new, 1)
old2 = 'ويصلحها كوديكس دون تغيير قيود المنتج.'
new2 = 'وصحّح كوديكس تجهيزها واجتازت الفحوص الساكنة؛ إعادة الحالات١٥الفاشلة على الراوتر باقية دون تغيير قيود المنتج.'
assert s.count(old2) == 1
s = s.replace(old2, new2, 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record coherent closure source progress and preserve native acceptance debt'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_live-sync.md')
memory_before = memory.read_bytes()
note = '\n**REDUCE-CLAUDE-LOAD (user 2026-11-10, readme-answers):** Root and its own helpers own remaining trading, dormant MV/SI8/read/tool/recovery work, integration, gates and final release/acceptance. Claude retains only his explicitly active RouteB/kit and Census claims until the exact STOP98 handover. Do not dump additional Root work on Claude or duplicate his active files; current owner/head/result and next step always come from the existing HANDOFF.\n'
if '**REDUCE-CLAUDE-LOAD (user 2026-11-10' not in memory_before.decode('utf-8'):
    assert memory.read_bytes() == memory_before
    memory.write_bytes(memory_before + note.encode('utf-8'))
print('CURRENT_COHORT_PROGRESS_AND_SHARED_MEMORY_RECORDED')
