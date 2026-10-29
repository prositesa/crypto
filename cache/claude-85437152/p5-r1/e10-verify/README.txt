PR20 E10 findings verification, Claude 85437152, win-naji, 2026-10-29 (read-only)
source: origin/codex/p5-e2-order-state 7ccd532679188d148e01229affe1579ce76813c4 (detached in worktree wf_727bfb2f-74e-17; no commit, no push; tree clean after restore)
runner: Windows .venv Python, worktree src first on sys.path (run.py)
committed tests used: tests/unit/sim, tests/contract/venue/test_sim_exchange.py, tests/contract/venue/test_fake_contract.py, OP3 -> baseline 162 passed (mut-baseline.log)
probe_findings.py: 19 independent scratch probes for findings 1-5 and 7 -> 19 passed on head (probes-head-7ccd5326.log)
mutants.py: 31 mutants (13 re-targeted survivors V10/V12(+b,s,a)/V13(+b)/V15/V19/V21/V22/V23/X05, 18 fix reversions R1a-R7b) -> 31 killed by committed tests, 0 survived, 0 invalid (mut-driver.log, mut-results.json, mut-<id>.log)
suite-collect.log: 12 shared test_contract_* methods collected on TestSimExchange and on TestFakeBinanceContract
probes-side.log: side notes outside the findings (exchange clock after a refused frame; COIN-M -4116 class)
