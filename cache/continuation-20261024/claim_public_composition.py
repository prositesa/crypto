from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
before = p.read_bytes()
text = before.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93 / win-naji: original final R11 gate TERMINATED RED, NOT accepted.
  Exact evidence: stopped worktree gate-root-P4-R11-r2/.cache/linux-gate/P4-R11/run-0001.
  LegA31413 PASS/6failed; legB31412 PASS/7failed; both3collect/115skip. Known5 failures remain
  exact; new layout failure in both legs is the launcher's stray TOP-LEVEL gate-run.log, not a
  missing product directory. New B-only loopback failure: a legal public route reconnected,
  but test demanded exactly4 physical connections. No ledger/defaults/timeouts were changed.
  Failed-only Linux B diagnostic on canonical tree: those2 cases PASS; this does NOT close the
  original RED or establish the intermittent loopback cause. Root owns ONLY
  tests/unit/ctl/test_market_loopback_hub.py for causal fixture/contract repair if proven;
  every wire/header/ordering/security/cleanup assertion must remain meaningful. Future gate
  stdout belongs under .cache, never in its source root. No redundant whole gate is launched
  between planned R12 changes; combine after focused repairs and current-source review.

  R12 genuine prerequisites now explicitly claimed before edits (same task/PR): NEW ctl
  public_settings.py and output.py; existing ctl real_wiring,market_real_wiring,market_wiring,
  market_observe,market_history,market_render_history,virtual_account,clock_service;
  transport/__init__.py and binance/{adapter,client}.py; exact3REST URL grant relocation in
  tests/architecture/rules/scope.py, owner pins in tests/unit/boundary/test_scope_rule.py and
  tests/unit/ctl/test_market_scope.py; NEW test_public_composition.py. One writer owns these.
  risk.py stays exclusively with R12-2 owner, who performs only coordinated output reexports.
  Preserve old aliases, signed identity checks, default behavior and WindowsVault ledger debts.
  Risk ctl direct credential imports/calls remain forbidden even inside functions. Dependencies
  are checked for eager imports and the actual public route is probed in a cold interpreter;
  type-only/uninvoked optional signed factories in other native modules remain possible, with
  zero forbidden modules loaded by this public route. No loaded-signing exception is granted.

  Native virtual factory gains explicit strict static_positions feeding its ORIGINAL seed,
  default empty; never splice a donor book/root after construction. R12-2 owner may extend
  trader/risk/{engine,inputs}.py plus dedicated tests for an explicit OFFLINE guard on previews
  ONLY: no LIVE, executable answer, reservation, audit write or effect; ordinary collect/evaluate
  and recheck unchanged. Review selection before source gate-code binding, preserving freshness
  and every unrelated refusal. Root review required; a printed OFFLINE label alone is invalid.
  R12-2/3 and these seams are IN PROGRESS, no full Phase4 or project completion claim.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
