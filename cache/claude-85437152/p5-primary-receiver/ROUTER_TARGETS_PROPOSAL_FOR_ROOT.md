# Proposal for Root: land the router target selector (test, test2, test3) on its own (Claude 85437152, user request 2026-11-17)

Goal: three native test containers instead of one. Today every router job of Phases 5 and 6 waits for the single
trader-test .3, which slows the closure of both phases (user: «ابيه يشد ويغلق خمسه وسته»).

## Measured now (origin/main, no change made)

- scripts/linux_gate.py hard-codes one target: ROUTER_TEST_HOST "root@172.31.0.3" and ROUTER_TEST_HOSTNAME "trader-test"
  (lines 358-364), and target_problems() refuses any other host name (line 2581). So trader-test2 (.4) and trader-test3
  (.5), created by the user on 2026-11-09 and accepted by the forward rule, cannot be used.
- The work already exists: branch claude/p6-router-targets (796b83292e, 2026-11-09), commits 0e136f2e1b ("closed router
  target selector test, test2, test3") and 796b83292e ("every selector is its fixed literal login on port 22", your 14:18
  rule). Its focused legs were GREEN on 796b83292: PRE-targets-796b-A 2023 passed, 1 skipped; PRE-targets-796b-B GREEN; both
  receipts PROVEN_CLEAN_AND_UNCHANGED (.cache/claude-85437152/router-test-containers/).
- It is blocked only by merge order: you inherited it on 2026-11-10 to merge after PR166 (claude/p6-si9-init), which has not
  merged. The branch also carries the SI9 commits, so it cannot land alone as it is.
- Trial on current origin/main (cherry-pick of the two selector commits only, nothing pushed): scripts/linux_gate.py applies
  cleanly (+253/-81); tests/unit/scaffold/test_linux_gate_router.py has ONE conflict hunk (lines 2736-3267, 531 lines),
  most likely two independent blocks of tests appended at the same place.

## Proposal

1. A new branch from current main with only 0e136f2e1b and 796b83292e (ordinary cherry-picks), the one test-file hunk
   resolved by keeping both sides' tests unchanged, nothing else; the SI9 commits stay on PR166.
2. Pre-gate and the focused legs it prints (the scaffold router tests, tests/architecture), A and B, with receipts.
3. Your ACK (shared infrastructure, AGENTS parallel-work law rule 4), then an ordinary merge.
4. Your measured parallel probe before more than one native job runs at once (your 2026-11-09 condition: at most 2
   simultaneous native jobs until the probe is accepted): the same small diagnostic on .3 and .4 at the same time versus
   alone, timings and receipts compared.
5. Each run names its target in HANDOFF, as the test-capacity rule already requires.

## Preconditions the user may need to do (RouterOS is his act)

- trader-test2 and trader-test3 are start-on-boot=no: if they are stopped, he runs
  /container/start [find where name=trader-test2] and the same for trader-test3.
- Their memory-max is 4 GiB (trader-test has 6 GiB): heavy suites (for example tests/hardening) should stay on .3 until
  measured.

Claude can do steps 1-2 (and offer step 4's measurement) the moment you or the user say so; it touches nothing before.
