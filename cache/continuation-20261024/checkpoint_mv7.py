from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
p = root / 'docs/HANDOFF.md'
before = p.read_bytes()
text = before.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93 / win-naji: MV7 + truthful public-bracket source checkpoint.
  Preserved Claude's12 Bybit modules/fixtures/tests and exact three MV7 URL grants. Resolved
  saved review gaps with68 targeted new cases +2 provenance assertions;69 PASS, one new wrong
  exception expectation corrected, ONLY that case rerun PASS (70 distinct, source pins stable).
  Preserved both original failures/INFRA. All46 saved surviving probes mapped to new regression
  assertions by author + different-peer review;5 prior kills reused, no claim of fresh46 kills.
  Fixed600s shared ban for10009 even with HTTP429, transport deadline bounds and named ASCII
  exclusion. Public risk tiers now explicitly VENUE_PUBLIC_READ rather than false SIGNED_READ;
  root added domain/independent-verifier ordering without changing old source relations or
  numeric limits. Risk-input/verifier Windows226 PASS, no skips, final4 pins unchanged;
  includes fresh/exact-age/stale/future real evaluate + independent-verify controls. Root's
  first sandbox attempt remains INFRA_TIMEOUT. Ruff/mypy PASS for changed scopes.
  Evidence: .cache/continuation-20261024/mv7/result.json and public-brackets/run-0002/results.json.
  Root and peer reviews closed the bounded repairs. Explicit OPEN debt: richer BybitDecodedFrame
  preserves update cursors/batches that shared hub DecodedFrame cannot hold; MV12 must consume
  it before integration is claimed. Full Linux + ARM acceptance still pending. NEXT: preserve
  published source snapshot for those checks after original R11 gate ends; continue R12-2/3.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
plan = root / '.cache/mv-design/PLAN.md'
prior = plan.read_bytes()
note = '''

MV7 IMPLEMENTATION HANDOFF 2026-10-24 (Codex continuation, not full gate acceptance)
The unsigned public risk-limit response is stamped BracketSource.VENUE_PUBLIC_READ. It
requires its real read time and the same freshness controls as all real tables. Newest
data wins; equal-time preference is signed account read, public venue read, contract push.
Synthetic paper tables keep their old restrictions and all old source relationships stay
unchanged. This repairs provenance; it adds no signing/key/account authority.

MV12 OPEN INTEGRATION: MV7's BybitDecodedFrame union retains Bybit update_id, trade and
liquidation batches and multi-bar kline frames. The Phase3 closed DecodedFrame union lacks
those facts. The adapter keeps them rather than discarding them; MV12 must map/consume
these frames losslessly at the hub seam. MV7 source/fixture/test work is preserved, but
working Bybit hub integration is not claimed before that task's tests and gates.
See continuation-20261024/mv7/result.json for all51 saved reviewer probe dispositions
and the bounded70-case repair evidence; no fresh mutation-kill claim is inferred.
'''
assert 'MV7 IMPLEMENTATION HANDOFF 2026-10-24' not in prior.decode('utf-8')
assert plan.read_bytes() == prior
plan.write_bytes(prior + note.encode('utf-8'))
