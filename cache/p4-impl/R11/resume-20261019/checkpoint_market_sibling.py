import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p4-impl/R11/resume-20261019'
proof = json.loads((cache / 'market-sibling-root-result-v1.json').read_bytes())
assert proof['all948TrackedExactBeforeDocumentation'] and proof['original18FunctionsASTAndSourceExact']
assert hashlib.sha256((root / 'tests/unit/ctl/test_paper_guard_wiring.py').read_bytes()).hexdigest() == proof['finalSourceSha256']
handoff = root / 'docs/HANDOFF.md'
raw = handoff.read_bytes()
text = raw.decode('utf-8')
start = text.index('- SAME R11 successor and genuine MarketHub control claim 2026-10-21')
end = text.index('\n\n- SAME risk-audit bounded Linux GREEN checkpoint', start)
entry = '''- SAME R11 genuine MarketHub sibling controls COMPLETE 2026-10-21
  Codex session01a15d74-ee68-74d1-bfbc-67afdf5a1cda on win-naji/main succeeds01a15a21 in SAME chunk-B/original checkout/Claude memory. Claim f51f88e7 committed and ordinarysync pushed BEFORE the only source edit, tests/unit/ctl/test_paper_guard_wiring.py. Production bytes and all18 original function AST+source remain exact; added two helpers/two controls. Genuine BinanceMarketSource/MarketHub on same actual bundle/SystemClock/native CandleStore changes NATIVE->ABSENT only through public set_candle_source(None), no fabricated frame/quality/fee/time or product hook. Before guard CAS, original retirement yields ATTEMPT_FAILED and preserves winning market/clock/config/all financial state; after activation, market-only publication keeps guard ACTIVE and complete historical facts/ceilings, with zero loader/clock reads.
  Actual Linux R11-MARKET-SIBLING/run-0001:2PASS/36deselected; helper wording only corrected, then whole native module run-0002:38PASS/0fail/skip/deselect (pytest22.3s, RSS127956KiB, Python3.14.8). Ruff/check-format/strictmypy pass. Root raw/log/summary proof7dd29b47 verifies all948 tracked bytes exact vs BEFORE-launch v3 freeze before this documentation update; independent market_control_review CLOSED. This is bounded test coverage, not a fresh whole gate or fullR11 acceptance. Existing fullgate USER-RISK-DISSENT/run0008/legacywire epochs reused without routine rerun.
  Selected old publication receipts primary53+auxiliary44 allExact at e90a0358/20ab99c3 were read, not extrapolated to whole cache. Current ordinarysync succeeds code/state with0conflicts; router unreachable SSHtimeout, no deploy. Docker was stopped at takeover; existing Docker Desktop started hidden, no dependency download/install.
  NEXT production scope is still UNCLAIMED: review/adopt native Stage A source design after genuine dependencies. Read cached recommendation4a71b30e plus stage_a_review findings: current virtual-account runtime and MarketHub wiring create separate bundles; no current CoinMappingFacts producer. Reuse preserved MV2 coin_map.py from .cache/reconciliation/pending/lane-newfiles.patch (newfile diff starts421; original build_coin_map at1507 and tests2731) by review/three-way integration, not guessed base_asset or the six monitoring reference roles. OwnedSeries.original_observed_mono_ns=None cannot become fresh completeness time. Establish real source/clock chronology and nonflat book coverage; call unchanged derive_inputs and later existing capture only with real decision context. Claim exact bridge/collector/mapping source paths in SAME board and sync before code. FeeSource/effective18P/admission/durable orders/Linux vault/e-mail delivery/economic evidence and broader thread/ABA/signing/durability remain incomplete; no LIVE/mail/account/router action.
'''
text = text[:start] + entry + text[end:]
old = '| ACTIVE explicit user resume 2026-10-20; continuity repair+selected publication COMPLETE;'
new = '| ACTIVE same successor2026-10-21; genuineMarketHub-only2controls COMPLETE/Linuxfullnative38PASS/0skip, original18AST+source exact/root7dd29b47; StageA native bridge/mapping scope UNCLAIMED; continuity repair+selected publication COMPLETE;'
assert text.count(old) == 1
text = text.replace(old, new, 1)
summary_heading = '## ملخص للمستخدم (Arabic summary for the user)'
text = text.replace(summary_heading, summary_heading + '\n\n- 2026-10-21، استكمال Codex على اللابتوب: أُغلقت فجوة اختبار نشر MarketHub الحقيقي؛\n  نجح اختبارا التزامن ثم جميع اختبارات الوحدة الـ38 على Linux. كود التشغيل لم يتغير.\n  ربط Stage A ومصدر خريطة العملات وبقية R11 ما زالت غير مكتملة.\n', 1)
handoff.write_bytes(text.encode('utf-8'))
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
note = '''CURRENT 2026-10-21 Codex01a15d74/win-naji SAME R11: genuine MarketHub-only sibling gap CLOSED by2 new real producer controls; full native Linux38PASS/0fail/skip/deselect, original18function AST+source unchanged,948 before/after exact root7dd29b47. Production unchanged; prior wholegate23583/leg reused. Claimf51f88e7 synced before test edit. Existing SAME memory in place.
Next source scope UNCLAIMED: native StageA same-bundle lifecycle bridge plus authentic CoinMappingFacts; inspect preserved MV2 .cache/reconciliation/pending/lane-newfiles.patch/coin_map.py and reuse by three-way review. Current virtual-account/MarketHub compositions separate; original_observed_mono_ns=None must stay unknown, no guessed map/reference role/freshness. FullR11/ENTRY/FeeSource/durableorders/Linuxvault/emaildelivery/economic evidence incomplete. Router currently unreachable, no deploy/LIVE/mail/account action. Exact evidence/checkpoint: docs/HANDOFF.md newest Now, .cache/p4-impl/R11/resume-20261019/market-sibling-root-result-v1.json and Linux R11-MARKET-SIBLING/run-0002.

'''
memory_changes = {}
for name in ('MEMORY.md', 'project_ai-trader-desktop.md'):
    path = memory / name
    original = path.read_bytes()
    current = original.decode('utf-8')
    marker = 'CURRENT 2026-10-21 Codex01a15a21/win-naji SAME R11:'
    assert marker in current and note not in current
    current = current.replace(marker, note + marker, 1)
    path.write_bytes(current.encode('utf-8'))
    memory_changes[name] = {'before': hashlib.sha256(original).hexdigest(), 'after': hashlib.sha256(path.read_bytes()).hexdigest()}
(cache / 'market-sibling-checkpoint-memory-v1.json').write_text(json.dumps({'memorySamePathsInPlace': memory_changes, 'handoffBefore': hashlib.sha256(raw).hexdigest(), 'handoffAfter': hashlib.sha256(handoff.read_bytes()).hexdigest()}, indent=2) + '\n')
print(json.dumps({'handoffUpdated': True, 'sameMemoryFilesUpdated': list(memory_changes)}))
