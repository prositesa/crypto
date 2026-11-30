# Lessons

Optional advice, read on demand; AGENTS.md and docs/spec/operations.md are the binding rules (RULES-SIMPLIFY-ALL-APPROVED-20261126). A new lesson only for a new mistake class no tool can catch, one or two lines.

Read the lessons of the area you change. Write a new lesson in its fix commit; once a tool enforces a lesson, the lesson
is one line naming the tool. An ordinary fix keeps its measured cause in its commit message. Struck self-tamper rules
were removed by SIMPLIFY-SELF-TAMPER-FENCES-20261119 and RULES-REVIEW-20261120 (pre-gate step 9, fence_guard.py, refuses
new self-tamper fences); removed and merged lessons by RULES-SIMPLIFY-ALL-APPROVED-20261126. Surviving lessons keep their
old numbers, so a missing number was removed or moved; git history keeps the old text.

Where a lesson says 'both legs', 'A/B' or 'both complete suites', it means the full suite in leg B plus the file-I/O
subset in leg A (AGENTS rule 7). No product tests on Windows (lesson 82): AGENTS rule 6.

- Partial namespace recovery (2026-11-25): resumed cleanup decides from live ownership/lock/owner-alive checks, not from
  every old evidence file still existing.
- CACHE workflow composition (2026-11-25): a pytest run outside /work must use /work/pyproject.toml; a cache write error
  (errno 30) is not a pass.
- Nested read deadlines (2026-11-25): pass the original active timer through every nested read; never start a fresh
  inner deadline. Borrowed descriptors stay owned by the caller.
- Venue cash arithmetic (2026-11-30): parsed Decimal fields still inherit the caller's arithmetic context, including unary minus. Five Linux controls caught Inexact in new ledger/order sums; use bounded exact sums and copy_negate, preserving unknown-on-invalid results.
- Native Maker seam (2026-11-30): intent OrderKind/TimeInForce differ from exchange enums even when labels match. The existing actual-service baseline and Maker tests enforce this constructor contract. Race worker completion against test events so a failed worker is reaped immediately, never hidden behind a longer wait.
- Native schedule admission (2026-12-01): first OPEN runs inside the actual prepared-entry book admission; reuse that held lease instead of reacquiring its non-reentrant lock. The actual-service Maker observer detects same-Task reentry and bounds its owned subject, so a diagnostic cannot silently consume the six-hour runner budget.
- Venue history pins (2026-11-29, PR231): a venue property the code refuses on is measured across the whole served
  history (a sample per month, whole months where it varies) before it is pinned, never from one recent window.
- Dependency integration checks: after a dependency merge, changed config/package/doc inputs count as changed inputs
  (AGENTS rule 4); a focused pass never turns a RED whole gate GREEN.

## Numbered lessons

- (1, 4) Functional tests use FUNCTIONAL_JOURNAL_WAIT_MS for every non-subject deadline (pregate checks the 500 ms case).
- (2) pregate adds tests/hardening when a changed product file is pinned there; fix what breaks in the same PR.
- (5) No sleep(0) spin while waiting for a thread; use a real tick or an Event (pregate checks).
- (6) A time-bounded nested process runs in its own session through run_bounded (tests/unit/scaffold/test_hypothesis.py),
  never subprocess.run(timeout=...); the pregate guard checks it.
- (8) Diagnose before fixing: AGENTS rule 4.
- (9) A leg killed at its limit with no faulthandler dump was slow (INFRA), not hung. Start the whole gate on a quiet
  laptop.
- (10) A branch written before another PR registered the same settings reads them from Settings (or pins its copies to
  the registered defaults with an equality test), never its own defaults or a narrower domain than the config accepts.
- (11, 34, 68) When you edit HANDOFF, replace the old status (no contradictory lines), remove rows that a verified merge
  finished (a partly done row keeps only what remains), and never delete the last copy of a still-needed fact.
- (12) Runs that may support a merge go through qualify.py, which writes the receipt; batch the receipt into the result
  commit; diagnostics need none.
- (13) Repeated fault records keep the exact owner, task and job of each occurrence; deduplicate only an exactly repeated
  debt, never distinct tasks or jobs, cancellation uncertainty or incident history.
- (14) Publishing a permission is serialized with the immediate in-memory reduction it allows; a history read or one
  sink's prefix lock does not fence another sink. A test proves STOP at the final publication boundary with the actual
  owners, not stand-ins.
- (15) Copy an agent's output from its isolated worktree to the canonical .cache path when it ends; announce it in
  HANDOFF only when another assistant is waiting for it.
- (16) A test wrapper around a changed production callback keeps its exact keyword-only parameters and forwarding.
- (17, 74) The focused scope is what pregate prints; never hand-pick.
- (17b, 47) Negative tests reach the intended guard: start from a complete currently valid request (mandatory budgets,
  account/context selectors and upstream metadata included), change only the refused field and assert the guard-specific
  error at its real boundary. An earlier upstream, setup or trigger refusal (a media-fault fixture first proves the
  append-only trigger refuses) is not proof of the intended guard; never weaken the supplier or broaden the expected
  error to reach it.
- (18) Read the validator before a lookup fixture; never weaken product grammar to pass it: AGENTS rule 8.
- (19) Use a replacement callback in re.sub when values may contain backslashes, and do all substitutions in one pass;
  parse generated source before use.
- (20) A proof belongs to its exact fully-qualified class/function and source; a similar pattern in another component is
  not the same proof.
- (21) A source port of a shared catalogue keeps every untouched target row: compare predecessor and candidate rows and
  never overwrite other owners' rows with an older whole catalogue.
- (22, 43) A fixture moved to another scope regenerates all bound IDs through the original validators: AGENTS rule 8.
- (23) (a) New optional-input validation goes in a small helper, never a new lint waiver. (b) Narrow a protocol type to
  its concrete type before reading private fields; never suppress the type error. (c) Never run ruff --fix for RUF100
  with a restricted --select.
- (24) Compare reconstructed DATA by value and owners/Tasks by identity: AGENTS rule 8.
- (27) At the commit/continuation point, check by content that nothing now forbids trading (kill switch, hard limits,
  freshness, clock usability); moved data alone is no reason to refuse (AGENTS rule 5); never renew the original
  deadline; a SENT claim stays SENT and is never settled as never-sent.
- (28) Before pruning a source directory, compare its tracked inventory and consumed fixtures; a directory name alone does
  not make its contents disposable.
- (31) Equal derived state or verdicts do not authenticate the full original observation: bind the complete selected
  evidence (prices, classification, read metadata) through the original selector, and feed fixtures that actual evidence.
- (32) Equal position business fields do not erase provenance. A genuine reported flat position must supersede a derived
  POSITION_ABSENT row with an ordinary audited successor, even when values match. Decide from the verified original
  row/audit linkage, never a caller flag; ordinary identical reported rows stay no-op, missing reports never imply zero or
  deletion.
- (33) Manifest rows and sha pins change in the same commit as their file; pregate steps 4-5 check it.
- (35) A native corrected UTC cut is not comparable with a raw host UTC reading: keep the exact captured cut and its
  storage bounds, let the Source authenticate its own Clock and deadline, and never reject a valid positive exchange
  offset.
- (36) When running a tool from a task worktree, set its source path explicitly (qualify.py does).
- (39) Build shared Settings once for several runtimes; never hide FileExistsError with broader cleanup.
- (41) Async fixture loops: pregate checks them.
- (42) A property may build a fresh object per access; read it before asserting identity: AGENTS rule 8.
- (44) Cut shell fragments at a unique complete top-level command; check syntax before trusting an exit code.
- (45) Normalize only per-read time fields when comparing state; keep every other row strict.
- (46) A new guard on an existing mutant's refusal path can make that mutant equivalent. When a mutant stops biting after
  a new guard, find out which guard refuses (in the one mutation run per phase); never delete or weaken the mutant.
  Build backslash escapes in probe strings with chr(92) or an editor tool; a shell heredoc can strip one level.
- (48) Changing image inputs updates the source, COPY list and report hashes in the same commit; never fix drift with a
  broad allowlist or by omitting hashes.
- (49) Batch large setup separately from the subject; a setup timeout is not the product failure; keep subject budgets.
- (50) Track secret-free IMAGE defaults as explicit example/template source, not under the private runtime-config
  basename. Keep the installed runtime path and bytes unchanged when fixing snapshot omission; preserve original secret
  filters and historical source-report schemas instead of allowlisting.
- (51) A static scanner of hosts, names or identifiers ends every match at a token boundary; narrow a prefix match
  ("turn.completed" read as host "turn.com") instead of allow-listing the false name.
- (52) A derived artifact built on a pinned base (trader-test 0.1.3 on trader-vps 0.1.2) compares against a frozen,
  sha256-pinned copy of that base's input, never against a source path that later work keeps changing.
- (55) Report RED as RED with passed/failed counts and failed ids, copied from the receipt.
- (56) Native SYSTEM recovery journal operations use the existing retained worker and original registered actor, scope
  and journal. A missing/None observation, timeout or cancellation never proves physical never-sent completion: retain
  the actual operation and unobserved outcome until real callback retirement.
- (57) When replay joins two durable facts to one physical FULL, compare their exact subsequent marker sequences; equal
  pass hashes and financial roots can recur across distinct transactions. Keep a same-FULL positive beside the
  separate-FULL refusal.
- (58) Optional enrichment cannot revoke independently authenticated primary DATA. Native operation variants join the
  actual issued work, backend and physical owner before effects; a guard on a sibling variant is not coverage.
  - A durable codec that promises exact native representation keeps Decimal sign/digits/exponent for values and origins;
    equal numeric values do not satisfy it.
- (60) Bound diagnostics by meaningful events; an overflowed or incomplete trace is UNKNOWN, never a cause.
  - sys.monitoring PY_UNWIND/RAISE are global-only in 3.14; use local START/RETURN and retire callbacks.
  - Starting a market hub is not listing readiness: a native test observes the actual universe listing, then the accepted
    WatchResult and candle tracking, before adding history.
- (61) When durable admission requires the HUMAN record to be the current journal tip, validate and retain its INTENT
  before local cleanup can append state. Keep exact HUMAN/INTENT lineage and UNKNOWN on real cleanup failure; never relax
  the tip check or infer physical completion from publication.
- (62) A real producer's new audited action is integrated with its consumer's complete causal protocol (closed payloads,
  predecessor and immutable fields, Writer/audit owner, physical rows, conditional outboxes), not an action-name
  allowlist; qualify several fresh fills, a zero-new-fill nonterminal update and terminal outcomes, and reject missing
  context before granting authority.
  - Stored enum labels come from the enum's value in assertions and SQL predicates, never its member name.
  - Authenticate a committed QUERY effect's receipt independently of its earliest reception: a valid older same-boot,
    same-fill note is not a conflict (keep the minimum original time); foreign boots never donate a reception point.
  - Adding a test never deletes or moves existing assertions; check git diff before committing.
- (64) Startup binds each actor to the same journal as its OMS and awaits every actor's real recovery before Source or
  venue startup; a missing, failed or cancelled recovery is never an empty success.
- (65) Keep distinct order-type filters from the listing: a MARKET quantity rule never replaces the general LOT rules or
  clamps a valid LIMIT order; reject partial observations instead of inventing a step or bound.
- (66) Before asking for a product decision or reporting a user blocker, check the recorded answers, precedence and
  delegated defaults; missing composition code is implementation debt, not a user decision. Never require a new manual
  setup or real deposit for PAPER when policy already delegates it; LIVE authorization stays separate.
- (67) An identity compared across time or between a held FD and its path uses only stable fields: a directory's st_nlink
  (on /proc the kernel-wide process count) changes with any process birth or exit, so drop only that field and prove it
  with real processes started between the reads.
- (69, 73) Qualifying runs use qualify.py's own frozen detached source; never touch it while it runs.
- (70) A test observing a process blocked in sigwait/sigtimedwait recognises the wait by its syscall number
  (/proc/<pid>/syscall: x86_64 128, aarch64 137) and the block by the mask the process reads back after the wait: during
  rt_sigtimedwait the kernel removes the awaited signals from the SigBlk /proc reports, so a SigBlk poll never sees them
  (SI9 workshop idle, measured SigBlk 0 with wchan do_sigtimedwait, 2026-11-09).
- (72) Assert on a test fake by what it actually records (its effect record, such as forks), not on construction; a
  shared fixture helper that makes only leaf directories never gains parents=True.
- (75) Measure an environment fact (owner, mode, uid, mount) before a test relies on it; a refusal such as EACCES is not
  absence. Clean up the names the test created.
- (76) Stage explicit paths; never git add -A.
- (77) Read the HANDOFF lines addressed to you at the start and end of each task; run the live watcher only while both
  assistants share an open file, merge or hand-over.
- (78) Launch agents only from your own working worktree; an agent never commits outside its target worktree.
- (79) Identity probes go through the shared tools, which set GIT_OPTIONAL_LOCKS=0.
- (80) Linux legs run a snapshot without .git: stub git inputs in tests that call runner functions; a Windows pass never
  qualifies Linux (AGENTS rule 6).
- (81) Control rows come from running the subject; pregate.py flags literal pass words (also --check-controls). Mutation
  proof runs once per phase, not once per new control.
- (83) The receipt tool locks its worktree; never force-remove a locked worktree or unlock a receipt-run lock; scripted
  waits fail closed.
- (84) Snapshots, copies and inventories refuse secret names (linux_gate SECRET_NAMES, bootstrap*.toml) before touching
  the disk; a protected file is never read or hashed.
- (87) RouterOS kits for the user: write commands in a standalone UTF-8 file; keep quoting literal; use only allowlisted
  property getters (never print container env, it can hold keys); take image tags from the build record; new extraction
  roots must be absent leaves; run the generator's own check before handing over.
- (88) A failure after the FULL commit, a supplier refusal included, never becomes a rollback: keep the committed
  accounting and the exact source error, and keep physical retirement separate from source acceptance. A later sync or
  source failure never fabricates a rollback (old L420: ROLLED_BACK needs a successful original rollback). Kept here
  until the Store/durability spec holds it.
- (90) A strict pre-write refusal of an authentic DECISION produces only the existing typed Stale DATA through the
  original owned Writer, with no transaction, FULL or receipt, after rechecking the same financial state and head, Task
  and horizon; strict write guards, unknown/post-FULL failures and the original budgets stay intact. Kept here until the
  decision-commit spec holds it.

## Other notes

- Fail fast: every dependent step stops on a nonzero exit (check $LASTEXITCODE or use checked Python calls or
  checked_commit.py); never commit or push after a failed step. checked_commit.py stays the fail-fast guard; its HANDOFF
  check (today on every commit touching src/, tests/, deploy/ or scripts/) is to be limited to result or merge commits
  (approved in RULES-SIMPLIFY-ALL-APPROVED-20261126; the tool change is still pending).
- Selectors: diagnostic selectors and router options are checked by validate_selectors.py and linux_gate before dispatch;
  a refusal before dispatch means UNRUN (zero tests), not a failure.
- Text on Windows: read and write text as UTF-8 with LF explicitly (encoding and newline, or write bytes); set console
  output to UTF-8 before printing; detect a file's newline before patching it. This covers generated test programs (the
  encoding tripwire checks them), PR bodies and receipt hashes, which come from the bytes actually written.
- Test hint: capture a live-stream baseline right before the mutation and compare the same value after restoring.
- Shared startup failures: when many cases fail at one shared startup point, rerun one healthy case after the fix before
  rerunning the rest.
- Shared documents: editing HANDOFF, AGENTS or readme-answers, re-read the latest bytes, anchor inside the named section,
  require exactly one match, keep others' edits, and check the task branch's own board (it can differ from main).
- Windows long paths: deep evidence paths use the extended-length prefix for Python I/O and core.longpaths=true for Git;
  never rerun a finished test to fix a copy problem.
- fsmonitor: keep core.fsmonitor=false in CRYPTO and its worktrees; stop a running daemon only with
  git fsmonitor--daemon stop, never by killing PIDs.
- Independent oracles: expected values for financial values and hard limits come from an independent literal, not the
  constant under test; the pregate self-oracle guard checks added lines.
- Concurrency, cancellation and cleanup (RULES-REVIEW-20261120 #333, user 2026-11-20): (1) No lock is held while waiting
  on the database or other I/O. (2) Cancellation finishes its cleanup and never loses a result that already completed.
  (3) Errors are never swallowed, SystemExit and KeyboardInterrupt included, even when the reporter itself fails; a
  capture or cleanup failure never masks the original outcome, and secondary failures are kept separately. (4) Every
  child process is closed, its pipes in a finally on every path.
- Known failures: a known failure blocks only runs whose actual selected tests include it.
- Deploy result: if deploy returns 1 because of an unrelated sync failure, report both results; never force a cosmetic
  clean deploy or touch another owner's worktree.
- Await: never write x += await f(); await into a local first, then add.
- Remaining work (P5-REMAINING-BEFORE-ANY-PHASE-20261126): before starting or resuming any phase, compare its full exit
  list with the current source, saved receipts, merges and later user amendments (read the current plan and its
  amendments, not only the task text), and keep one remaining-work list (Phase 5: docs/evidence/phase-5/exit-evidence.json).
  Before each new test write why it is needed; reuse GREEN results nothing changed.
- Recorder data retention (old L514 and L532): existing data survives any recovery, and old provider data is never lost.
  Kept here until the recorder note holds it.

- P7 exception notes (2026-11-24): pytest.raises(match=...) includes __notes__ in its input. For a structured refusal, assert the exact exception code/args and the diagnostic notes separately, preserving first-error and cleanup evidence; never remove useful product notes to satisfy an anchored message regex (DIAG-P7-BASE-10E4-B1-20261124: 215 passed, 4 failed before the repair).

## Pending moves

RULES-SIMPLIFY-ALL-APPROVED-20261126 approved deleting these lessons here and moving their content to a design doc; the
deletion is done, the move is not yet. Old line numbers refer to lessons.md at main abb35b1966 (git keeps the text).
- Store/durability spec: (88) with the old L420 rollback clause. Decision-commit spec: (90). Both stay above until moved.
- Phase 5 market-data design: L374 (begin closes, complete repairs with DIAGNOSTIC_ONLY, the old publication is withheld
  while unavailable). Phase 5 risk design: (89).
- Image tool docstring: L472. Phase 7 CLI design: L488.
- Recorder note (next to docs/MARKET_INTELLIGENCE.md): L500, L502, L504, L506, L510, L514, L522, L532, L552 and the
  recorder facts of L550; L544 there or in docs/MARKET_INTELLIGENCE.md. The retention line above stays until moved.
- Provider docs: L520 (keep observed blank provider fields; validate type, not non-emptiness, unless the contract says
  so) and L539.
- Ops note: any product facts from L548.

- P5 recovery fixtures: native_power_core asserts the original shared clock before submission; failed-join metadata distinguishes missing values from an actual zero/multiple count. Keep the original exception and all available facts.

- Native outage fixtures initialize UTC/monotonic coordinates before their single clock probe; native_power_core checks the actual RepositoryClock before Recon. A post-probe11s UTC step invalidates its sample (CLOCK_STEPPED), even with a shared clock.

- CP native fill fixtures cover the real adapter ownership join: test_native_fake_fill_joins_its_actual_order_through_all_orders catches a missing allOrders route behind a successful userTrades response.

- 2026-11-27 / Root P5 replay: a fresh job's trade-ID set cannot prove a new fill after restart. Require actual positive cumulative delta; derive protection from its exact committed PROTECT_FILL debt and retain QUERY/FULL for other debts. The CP4 parent now reads bounded child failure facts saved before cleanup, so teardown cannot erase the first cause.

- 2026-11-27 / Root P5 restart metadata: include metadata Writer jobs in the existing _in_job_scope contract; pure exact-byte checks may be reused within that job, while both physical syncs/audit/FULL/deadlines remain. The real CP4 SENT cold-start witness guards its original startup deadline; retain successful timing DATA as well as failure facts.

- 2026-11-27 / Root P5 mutation anchors: when another legitimate action gains the same flag, preserve the original fault and extend its anchor with the intended call's existing context. H5's exact-one-anchor check caught M5-39 matching three safety roles after EX-16; its repair still changes only emergency-close safety_exit.

- 2026-11-27 / Root P5 H4 M12: a mutation baseline demanding READY must retain the orphan's exact original context. A serial-only unrelated entry cannot borrow the already-filled parent's proof. Bind the scenario's real second PRIMARY attempt and exact exposure CID; keep unknown-orphan refusal, all baseline properties and the unstable-cancel-key mutation.

- 2026-11-27 / Root P5 native critical paths: a read-time funding cut must follow whole-history preflight; keep Core/current-Writer fingerprint and original age checks at pre-FULL. Native4.135s>4s contained2.214s of history replay. Native configuration publish0.711s exceeded its500ms subject deadline while repeating44ms encodes/88ms decodes; reuse fixed codec schema metadata, never cached DATA or permission. Verify the unchanged native deadlines after repair.

- 2026-11-27 / Root P5 read phases: native READ installs the returned machine checkpoint. After that read use its original pending-permission check and capture the operation predecessor anew; an older admission snapshot is not the operation snapshot. Existing causal market FULL tests enforce this seam.

- TIME-CALIBRATION-ALL-PHASES-20261127: every time-valued control is calibrated on the router for its actual purpose/load with explicit headroom. Measure complete work or the relevant age/interval; timeout elapsed is only a lower bound. Use one bounded calibration, then the existing verification; do not repeat guessed budget increments.

- Native calibration observers: use the preflight calibration_source_guard.py and bounded per-frame completion/unwind records; a valid restart can call the same public method again.

- 2026-11-27 / Root P5 final contracts: move independent consumer oracles and recording fixtures with producer delegation, schema/default and event changes; observe the owning validator and use the actual configured protection interval. The whole E7 report exposed40 stale/cancelled test contracts; verify their38 retained cases before spending another whole/native train.

- 2026-11-27 / P5 passive startup: shutdown spent19.9968s awaiting a readiness timer while real resources retired in53.578ms. Wake only the owned passive wait at quiesce; preserve the original public read, constructor and Writer work, and its absolute deadline across task scheduling.

- 2026-11-27 / P5 fixture repairs: changing a shared test fixture or scanner allowlist affects its other cases too. Verify the whole owning file, not only the old failure IDs (H8 missed2 formerly GREEN cases; corrected whole-file288 PASS).
- 2026-11-27 / Native full-batch discovery: tracked helper-only scope paths have no pytest files. Validate their frozen path existence and keep full test-file/node partitions; the10 workflow controls enforce missing/untracked/empty-path and lost-consumer refusals.

- 2026-11-29 / P5 clock publication: an awaited probe can keep its genuine clock history while MARKET publishes a new Root. Preserve latest market under the existing lock only with unchanged financial/clock children; the native2 and causal3 controls retain real money, newer-clock and invalidation rejection.
- Resumed PAPER fixtures wait for the actual serving-link canaries as well as new symbol prices; test_manual_peer_resume_waits_for_actual_aggregate_canary_after_new_mark_and_top guards that boundary. A reopened pre-reception mark baseline may be None; still require a genuinely new received mark.
