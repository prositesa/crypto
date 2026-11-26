# Lessons (moved verbatim from AGENTS.md on 2026-11-20)

- Current cleanup input contracts (2026-11-26): before issuing a native administrative call, compare the actual closed present-prefix set with the selected adapter constructor. A prior one-prefix adapter cannot represent a later terminal case with all15 present. Preserve a real precheck refusal; select the original per-prefix producer/retirement contracts and validate the new assembled shape locally before another authorized attempt. Do not weaken the constructor or repeat target reads to fit stale assumptions.

- Partial namespace recovery (2026-11-25): initial resource evidence files can be legitimately retired by the owner. Resume the actual original remaining-only contract using live physical ownership/lock/dead-owner/W/boot/namespace/DATA/marker guards and immutable archived provenance; do not require every owned evidence file to remain. Preserve explicit external witness admission before kernel/effects. Peer review debt closes in the one final integrated batch, not at every small delivery.

- CACHE workflow composition (2026-11-25): read the actual exported constructor before wiring modules; use an assembled real Linux profile-refusal control to distinguish a missing API from genuine guard refusal before open. For pytest selectors in external CACHE, validate the actual argv has the original /work/pyproject.toml configuration before freeze; an errno30 cache failure is not a subject pass.

- Nested read deadlines (2026-11-25): pass the original active timer through every nested read/loop. Starting a fresh inner horizon and refusing only afterward does not preserve the parent resource budget. Borrowed descriptors remain owned by the caller. V2 uses the same timerfd; the genuine Linux natural-expiry and pipe control guards this boundary. Original OPEN1 and runtime limits remain explicit.


- Workflow generated-output evidence (2026-11-25): keep the reviewed template digest separate from
  the optional dynamic payload digest. Initialize the latter to unknown and assign it only after
  generation succeeds; a failed assignment must never report the previous template as a generated
  payload. Retain the initiating error and the actual invocation stage independently.

Decision LEGENDARY-HOME-ROUTER-20261120 (docs/spec/readme-answers.md) made the rule files small: AGENTS.md keeps the core working rules and this file keeps every numbered lesson and application note, byte for byte, in their original order, with their original numbers and their `~~...~~ [superseded SS-nn]` marks (docs/spec/simplify-agents-supersede.md). Read the lessons of the area you change; they stay binding where not superseded (AGENTS.md section 1a).

Lesson 82 (NO TEST RUNS ON WINDOWS, user 2026-11-12) stays in AGENTS.md section 4 as a core testing rule; its neighbour 83 (receipt worktree lock) is below. Where a lesson below says 'both legs', 'A/B' or 'both complete suites', the AGENTS.md 'Test legs' rule applies: the full suite runs in leg B, leg A runs only the encoding/file-I/O subset. New lessons are added here (not to AGENTS.md), in the same commit as their fix.

- Dependency integration checks: unchanged test/function AST is not unchanged behaviour when its
  package/grant/doc/config inputs changed. Qualify those inputs explicitly after a dependency merge and
  run the affected architecture checks before an expensive authoritative gate. Preserve failed or
  interrupted runs; a focused pass never upgrades a RED whole gate to GREEN.

- Execution contract preflight (user 2026-11-07, «من الان وطالع ماعاد نبي اخطاء تسوون الشي صح من البدايه»):
  before changing a capability, trace its actual consumed path from construction and startup through
  routing, original commit and retirement. Confirm the current concrete input/output types, model
  constructors, table grammar, scope, identities and dependency contracts from the real source.
  Qualify test fixtures against those same contracts before running them; a disconnected helper or
  an always-refusing default factory is not an implemented path. Do this for the affected scope,
  reuse the preflight while its inputs are unchanged, and keep all existing checks and acceptance
  gates. This applies to Claude, Codex, Kimi and every helper.

- Test authoring, three mistakes not to repeat (user 2026-11-06, «علمه ماعاد يعيد نفس الخطا»): (1) a functional test that commits
  through the Core writer imports `FUNCTIONAL_JOURNAL_WAIT_MS` from `tests/support/journal_wait.py`; the product's 500 ms wait stays
  only where the timeout itself is the subject, with a deterministic block (a 500 ms wait on a FULL-sync COMMIT turns gates RED under
  load: the DB_WRITE_FAILED class); (2) before moving, renaming or splitting product code, run `tests/hardening` (h1-h5 pin exact
  source text) and fix or report what breaks in the same PR; (3) replaced by RULES-REVIEW-20261120 #334 (the performance rule at the end of this file).
- Lessons of 2026-11-07, and the rule that keeps this list growing (user «هاذي المشاكل والأخطاء اللي تكتشفونها
  تعلموها عشان ماتعيدونها»): every defect class an assistant finds gets one short rule here, in the same commit as its
  fix, and every assistant reads this list at session start. (4) Any real-clock caller deadline in a functional test
  that is not the test's subject (a fill or settlement deadline, not only the journal wait) uses
  `FUNCTIONAL_JOURNAL_WAIT_MS`; a 1 s fill deadline turned TRAIN5R RED under load. (5) A test that waits for another
  thread never spins `await asyncio.sleep(0)` or a bare loop: on the router's arm64 the spin keeps the GIL and starves
  the thread it waits for (train6c-arm RED; rs-gil-arm proof); wait with a real tick (`asyncio.sleep(0.001)`) or an
  Event. (6) A test that runs a nested process with a time bound starts it in its own session and kills the whole
  session at the bound (`run_bounded`, tests/unit/scaffold/test_hypothesis.py): `subprocess.run(timeout=...)` waits
  forever when a grandchild holds its pipes (TRAIN5R2 sat 3 h). (7) A `pytest.raises(match=...)` or `re` pattern with
  regex metacharacters is a raw string (ruff RUF043 turned a whole gate RED). (8) Diagnose before fixing: a failure
  seen only on one platform or only under load gets stack dumps (`faulthandler.dump_traceback(all_threads=True)`) or
  timings on that platform first; never stack guesses (a bigger budget and a warm-up read both failed before the GIL
  cause was measured), and revert the guesses once the cause is known. (9) A leg killed at its time limit with no
  faulthandler dump at the kill was slow, not hung: report it INFRA, and start a full gate only on a quiet laptop (at
  most 2 slots busy) without adding your own Docker work while it runs. (10) A branch written before another PR
  registered the same settings reads them from Settings, or pins its copies to the registered defaults with an
  equality test; it never keeps its own defaults or a narrower domain than the config accepts (train-6c review:
  MV21/MV23 copies vs PR95's keys). (11) Before removing a HANDOFF or memory entry because another entry keeps its
  fact, check that the other entry survives the same cleanup (two paired deletions nearly lost PR106's FIRST36 result).
  (12) Every gate or router run whose result may support a merge records its source identity before and after
  (HEAD, tree, git status with untracked files, tracked count and index digest), e.g. through
  `_wf/claude-85437152/run_with_receipt.py`; a summary that says `head: unknown` cannot carry an exact-head ACK, and a
  receipt is never written after the fact.
  (13) Known repeated fault metadata (Root, 2026-11-07, from the Guard 6f43 remedy 32) keeps the exact physical
  owner, task and job of each occurrence, and deduplicates only an exactly repeated debt: distinct tasks or jobs,
  cancellation uncertainty and the original effect, retry and incident history are never merged away.
  (14) Final in-memory boundary (Root, 2026-11-07): publishing a permission is serialized with the immediate in-memory
  reduction it allows; a history read or one sink's prefix lock does not fence another sink. [Short-lock part replaced by
  RULES-REVIEW-20261120 #333.] A test proves STOP at the final publication boundary with the actual owners, not stand-ins.
  (15) A file an agent writes for another assistant (a design, signatures, a delta) is checked at its canonical path
  the moment the agent ends: an agent in an isolated worktree cannot write the canonical `.cache`, so the coordinator
  copies the file there and announces path and sha256 in HANDOFF at once (the E17 SIGNATURES.md sat two hours in a
  session worktree while Codex waited for it).
  (16) Fixture API evolution (Root, 2026-11-07, first written inside PR48 and moved here so every assistant sees it
  now): when a retained functional or unit rig wraps a changed production callback, preserve its exact keyword-only
  parameters and original forwarding. Qualify positive table/render controls against the current closed
  account/context grammar and keep separate unbound refusals; decoded DATA never proves native HOME custody or helper
  authority. Source-pin tests follow the exact reviewed dependency bytes, and their native self-test acceptance is
  requalified separately. Preparation uses exact source literals and existing project tools before dispatch. New
  rules go here as numbered lessons in an ordinary docs commit on main, never only inside a feature PR.
  (17) A focused pre-check of a train or a PR covers every test package that imports a changed module, chosen by the
  import graph, not a hand-picked list (PR141 changed the Store audit path and only tests/unit/paper caught the extra
  audit read; no focused leg ran it, so it surfaced first in the full gate).
  (17) Refusal controls start with the complete currently valid request, including mandatory budgets and account/context selectors, then change only the field being refused. Keep the valid control reaching the intended boundary; an earlier missing-field or unbound-owner refusal must not make it pass.
  (18) AuditLog.rows_with_prefix accepts only the actual dotted namespace grammar. Read its validator before writing a lookup fixture; fixed action lookup uses the original exact-row query/payload APIs. Never weaken the product grammar to pass a fixture (E11 9deb and P6 report metadata repeated this class).
  (19) Generated caller source keeps replacement strings literal: use a replacement callback with re.sub when values can contain Windows backslashes, or replace a uniquely matched whole line. Parse the generated source before freeze or native dispatch and preserve preparation refusals.
  (20) A proof belongs to its exact fully-qualified class/function and source. Similar constructor patterns are not the same component: NativeLocalStateSource constructor checks do not qualify NativeOrderRecords. Read the actual consumer before claiming a delivered fix; compare lock and callback context as well as names.
  (21) A source port of a shared catalogue preserves every untouched TARGET row. Compare predecessor and candidate rows and all anchors before native dispatch; never overwrite other owners' rows with an older whole catalogue or label the resulting failures inherited before checking the predecessor.
  (22) A DATA fixture moved to another book or venue regenerates EVERY bound identifier through the original codecs and validates the complete original constructor before native dispatch; replacing scope alone leaves client IDs/lineage foreign. Preserve the refused fixture and rerun only unexecuted cases (Guard-group PAPER fixture, 2026-11-07).
  (23) Source-proof preparation reads the actual typed catalogue/constructor first: only RUN/EQUIVALENT rows carry mutation anchors, and module origins can be project tests as well as src. Validate the complete proposed edit and every affected source before writing. Put multi-line generated proof code in a parsed file rather than a shell-escaped inline command. Preserve preparation refusals; no native dispatch or readiness follows a failed proof. Preflight the existing constructor complexity budget before adding guards: keep NEW optional-input validation in a small dedicated helper rather than adding a new lint waiver. In controls, narrow a protocol-typed collaborator to its actual concrete type before inspecting concrete private fields; never suppress the type failure. Never autofix RUF100 under a restricted --select that excludes existing suppressed codes: it can delete valid original noqa clauses. Use the full configured rules and preserve the original comments and suppressions with an exact recovery proof before freezing source.
  (24) Validated DATA may be reconstructed by the original API: assert its full canonical content/equality at that boundary, while checking actual owner/Task/receipt identity separately. Read the consumed constructor before asserting packet object identity; a DATA clone is never a replacement owner or a reason to weaken custody guards (dispatch TX2 and captured ReadSet fixtures).
  (25) replaced by RULES-REVIEW-20261120 #333 (the concurrency rule at the end of this file).
  (26) A finite batch revalidates its captured original owner references before every next handler after an await. [Retry part replaced by RULES-REVIEW-20261120 #333.]
  (27) A newly introduced await invalidates prior observations of current guards. Recheck the original clock/config/owner predicates at the actual continuation and before handoff, without renewing the original horizon; a completed SENT claim remains SENT and is never settled with CREATED-only O2.
  (28) Before pruning a source directory, compare the actual tracked inventory and each consumed fixture. Keep tracked app/project files; exclude only the identified local metadata and generated worktrees. A directory name alone does not establish that all its contents are disposable or non-source.
  (29) replaced by RULES-REVIEW-20261120 #333 and #334 (the concurrency and performance rules at the end of this file).
  (30) Inbox acknowledgement consumes ONLY the immutable full snapshot actually read and answered; never refetch at ACK or let another poll overwrite that pending set. Serialize short state updates, preserve later arrivals as unread, and treat Git fetch/show failure as an error, never an empty inbox. Read full addressed lines, not truncated previews.
  (31) Equal derived state or verdicts do not authenticate the full original observation. Bind complete originally selected evidence (prices, classification and read metadata included), reusing the original selector rather than copying its priority. A field omitted from a reduced state can still affect durable rows. Fixtures consume the actual original selected evidence, not a separately reconstructed equivalent outcome.
  (32) Equal position business fields do not erase provenance. A genuine reported flat position must supersede a derived POSITION_ABSENT row with an ordinary audited successor, even when values match. Decide from the verified original row/audit linkage, never a caller flag; ordinary identical reported rows stay no-op, missing reports never imply zero or deletion.
  (33) A file listed in a hash manifest (src/trader_safebox/data/MANIFEST.toml for every safe-box file, the
  hardening source anchors) changes together with its manifest row in the same commit, and the manifest's own test
  (tests/safebox/frozen for MANIFEST) is part of the focused pre-check (TRAIN6E RED on test_web_pins_leaf.py's row).
  (34) Updating current HANDOFF status asserts exactly one match for every affected Now, board, summary and priority-queue entry, then checks that no superseded current claim survives. A missed prefix or silent zero-match replacement is a failed update, not a published result; preserve the latest shared bytes before fixing it.
  (35) A native corrected UTC cut is not comparable with a raw host UTC reading as an authority check. Preserve the exact captured cut and its strict storage bounds in row primitives; the actual Source authenticates its original Clock/controller/epoch and deadline. Never reject a valid positive exchange offset or replace source proof with a raw-host future-time fence.
  (36) A shared development venv can still import the canonical checkout when a tool runs in a task worktree. Qualify the actual module/source origin and set the tool process task source explicitly for import-graph checks; the working directory alone proves nothing. Preserve the failed/foreign-source result and never call it a product pass or replay native work to diagnose it.
  (37) replaced by RULES-REVIEW-20261120 #333 (the concurrency rule at the end of this file).
  (38) ~~Original-method checks compare against function references captured at trusted module initialization, never fresh mutable class attributes that can compare a replacement to itself. Require actual owner binding; class-level replacement controls accompany the original instance replacement controls.~~ [superseded SS-02]
  (39) A fixture helper that creates directories without exist_ok is not idempotent. Construct shared Settings once for multiple real runtimes, preserving the original assertions and runtime/Store identities; never hide FileExistsError with a broader fixture cleanup.
  (40) ~~Inventory every actually consumed method in an original-function fence, including synchronous invalidation. Capturing a subset does not protect a dynamic call omitted from that subset; qualify the exposed path with real owner class-replacement refusal and unchanged original positive behavior.~~ [superseded SS-03]
  (41) [Fixture part replaced by RULES-REVIEW-20261120 #333.] Run the cheap async-fixture AST check against the actual task source before native execution.
  (42) A Runtime property may construct a fresh repository facade on each access. Read its getter before
  asserting identity: compare Engine/System ports to the original retained native composition's instance,
  and compare distinct legitimate facades by their actual Writer/Clock metadata. A setup identity failure
  is not a product failure; matching facade metadata does not replace native origin or custody proof.
  (43) Before deriving a new fixture record identity from a real record, inspect the original bound-identity
  validators. Never retain another record's opaque venue or child ID. Keep the declared query's ID and
  exchange timestamp coherent with the original record before execution; a fixture mismatch is not a product failure.
  (44) Shell fixture slices end at a unique complete top-level command boundary, not the first repeated
  substring inside a new branch or heredoc. Preserve the original full guard and validate syntax separately
  before interpreting its refusal exit code; changing a prefix selector never changes product or refusal oracles.
  Qualify EVERY extracted fragment, including payload delimiters: an earlier sibling heredoc can match the
  same first line while silently expanding unrelated shell body in a transport fixture.
  (45) Compare stable native state separately from per-read observation metadata. If the original census
  re-samples its monotonic/UTC observation fields, normalize only those two incidental fields in comparison
  copies, retain the actual observations, and keep every audit/root/generation/owner and execution row strict.
  Prove the original equality cause and changed-row refusal; a host value probe never counts as native runtime acceptance.
  (46) A new guard that overlaps an existing mutant's guard can make that mutant equivalent: the check still passes
  because the other guard refuses. Before a guard merges, run every mutation on the same refusal path; when one
  stops biting, measure each single mutant and the combined one with a probe, then mutate the whole refusal with
  the same check and assertion. Never delete or weaken the mutant. Build backslash escapes in probe strings
  with chr(92) or write the file with an editor tool: a shell heredoc can strip one escape level.
  (47) A test isolating a downstream policy supplies newly mandatory upstream metadata explicitly and
  proves the intended subject is reached. Synthetic role/account fixture input stays DATA, with its own
  retirement assertion; it never relaxes product guards or counts as native role, permission or process proof.
  When a composite DATA fixture changes book or scope, rebuild its paired scoped facts through the
  original closed validators too. A new LIVE label on synthetic facts never promotes them to native evidence.
  (48) When generated IMAGE inputs change, update the exact source, COPY and report provenance censuses
  together. Keep generated artifacts bound to their original source producer, preserve legacy field order,
  and test missing or substituted new leaves; never solve drift with a broad COPY allowlist or omitted hashes.
  Qualify dependent literal counts, exact COPY lists and current documentation claims in the same change;
  retain closed path/mode assertions and historical evidence instead of dropping the stale assertions.
  (49) Bound large DATA setup batches independently from the behavior under test. If an original
  checked Writer call times out before the subject, preserve that setup failure and retain every record,
  original producer and per-call budget when batching setup; never report a setup timeout as the intended
  product cause or weaken the subject watchdog, physical-state assertions or cleanup.
  (51) A static scanner of hosts, names or identifiers ends every match at a token boundary. A prefix
  match ("turn.completed" read as host "turn.com") is a scanner defect: narrow the pattern to the sibling
  scanner's boundary and replay old versus new over the whole scope, showing only the false matches drop and
  every real one stays. Never add the false name to an allow-list.
  (52) A derived artifact built on a pinned base (trader-test 0.1.3 on trader-vps 0.1.2) compares against a
  frozen, sha256-pinned copy of that base's input, never against a source path that later work keeps changing.
  (53) A test that pins a whole table imports it in any form, including `from package import module`; the
  affected-test graph (pregate) resolves every import form, so a changed table file always selects its pins.
  (54) A 64-hex literal beside a path is not always that file's sha256 (exec_static pins an AST digest). Judge a
  pin as stale only when its merge-base form equalled the file's merge-base sha256; leave other digests to their
  own test. Keep a positive control: a real whole-file pin must still go RED after the file changes.
  (55) A PR body or HANDOFF line copies the gate's verdict word and every count from its receipt: RED with
  "N passed, M failed" and the failed ids, never the pass count alone. Re-read the receipt before writing.
  (50) Track secret-free IMAGE defaults as explicit example/template source, not under the private
  runtime-config basename. Keep the installed runtime path and bytes unchanged when fixing snapshot
  omission; preserve original secret filters and historical source-report schemas instead of allowlisting.
  (56) Native SYSTEM recovery journal operations use the existing retained worker and original registered
  actor, scope and journal. ~~Freeze original bound primitive functions at genuine binding and revalidate
  their custody before use.~~ [superseded SS-01] A missing/None observation, timeout or cancellation never proves physical
  never-sent completion: retain the actual operation and unobserved outcome until real callback retirement.
  (57) When replay joins two durable facts to one physical FULL, compare their exact authenticated
  subsequent marker sequences. Equal pass hashes and financial roots can recur across distinct
  transactions; they never prove one interval. Keep an actual same-FULL positive beside the separate-FULL
  causal refusal, with every original audit, owner and outbox check unchanged.
  (58) Optional enrichment cannot revoke independently authenticated primary DATA. Native operation
  variants must join the actual issued work, backend and physical owner before effects; a guard on a sibling
  variant is not coverage. Keep actual no-effect and healthy-owner controls, with functional database waits
  explicit; separate production-default deadline failures from those functional results.
  Test Settings and the actual native Core audit/value/version must represent the SAME explicit rows.
  Serialize the SAME typed fixture DATA with its original canonical codec before strict roundtrip validation; generic JSON spelling must not change or bypass original decimal/value semantics.
  When a durable codec promises exact validated native representation, preserve Decimal sign/digits/exponent for values AND origins before generic canonical formatting; equal numeric values do not satisfy an exact-representation comparator. Keep the original comparator and roundtrip oracles.
  Before serializing a producer result, check its exact native type against the original codec.
  A frozen dataclass is not a BaseModel or Mapping; use its original typed copier when no codec
  exists, rather than inventing asdict/generic JSON conversion or repairing defaults.
  (59) ~~A native binding fence compares each bound operation with the original function captured from
  its defining module before caller construction. Comparing it with the current class attribute lets
  class replacement change both sides. Freeze every operand in that same closed binding census, preserve
  the existing owner and check order, and test the healthy binding plus each affected replacement without
  executing the donated callback.
  Apply the same before-getter rule to newly consumed DATA fields: use the defining original slot descriptor and verify its exact owner/class slot before reading it. A property returning the genuine original value still must not execute; cover donor0 and healthy restoration on the real owner.
  A retained original helper can still dispatch mutable module aliases. Fence those actual namespace operands against defining originals before calling it or its retained currentness closure; original function Code/globals identity alone does not freeze the values dispatched through its globals.
  A constructor-shaped native shell may have uninitialized slots. Authenticate its actual completed-instance registry before reading the original slot descriptor; normalize only a missing builtin slot to the same strict domain refusal. Keep copy/unissued-shell controls and a genuine issued missing-slot/refusal/restoration control.~~ [superseded SS-04]
  (60) Keep causal diagnostics bounded by meaningful events, not hot helper successes. For a
  frequently called assertion helper, collect its exceptions only and retain the trace callback so
  later exceptions remain visible. Keep the original fixed CodeObjects, outer phase events,
  guard/budget/data and event cap unchanged. Overflow means UNKNOWN, never a guessed cause; preserve
  that run and repeat only the corrected diagnostic, reusing unchanged passing cases.
  Monitoring diagnostics must preflight the exact supported event mask on the same Python version before native dispatch. sys.monitoring PY_UNWIND is global-only; never pass it to set_local_events. Prefer only the required local START/RETURN events, prove callback cleanup with a standalone no-product sample, and preserve any failed probe separately from the original product failure.
  An error label or incidental age is not the failing predicate. When an existing original clause trace identifies a different guard, preserve that evidence, observe the exact original operands without another probe, and qualify their change before selecting a repair.
  Starting a market hub schedules its jobs, not listing readiness. A functional native test must observe the actual universe listing before watch, assert the accepted WatchResult and resulting candle tracking, then add history. Instrument risk-listing metadata is not universe membership; never repair unknown membership or tracking by hand.
  Before asserting a native negative error, trace the actual ownership boundary used by that operation. Execution and retirement may intentionally have distinct exact refusal codes; update only the mismatched test literal and retain every before-getter/no-effect oracle instead of broadening the exception or regex. [partly superseded SS-16]
  (61) When durable admission requires the HUMAN record to be the current journal tip, validate
  and retain its INTENT before local cleanup can append state. [Retire-before-register part replaced by
  RULES-REVIEW-20261120 #333.] Keep
  exact HUMAN/INTENT lineage and UNKNOWN handling on real cleanup failure; never relax the tip
  check or infer physical completion from publication.
  (62) When a real producer adds an audited action, integrate its consumer with the complete original
  causal protocol, not an action-name allowlist. Trace the actual closed payloads, predecessor and
  immutable fields, genuine Writer/audit owner, physical rows and conditional outboxes. Qualify multiple
  fresh fills, a zero-new-fill nonterminal update and terminal outcomes with the original producer;
  preserve existing action calls and reject missing or donated context before granting authority. [partly superseded SS-15]
  Media-fault fixtures first prove the original append-only trigger refuses the mutation; use the
  existing test-only corruption pattern and restore its exact captured definition before observing
  the consumer. A trigger/setup refusal is not evidence that the intended consumer rejected damage.
  Read the original producer's value codec before comparing payloads: object-only wrappers reject
  scalar quantities and effect lists. Serialize each actual dataclass effect through its original
  closed field expression; preserving an object wrapper or traversing an unsupported dataclass is
  not a valid shape correction.
  Derive stored enum labels from the original enum's value in assertions and bound SQL predicates;
  a display/member name can differ from its persisted value and make a healthy assertion fail or a
  corruption fixture select zero rows. Qualify every such new predicate before native execution.
  A negative must prove its intended guard, not pass through a later unrelated refusal. Assert the
  original guard-specific error; if that error occurs at multiple sites, prove the actual original
  code object and fixed causal sequence in the exception. Keep genuine positive and physical joins.
  [Writer self-wait part replaced by RULES-REVIEW-20261120 #333.]
  Authenticate the current committed QUERY effect's exact original receipt independently from its
  earliest historical reception. A valid older same-boot, same-fill Source note is not a conflict:
  validate every matching original note, retain the minimum original time only, and keep the current
  OMS evidence/event/cause and physical effect joins. Foreign boots never donate a reception point.
  Before formatting or checking a new test addition, verify that the complete original module
  prefix is unchanged and the whole new node is at the true module end; preserve displaced
  assertions and preparation-failure bytes before correcting a partial patch anchor.
  If an upstream supplier rejects damaged physical lineage before the intended primitive, retain
  that composed refusal with a finite source-qualified error set and separately prove the original
  owned primitive's exact causal error using actual physical inputs. Never weaken the supplier,
  reset its cache, substitute an audit/row or count an unrelated earlier refusal as downstream proof.
  [Getter Writer-call part replaced by RULES-REVIEW-20261120 #333.]
  (63) replaced by RULES-REVIEW-20261120 #334 (the performance rule at the end of this file).
  (64) Startup consumes the actual native SYSTEM recovery, not a second journal facade or
  a readiness flag. Bind each sealed actor to the SAME captured journal used by its OMS, await
  every original actor recovery before Source or venue startup. [Startup-task part replaced by
  RULES-REVIEW-20261120 #333.] Recheck the sealed actor set, owners and original methods after
  awaits; a missing result, error or cancelled operation is never an empty successful recovery. [partly superseded SS-05]
  [Startup-task cancellation-control part replaced by RULES-REVIEW-20261120 #333.]
  (65) Preserve distinct order-type filters from the actual listing. A MARKET quantity rule
  must not replace the original general LOT rules or clamp a valid LIMIT order. Extend the
  explicit profile with complete native facts, retain old wire bytes when those new facts are
  absent, and reject unsupported/partial observations instead of inventing a step or bound.
  Qualify the producer and its actual matching consumer; host-only logic is not native acceptance.
  (66) Before asking for a product decision or reporting a user-dependent blocker, qualify the
  existing answers, precedence and delegated defaults against the original producer contract.
  Missing composition code is implementation debt, not a new user decision. Never require a new
  manual setup or real deposit for PAPER when existing policy already delegates its configuration;
  preserve approved limits, actual market facts and separate LIVE authorization.
  (67) An identity compared across time or between a held FD and its path uses only stable fields. A
  directory's st_nlink counts its subdirectories, and the /proc root's is the KERNEL-WIDE process count, so any
  process birth or exit in any container changes it: drop only that field (dev/ino/mode/uid/gid still fence)
  and keep it where it is stable. Fix every copy of the pattern together, and prove it with a native test that
  starts real processes between the reads (RED before, GREEN after); never fake stat values or rerun a red away.
  (68) A merge record removes, in the same commit, the board row of every task that merge completes. The merger
  checks each contained PR and its row (gh state MERGED, head an ancestor of main, no remaining step in the row or
  in a newer Now line) and rewrites a partly covered row to state only what remains. A train merger does this for
  every contained PR, not only its own row. A merged PR alone never makes a row finished.
  (69) A receipt run's worktree is frozen until its terminal: no commit, edit, checkout or mutation probe in it
  while the run is active, because the receipt proves source identity only when head, tree and index match
  before and after. Make follow-up commits and probes in another worktree, then rerun only the changed scope on
  the new head. A run whose identity is unproven is UNQUALIFIED even when every test passed.
  (70) A test observing a process blocked in sigwait/sigtimedwait recognises the wait by its syscall number
  (/proc/<pid>/syscall: x86_64 128, aarch64 137) and the block by the mask the process reads back after the
  wait: during rt_sigtimedwait the kernel removes the awaited signals from the SigBlk /proc reports, so a SigBlk
  poll never sees them (SI9 workshop idle, measured SigBlk 0 with wchan do_sigtimedwait, 2026-11-09).
  (71) replaced by RULES-REVIEW-20261120 #333 (the concurrency rule at the end of this file).
  (72) Assert on a test fake by what it actually records. When the product moves a declaration earlier
  (ServiceSpec built before the first filesystem effect), a fake that records construction is no spawn count:
  assert real effects through the fake's own effect record (forks) and pin the declarations separately. A
  fixture helper that makes only leaf directories needs its parent created by the test, never parents=True
  inside a shared helper that other tests rely on to refuse a missing parent.
  (73) Every receipt run and every native packet runs from its OWN detached, clean, frozen worktree (`git worktree add
  --detach <exact sha>`), never from the working worktree. Name that path in HANDOFF, never edit or switch it, and
  remove it only after the run's owner says it ended. (A branch switch in the working worktree during a run cost a
  rerun and blocked another owner's native run on 2026-11-09.)
  (74) The x86 focused legs of a piece are the pre-gate's full import-graph affected set against its merge-base with
  main, plus every test importing a changed module under scripts/; a native packet list or a hand-picked list is never
  the focused set (lesson 17). A test missed this way surfaces later in someone else's run.
  (75) A native control lists its environmental preconditions (ownership/mode of every parent it observes,
  capabilities, mounts, uids, processes) and measures each one before its first effect, read-only and before any
  privilege drop, or in the governed census of the same run. An unmeasured precondition is never an oracle input, and
  a refusal word (EACCES, REFUSED) is never read as absence. The oracle cleans up its own recorded names on failure.
  (76) Host pytest runs with --basetemp outside the worktree (the session scratchpad), and commits stage explicit
  paths: never `git add -A` after a host test run (it committed pytest-of-<user> folders on 2026-11-09).
  (77) The HANDOFF inbox watcher runs as a tracked background job whose exit wakes the session and is restarted after
  every --ack; a detached watcher (`&`, disown, output to /dev/null) is no watcher.
  (78) An agent inherits the coordinator's current directory as its writable worktree. Launch agents and workflows
  only while the session's current directory is its own working worktree, never a frozen run worktree (cd into a
  frozen W made the SI9 cofactor agent commit there on 2026-11-09). An agent refused in its target worktree stops
  and reports; it never commits in another worktree. If it happened: anchor the commit on its branch, return the
  frozen W to its recorded head with a clean status, and say so to whoever relies on that W.
  (79) A source-identity probe never writes: run every git call of a before/after identity with GIT_OPTIONAL_LOCKS=0.
  A plain `git status` refreshes and rewrites the index stat cache, so the index digest changes with no source change
  (measured on the SI9 route B image build 2026-11-09: run 1 kept UNQUALIFIED, run 2 lock-free and unchanged).
  (80) A Windows host pass does not qualify a fixture for the Linux legs. A test that calls a real runner function
  stubs its git inputs (the leg runs a snapshot without .git), and a fake filesystem creates the ancestors of a tmp
  path (/scratch/basetemp/... on Linux, C:/... on Windows). Measured on PRE-precond-a1a9-A/B 2026-11-09 (23 errors
  'installed-role Git input unavailable' + 28 KeyError 'basetemp', host 295 passed).
  (81) A control row is produced by running its subject on a concrete input and comparing the actual output. A literal
  success word assigned into a results/checks map, or a row that cannot fail, is not a control: it hides the case it
  claims to cover. Every new control shows one mutant of its subject that turns it RED (L46). Measured 2026-11-09: the
  CENSUS-S1 controls set 'healthy_dirty_is_1_not_infra' = 'ok' without running diff-index 0/1 (Root found it). The
  pre-gate now flags a literal pass word assigned to a subscript in ADDED test lines outside a try success path, and
  `pregate.py --check-controls FILE...` checks untracked producers/controls the same way.
  (83) A receipt run's worktree is locked for the whole run, automatically (user 2026-11-18, «صلحها عشان ماتكرر وتعلم الدرس»): _wf/claude-85437152/run_with_receipt.py runs `git worktree lock` with a 'receipt run <label>' reason before the gate and unlocks only when no run marker of that worktree remains, so a plain `git worktree remove --force` is refused while any run uses it; if the worktree still vanishes or changes, the wrapper writes the receipt (IDENTITY_UNPROVEN) and the full gate stdout to .cache/integration/receipts/ instead of crashing, so no result is lost. Waits in orchestration scripts fail closed: check the awaited file exists and holds a number, or wait on the job's own process or terminal line; never remove a shared worktree with -f -f or by unlocking a 'receipt run' lock. Measured 2026-11-18: a fail-open wait removed the main baseline worktree under shard A-s2 (receipt lost, leg B lost).

- Parametrized refusal controls choose the operation outside pytest.raises, then put only the actual target call inside the block. Run the project Ruff check before freezing generated tests; a static preparation failure is preserved and never reaches native dispatch.

- Before an expensive dependent native run, compare the frozen supplier hashes with newer accepted prerequisite fixes already delivered to the project. Integrate those required inputs with ordinary history first; an old financial codec ancestor is not the current qualified input merely because a new kernel test is unchanged. An externally interrupted diagnostic run stays explicitly interrupted and cannot become whole-gate acceptance.

- Before a carrier full gate, qualify current main against the candidate by actual non-document paths and blobs, not a remembered docs-only update. Preserve and integrate already-merged parallel source changes before freezing the final candidate. A GREEN gate on an older carrier is reusable evidence for that carrier, never a GREEN claim for an untested composition.

- Test authoring: pytest reserves the parameter name `request`; never use it in
  `@pytest.mark.parametrize`. Check new literal parametrize names before the first native run. On a
  collection error, preserve the result and passing files, fix only the offending variable without
  changing payloads/assertions, and run the previously uncollected scope only.

- Effective task scope: before a new task or capability expansion, verify the current phase plan hash
  and its superseding amendments, departures and cross-plan ownership rules, not just the original
  numbered task. Record the applicable amendment and effective owner in the existing task claim/evidence.
  Reuse that preflight while its inputs are unchanged. A narrow later exception applies only to its
  stated scope: Q-SI3-1/A3 retains vault/KeyManager custody until SI9; it does not authorize Core
  exchange writes contrary to P5 AMENDMENT 5. Preserve a wrong-scope experiment and its results as
  historical UNQUALIFIED, then correct it with ordinary commits; never upgrade its passes into acceptance.

- Check orchestration must fail fast. PowerShell does not reliably stop after a native process returns
  nonzero; `$ErrorActionPreference` alone is insufficient. Use checked Python subprocess calls or
  inspect `$LASTEXITCODE` after every dependent external step. A failed proof, static check or freeze
  must stop the dependent readiness/commit/push sequence. A deliberate WIP or failure-record commit is
  allowed only when Now, task row and summary state the failure and exact next step; never let a shell
  fall-through imply readiness.
  Repeated Phase6 fall-through is now guarded by canonical _wf/codex-01a20b61/checked_commit.py:
  explicit owned paths, checked diff/staged-diff/commit/push calls, no dependent commit or push after
  failure. Its three workflow-only failure barriers are measured GREEN; use it for this session's
  later commit/push sequences. This is a workflow guard, not Linux product acceptance.

- Before a focused native run, validate literal file/class/function selectors against the frozen
  source AST and check literal parametrize names for reserved `request`. Do not import tests or launch
  Docker merely to check a spelling. Pytest still validates parameter IDs and dynamic collection.
  Archive identity must match before AND after the run; a source-identity failure is
  nonzero/unqualified even when pytest itself passes. Preserve earlier collection/proof failures and run
  only the uncollected, changed, failed or concretely affected scope.
  Also preflight every proposed router pytest option through the frozen original
  validate_router_pytest_args closed contract; a local presentation flag is not an accepted
  router flag. On exit2 before dispatch, preserve USAGE with zero tests, check whether result
  files exist before parsing them, and never infer a native run or cleanup receipt.

- Full physical identity uses one Git tree/index table and direct raw-file hashing, not one
  Git subprocess per file. Confirm the Git object format first; for SHA1 blobs compare the
  raw blob-header SHA1 and SHA256 without filters or line-ending normalization. Reject
  unsupported modes/unreadable paths instead of adopting them. Preserve interrupted proof
  evidence; never interrupt a test or gate to speed up its separate identity recorder.

- UTF-8 on Windows: read and write project text, JSON, plans, evidence and memory with explicit
  encoding="utf-8" in Python. Never rely on Python 3.14 Windows defaults when comparing ASTs or
  literals. For PowerShell pipelines containing Arabic or other non-ASCII source, set UTF-8 output
  before piping to Python. Preserve original bytes before any decoding repair; a display/decoding
  artifact is not a source change.

- A physical fsync stall under competing development legs is measured infrastructure context.
  An optional serial full gate keeps the same tools, BOTH complete suites/environments, timeouts,
  strict skip/failure policy and source identity. Never replace the full gate by replaying a
  formerly failing timing node, adding a skip, or changing the product deadline.
- Derive argparse test expectations from the declared parser defaults; an absent repeatable
  selector can be None while still requesting the complete tool list. Preserve a wrong-oracle
  preparation result and rerun only the failed/uncollected host control after correcting it.

- Agent dispatch: send_message communicates only with an already running agent. For an actionable
  assignment or release to an idle/completed agent, use followup_task (or the actual resume API) and
  verify its reported running state. Do not count queued messages, pending initialization or completed
  agents as active progress. Resume the same ownership and reuse existing evidence.

- Native DATA invalidation: qualify the complete original begin/complete transition. Begin may close a boundary and successful completion repair it while publishing DIAGNOSTIC_ONLY. Withhold the old publication for that authenticated unavailable state; reject direct field changes inconsistent with the actual Root, including after an earlier legitimate transition. [partly superseded SS-14] Inspect the defining record fields (compacted _FencePoint.cause, not predecessor _MarketFence.kind). Exercise setter detach/reattach and direct mutation/refusal/restoration before and after it; a point existing alone is not authority. [partly superseded SS-14]

- For a negative control on a live stream, retain its actual baseline immediately before the synchronous mutation and compare that SAME value after exact restoration. A prior sleep may admit a newer real publication. Do not recapture the expected value after the effect or replace equality with a weaker predicate.

- Qualify repository-wide unchanged inputs with a batched Git diff/tree/index operation. Do not spawn a process per file for whole-tree blob comparison; preserve an interrupted slow preparation as unqualified and replace only that preparation, not passed tests.

- Before asserting an age/future refusal in a real PaperMarket lifecycle, establish every earlier exact listing/book prerequisite through the genuine external REST/WS producers. Keep snapshot/depth/ticker counters coherent per connection; a missing-book refusal does not prove the intended age rule. Preserve the original freshness limit, raw price lineage, and negative oracle.

- Before dispatching a special gate variant, validate its complete command against the frozen parser, including required flags retained from the ordinary command. `router-pytest --root-control` still requires `--leg A|B`; a parser exit before dispatch is UNRUN, never a native failure. Preserve that receipt and use a new label for the corrected command.

(82) A diagnostic receipt, or a union of diagnostic passes across a repair, is not the required current scope-qualified affected leg. Preserve those facts, run the unchanged receipt tool without --diagnostic on the actual full affected set, and follow ONE-FINAL-TRAIN; do not start an intermediate whole gate to compensate for missing qualification. Explicitly qualify doc-carrier inputs before reusing any preflight.

(83) After stopping an exactly identified owned Docker job, distinguish running state from retained stopped-container metadata. A successful stop does not prove removal; inspect running state, then join the original owner cleanup result before claiming retired. Never repeat a stop or touch another job because docker ps -a still lists a stopped container.

(84) A source snapshot applies the existing secret-name refusal to relative NAME strings BEFORE constructing, statting or reading any file Path, and prunes protected directories before descending. Keep the same policy in Docker and native packing, with a synthetic no-filesystem sentinel and healthy public-file controls. A run lacking that exclusion retains its real outcomes but gains no private-input qualification.

(85) A diagnostic reporter preserves an already active subject exception even if fallback output fails. Capture the active exception before reporting; reporting failure without a subject still fails, and best-effort fallback suppression applies only while the original exception is active. Exercise closed-output ValueError and restored output using actual stdlib streams; never replace or hide the original failure.

- Owned helper cleanup: replaced by RULES-REVIEW-20261120 #333 (the concurrency rule at the end of this file); its pipe-EOF, reap and empty-group proofs are dropped.

- Before synchronizing workflow templates and generated helpers, compare the WHOLE module. Preserve empty template inputs and refusing template __main__ guards; equal function ASTs do not mean equal modules. Apply the narrow fix while retaining original generation substitutions and bind checks to actual helper paths.

- Receipt log hashes come from actual persisted read_bytes() after writing. Specify UTF-8/newline, and assert reread equality when claiming exact bytes, before writing a receipt. Preserve mismatched original Windows LF/CRLF receipts and bind their actual raw hashes; do not replay unchanged tests to hide a receipt-format defect.

- RouterOS continuation rendering preserves the original quoted regex escaping as literal bytes, checked automatically against the source before release. Do not name local variables after built-in properties (for example env); use task-specific names and one declaration followed by assignments. Preserve rejected drafts; a source-review defect is not evidence of the cause of a separate operator error.

(86) Failure diagnostics freeze bounded primitive DATA on the original raising frame/thread before unwind. Derive and assert guard/raise AST and bytecode positions, then match original code/frame/offset/error after Future transfer; do not require the receiving thread or reconstruct Clock/root/readiness. UNKNOWN facts never identify a failed clause.

(87) Prepared owned directories and container extraction roots are separate contracts. Before releasing RouterOS add commands, validate that every extraction root is a unique absent leaf beneath its retained parent, with explicit before-effect absence guards. Bind later exact-root/rollback consumers to that same path. Keep original ownership capsules and failed kit pins; never repair an existing-root refusal by deleting prepared parents or silently replacing accepted artifacts.

- Dependency-repair tooling is qualified on its own exact source and complete tool-derived affected scope before it generates replacement dependency evidence. Do not require a known failing product dependency regression to pass before resolving its approved repair. Preserve that regression and run it with the repaired dependency before product acceptance. A narrowed tool carrier must prove every runtime input unchanged, keep all other parent source entries exact, retain current pre-gate/receipt/review guards and bind any deployment helper to the honestly qualified head; no diagnostic-to-qualified promotion.

- A workflow that extracts and executes helper functions from another file pins the complete loaded source bytes BEFORE parsing or execution and rechecks that source after the operation. Pinning the invoked gate alone does not cover a separately loaded capture helper. Bind an expected saved snapshot to its original qualified receipt hash before comparing it; preserve any pre-execution review finding and original helper bytes.

- Coordination event times come from the actual UTC clock or verified Git/receipt metadata, never an estimated future time. A prepared handover is not an executed transfer: keep current ownership until the owner posts the explicit execution marker in the current HANDOFF, and recheck new messages before dispatching a formerly reserved check. Preserve and correct premature claims; do not reset valid source work or duplicate a newly started run.

- Lifecycle tests obey the original nonzero-yield rule even for a fixed small cancellation loop. Before the first expensive pre-gate, inspect new loop waits with its literal/async-loop guards as well as Ruff; keep cancellation counts and assertions unchanged when fixing a refused zero-delay yield. A static refusal is not an observed target-hardware starvation result.

(88) ~~A post-FULL source value is authenticated by its defining capture callback and every consumed graph/property/slot operand BEFORE a getter or dispatch, not by exact result type/publication id alone. Retain the original callback and authenticate the existing closed helper alias/census; a mutable cast/selector must not transform its return.~~ [superseded SS-06] Supplier refusal preserves original committed accounting and the exact source error; it never makes the FULL a rollback. Keep genuine donor0/refusal/restoration controls and physical retirement separate from source acceptance. [partly superseded SS-06]

(89) A truly unchanged expiry is recognized by the SAME original pure transition over the actual owned ledger and corrected time before issuing asynchronous Writer work. It returns no state, receipt, source or grant and retains every counted reservation. Keep the existing changed-transition issuance/FULL/currentness/physical-accounting guards intact; prove no native work, unchanged physical census and continued genuine owner use. A caller no-op flag or unknown outcome never replaces that calculation.

(90) A strict pre-write Root refusal for an authentic DECISION may produce only the existing typed Stale DATA through the original owned Writer with no transaction/FULL/receipt, after rechecking the same financial/head/Clock identities and original Task/horizon. [partly superseded SS-07] ~~Authenticate the actual Store return before after-return retirement/recollection; a donated Stale, callback or exception never supplies that authority.~~ [superseded SS-07] Keep strict write guards, unknown/post-FULL failures and original budgets intact, with genuine no-effect/current-recollection and donor0/restoration controls. [partly superseded SS-07]

(91) A causal control must use the exact currently owned producer of its active chain. An initial/bootstrap source may be obsolete, and a field named source can be VenueId DATA rather than a producer object. Follow the real owner/controller/hub identity and original supported callback before asserting metadata drift; never expand an unadopted product capability to satisfy the test. Preserve the first exact subject error through joined-task and fixture cleanup, retaining secondary failures separately.

2026-11-13 R6 QUERY proof boundaries: Current boot comes from the original registered records/engine and owner; a runtime kernel observation is only an additional join. Classify unavailable/horizon/not-found outcomes at their exact producer boundaries, with None distinct from an issued result. ENTERED begins inside the actual Writer body, BODY_DONE ends it, ROLLED_BACK needs a successful original rollback, COMMITTED needs original transaction-context return and RECEIPT needs actual registered receipt; later sync/source failure never fabricates rollback. Qualify T0/F0 before incremental replay; preserve budgeted full fallback and invalidation. QUERY evidence always requires its canonical Q13 origin and served/audit/replay joins, including omitted or substituted origin variants. Recheck freshness after awaited census and retain UNKNOWN reservation debt before terminal DATA. A stage terminal supplies neither completion, S9 recovery nor ACTIVE authority.

2026-11-13 inherited-method donor controls and text writers: ~~To restore an inherited instance method, preserve original own-namespace absence with a mapping patch or exact deletion; getattr returns a bound method and setattr/undo can leave an own shadow even when the original had none. Prove absence before and after, preserve the actual donor/refusal payload and keep the production shadow guard strict.~~ [superseded SS-08] For tracked text, .gitattributes requires LF in both Git and working tree: Windows Path.write_text needs explicit newline handling, or write explicit UTF8 bytes. Preserve the original raw bytes before correcting CRLF and use a fresh compare-before-write on shared HANDOFF; Git normalization alone does not fix physical pinned text or another assistant's marker checks.

2026-11-14 portal import and declaring-property lessons: Keep package ownership plan literals when replacing __init__ documentation. Module import must not run a validation statement or a policy donor; qualify immutable fallback response bytes against the original declaring policy in the real owner constructor before fields/native effects, retain those original operands after drift, and preserve existing refusal/healthy controls. [partly superseded SS-09] This records the HTTP72c repair after its original commit, not same-fix-commit credit; original NORMAL66 RED and the failed/new/affected8 receipt remain separate. ~~A consumed property needs the original declaring descriptor, fget object and CodeType checked BEFORE getter execution; the same class or returned Clock identity cannot prove its producer.~~ [superseded SS-09] Clock repair source is currently under independent review; no runtime result is claimed by this rule.

2026-11-17 Core fixture and retained-absence lessons: [Async fixture drain part replaced by RULES-REVIEW-20261120 #333.] ~~A binding census and its validation use the SAME missing-value sentinel: absence is distinct from an explicit None or donated global. Fix a mismatched default, never remove the protected name, learn a new expected value or treat absence as permission.~~ [superseded SS-10] When many cases fail at one shared startup boundary, run one existing healthy control after the concrete repair before dispatching the other failed cases; preserve every earlier failure and passing receipt.

~~Recheck the retained source and its defining operations at each actual fact consumption: a constructor-only fence does not protect a later dynamic callback lookup.~~ [superseded SS-11] A refusal-only read guard carries no health, approval or new authority.

When reusing a checked command packet, locate its literal -- argument separator; never infer selector positions from a fixed argv offset. Validate the resulting selectors before any mutation or run.

Validate all required shared-document edit anchors before the first write; an older task branch can contain a rule absent from canonical main. Append only the missing rule while preserving current shared edits.

~~When a hostile test replaces an inherited method on a real instance, patch its raw namespace and restore its exact prior keys/value identities. pytest setattr can restore an inherited bound method as a new instance shadow; a correct lifetime guard must still reject that shadow. Preserve the refused callback and healthy-restoration oracles.~~ [superseded SS-12]

For a shared-document table edit, anchor inside the named section first. A repeated Markdown column delimiter is not a unique work-board anchor; verify the final row is in that section before commit.

- Before a native dispatch, validate both literal selectors and every CLI option against the frozen runner allowlist. router-pytest accepts -k/-m/-x/-q/-v, not -s; use a test-local capture fixture for bounded nonsecret diagnostic output when needed. A clean source receipt with exit2/no strict report is a pre-run rejection, never a passing test. Read the actual producer receipt schema before validation (for example returncode versus exit); validate its source identities and log/tool hashes explicitly rather than assuming another wrapper format. Preserve it and retry only the unrun subject with supported arguments.

Defining-origin metadata placement: check the actual architecture forbidden and indirect-import contracts before proposing a lower producer. [partly superseded SS-13] A local EOF import or dynamic lookup is still a dependency. Two fixed own-package metadata completions may use the existing package owner; never import a forbidden higher Core package, hide that edge in sys.modules, or relax the architecture rule. [partly superseded SS-13] A preflight refusal before source edits stays recorded and the invalid proposal is explicitly superseded.

- Protected-NAME evidence boundary (2026-11-10): before any generic tracked-file physical inventory, apply the current explicitly protected NAME table BEFORE path construction, stat, read or hash. Record only its original Git/index OID and UNREAD_UNQUALIFIED for future runs; never borrow an earlier derived content hash as acceptance. Enforce separate index/physical counts and a no-filesystem sentinel proving the protected branch returns first. Preserve an actual historical read/hash truthfully; withdraw its physical acceptance credit without relabelling it never-read. Identity Git probes always retain GIT_OPTIONAL_LOCKS=0.

- Native receipt consumers must join the actual inner report to the host summary before interpreting cleanup: inner complete/run/steps are not host cleanup facts. Check actual host removed and matching run basename/steps; never assume the raw report shares the enriched summary schema.

- A diagnostic must not add default/underscore parameters to a pytest test function: configured PT019/PT028 reject them. Keep the original test signature, reuse existing observation controls through scoped test-only DATA restored in finally, and preserve actual masks/overhead classification. Never waive the lint to run it.

- Operator-kit prose image identity must derive from the pinned build record tag, not a copied prior tag. Before releasing a bundle, assert README tag equals both stage manifests and the actual record; a metadata-only correction reuses unchanged RSC/source tests but regenerates and binds manifest/ZIP hashes.

- RouterOS operator preflight must use allowlisted property getters: broad container detail can emit env-current values even when no env command is requested. Inspect actual get completions and measure type/value before rendering state predicates; RouterOS7.25 here rejects status and represents the inactive stopped flag as nil. Never infer STOPPED or health success from a missing flag/empty field, and never impose container-ID grammar on opaque file IDs. Preserve failed getter evidence and require actual stopped-role U1 observation.

- RouterOS command text containing quotes or dollar variables must be authored in a standalone UTF-8 workflow/data file, never nested inside PowerShell inline Python. Compile the workflow before running it and preserve parse failures; a parser error is not an executed router action.

- A no-environment-output guard distinguishes broad container detail from an exact no-detail census. Preserve a correctly generated bundle when a validation guard itself fails; correct the narrow guard and verify the same immutable bytes rather than regenerate completed output.

- Inline Python subprocess fixture strings are not type-checked as executable code by Mypy. Before their first run, compile them and validate concrete method owners, method names and keyword arguments against the actual Source AST; a similarly named issuer from another boundary does not share its API.

- A capability observation on an image that lacks the tested feature does not qualify adoption of that feature from a different image. Join actual carrier/config identity to target config; when only created-stopped target rows can measure inherited defaults, require those original U1 fields before any start. Never replace an unmeasured healthcheck with a guessed disable or always-healthy command.

- On Windows, an evidence archival target can exceed MAX_PATH even when its parent exists. Validate canonical workspace containment before extended-path IO, reject symlinks/unknown partial entries, and resume only byte-identical expected artifacts. Preserve the failed archive attempt; never rerun an already terminal test to repair copying or treat an unreadable path as an empty/complete inventory. Keep the extended prefix for stat/read/copy and relative joins; normalize only a separate comparison string. The publisher must assert that its known >260-character artifact remains a regular readable file and matches the declared SHA after the join (P6 publication2026-11-26: normal284/283 paths returned false is_file, extended paths read the unchanged wheel).

- Workflow preparation metadata must bind its own input values in the builder process, not only inside a generated child script. A script generator can compile successfully while its final evidence writer raises NameError. Finish and verify the complete preparation result before dependent dispatch; when orchestrating tool calls, inspect the returned exit code and stop on nonzero. Preserve any partial preparation and exact already-started governed run instead of replaying it.

- When patching shared text, detect its actual newline convention and assert the exact anchor before writing; never assume Windows files are CRLF. Preserve bytes when an anchor precondition refuses.

- Text reads in generated or embedded test programs obey the same UTF-8 rule as product files, including ASCII-only /proc text. Check them with the existing encoding tripwire before qualification; binary protocol decoding remains a separate contract.

- For deep Windows evidence, use extended paths for Python file I/O but ordinary absolute paths with core.longpaths=true for Git merge-file. Preserve failed path-adaptation attempts before repair.

- For source-union custody, compare imports by their actual module, level, name and alias bindings as well as method AST and whole-byte inverse; formatter grouping of ImportFrom nodes is not removed import authority.

- A native metadata derivative preserves every original config value including created/history except its explicitly selected field, then recomputes the real content-addressed graph. Never claim BuildKit history or Docker inspection for a Python transform. Snapshot source hashes are DATA tied by the original governed transport, not a replacement Git or permission authority. Native workflow deadlines use an owned Timer/Event with cancellation and join; do not add a banned raw-clock API or a Windows qualification prerequisite.

- File-shape refusal note (FIFO, O_NONBLOCK, Timer): removed from the rules by RULES-REVIEW-20261120 #321; it stays as a test in the code.

- Temporary parallel worktrees must not multiply Git fsmonitor daemons without a measured resource budget. Keep canonical CRYPTO core.fsmonitor=false, including new worktrees; do not re-enable overrides automatically. Repair only registered worktrees whose verified common Git directory belongs to this repository, preserving original values and before/effect/after receipts. Use Git own status/stop only for a verified running daemon and verify absence; an already absent daemon needs no stop. Keep timeout exit UNKNOWN even if a later same-owner postcheck verifies current absence. Never use PID killing, deletions, index resets or sync-lock overrides. Resource pressure is not proof of a product failure cause.

- When rebinding an operational preparation, validate all nested current result/receipt retrieval paths against the same actual carrier and label, not just argv and source head. Preserve stale unexecuted preparation and repair only the mismatched paths and dependent pins; metadata correction does not require replaying unchanged product tests.

2026-11-13 branch handoff rows: Inspect the task branch work board independently of canonical main before preparing an edit. A row present on main may be absent on an older task branch. Insert one current row at the measured board anchor when absent; replace exactly one when present. A failed preparation must preserve its immutable files and resume by byte equality, never overwrite or imply a runtime launch.

2026-11-13 native maintenance capture: A capture or after-operation source-pin failure must not mask the original operation outcome or prevent the terminal result record. Preserve the original exception type and report capture/pin failures separately, mark HOLD, and never promote partial native observations into successful deployment. Bind each released orchestration driver to its own final file bytes before and after execution.

PR prose newline custody (2026-11-14): normalize API-provided CRLF prose to LF before serialization, then write exact UTF-8 bytes for --body-file. Windows text-mode writing can turn an existing CRLF into CRCRLF. Preserve the first raw mismatch/refusal and stop dependent commits until exact normalized read-back succeeds; never treat a body serialization error as product or phase acceptance.

Literal selector preparation (2026-11-14): validate every supplied parameter ID against the actual runner support before creating its label/worktree; a function-name AST match alone is insufficient. When every parameter of a function is in the original failed report, a grouped function selector is allowed only after frozen literal decorator expansion proves exactly the same failed case set; retain partially failed functions as exact IDs. Preserve pre-dispatch refusals as preparation evidence with zero test execution, then correct only selector metadata without replaying passed cases or changing product/test bodies.

- CLI artifact staging (Phase7, 2026-11-17; simplified by RULES-REVIEW-20261120 #325): write the artifact to a temporary file, then rename it into place, and clean up only our own temporary file. No inode tracking and no HOLD/UNKNOWN states.

- Independent test oracles (Phase8, 2026-11-17): never derive a fixture, expected row or boundary from the subject constant/function it guards without an independent literal or recomputation and an executed biting control. The shared pre-gate now checks added direct constant/private-size uses through its source-pinned AST helper; explicit enum identity uses are distinct from serialized values. Only reachable collected pins count. This narrow static check supplements integrated review and runtime tests; it does not prove dynamic purity or phase acceptance.

- A static oracle guard must distinguish an actual invocation input from an expected result. Any finite exception binds the exact producer, independent consuming controls, import reference and AST site; a path/name-only or generic control-flow exemption is insufficient. Preserve the refusal and make a changed producer/consumer lose that proof.

- Concurrency, cancellation and cleanup (RULES-REVIEW-20261120 #333, user 2026-11-20; replaces lessons (14) short-lock part, (25), (26) retry part, (29), (37), (41) fixture part, (61) retire-before-register part, (62) Writer self-wait and getter Writer-call parts, (64) startup-task parts, (71), the Owned helper cleanup note and the 2026-11-17 async fixture drain): (1) No lock is held while waiting on the database or other I/O. (2) Cancellation finishes its cleanup and never loses a result that already completed. (3) Errors are never swallowed, SystemExit and KeyboardInterrupt included. (4) Every child process is closed, its pipes in a finally on every path.

- Performance (RULES-REVIEW-20261120 #334, user 2026-11-20; replaces lessons (3), (29) and (63)): measure on the router at real size before saying 'faster', and never hold a lock while waiting for the database.

- SYSTEM clock at the read (2026-11-23): an awaited operation lookup or Store load lets actual public producers advance. Capture the funding/operation instant after those awaits, in the same synchronous section as the market read and wire plan, while preserving original deadline, approval expiry and data-age/settlement limits. A positive integration fixture keeps its actual exchange peer live through the operation; silence stays explicit in negative freshness controls. SettingsVerdict.NOT_SENT is an ENTRY prohibition, not evidence about the earlier SYSTEM dispatch outcome.

- Retired private guard subjects (2026-11-24): reconcile eager diagnostic parametrizations and old donor/composition-seal tests with the exact source simplification. Remove canceled authentication subjects without restoring private classes or skipping the module; retain opaque-payload repr and every genuine copy/math/money/freshness/lifecycle assertion. Factory-assigned functions count as present. Preserve original collection errors and qualify the actual surviving Linux suite; static success alone does not close it.

- Unregistered facades (2026-11-24): a lawful constructor can return an unregistered facade without publishing source authority. Keep the actual registration/capture/facts refusal and unchanged canonical owner/root assertions; do not restore a canceled constructor fence to satisfy an old TypeError expectation.
- Official Windows metadata transport (2026-11-24): Python version, same SID and installed packages do not establish SSH-agent access. Observe the actual interpreter integrity and named-pipe result before choosing a runtime. A global development-package AccessDenied is a terminal route refusal: preserve shared paths and existing ACLs, do not infer filesystem absence from missing distribution metadata, and do not retry by changing permissions. Source/tool alternatives require their own actual review and gates.

- Public recorder observations (2026-11-24): parse the exact local workflow script before SSH. An empty global proc-lock view is not proof a worker stopped: positive same-UID fd/fdinfo kernel FLOCK and parent-child ownership can establish the actual launchers. Content-addressed compressed closed chunks are immutable; prove new recording from stored frontier/new-record progress rather than growth of old sampled files. A Bybit TakerBuckets stream frontier advances at completed five-minute buckets, not every raw trade. Night catchup and full coverage remain separate obligations.

- Public history policy (2026-11-25): a live worker and a generic statistics-pass log do not prove every metric is current. Observe stored market timestamps per metric and actual ZIP partial/frontier progress. Keep provider request pacing and durable checkpoints when an authorized bandwidth/time-window policy changes; restart only the actual owned worker through the official deploy path and physically join it. Missing /proc/PID/io is an unavailable counter, not a stopped process or zero I/O.

- Inherited FLOCK ownership (2026-11-25): actual x86 fdinfo showed the live supervisor descriptor and lockfile on the same inode with FLOCK WRITE owner PID0 after the external flock helper exited. FLOCK attaches to the open file description; do not equate its diagnostic PID column with the descriptor-holding supervisor PID. Preserve real same-UID FD/inode/held-lock, process-session and pidfd identity checks before signalling. The actual restart and foreign-holder controls guard this mistake class.

- Native process discovery (2026-11-25): test3 exposed a same-UID unrelated process whose /proc/PID/fd is unreadable. Identify the closed actual runtime command before opening candidate descriptors; require positive same-FD/inode/FLOCK/session/pidfd custody for signals. If no readable history owner is found, prove the real kernel lock free rather than interpreting EACCES or an incomplete process census as absence. Keep a live nondumpable unrelated-child regression and real foreign-held-lock refusal.

- Literal selector dispatch (2026-11-25): a mistyped nondumpable regression name caused a zero-test collection failure. Preserve it as metadata failure, not product evidence. The owned workflow `_wf/recorder-health-20261125/validate_selectors.py` now checks each whole-function selector against the actual test-file AST before official dispatch; use literal whole functions for all their parameter variants.

- Archive throughput (2026-11-25): the byte-rate cap was not the only delay. Actual same-source size growth was ~332MB over79min and status repeatedlyDVOL; causal real-ZIP controls proved one-file passes counted rechecks and retained the shared mirror lease across the pass. Count actual transfers in bounded bulk passes, release the real shared lease between complete artifact transactions, and preserve provider pacing and durable validation. A zero byte cap alone does not establish continuous throughput; measure actual native progress after deployment.

- Deployment metadata concurrency (2026-11-25): source review caught a real cached-metadata promotion window across a bounded receipt check. Pin backup bytes to the reviewed originals, hold the existing sync-state shared exclusion during backup/check/promotion, and recheck those originals immediately before replacement. Busy means refuse before writes. The final activation workflow automates these checks without breaking an active lock.

- Retention recovery diagnosis (2026-11-25): a persistent collector can retry a stale historical cursor every hour while newer metrics remain healthy. Actual active BTC/ETH OI and taker requests repeated an Oct23 startTime and HTTP400 after the retention window; basis and order books were current. Check metric-specific source timestamps and exact rejected request ranges before attributing stale files to delisted instruments. Existing data must survive any later retention-aware recovery.


### 2026-11-25: inspect each actual literal test scope before carrying a blocker
Root initially carried architecture membership from R8 B18 into R10 B19. The original R10 pre-gate selected19 brain/admin/service paths and no architecture; parent proof11815129 asserts that exact list and empty A before qualifying launch. Use the actual current literal selection and explicit known-failure intersection, not a count/label or another cohort. Preserve the corrected inference and original metadata; do not narrow the official selection or replay an unrelated RED gate.

- Public response metadata (2026-11-25): the actual OKX MARGIN EIGEN-USDT liquidation carried ccy="" with valid size/timestamp, while the response contract declares String without a nonempty guarantee. Preserve observed blank metadata rather than inventing a required value or deriving a currency. Root official DIAG-OKX-MARGIN-OLD-B on2b8add/old5be9 measured the exact captured realWS→durablegzip false-invalid classification RED1/.30s while all5 nonstring negatives passed; the repair removes only nonempty, retaining actual String/missing/type/size/time/channel validation. Keep exact original frame byte pin cdb5d380 and this actual regression as the automated guard for the metadata-assumption mistake class. Raw canonical evidence8dafe3c2/contracttriageb2613534 remains immutable; qualification/deployment credit requires new exact-source evidence.

- Closed collector reload (2026-11-25): actual unchanged startup3aa rejected the three new liquidation-reload controls before any resource operation because only archive reload was supported (DIAG-LIQUIDATIONS-RELOAD-OLD-B, 3 failures/.71s; preserve its zero-pass floor findings). Reload each supported service through its own exact runtime argv and actually held resource/launcher locks, bound UID/session and pidfds, then join only that worker physically. Extending the closed mode set must preserve the existing archive/foreignPID/EACCES/prelock controls and must not imply that an already-running worker has loaded new source.

- Workflow console encoding (2026-11-25): conflict evidence was byte-saved before an Arabic Windows console rejected a Unicode arrow in display. Configure UTF-8 output before rendering, and resume archival only when existing raw-stage bytes match exactly; never overwrite a preserved different stage. The conflict archiver now automates both checks. Product source and tests were unaffected.


2026-11-25: separate native diagnostic admission from final acceptance.

The original Gate marks fixed privileged component cases as component-only, pytest-not-accepted and phase-not-accepted; the original receipt command classifier refuses root-control as qualifying pytest. Do not turn a courier acceptance plan or an unbound CACHE readiness placeholder into a blanket formal-phase gate for all diagnostic work. Bind actual current component source/review/x86 health and use the original diagnostic route; retain every real profile, image, deadline, namespace and cleanup check. Explicitly retain any missing Source0/qualifying inputs for acceptance instead of forging or normalizing them. Audit9bdd26d5 documents the exact contracts.

- R13 custody metadata (2026-11-25): derive an ownership release from the exact committed authority entry and its hash. Do not infer chronology against artifact publication. Parent4651 had unsupported after-publication wording; erratum2298 preserves the raw record, while record_r13_custody.py checks actual HANDOFF045c authority. Source bytes,66-member delivery and all measured runtime outcomes remain unchanged.
- Binance stale statistics recovery (2026-11-25): compare the saved per-metric cursor with the provider's available window before constructing a retry. OI/taker repeatedly requested Oct23 and received HTTP400 while the same BTC/ETH basis remained current on Nov25. Preserve old provider JSONL, publish a durable separate record of the skipped recovery-policy interval before admitting replacement pages, and distinguish the conservative29day boundary from a proved unavailable period. Keep the same writer, chronological pages, provider pacing and disk reserve. Prioritize the two diagnosed symbols without dropping the remaining universe. A recovery test must use a real HTTP peer, stored old rows and reopening the files; restoring the old cursor logic must fail that same oracle. Linux/native acceptance and actual production freshness remain distinct results.

- Native fixture volume relocation (2026-11-25): chained substitutions can replace text that the first substitution just inserted. Actual test3 work lives under /data while x86 uses /scratch; replace only original /data/recorder and /data tokens in one pass. Keep the real startup/owner assertions and verify the actual native path, with bounded original stdout/stderr notes on refusal.



P6-PRECHECK-NUMERIC-EVIDENCE-20261125: A refusal before destructive cleanup must retain the bounded numeric PID/birth/relations that caused it, before raising the unchanged safety predicate. Preserve primary failure if evidence output fails. A precheck-only observation must have no execute/resource/marker path; recording an unknown process grants no ownership or cleanup permission.
- Provider runtime request bounds (2026-11-25): a provider may enforce a smaller batch than its current public documentation. Preserve the observed error and doc discrepancy, use the smaller compatible batch, and prove all-family coverage through the remainder with a real transport/verified-file/reopen control. A daily pass completion does not erase a separately logged repair failure.


- Causal-control preparation (2026-11-25): a refused metadata mutation followed by a shell newline can accidentally run an unmutated positive under a negative label. Check the builder exit before launching and bind the actual clean head/source/oracle in the diagnostic. Preserve the mislabeled positive with no causal credit; select batch AST nodes by their range/slice role rather than all matching integers. Assert the complete repaired output before checking the requested batch shape.

- Provider aggregate timestamp semantics (2026-11-25): read the field contract before judging stored freshness. Binance taker timestamp is period START, OI timestamp is period END. Actual taker08:55 covers through09:00 and therefore has the same6m08.530s interval age as OI09:00 at pre09:06:08.530. Original raw-time checker failed honestly by68.530s and stays immutable. A separate reviewed metadata checker derives takerEND using the qualified5m period, retains the same600000ms window and checks derived future bounds; it does not claim current-time freshness, alter producer requests or invent publication latency. Real long/short and1ms end-cutoff controls distinguish bucket semantics from page truncation.

- Public metadata serialization boundaries: use the real reader and JSON roundtrip in causal controls; tuples become lists. Normalize representation before exact comparison and retain all identity/hash/held-FD guards. In-memory fixtures alone cannot validate this boundary (P7 JSONSTAT6, 2026-11-25).

- Bounded observation composition (2026-11-25): a raw124 alone does not identify network versus host/remote deadline or readstage. One realtrace proved fullinput/EOF and source/process completion before an unfinished funding summary; later isolatedfunding completed, leaving exactoldcause unknown. Keep source/real-owner admission independent of unrelateddata auditing, retain the same deadlines/identity/lock/source checks, and mark omittedcoverage NOT_OBSERVED. A scoped diagnostic cannot become finaldata/activation proof, and a finally-END marker cannot become readsuccess. After an admittedinstalltransportfailure inspect actualdisk/loop state before continuing the original engine with CURRENT activatedmetadata; never infer no-effect from transportfailure or overwrite/replay oldactivation receipts.

- Component versus post-sync result (2026-11-25): originaldeploy emits a deployed-entry line only after install/after-check/restart succeed, then can returnoverall1 from unrelatedsync.failures. Preserve that1 and its exactfailure; observeactualnewqualifiedsource/newpositiveowner/otherworkers and independentlyreviewcomponent scope before anyoperationalcontinuation. Do not forcehashes/noopdeploy forcosmetic0, replayoldactivation, or fixanotherowner's vanishedworktree. Actualfetch0 also needsstoreddata evidence:118newJan2022files observedwhilethreeoldermonthlyqueries returned0 andJan124families yielded118files. Listingcheckpoints andsampleMD5s are limitedproofs, not fullhistory/nonexistence or a completewhole-filecensus.

- Public-data scheduling and zero-rate policy (2026-11-25): priority once per whole retained-history sweep does not establish hourly service. Actual BTCETH interval age256min plus a realHTTP/empty-page barrier causal failure proves starvation. Service due focus sequentially at page boundaries with the same limiter/files and resume original background start/end. A zero bandwidth setting must actually bypass byte debt; olddefault60 and zero-to0.1 produced realTLS pacing failures while positive caps passed. Start the existing locked loop immediately and use positive complete/incomplete waits (3600/900s) without removing the real20h per-pass deadline or provider/backoff/reserve/durable ownership checks. Never infer runtime environment overrides or actual throughput from source defaults.

- Augmented assignment across await (2026-11-25): Python captures the left-hand value before awaiting the RHS. A sequential page callback that increments the same nonlocal total can therefore have its rows overwritten by the suspended outer += await, even with one writer. Actual realHTTP/fsync/reopen control stored8017 newlines while logging7933 (84lostfromthecount). Await into a local result first, then add to the current total; compare the original passlog with after-minus-before physical rows while preserving all prior freshness/page/limiter oracles. No extra counter cache or scheduler is needed.

# P5-PAPER-FACTS-VALIDATE-ONCE-20261126

The actual native first failure remains the protection stage horizon after a committed reply is lost; current cost and during-load attribution are unproved. The reached source repeats validated Engine→State→Transition→Saved graph construction, defeats the exact-identity per-job encoder cache, and strictly decodes/re-encodes its own JSON. The same-owner repeated validation is cancelled by the shared simplification baseline.

Reuse instances only for the three deep PAPER persistence wrappers. Keep all real constructor/field/model/CoreSnapshot and money checks, public wrong-kind checks, actual Store FULL/mirror/recovery/race/deadline checks, and the unchanged strict external byte decoders and canonical-lossless checks. Canonicalize own typed facts once; do not reconstruct them or decode the output solely to distrust the same producer. All other local model instance policies remain unchanged.

The original wire test retains genuine roundtrips and replaces only own model_copy/vars-counterfeit probes with actual invalid constructor and external canonical-byte mirror refusals. Existing derive-once control now checks Saved identity and one canonical serialization; restore-old-duplicate mutant is supplied, not executed here. No new test node/framework, clock-case replay, deadline extension or timing-gain claim. Root owns Linux causal/mutant and original native acceptance.

### Administrative extraction and partial retirement contracts (2026-11-26)

The first readonly A390 administrative census refused BOUND_SOURCE_SIZE_MODE without mutation because the adapter assumed every bound file was0444. Read the actual original extractor: source is0644, payload0444. The corrected adapter derives both modes from those original unpack calls and preserves binding sizes; a finite first-row metadata diagnostic retains a genuine mismatch. Source-only ownership never implies an invented mode.

Keep tool inputs outside the tree being retired. Actual2958-entry retirement reached the unchanged2s boundary after2245 removals; the original immutable full census then proved the fresh713-entry surviving subset under a new real EXNB acquisition and exact Root ACK. Both old and new invocations remain recorded. Delete the uncertainty marker last and confirm root removal; an administrative cleanup does not turn its original failed native case into GREEN.

### Native read readiness is not keyed write evidence (2026-11-26)

Actual1003 GateRead component GREEN7ad1 proves kernel UIDs/channel/real KEY_MISSING and protected DATA restoration, while its product-init/slot/write flags stay false. Exercise the separate native keyed endpoint with public FileVault/KeyManager/VaultKeys and actual1010/1001/1012, real TLS/TimeProbe and named early-boundary refusals. A valid signed loopback control must verify SENT/request/journal, never zero POST alone. Preserve the real SDK software lock and mark the direct kernel-peer Gate contract separately; no emergency/production/init/slot acceptance follows from a lower endpoint fixture.

### Current request-price contract and failure-local clock evidence (2026-11-26)

Actual B1003 had nine E14 failures from three best-quote expectations and two obsolete mutant literals. Read the retained LIMIT price policy before fixtures: a moved quote cannot raise the request limit; keep true out-of-cap and out-of-band refusals, exact mutation IDs and call-phase kills. Do not change correct product tools to satisfy the old quote oracle. A real Ledger payload is dict[str, object]; narrow observed UID to int before sorting while retaining exact kernel peer and reason assertions.

The quiesce failure occurred at bootstrap second funding clock projection before the subject. Existing flags cannot distinguish invalidation, no sample, age or step; serialize only immutable already-held failed-frame snapshot/estimate/bracket inputs after the error. Never recapture the clock or infer a cause from selection_stable=false alone. Public decoder memoization would retain all distinct transitions during unbounded recovery replay; inspect actual retention before adopting a job cache.

- Strict native fixture projection (2026-11-26): fullPGc15c caught model_dump recursively converting DispatchKey/InstrumentKey to dicts before strict OrderRequest Python validation. Mypy GREEN does not prove runtime constructor validity. Use shallow dict(model) to keep original typed fields, change the one intended price, then run the original strict constructor. Preserve the real guard failure and every cap/limit assertion.

### Incremental historical target decoding (2026-11-26)

Measured current1003 native original: persisted STOP was ACCEPTED, but original5s verification expired. Existing inner monitor found recordOutcome956.899ms, with two check_system_origin calls463.495ms/CPU355.816 and nested origin_history299.045ms/CPU236.381. BEGIN/COMMIT control was0.846ms, cover codec5.793ms; neither supports a disk or cover bottleneck claim. Source shows repeated historical Saved rebuilding inside the SAME SYSTEM Writer job. Re-read/prove every actual audit row, delta and digest, then reuse ONLY strict-decoded identical TARGET bytes through the existing owned per-job financial scope. Prefix intermediates are never decoded/cached; full replay has both original trust marks absent and adds no entries. Existing older same-job entries are not consulted in full replay and clear at original finally. Public decode_transition, real mutable facts/currentness, FULL/retirement, read budget and5s/6s remain intact. No global cache, new context, cap or refusal. All83 nested classes/374 fields were audited frozen with tuple-only stored containers. Do not infer isolated decoder time, saved299ms, retained-key census, speed gain or phase cure: those are unproved until changed-source original runtime with load.

### A real Vault backup is an owned fixture resource (2026-11-26)

Actual keyed-native e996 cleanup refused the regular-file nlink predicate. One original-kernel-lease readonly observation proved two complete private FileVault backup/current inode groups, each nlink2 with both names inside the literal fixture vault (136B/537B); the size and2s deadline were not the observed failure. Keep real FileVault backup behavior and generic Root external-link isolation. Retire only the fresh fixture vault through its held parent directory FD after every existing ciphertext/header/log/journal canary scan and all real IO/key owners close, inside original Role180. Do not delete before the oracle, weaken global nlink checks, extend deadlines or turn a cleanup failure into native acceptance. Remaining failed resources still require separate real ownership proof before administrative disposal.

### Match a functional recovery fixture to its subject, keep financial time limits (2026-11-26)

Native fed00 protection failed before Guard: real connection canaries advanced/LIVE yet symbol gate retained MD01 silence3024>3000; published globalNO_TRADE was known, the global-view UNKNOWN was only short-circuit. The exact fixture builds real clear_hold30 while the shared functional30s window begins before production observation/recovery. Use the existing audited pre-Hub functional setting route with nonzero1s for this Guard-horizon control; productiondefault30, all real silence/freshness/current-canary predicates and default-PAPER E2E remain. Never reuse the entire invalidation helper tuple blindly: its gate_write30000 flows through ExecTiming to ProtectionKeys.handoff_ms/max_position_age. The protection selector changes ONLY the data hold; actual5s verification/6s handoff remain. Original failures stay archived; the changed fixture needs real Linux acceptance.

### Remove a discarded own financial parse, preserve real constructors and input decoding (2026-11-26)

Current exact-source003 native measured FinancialRepository.propose279.511ms/CPU203.638ms as an inclusive parent, not isolated encoder time. Root/source audit identified the reached encoder returning _codec_data bytes but separately parsing those SAME own output bytes into a discarded Cut/Policy. Remove only that canceled own-code/DATA runtime fence, retaining canonical/per-value validation, numeric limits, all real constructors, especially the new derive Cut JSON constructor, and strict canonical/lossless external decode. Returning bytes changes no alias/cache authority. Precisely two tests that required self-parse are retired under the existing user baseline; their genuine proxy/golden/distinct-policy assertions remain in existing parity/derive nodes. Same causal node counts genuine once serialization and zero own parse, then actual external strict decode/noncanonical refusal. The old-line mutant must fail that same node. Do not confuse financial_guard's separate decode/encode with the derive return, remove real constructor/per-field checks, or claim279ms saved. Before/after native gain and horizon acceptance remain unproved; fed00 failed before Guard in setup, so Root measures unchanged before and changed after under the same fixture/load.

## Verify remaining work before every phase or resume (2026-11-26)

User P5-REMAINING-BEFORE-ANY-PHASE-20261126 said «حطها بالدروس عشان ماعاد تتكرر وقبل لاتبدا اي مرحلة مستقبلا تتاكدي وش ياقي». Root incorrectly reported default PAPER→durable result→restart/recovery as missing despite GREEN3 archive b48bce5a, and carried obsolete twice-x86/default30/whole-P6 labels into current remaining lists. Full18-row audit used1828 saved receipt JSONs, preserved successful cases inside RED runs and found a real current native protection failure plus original missing E18; evidence gaps remain explicit. Before starting or resuming ANY phase, reconcile its complete exit list with the current source, saved receipts, merged work and later user amendments; record one evidence-linked remaining-work ledger. OPEN text or a new HEAD alone never means unfinished. Before each new test record its precise failed/changed/required-proof reason; reuse unaffected GREEN evidence and report proof uncertainty separately from missing implementation. The canonical ledger is docs/evidence/phase-5/exit-evidence.json; the existing status publisher must verify its18 keys/product pin and evidence hashes before publishing another current summary. No percentage or final completion claim while actual proof remains unresolved.

### Reuse immutable plan fields inside the actual job, keep physical origin checks (2026-11-26)

Current e139 native protection still fails after checkpoint FULL (0558); finite ca733 measured outcome check_system_origin294.754ms and nested history195.931ms, inclusive/nonadditive, not isolated parse savings. Source proves the SAME original plan text reaches four strict field decoders at least three times in one synchronous financial job. Store at most one last exact-text frozen four-field DATA value through existing job ownership; successful original strict construction and pure approval seal check occur on a miss. Retain every outer schema/canonical parse, physical audit/history/hash/Saved/fill/currentness and pre/post-FULL origin join, actual constructors and5s6s deadlines. No permission/currentness/SYSTEM origin authority cache. Same existing delayed-fill node observes real uses/builds and separate jobs without extra operations; old always-build behaviour must fail that node on x86. All original12 helper asserts and original scenario statements remain; changed node originally had0 direct asserts and now adds3 causal assertions. Seal verification moves before two independent record parses on a miss; all checks and accepted values remain. Independent candidate C0 c8075735 CLOSED0; actual carrier association is AST-exact aside import ordering/format. Root actual project Ruff/format GREEN; earlier author mkdir and Ruff atomic-write refusals retained, no ACL change. Native gain/cure and final whole-phase acceptance remain unproved.

### Exact immutable pool reuse and the original read-time failure facts (2026-11-26)

The current b103 native original case remainsRED1/85.34s/74304 despite proven same-job plan reuse; neither total pytest duration nor the old inclusive220ms propose parent isolates pool cost. Reuse only exact already-constructed PaperPoolLedger instances via its class-local subclass-instances policy (10classes/40fields/frozen/tuple-only). Keep actual _ledger construction, new Cut JSON constructor, _numbers, all money/canonical/external validations and subclass revalidation. Never change the global base, FinancialInputs/Cut or a mutable source detach boundary. Same derive node delegates the real cached adapter and proves actual input/result ledger identity; old-policy mutant must fail it. For the current native read refusal, preserve clock identity first and the SAME one monotonic read and deadline/error, while adding bounded notes ONLY on failure with actual read-time values or CLOCK_CHANGED. Capturing a new clock later would not measure the failed read. Existing failure channel carries at most2 fixed-prefix notes of192chars; no new profiler/window/timer/SQL or authority grant. Candidate independent review f825203e CLOSED0; static/external boundaries and honest native before/after remain mandatory, no cure claim.

### Historical source evidence is an artifact link, not a current source pin (2026-11-26)

Root made PG-P5-POOL-READ-FD60BB RED solely by embedding old b103 path/sha rows in the shared Phase5 ledger. Real changed-file Ruff/Mypy/fence stages passed; no product tests ran. The two stale pins were RepoProtection a498→77a3 and filltestb26→4695. Never bump historical hashes to pretend they certify a different source. Preserve the original head-bound association unchanged in canonical CACHE, link it by whole-artifact hash, and link the new source association separately. Shared status docs can reach main before their source PR, so branch-specific per-source hashes must not act as current-main pins. The existing checked Git workflow now rejects that relative path+sha layout before committing a phase ledger; current linked layout and original bad layout received finite metadata-only positive/negative controls. Original RED archive a57715e9 and ownedcleanup remain. This is a docs-only pin repair; repeat no product test because of it.

### Skip only an immediately completed unchanged verified checkpoint (2026-11-26)

Latest original native case fc8 failed at outer _algo_result945 after _act returned, during a new checkpoint sync; same original read captured now445376749982057 >= deadline445376749681681, late300376ns. Numeric expiry is measured; effects/VERIFIED were not captured, so do not assert a native cure. Code protocol permits one narrow elimination: both direct _verify branches of _act return an ephemeral bool only when actual _verify returned VERIFIED after its ORIGINAL completed FULL checkpoint; _algo_result alone skips its immediately repeated post-act checkpoint. Every other branch returnsFalse and keeps checkpoint; errors/cancellation propagate beforeTrue. No mutation/await occurs between that successful return and the removed duplicate. KEEP _protect terminal checkpoint: _place_stop finally changes depth1→0 and full cover bytes include depth. Keep every initial/PREWRITE/newstate/unknown/emergency/replacement/concurrency and separate terminal delivery capture. No stored success/fingerprint/authority cache, new clock, deadline or SQL. Existing genuine recorder node keeps223 original asserts and adds1 actual four-state ordering assertion; old unconditional caller must fail it. Independent same-review4f31efb2 closed0;126 old await-call expressions/all8callers held. Native original case remains the acceptance subject; no assumed savings.

### Recheck SIM admission and resume the original durable decision boundary (2026-11-26)

The original E18 Tool contract was absent, not satisfied by brain.sock. One integrated source review found six concrete defects in its first private implementation: stale SIM admission after an awaited input read, stale partial-fill protection, a crash gap between persisted PARSED FINAL and its append-only decision record, failed retirement masking writer closure, unsupported SIM intents escaping as EOF, and unresolved cover never retried after transient working-algos read failure. Same-author v3/v4 repairs and same-review4ac213fa close all six SOURCE findings; runtime acceptance is still unproved. Recheck actual admission after awaits, protect each real cumulative fill, recover from the actual durable producer record, retire on physical writer closure, return structured refusals, and reuse the original ProtectionDesk tick/deadline for unresolved cover. Never mint AI authority from caller input, alias AI to MANUAL, alias SIM to PAPER, renew protection deadlines or substitute source review for runtime proof.

### Encode the actual mutable cover freshly without parsing our own output again (2026-11-26)

Original178 native protection still failed at the required final depth0 FULL/read_items deadline, late43564030ns; archive00544295. Existing old003 measured one same-AST cover_bytes call5.282557ms (not terminal count/cost or43ms saved). Source chronology reaches own serialization/strict-parse/redump before the physical failed read. Remove only this discarded self-roundtrip: serialize the actual mutable Cover freshly on every call, preserving kind and canonical bytes and all image/currentness comparisons. Never cache mutable cover or remove terminal depth0 FULL. The Store still strictly decodes complete external image/canonical/money/fill/Saved joins before FULL; recovery decode_cover retains its original incoming strict parse, canonical/origin/fills/horizon checks. Same recorder preserves224 existing assertions including real four-state/prewrite/write sequence, adds actual canonical-byte comparison and zero own-parse count; restore-old-block mutant must fail. Independent same-source reviewffb3eb4a CLOSED0. No native cure or performance gain without the actual original-case result.

### Use real fixture constructors and the existing neutral version base (2026-11-26)

The first official E18 pre-gate on ab1 stopped before product runtime:10 Mypy errors across5 files and3 unpinned new LIVE oracle constants, archive4bcc1a2f. Correct only these inputs in one six-file batch: append-only DecisionRecordV2 uses existing version-neutral JournalRecord, keeping all legacy BrainRecord Literal1 schemas and bytes; actual frozen GuardFacts fixtures use dataclasses.replace; malformed external intent is constructed as raw JSON rather than duplicate typed call arguments; post-await properties and cover status are freshly read rather than statically narrowed earlier state; actual SystemClock contract is narrowed explicitly. New expected LIVE code is pinned as its exact wire literal. Automatic approval review refused deleting the exhaustive origin membership check for risk of unauthorized origin; that deletion never executed, and the safer object-typed helper preserves its exact original predicate. Host Ruff/format pass does not prove strict Mypy or runtime acceptance; the normal coherent full pre-gate remains required. A git diff against a newer commit can call old-index untracked new files deleted: compare actual bytes before reporting another writer or adding those paths to a repair.

### E18 fixture chronology and execution contracts (2026-11-26)
Actual Linux29PASS6FAIL/c42ca857 and first-return43e50b6f show fixture GTD300 violates original minimum600, omitted liquidation status rejects an approved entry, and constructing OutputCheck after a real-clock result yields STALE_RESPONSE. Use originalGTD900 and status from the actual retained verdict; construct checker before the controlled response. Existing six failed cases are the regression controls; retain all104 assertions/real deadlines/product validators.

### Reuse own SYSTEM origin DATA after the confirmed FULL (2026-11-26)
Native0996 stillfailed at finalFULL (857fd881, readlate1010611ns). Unlike own economic/checkpoint paths, SYSTEM repeated the pre-FULL protection-origin join during post-FULL consume. Reuse only through existing_Known after actualFULL and existing sameWriter/data_version guard, bind actual physical payload separately from synthetic checkpoint DATA, fresh-check currentparent/fingerprint, pop in finally; keep all physical audit/Risk/money/Saved/recovery/deadline work. Same original node preserves15 assertions plus3 causal controls; no gain/cure claim before native result. Historical file fingerprints belong inside immutable CACHE evidence: even a direct archived-snapshot SHA in shared JSON triggers the format-free stale-pin check; link the whole decision artifact instead.

### E18 Core UID proof must execute Root-sealed inputs (2026-11-26)
The original source review found actual Core1001 cannot traverse tester1000-owned0700 native parts, and privileged execution depended on tester-writable source/cached venv. Preserve part0700 and permanently drop Core UID/GID before importing application code. The original runner now seals current source and exactly19 hash-verified offline dependencies under Root custody before tester execution; use the same fixed endpoint namespace and original lifetime/cleanup. The preparation must accept the existing native24000/45600 budget without extending it, and only the exact E18 node/file/ancestor selects this work. Same independent review eae9caaa closes source findings; host static checks do not establish actual UID/DAC/runtime acceptance.

### Present a measured deadline decision promptly (2026-11-26)
Original test3 case1444 failed at the final pre-FULL origin read68.244502ms after its5s deadline; in-memory VERIFIED4.652902570s did not prove durable completion. Repeated incremental optimizations had not closed the acceptance case. Once the original failed read and configured bound are established, explain the timing constraint and a configurable-deadline option to the user promptly, retaining measured costs and real safety. User explicitly chose10s; apply only the existing protection verification setting from the original first fill, with no timer renewal or unrelated timeout changes. Old5s RED results stay historical, not new10s passes.

### Carry SIM liquidation metadata from its actual Core snapshot (2026-11-26)
Linux1444 had40PASS4FAIL/ae248217: the price-only facade discarded actual liquidation_status, so the original protection planner correctly refused unknown liquidation and closed the simulated position. Preserve the original Core liquidation_result status and price together for one explicitly requested instrument; faults/flat/unknown/multi stay unknown. Resting maker fills require strict price crossing by the real instrument tick; equal-price test frames prove no fill. Existing assertions/algorithms/independent deadlines remain, same-reviewd7ead169 sourceclosed0; runtime acceptance pending.

### Keep a SafeBox manifest with a comment-only source change (2026-11-26)
PG-C245 was RED only because two changed backstop docstrings changed file bytes without updating the mandatory manifest row; Ruff/Mypy/fences passed and no product test ran. Source runtime/5s SafeBox constants are unchanged. Update only that exact FILE row; frozen test kinds and other hashes stay. Existing checked-commit workflow now checks changed SafeBox source and changed manifest rows directly against staged bytes before committing, including comment-only changes, so this cheap failure is caught before the whole pre-gate. Original stale row is the actual negative control; the fixed row passes the same guard in this commit.

### Recognize the actual reducing child of a whole-position SIM stop (2026-11-26)
The remaining30a SIM failure had an actual closed position but reduced_quantity0 versus filled_quantity0.006. A whole-position conditional is a stored ALGO with quantityNone/reduce_onlyFalse by the validated AlgoRequest contract; its genuine triggered child reduces with the same clientID. Include that existing stored form in the original owned-reducing filter, preserving trade/scope/instrument/client joins and original on_fills side/book/dedup/quantity guards. Original test is byte-held; source-review3f956991 closed0, runtime recheck pending. Native PAPER original case now actually GREEN with user-approved10s (3221e84e); previous5s RED receipts stay historical.

### Preserve courier cleanup and read the real enum export (2026-11-26)
Actual30a E18 batch453PASS16FAIL: fifteen router transport fixtures omitted the new opaque E18 producer boundary; keep the real UID test as actual wheel/materialization proof and update only mock transport data/expectations. The original snapshot-first upload also left no verified cleanup code when its first upload failed: send the Root courier first; its own failure may only unlink the checked Root input leaf and rmdir its checked empty owned run via held FDs, never execute uploaded data. Keep all original failure IDs/floors/secret/target checks. The SIM follow-up pre-gate caught one invented import name: DispatchRecord.kind uses exchange_models.OrderKind, imported as the existing local alias; source logic unchanged. Use actual enum definitions and the normal strict Mypy boundary, with its canonical writable temporary cache (the default cache causes a known compiled-tool ACL error). Current three-file Ruff/Mypy and independent reviews pass; runtime still required.

### Keep checksum text UTF8 and name decision jobs without order verbs (2026-11-26)
Actual18b tool-selected B had2159PASS2FAIL1native-onlySKIP; all E18 functional and15 router transport regressions passed. ENC3 found ASCII text I/O for a generated64hex checksum: use UTF8 on both ends, preserving emitted bytes and exact hex/payload hash checks. SCOPE-TRADE matched the unused submit_order_decision helper even though it only queues a FINAL/DECISION BrainJob; rename it submit_decision_job with no old callers and an unchanged body, never widen the exchange-operation allowlist. Same independent review43204294 and strictMypy3 pass. Recheck the actual two failed architecture nodes and reuse unchanged functional evidence. A615PASS1native-onlySKIP is retained, not a native latency pass.
