from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
before = p.read_bytes()
text = before.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93, SAME R11/MV claim extension: MV7's public risk-limit parser
  currently labels an unsigned response SIGNED_READ because L0 has no public venue source.
  Root owns src/trader_domain/risk_inputs.py, risk_verify.py, tests/unit/risk/test_inputs.py
  and test_verify_independence.py for the narrow provenance repair: explicit VENUE_PUBLIC_READ,
  real read-time/freshness rules, deterministic source tie rank below account-specific signed
  read and above contract push, matching independent verifier and controls. Existing sources'
  order and all numerical/product limits remain unchanged. MV7 agent owns only its parser/test
  switch to the new truthful label. Commit/sync this claim before those edits.
  MV7 codec's richer batch/book cursor frames remain a documented MV12 integration handoff;
  converting them to lossy Binance-only events would discard required facts. Do not claim
  working Bybit hub integration until MV12 consumes those frames and passes its own checks.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
print('Public bracket provenance repair scope claimed.')
