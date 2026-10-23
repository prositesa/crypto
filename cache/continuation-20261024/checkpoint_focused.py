from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
before = p.read_bytes()
text = before.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93 / win-naji: missing KR4 edits + focused verification complete:
  Windows 623 unit/config/standing cases + 9 loopback cases PASS; ruff23/mypy5 PASS. The first
  sandbox loopback attempt is retained RED_INFRA_INTERRUPTED. Root reviewed config/transport
  diffs and appended the existing-approval reconciliation to .cache/kr-design/PLAN.md.
  Two obsolete MV5 mutation anchors updated at the SAME relative canonical table; baseline3
  PASS and both changed probes KILLED, original source/tests hashes unchanged (mv5-reanchor-probes).
  MV14c now has 60 actual concurrent candidates (20/venue), persisted approvals/refusals and
  Fraction cap/fence checks: Windows2 PASS, ruff/mypy5 PASS; changed M14-4 KILLED, other7 reused.
  KR4/MV14c Linux/full gates remain pending; no completion claim yet. Evidence lives under
  .cache/continuation-20261024/{kr4,mv14c}. MV7 review maps all46 saved survivors to new tests;
  peer found HTTP429+retCode10009 IP-ban corner, owner fixing it before final focused checks.
  Public bracket evaluator boundary controls4 PASS; broader root Windows run is still pending.
  NEXT expanded SAME claim: resume the never-started R12-2 risk-check command and R12-3 guards
  after these repairs, using existing R11/Phase3 composition and offline fakes. Exclusive R12-2
  scope: src/trader/admin/ctl/{risk_wiring,risk,risk_render}.py,
  tests/unit/ctl/{test_risk_command,risk_support}.py and the four planned intent/book JSONs.
  R12-3 owns only NEW tests/architecture/test_ctl_risk_scope.py. No signed/account/router/live
  call; no redo of R12-1. Final original R11 snapshot gate remains running and is left alone.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
print('Focused results and next R12 scopes recorded without accepting pending gates.')
