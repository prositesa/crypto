from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
claims = {
    'kr1-risk': '''- 2026-10-24, Codex 01a16a93 / win-naji / agent mv14c_review: CLAIM KR1 on
  codex/kr1-risk-recovery, isolated review worktree inside the canonical project's cache.
  Recover and REVIEW saved .cache/claude-85437152/kr1/{base,tree} partial changes; root's
  partial-work-inventory.json identifies12 paths, not an acceptance. Scope: config
  {consistency,keys,registry,settings}.py; domain {risk_codes,risk_evaluate,risk_inputs,
  risk_limits,risk_money,settlement,venue_liquidation}.py; architecture/test_venue_static.py,
  unit/domain/test_venues.py, unit/risk/test_risk_math_golden.py; NEW focused KR1 regression
  tests only as needed. Reconcile the newer public-bracket enum/rank; no old whole-file
  overwrite. Read the full KR1 amendments before coding and report any additional path first.
  No other active writer owns these files in THIS worktree. Preserve every original partial,
  record checks/pins and incomplete Linux/ARM acceptance. No main merge or router action.

''',
    'mv8-public': '''- 2026-10-24, Codex 01a16a93 / win-naji / agent handoff_audit: CLAIM MV8 on
  codex/mv8-public-read, isolated review worktree inside the canonical project's cache.
  Implement the existing MV8 public OKX read plan using saved vendor captures/fixtures;
  inspect for prior partials before writing. Scope: src/trader/adapters/okx/* NEW public
  modules, tests/unit/adapters/okx/* and tests/fixtures/okx/*; exact OKX settings URL grant
  rows in tests/architecture/rules/scope.py and their owner/negative pins. Report additional
  shared paths before editing. Preserve native transport identities, all financial decimals,
  explicit unknown/refusal states, budget/source provenance and no signed/write endpoint.
  Finish current canonical public-composition tests and hand off those stable files BEFORE
  entering this worktree. No other active writer owns these files in THIS worktree. Evidence
  goes in the canonical cache. No main merge, credentials or live exchange probe.

''',
}
marker = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)\n\n'
for name, note in claims.items():
    path = root / '.cache/continuation-20261024/branches' / name / 'docs/HANDOFF.md'
    before = path.read_bytes()
    text = before.decode('utf-8')
    assert marker in text
    assert note not in text
    after = text.replace(marker, marker + note, 1).encode('utf-8')
    assert path.read_bytes() == before
    path.write_bytes(after)
    print(name, 'claim prepared; original handoff retained')
