import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
paths = ('src/trader_domain/risk_book.py', 'src/trader_domain/risk_evaluate.py',
         'src/trader_domain/risk_verify.py', 'tests/unit/risk/test_mapped_economics.py')
receipt = root / '.cache/p4-impl/R11/resume-20261019/mapped-economics-claim-01a15df5.json'
assert not receipt.exists()
receipt.write_text(json.dumps({p: hashlib.sha256((root/p).read_bytes()).hexdigest()
                              if (root/p).exists() else None for p in paths}, indent=2)+'\n')
hf = root/'docs/HANDOFF.md'
text = hf.read_text(encoding='utf-8')
marker = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
entry = '''

- SAME R11 mapped economic identity CLAIM 2026-10-21
  Codex session01a15df5-6257-7fc3-afe6-b80353d44d12 on win-naji/main succeeds01a15d74 in SAME chunk-B/original checkout/shared Claude memory. Initial ordinarysync completed at5eecc4bb with0WIP/0conflicts, router SSHtimeout; no deploy. Previous StageA fullgate23837/leg and selected-publication-v2 remain accepted at their original epochs. Root and read-only peers found a concrete downstream gap: native mapping/scenarios resolve e.g.1000SHIB->SHIB, while book/evaluator/independent-verifier still use raw spec.base_asset. This can reject a matched entry with STATS_UNAVAILABLE or split the underlying bucket. Native quantity times native price is already correct; never multiply native notional again.
  Exact BEFORE-CODE four-path scope: src/trader_domain/risk_book.py, risk_evaluate.py, risk_verify.py and new tests/unit/risk/test_mapped_economics.py. Preimage SHA values retained in mapped-economics-claim-01a15df5.json in existing R11 cache. Root owns the three source files; multiplier_review owns ONLY the new regression test after claim commit+sync. r11_next_review independently reviews source semantics; no shared-file concurrent edits. Resolve actual matched CoinKey for exposures/clusters/stress/CVaR and collateral prices; normalize index per confirmed multiplier with exact arithmetic. Preserve empty-map legacy standalone book calls, fail closed for present but incomplete/unmatched maps, keep raw contract units/prices/ATR. Independent verifier resolves original mapping itself without importing book/evaluator helpers. No new thresholds, fees/time assumptions, limits, ledger or producer authority.
  NEXT after claim publication: meaningful original-source RED controls, bounded source repair, actual focused Linux tests/statics and independent review, then one authoritative full gate at clean published source. FullR11/engine/FeeSource/effective18P/admission/nonflat native account/durability/Linuxvault/email delivery/economic evidence remain incomplete. Cache-only dry_run design and fee-source findings are next integration notes, not implementation. User asks continued work until usage exhaustion; same project task continues without routine approval questions.
'''
assert text.count(marker) == 1
text = text.replace(marker, marker+entry, 1)
lines = text.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('| P4 chunk B '):
        cols = line.split('|')
        cols[2] = ' Codex desktop `win-naji`, successor session `01a15df5-6257-7fc3-afe6-b80353d44d12` to `01a15d74`; SAME claim continued 2026-10-21 '
        cols[3] = ' ACTIVE SAME R11; mapped economic identity four-path scope CLAIMED before code. Preserve StageA23837/leg GREEN and all prior evidence; fix mapped CoinKey propagation through book/evaluator/independent verifier with native units unchanged. Root source3, peer new regression1 after commit+sync. Then focused Linux/statics/review/fullgate. Same checkout/main/shared memory; fullR11/engine/FeeSource/effective18P/nonflat account/durability/Linuxvault/email delivery remain incomplete. '
        lines[i] = '|'.join(cols)
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
answers = root/'docs/spec/readme-answers.md'
text = answers.read_text(encoding='utf-8')
marker2 = '## Same R11 continuation until usage exhaustion (2026-10-21)'
assert marker2 not in text
answers.write_text(text+'\n\n'+marker2+'\n\nThe user requests continued work through completion or usage exhaustion without routine stops. Continue the SAME claim/main/checkout/shared memory from the saved next step; preserve accepted checks, original failures and exact handoffs. This changes workflow persistence only; product limits, source sufficiency, phase gates and existing LIVE authorization remain binding.\n', encoding='utf-8', newline='\n')
print(json.dumps({'claimedPaths': paths, 'successor': '01a15df5', 'sameClaim': True}))
