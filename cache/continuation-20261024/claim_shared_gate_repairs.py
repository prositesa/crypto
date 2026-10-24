from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
marker = '## Now (latest checkpoint first; assistant/session ownership is on the work board)\n'
block = '''
- 2026-10-24, Codex 01a16a93 / win-naji: CLAIM shared full-gate closure BEFORE edits.
  Native preserved KR1gate336f and MV8gatec414 are both RED/source-unchanged: KR1A/B32568PASS,
  15FAIL/3collect/115skip,20NEWleg findings; MV8A/B32366PASS,12FAIL/3collect/115skip,14NEWleg
  findings. These are17task-node findings,13distinct IDs, six causal clusters, NOT known debt.
  Matrix kr1/red-causal-overlap-matrix.json separates shared roots/downstream seeded failures.
  Existing adf1c6eb6 ping coverage closes MV8config3+seed2; reuse exact two rows, no new product
  implementation. Common native missed coverage: UTF8 _fresh subprocess and lazy signing's
  importlib breach (3staticnodes), plus legacy Binance host test counting legitimate Bybit
  literal (2nodes). These still exist on canonical0525; do not call them already repaired.
  handoff_audit owns ONLY canonical transport/__init__.py lazy local import +
  tests/unit/ctl/test_public_composition.py explicit UTF8; preserve cold zero signing/native
  immutable identity capsule, no grant/allowlist widening. kr4_review owns ONLY canonical
  tests/unit/ctl/test_market_scope.py, keeping exact Binance counts/locations and negative
  copied-literal controls while recognizing exact existing MV_GRANTS. mv14c_review owns ONLY
  KR1branch tests/unit/risk/test_inputs.py and the P5 venue-liquidation property: four exact
  LEGACY-BYTES None-field exceptions only; native Kraken Fraction oracle/cum0 input branch,
  never remove Kraken from generation. Root owns all git/HANDOFF/assembly; no shared writers.
  NEXT failed/affected checks only, reuse existingconfig repair. Then assemble finished source
  branches on an isolated REVIEW integration branch for ONE coherent full gate rather than
  restarting separate obsolete whole gates. Keep task branches/PRs and all rawRED; main USER
  merge only. A known-failing R14whole on identical old shared bytes may be stopped explicitly
  after exact process/container identity proof; ARM/thorough/other focused jobs continue.

- 2026-10-24, Codex 01a16a93 / win-naji: H1/H2 source5851492d17d01f1d238c0f55bebb20d346bf930f
  PUBLISHED in draft PR8 https://github.com/prositesa/crypto/pull/8, attached to this chat.
  First focused LinuxB exec96250 pinned1187files under linux-archives/P4-HARDENING-FOCUSED;
  14existing/new risk+architecture paths, same6slotbound, no duplicate whole gate. Read result
  JSON before rerunning; full hardening/ARM/phaseacceptance OPEN. PR4/5/6/7/8 all unmerged.
'''
assert text.count(marker) == 1
assert 'CLAIM shared full-gate closure BEFORE edits.' not in text
text = text.replace(marker, marker + block)
board = '| Task | Machine | State |\n|---|---|---|\n'
assert text.count(board) == 1
text = text.replace(board, board + '| Shared gate closure and coherent integration review | win-naji; Codex01a16a93 ROOT + disjoint reviewers, canonical PR4 and KR1 task branch | CLAIMED before source edits. Repair6causal clusters via savedconfig reuse, native lazy import/UTF8, exact host scope and Kraken-aware fixtures. Failed/affected checks then isolated combined review source; ONE new full gate, no main merge. |\n')
path.write_text(text, encoding='utf-8', newline='\n')
(root / '.cache/continuation-20261024/shared-gate-claim-commit.txt').write_text('docs: claim shared gate repairs and record source-pinned red results\n', encoding='utf-8')
print('Updated canonical HANDOFF claims and exact terminal gate checkpoint.')
