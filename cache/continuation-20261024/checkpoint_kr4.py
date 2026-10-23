from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
before = p.read_bytes()
text = before.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93 / win-naji: KR4 source checkpoint on PR #4 (not full acceptance).
  Preserved Claude's implementation and applied only missing config and standing guard controls:
  class C/NEVER ws_ping_s=30, bounds1..50; exact export/glossary; one occurrence per pinned grant
  and no stream grant in another table. Root reviewed the actual config/transport diffs; plan
  reconciliation explicitly ratifies ONLY the two redaction rows under the prior user approval.
  Current-source Windows632 distinct PASS (623 unit/config +9 actual loopback); ruff23/mypy5 PASS.
  MV5 re-anchored X5/X13 KILLED on scratch only, baseline3 PASS; originals unchanged and retained.
  Evidence: .cache/continuation-20261024/kr4/verification.json and mv5-reanchor-probes/results.json.
  DEBT: full Linux + ARM gates still pending; KR9 must consume configured ws_ping_s when its hub
  exists. Original R11 gate snapshot is still running and excludes this checkpoint. NEXT: commit
  MV14c and MV7 focused-green checkpoints, then current-source Linux acceptance once that gate
  ends; R12-2 and R12-3 are being implemented in disjoint claimed files.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
print('KR4 checkpoint recorded with full-gate debt explicit.')
