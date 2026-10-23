from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
p=root/'.claude/worktrees/codex-mv8-public/docs/HANDOFF.md'
before=p.read_bytes()
start=before.index(b'## Now (')
point=before.index(b'\n\n',start)+2
entry='''- 2026-10-24, Codex 01a16a93 / win-naji ROOT CLAIM: minimal MV8 review repair in
  src/trader/adapters/okx/stream_catalog.py and tests/unit/adapters/okx/test_streams.py ONLY.
  Independent peer found bare intervals (1m without candle prefix) admitted as vendor topics;
  source review otherwise closed. Fix explicit candle predicate and prove direct/parse/control/
  decode refusal plus valid prefixed routes. No REST/financial source changes.
  Stop old full gate deliberately before wasting more suite time on known-incomplete source:
  only exact MV8-labelled/mounted2containers5a10c48de4cb/c2a1ea220e5a stopped, KR1 untouched.
  Original logs kept: exit143, hostEXIT3 INFRA, no whole-gate acceptance or rerun credit.
  Linux1199PASS on deb3ae4bd remains bounded original-source evidence, not final gate.

'''
assert 'ROOT CLAIM: minimal MV8 review repair' not in before.decode('utf-8')
assert p.read_bytes()==before
p.write_bytes(before[:point]+entry.encode('utf-8')+before[point:])
print('Claimed exact2file repair; cancellation evidence retained.')
