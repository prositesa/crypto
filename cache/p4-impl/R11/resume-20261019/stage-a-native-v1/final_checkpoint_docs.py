"""Update the existing handoff/memory only after the final gate was accepted."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
MEMORY = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


receipt_path = HERE / 'final-gate-root-receipt-v1.json'
receipt = json.loads(receipt_path.read_bytes())
assert receipt['status'] == 'GREEN_WITH_EXACT_UNCHANGED_KNOWN_DEBT'
assert receipt['all960TrackedFilesExactBeforeDocumentation']
assert (HERE / 'full-gate-independent-audit-v2.json').is_file()
audit = json.loads((HERE / 'full-gate-independent-audit-v2.json').read_bytes())
assert audit['independentAuditStatus'] == 'CLEAR_LEDGER_EXACT'
assert audit['independentAuditFindings'] == [] and all(audit['checks'].values())
counts = receipt['summary']['counts']['pytest-A']
assert counts == receipt['summary']['counts']['pytest-B']
passed = counts['passed']
hf = ROOT / 'docs/HANDOFF.md'
text = hf.read_bytes().decode('utf-8')
start = text.index('- SAME R11 native StageA/CoinMap IMPLEMENTED; final whole gate NEXT 2026-10-21')
end = text.index('\n\n- SAME R11 genuine MarketHub sibling controls COMPLETE', start)
entry = f'''- SAME R11 native StageA/CoinMap integration COMPLETE; full Linux gate GREEN 2026-10-21
  Codex01a15d74/win-naji/main SAME claim75d065e4 committed/synced BEFORE exact22 source paths; implementation86a845385bd8ae880177871253dd498651e5259b published before testing. Original MV2 CoinMap restored from preserved patch, including original fixtures/support/tests and four original class-C map.* keys. All225 previous config values AND types unchanged. Original Decimal context rounding defect proved42RED/57PASS and repaired with two copy_abs calls; Linux mapper run0002:3135PASS. Optional instrument_references preserves the old None graph/hash (5 comparisons), one reference CoinSeries per CoinKey and original statistics; actual instrument bars retain their own price-unit ATR. StageACapture copies/retains the references; mapped-kernel Linux run0001:80PASS. Independent source/AST reviews CLOSED; original51 native methods unchanged.
  Actual acquisition is source.collect_stage_a(intent) in existing admin/ctl/market_source.py, preserving AR-P04; new risk/inputs.py is historical data/context association only. Same owned bundle/repository/MarketHub/SystemClock/config, genuine account+retained reservation keys, original mapper from native Binance listings and current configured class-C values. Fresh CandleStore coverage/closed/facts observations use held original readers. SOURCE/HANDLER/LISTING_READ/SERIES fences, original clock plan, three actual brackets, closure stability, exact Root/operation revisions; calculation outside publication lock. COIN-M to genuine USD reference uses reference volatility and own instrument ATR. No donated map/method/clock, restamped observations, fabricated nonflat account, ENTRY flag or new product limit.
  Final authoritative Linux R11-STAGE-A/run-0001 at86a84538:GREEN, {passed:,} passed in EACH of two unfiltered legs, 0deselected; exactly5known failures/3known collection errors/115known skips perleg and the same6known mypy diagnostics. Ledger SHA0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa UNCHANGED; no new findings. Ruff/check-format/import20contracts/lock verification pass. Root final-gate-root-receipt-v1.json verifies raw6, baseline failure identities/fingerprints and exact observed pytest/mypy/skips, clean HEAD==origin and all960 tracked bytes unchanged against separately completed BEFORE-launch freeze d958d5ae before these documentation edits. Peer full-gate-independent-audit-v2.json independently verifies the same boundary; diagnosticv1 retained because four stored evidence lines were capped500chars and could not alone reproduce full raw fingerprints. v2 uses complete raw evidence, no gate/ledger/source change or rerun. Gate copies one additional ignored local settings file; no extra-file byte/contents claim. All final26 native cases are included with no native failure/skip/collection entry in either complete leg; individual passed-node IDs are inferred from unchanged full-suite coverage, not fabricated raw events. Earlier focused runs24+1+1 and all original RED fixtures/results remain preserved.
  This completes the requested native Stage A/coin-map source slice, not fullR11 or ENTRY/admission authority. Current native account producer is Binance PAPER/SIM genesis plus genuine retained reservations; real nonflat account lifecycle and downstream multiplier exposure/sizing remain unfinished. Full effective18P/FeeSource/RiskEngine/admission wiring, durable owned orders/protection, Linuxvault/entry migration, configured mandatory e-mail delivery and economic/capacity evidence remain other R11/later obligations. User real-money-first/Linux-only product/mandatoryEMAIL decisions unchanged. Router SSH timeout still blocks router reachability; no deploy/account/secret/mail action. NEXT for the same claim: final checkpoint commit+ordinary sync and explicit selected main/cache/SAME2memory publication proof; then review existing R11 plan and claim exact remaining engine/FeeSource/effective18P/nonflat-account source paths before code. Reuse this completed gate; rerun only after meaningful new changes/failures. Same checkout/main/shared memory, no new lane. FullR11 stays ACTIVE.
'''
text = text[:start] + entry + text[end:]
old_summary = '''- 2026-10-21، استكمال Codex على اللابتوب: أُغلقت فجوة اختبار نشر MarketHub الحقيقي؛
  نجح اختبارا التزامن ثم جميع اختبارات الوحدة الـ38 على Linux. كود التشغيل لم يتغير.
  ربط Stage A ومصدر خريطة العملات وبقية R11 ما زالت غير مكتملة.'''
assert text.count(old_summary) == 1
text = text.replace(old_summary, f'''- 2026-10-21، استكمال Codex على اللابتوب: اكتمل ربط Stage A بمصادره الأصلية
  وخريطة العملات، مع حفظ تقلب المرجع وATR الخاص بكل أداة. بوابة Linux الشاملة GREEN:
  نجح {passed:,} اختبارًا في كل مسار، والديون المعروفة بقيت كما هي بلا إخفاق جديد.
  بقية R11 وربط التنفيذ والتخزين الدائم والبريد ما زالت قيد العمل.''', 1)
rows = text.splitlines(keepends=True)
for i, line in enumerate(rows):
    if line.startswith('| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier;'):
        cells = line.rstrip('\r\n').split('|')
        assert len(cells) == 5
        cells[3] = f' ACTIVE SAME R11; requested native StageA+originalCoinMap22path slice COMPLETE at86a84538. Full Linux R11-STAGE-A/run0001 GREEN {passed}PASS/EACHleg,0deselected, unchanged5failed/3collect/115skip+6mypy known debt only. All960 tracked bytes held exact against BEFORE-launch freeze, root+independent audit CLOSED; native26 final cases covered in each fullsuite. Source returns historical data, never ENTRY authority. Previous R8/R9/R10 accepted checkpoints retained in Now/history. Remaining: native real nonflat account producer, downstream multiplier economics, effective18P/FeeSource/engine/admission, durable orders/protection, Linuxvault/entry, configured mandatory e-mail delivery and economic evidence. NEXT final ordinarysync+selected publication then claim exact next remaining source scope; reuse completed checks. SAME win-naji/Codex01a15d74/main/Claude-memory; no branch/worktree/routerdeploy/account/mail action. Full R11/project INCOMPLETE. '
        rows[i] = '|'.join(cells) + '\n'
        break
else:
    raise AssertionError('current P4 work-board row missing')
hf.write_bytes(''.join(rows).encode('utf-8'))
note = f'CURRENT 2026-10-21 SAME R11/Codex01a15d74: requested native StageA+originalCoinMap22path source slice COMPLETE, implementation86a84538. Authoritative Linux R11-STAGE-A/run0001 GREEN {passed}PASS/EACHleg,0deselected; unchanged5failed/3collect/115skip and6mypy known debt, no new findings/ledger waiver. Root final-gate-root-receipt-v1.json + independent full-gate-independent-audit-v2.json pin raw6 and all960 tracked source exact against BEFORE-launch d958 freeze before docs; diagnosticv1 capped-line recompute limitation retained, v2 uses full raws. All final26 native cases included in each fullsuite, inferred pass-node coverage clearly labeled. Mapper3135/kernel80 focused reused, originalsRED retained;225old configvalues/types unchanged+4original classC mapkeys. Actual samebundle/SystemClock/MarketHub/config/native CandleStore and retained reservation roots; referencevol/ownATR, old None graph/hash preserved. Historical snapshot only, not ENTRY authority. FullR11 remains ACTIVE: nonflat account producer/downstream multiplier economics/FeeSource/effective18P/engine/admission/durability/Linuxvault/email delivery/economic proof unfinished. Next finalcommit+ordinarysync+explicit selected main/cache/SAME2memory proof, then claim exact remaining source scope. Router unreachable; no deploy/account/mail. Read newest existing HF; no new memory/checkout or repeat of completed gate without change.\n'
memory_pins = {}
for name in ('MEMORY.md', 'project_ai-trader-desktop.md'):
    path = MEMORY / name
    lines = path.read_bytes().decode('utf-8').splitlines(keepends=True)
    indices = [i for i, line in enumerate(lines) if line.startswith('CURRENT 2026-10-21 SAME R11/Codex01a15d74:')]
    assert len(indices) == 1
    lines[indices[0]] = note
    path.write_bytes(''.join(lines).encode('utf-8'))
    memory_pins[name] = sha(path)
proof = {'rootGateReceiptSha256': sha(receipt_path), 'independentAuditSha256': sha(HERE / 'full-gate-independent-audit-v2.json'), 'handoffSha256': sha(hf), 'existingMemoryPins': memory_pins, 'source22Pins': receipt['source22Pins'], 'passedPerLeg': passed, 'fullR11Complete': False, 'requestedSourceSliceComplete': True, 'publicationPending': True}
with (HERE / 'final-checkpoint-documentation-v1.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
print(json.dumps({'requestedSourceSliceComplete': True, 'passedPerLeg': passed, 'handoffAndExistingTwoMemoriesUpdated': True, 'publicationPending': True}))
