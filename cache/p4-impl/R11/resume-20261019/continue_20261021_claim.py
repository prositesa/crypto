import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p4-impl/R11/resume-20261019'
for name, count in [('guard-combined-final-publication-primary-v4.json', 53), ('guard-combined-final-publication-auxiliary-v4.json', 44)]:
    evidence = json.loads((cache / name).read_bytes())
    assert evidence['allExact'] is True
    assert len(evidence['objects']) == count
    assert evidence['referenceHeads']['main'] == 'e90a0358e0e0d4f49bb0959dd7956af2f0384347'
    assert all(row['exact'] for row in evidence['objects'])
proposal = cache / 'next-guard-following-r11-slice-v1.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest() == '4a71b30e5d2b951610cf5f5f1685a57b0ac2876cf4de9e6bbb33fb72cecdbcc5'
handoff = root / 'docs/HANDOFF.md'
raw = handoff.read_bytes()
text = raw.decode('utf-8')
heading = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert text.count(heading) == 1
entry = '''

- SAME R11 successor and genuine MarketHub control claim 2026-10-21
  Codex session01a15d74-ee68-74d1-bfbc-67afdf5a1cda on win-naji/main succeeds session01a15a21 in the SAME chunk-B claim, original checkout and existing Claude memory. No other task is taken. Prior full Linux USER-RISK-DISSENT/run-0008 GREEN23583/leg with unchanged known debt is reused. Read selected final-publication v4 receipts: primary53 and auxiliary44 allExact at main e90a0358 / sync-state20ab99c3; scope is selected paths only. Stage A recommendation4a71b30e is read and remains design, not implemented.
  BEFORE-CODE narrow scope: tests/unit/ctl/test_paper_guard_wiring.py only, append genuine same-bundle BinanceMarketSource/MarketHub market-only sibling controls before initial guard CAS and after activation. Preserve original assertions and production bytes; no fake Root, frame, fee freshness, authority flag or new production hook. Root owns the actual test edit; read-only subagents review native Stage A seams and genuine market setup. If supported composition cannot be demonstrated, record the blocker instead of fabricating it. Stage A source changes need a later exact scope claim.
  Start sync attempts hit the live background sync lock; escalated status confirms win-naji/main ahead0/behind0 and no state conflicts. Router currently unreachable (SSH timeout), not the prior reachable drift5. Ordinary sync is being retried; no router deployment or external-account action. Next: finish claim commit+sync before test edit, construct genuine market-only controls, run only changed controls then relevant native module on Linux with preserved raw evidence. FullR11/ENTRY/FeeSource/mapping/durable orders/Linux vault/e-mail delivery remain incomplete.
'''
text = text.replace(heading, heading + entry, 1)
old = 'Codex desktop `win-naji`, successor session `01a15a21-a1e7-7a20-af71-fa75846e9445` to `01a152f4-fc87-7002-8889-bb65035d810f`; SAME claim resumed at home 2026-10-19'
new = 'Codex desktop `win-naji`, successor session `01a15d74-ee68-74d1-bfbc-67afdf5a1cda` to `01a15a21-a1e7-7a20-af71-fa75846e9445`; SAME claim continued 2026-10-21'
assert text.count(old) == 1
text = text.replace(old, new, 1)
scope = root / 'tests/unit/ctl/test_paper_guard_wiring.py'
receipt = {'at': datetime.now(timezone.utc).isoformat(), 'handoffBeforeSha256': hashlib.sha256(raw).hexdigest(), 'claimedPath': str(scope), 'sourceBeforeSha256': hashlib.sha256(scope.read_bytes()).hexdigest(), 'sourceBytes': len(scope.read_bytes()), 'publicationReceiptsRead': [53, 44], 'stageAProposalSha256': hashlib.sha256(proposal.read_bytes()).hexdigest()}
(cache / 'continuation-20261021-market-claim.json').write_text(json.dumps(receipt, indent=2) + '\n')
handoff.write_bytes(text.encode('utf-8'))
print(json.dumps(receipt))
