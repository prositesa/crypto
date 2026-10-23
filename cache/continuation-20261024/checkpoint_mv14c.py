from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
before = p.read_bytes()
text = before.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93 / win-naji: MV14c source checkpoint, preserving the five partial
  Claude test files and all completed property/mutation evidence. Corrected RK-T06 from20 total
  to3x20 candidates and replaced obsolete all-CALC_FAILURE/empty-ledger expectation with actual
  persisted approvals/refusals, one admission per intent, audit/reservation matching, coin lock,
  per-venue/aggregate Fraction caps and guard-fence budgets. Root reviewed the actual changed
  test and retained all prior serialization assertions. Windows2 PASS (142.28s), ruff/mypy5
  PASS; only changed M14-4 rerun, KILLED by the original one-collection assertion on scratch;
  other7 successful probes reused. The blocked initial Windows socketpair run remains INFRA.
  Evidence: .cache/continuation-20261024/mv14c/. Full Linux/phase acceptance still pending.
  NEXT: MV7 checkpoint then missing Linux verification after the existing R11 gate ends.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
