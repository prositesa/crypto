from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
original = p.read_bytes()
text = original.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93 / win-naji: RECOVERY COMPLETE. 84 uncommitted source/test files
  copied byte-exact into canonical C:/Users/NSDAA/CRYPTO on the SAME PR #4 branch; verified ZIP,
  raw binary diff and SHA256 manifest in .cache/continuation-20261024/{recovery,restore}.json.
  Stopped linked checkout detached at 730bc988d; its bytes and pytest scratch remain intact.
  main takeover pointer 75694d7e1 is published; branch merged it (ff3918969), preserving both
  HANDOFF sides. Final gate STILL ALIVE (python 22312; two CPU-active Docker legs on the fixed
  gate-root-P4-R11-r2 snapshot); no rerun. Evidence map: continuation-20261024/evidence-map.json.
  COMPLETED evidence reused: R11 468/468 mutants + R13 22/22; MV7 focused A2 524 and broad B2
  1214/known IMP-3 only; KR4 2398 focused, broad-r2 4399/known IMP-3 only; MV14c baseline 7 and
  8/8 mutants. These do not accept newer untested edits. MV7 saved reviewer campaign was found
  (51 probes, 46 survivors); use it, do not recreate it. Its scratch parse_instruments.py still
  has an interrupted mutant: NEVER copy that file. Other pinned source/tests match originals.
  NEXT / delegated scopes, all under this SAME claim: MV7 source+tests (new missing reviewer
  cases/minors only); KR4 existing stream paths plus config registry/keys/default export,
  GLOSSARY and new config tests, scope.py comment/tripwire guards; MV14c existing five risk
  test files (60 concurrent entries and actual persisted scoped decisions; old refusal-only
  oracle is obsolete). Root owns shared HANDOFF/plan notes and commits. No concurrent edits
  with Kimi. Linux checks target changed cases, then missing whole acceptance; preserve old
  results. R11 is still pending the running gate, and all remaining steps in Claude's full
  handover remain OPEN unless later evidence explicitly closes them.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == original
p.write_bytes(text.encode('utf-8'))
print('Recovery checkpoint and exact delegated scopes recorded.')
