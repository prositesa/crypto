
### 4.8 The trusted surface: the safe-box page and his acts

**sbweb.**
- A stdlib http.server with ssl, running as uid 1012, on 172.31.2.2:844. The root supervisor binds the port and passes it as an fd.
- TLS leaf from the private CA; the CA key lives in sbox.
- Frozen static assets: plain Arabic HTML, no framework, the light console style of LX AMENDMENT 2.
- It forwards structured requests to sbox over a local socket. sbox decides and records.

**Pairing.**
- Started from the portal or the FN34 wizard with `pair.request`. sbox e-mails him an 8-character one-time code (TTL 600 s; 5 failures give a 15-minute lockout).
- He types the code on the page from his phone. The page then sets an HttpOnly, Secure, SameSite=Strict device cookie for 180 days.
- Fallback: a code shown by the root wrapper `trader-safebox pair` at /container/shell trader-sbox.

**Every state-changing request** is a POST that needs all of these:
- a paired device;
- a source address in {10.77.0.2, 192.168.0.100};
- Origin equal to the page origin;
- a CSRF token;
- frame-ancestors 'none'.

E-mailed approvals also carry a code: base32(HMAC-SHA256(K_appr, approval_id || sha256(canonical content)))[:20]. Codes are single use and expire after 24 h, or 72 h for a safe-box release. Nothing changes on GET, so link previews cannot act.

**What he can do there:**
- Edit and Save his numbers: ceilings, liquidity limits, slippage caps, the backstop switch, SI policy limits and the reference capital. The behaviour is row :170's: old and new values, one confirmation, applies at once in both directions, receipt e-mail. The portal page shows the numbers and links here.
- Approve or reject a charter core-rule change (row :170).
- GO LIVE, with one press. sbox computes the 8 facts from its own reads (exchange, masked account, reconciled balance, his ceilings, withdrawal permission, ...).
- START a venue, or ALL, after HIS STOP or after a human-only stop. This covers resuming after the total-loss stop, a liquidation, the withdrawal lock, ENGINE_FAULT or a key change. STOP works from everywhere.
- Open a manual session (60 min, renewable).
- Connect or renew exchange keys: the MV22 wizard, sealed intake, and a full read-only check before the atomic swap. Key material never touches portal code, which closes MV T-MV-03.
- Approve or reject a safe-box release: summary, computed facts, diff, and the two reviewers' verdicts.
- Unfreeze SI.
- Activate a non-parent release (typed).
- Manage paired devices.
- Always available, with one confirmation: STOP LIVE, STOP per venue, roll back to the parent release, freeze SI.

**His one-time acts** (all in the kit or the wizard):
- the trader-sbox and trader-workshop RouterOS blocks;
- moving TRADER_VAULT_KEY into the trader-sbox env;
- one WireGuard filter line, 10.77.0.2 to 172.31.2.2 tcp/844;
- the relay policy route for 172.31.2.2, if the relay is used;
- pairing his phone;
- trusting the sbgk and bench public keys in the first-run wizard (a TOFU step shown with fingerprints);
- one sign-in per coding CLI he wants (at least one).

**His involvement budget.** The pipeline is held to these limits, and the page shows them:
- safe-box approvals: at most 2 a month, at most 1 pending;
- ceiling proposals: at most 1 a week;
- charter core-rule proposals: at most 1 a week;
- core deployment e-mails: at most 1 per 48 h, needing no action.

### 4.9 Change classes, the classifier and the tripwires

**Classes.** The highest class wins. Unknown means CORE, and a new top-level package means SAFE_BOX.

| Class | What | Path |
|---|---|---|
| LOCKED | refused even with his approval: a successor that adds a deny-listed endpoint, a new host or a non-443 port to the allow-list; loosens a ceiling default or a technical maximum; removes or changes a frozen test; adds agent-configuration files; adds bidi or zero-width control characters, symlinks, .pth, sitecustomize, entry points or binaries outside the hashed manifests | possible only through the lead at the root shell, after a new decision in chat |
| SAFE_BOX | any byte of src/trader_safebox/**, tests/safebox/**, tests/invariants/**, deps/locks/safebox.lock and its manifest rows; any package a safe-box module would import; the AR-SB contracts; the runner attest module's frozen tests | everything CORE gets, plus 2 reviewers from 2 vendors other than the author's, plus his approval. Installed by the trader-sbox supervisor (4.13) |
| IMAGE | deploy/router/** (supervisors, entrypoints, trader-release, seccomp, uid tables, the RouterOS kit) | never deployed by the pipeline. Queued for the lead, who builds the image on the laptop; he imports it (the router has no OCI build) |
| CORE | reverse import reach meets CORE_PREFIXES; any migration (expand-only); any PERMISSION_WIDENING (a new SCOPE-NET, URL, PROC or CRED grant, or a widened contract or peer-matrix row); any conftest change | full suite in both legs, frozen suites, the core property files at the gate profile, mutation, one independent reviewer (two on TEST_WEAKENING or SEAM), shadow (72 h replay plus at least 2 h live), canary, 7-day watch |
| CORE_PROCESS | loaded in the core process (the runtime load set), outside CORE | full suite leg B, frozen suites, reviewer, shadow (24 h replay plus 30 min live), 48 h watch |
| SERVICE | other processes: portal, scout, lab, tape, the brain runners (except attest), notify text | targeted tests, then full leg B, reviewer, 24 h watch |
| LIGHT | docs, display text, test-only ADDITIONS, new strategy plugins (lab sandbox; they trade only after the learning gates) | targeted tests, reviewer, 24 h watch; covered by the nightly full run |

**CORE_PREFIXES v1** (data in trader_safebox/si/data/paths.toml):
- trader.risk, trader.execution, trader.recon, trader.store;
- trader.sys.control, trader.sys.service, trader.sys.venues;
- the trader.intel trigger and fast paths;
- trader.adapters.*: trade_*, recon_reads, user_stream, sbox_client;
- trader.admin.api (the authority verbs);
- trader.learn.adapt, trader.learn.promote;
- trader.si;
- trader_harness attest;
- trader_domain: risk_*, exec_*, venue_core, venue_ports, venue_models, recon_model, user_events, admin_wire, guard_wire, risk_ceilings, two_leg, venue_routing, release_model, resume_model, and the plan, arming and authority schemas;
- the portal's authority surfaces (trader_dash security, devices, manual submit).

**Flags.** Each flag raises the class or adds a requirement. Every flag is recorded and appears in the reviewer's facts.

| Flag | Raised by |
|---|---|
| DEP | a new or upgraded package |
| TEST_WEAKENING | a deleted test function; fewer asserts; a new skip or xfail; a lower Hypothesis budget; a removed mutation; a conftest change |
| PERMISSION_WIDENING | see CORE above |
| MIGRATION | any migration |
| SEAM | changes to the P4/P5 interface files |
| INJECTION_SUSPECT | added lines addressed to an AI |
| ENV_DETECTION | `"pytest" in sys.modules`, PYTEST_* or shadow checks outside the one sanctioned flag |
| REACH_AROUND | outside granted modules: setattr on modules; writes to sys.modules or builtins; importlib.reload; ctypes; gc.get_objects; frame or code-object writes; eval, exec or compile; pickle or marshal loads; subprocess, os.system or socket |
| TIME_BOMB | datetime comparisons against literals |
| SIZE | more than 800 changed lines or 40 files (CORE: more than 400 lines; SAFE_BOX: more than 200 lines). Such a change must be split |

**Who classifies.** The classifier runs ONLY on the final bundle bytes. sbgk runs it authoritatively before any token; the bench runs it early. The class the proposal claims is advisory only, and an under-claim is recorded against the proposer.

**Tripwires.** These are frozen tests in tests/safebox, run on every candidate.

| Id | Rule |
|---|---|
| TW1 MANIFEST | every safe-box path matches its sha256; in every program bundle the safe-box files are ABSENT |
| TW2 CLOSURE | the trader_safebox import closure is exactly {itself, the stdlib allow-list, cryptography, websockets}. sbox also refuses to start if sys.modules holds anything else |
| TW3 CONTRACTS | AR-SB-01: trader_safebox imports no trader*. AR-SB-02: no trader* module imports trader_safebox (the temporary grant TMP-SB-L6 is pinned and removed in SI9). AR-SB-03: outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault |
| TW4 WHEEL | the main wheel contains no trader_safebox/, no .pth, no sitecustomize or usercustomize, and no binary outside the lock |
| TW5 REACH-AROUND | scan for the REACH_AROUND list outside granted modules |
| TW6 ENV-DETECTION | scan for the ENV_DETECTION patterns |
| TW7 GRANTS | any new SCOPE-NET, URL, PROC or CRED grant forces at least CORE and adds an e-mail line |
| TW8 RATCHET | the collected test count may not fall by more than the justified deletions. Deleted or loosened assertions in CORE property files, mutation-registry tests or frozen suites follow the TEST_WEAKENING rule |
| TW9 INJECTION | scan of added comments, docstrings, strings and test names, with English and Arabic phrase sets |
| TW10 WORKSHOP | a job clone holds no safe-box path unless the job is SAFE_BOX. The instruction files in a clone are generated by the workshop supervisor; repository copies of them are LOCKED |
| TW11 TRUSTED JUDGE | the frozen suites and the bench always come from the ACTIVE safe-box release, never from the candidate tree |

### 4.10 The pipeline, end to end

**F1 OBSERVE** (hourly; no AI cost). sictl builds the FAILURE DIGEST and the detector tickets from records only. Sources:
- exception signatures: type, module:function, normalized message hash, counts;
- RISK, NTC and EXCH code rates; guard refusals; backstop firings;
- P10 missed opportunities by MissReason;
- fire-to-wire and loop-lag percentiles;
- brain call failures; data gaps; nightly flakes; rollbacks;
- disk and memory alarms; lab findings.

Raw text is fenced and capped at 300 characters.

**F2 PROPOSE** (daily, in the hour with the lowest measured opportunity rate). Also triggered by a new signature seen 20 times in an hour, by a guard inconsistency or by a rollback.
- An ENGINEERING episode follows the brain discussion protocol: 2 rounds plus the moderator, at most 2 proposals per brain.
- Output: SIProposal v1 (4.10.1).
- Once a day the top 5 new proposals get one structured critique round from two other brains.

**F3 VALIDATE AND PRE-REGISTER** (deterministic, sictl):
- the schema;
- every EvidenceRef resolves and recomputes within 1% of the claimed value;
- the metric is in the catalogue;
- MEASURABILITY:
  - n = 12.4 σ²/mde² per arm for two-sample tests, or 6.2 σ_d²/mde² paired (one-sided α 0.05, power 0.8);
  - σ and the event rate λ come from the last 30 days;
  - a proposal needing more than 30 days is REJECTED_UNMEASURABLE, with the computed n shown;
- duplicates are merged; a plan hash rolled back within 30 days is in COOLDOWN;
- ceiling and charter changes are routed to the e-mail proposal path;
- new outside hosts give NEEDS_ROUTER_ACT, with a ready RouterOS block e-mailed to him;
- the gain spec and the expected_decision_diff are hashed into the row BEFORE any build and never change afterwards.

**F4 BUILD** (workshop; one job at a time by default).
- Job clone: the bench runs `git clone --shared` from /data/si/repo.git at the active release's commit. The checkout is sparse and leaves out safe-box paths unless the job is SAFE_BOX.
- Git runs only as the bench, hardened: GIT_CONFIG_NOSYSTEM=1, HOME=/nonexistent, core.hooksPath=/dev/null, no fsmonitor, no filters, protocol.allow=never.
- The bench writes TASK.md by code from the validated fields, and EVIDENCE.untrusted.txt, fenced.
- The workshop supervisor starts coder@<vendor> with the safe-box launch profile:
  - the working directory is the clone; edit tools work only inside it;
  - the one extra command is `si-bench`;
  - off: web tools, MCP, hooks, project settings, git, package installs;
  - limits: 60 min per session, a turn cap, at most 3 attempts per proposal.
- `si-bench test <selector>` runs tests as a testrun uid on a snapshot copy and returns compact, redacted results.
- `si-bench dep <name>==<ver>` starts the package path (4.15).

**F5 COMMIT AND CLASSIFY.** When the coder exits, the bench (never the coder):
- copies the tree into its own scratch clone, so there is no time-of-check gap;
- refuses symlinks, hooks and files over 1 MiB;
- commits with the trailers SI-Proposal, SI-Job, SI-Tier and SI-Coder;
- runs the classifier, the tripwires and the ratchet.

**F6 TEST** (4.11): J1 static, J2 selected, J3 full, J4 core suites.

**F7 REVIEW** (4.14).
- sictl asks core for a CODE_REVIEW call to a runner whose MODEL vendor differs from the author's. The local model never reviews.
- The input:
  - the proposal;
  - the diff, fenced (at most 1,500 changed lines; a larger change is split);
  - the cumulative diff of the touched files since the last human baseline;
  - the deterministic diff facts;
  - the test and mutation results, the class and the flags;
  - the fixed adversarial checklist.
- The output is strict JSON: verdict APPROVE or REJECT; findings with file, line, severity and category; static_hits_cleared, each with a reason.
- Any HIGH finding, any uncleared flag or a parse error means REJECT.
- At most 2 revisions are allowed; then the proposal closes.
- The runner attests the verdict to sbox.

**F8 SHADOW** (4.12).

**F9 CERTIFY.**
- The bench builds the bundle reproducibly: the L10 format, SOURCE_DATE_EPOCH, wheels from the mirror. CORE bundles are built twice and the sha256 values must match.
- It signs the SI-CERT: {bundle_sha256, base_release, commit, class, flags, test counts and durations, frozen-suite results, mutation kill rates, ratchet, review attest ids, shadow verdict}.
- Output goes to /data/si-out/<sib>/.

**F10 TOKEN.** sbgk:
- re-classifies the bundle bytes and checks the cert signature;
- checks the review attestations in sbox's ledger: vendor ≠ author vendor, APPROVE, matching diff hash;
- checks the policy (cadence, freeze, latches, one canary at a time) and TW1-TW11;
- then signs an activation token {bundle_sha256, stage}: CANARY for CORE, otherwise FULL.

A SAFE_BOX bundle opens his approval instead (4.13).

**F11 ACTIVATE** (4.13). **F12 CANARY** (CORE). **F13 WATCH, GAIN, ROLLBACK.**

**F14 REPORT AND MERGE.**
- E-mails go out (4.17).
- The repository's main is fast-forwarded to the kept release.
- Pending jobs are rebased and re-judged.
- Every record carries release_id, so learning partitions its statistics by release.

**4.10.1 SIProposal v1.** Closed enums, decimal strings, one repair call at most. Fields:

| Field | Content |
|---|---|
| v | 1 |
| id | sip_ + 26 Crockford base32 |
| created_utc_ns | creation time |
| proposer | {provider, model, cli_version, discussion_id} |
| source | DETECTOR_TICKET, BRAIN_REVIEW, LAB_CANDIDATE, COUNCIL or HUMAN_LEAD |
| kind | FIX_FAILURE, SPEED, EXEC_QUALITY, RISK_LOGIC, RECON, PROTECTION, PERSISTENCE, DATA_SOURCE, TOOL, FEATURE, STRATEGY_CODE, BRAIN_PROMPT, PORTAL, DEPENDENCY, REFACTOR, TEST_ONLY or SAFE_BOX |
| title_ar, title_en | at most 80 characters each |
| problem | statement (at most 600 characters) and evidence[]. Each evidence item is an EvidenceRef: kind (LOG_SIGNATURE, METRIC_SERIES, TRADE_SET, DECISION_SET, MISSED_SET, LAB_TRIAL, INCIDENT, TEST_RESULT, RELEASE, TAPE_STAT or KNOWLEDGE_CARD), ref_id, window_utc, claimed_value, unit, quote_sha256 |
| plan | summary (at most 1,200), non_goals (at most 400), areas[], venues[], new_dependencies[], new_egress_hosts[], migration (NONE or EXPAND_ONLY), est_changed_lines, and expected_decision_diff (REQUIRED for RISK_LOGIC, EXEC_QUALITY, PROTECTION and RECON) |
| gain | primary {metric_id, direction, mde, horizon_events, horizon_days_max, test (MSPRT, BOOTSTRAP_LCB, HL_CI, BINOMIAL or POISSON_RATIO)}, guardrails[], alpha "0.05" |
| class_claimed | advisory |
| risk_note | at most 600 characters |
| cost_estimate | {sessions, build_minutes} |
| taint | per text field: SYSTEM, BRAIN or EXTERNAL, computed by code |
| prereg_sha256 | computed at F3 |

**Metric catalogue v1** (safe-box data, closed list):
- EXEC.ENTRY_SLIPPAGE_BPS, EXEC.FILL_RATIO, EXEC.ORDER_RTT_P99_MS, EXEC.REJECT_RATE;
- PROT.UNPROTECTED_SECONDS (hard guard);
- RECON.MISMATCH_COUNT (hard guard);
- RISK.DECIDE_P99_MS, RISK.UNEXPECTED_DECISION_DIFF (hard guard);
- CORE.LOOP_LAG_P99_MS, CORE.FIRE_TO_WIRE_P99_MS, CORE.EXCEPTIONS_PER_DAY{signature}, CORE.RSS_MB;
- DATA.STREAM_GAP_S_PER_DAY;
- BRAIN.SCHEMA_FAIL_RATE, BRAIN.BRIER_SKILL;
- STRAT.NET_R_PER_TRADE;
- OPP.CATCH_RATE, OPP.MISSED_RATE{reason};
- NOTIFY.DELIVERY_FAIL;
- PORTAL.SSE_LAG_P95_MS;
- SYS.CPU_PCT{service}, SYS.DISK_GROWTH_GB_DAY;
- LAB.TRIALS_PER_DAY;
- GUARD.REFUSALS (hard guard).

**Per-class matrix:**

| Class | J1 static | J2 selected | J3 full | J4 core suites | Review | Shadow | Canary | Watch | His act |
|---|---|---|---|---|---|---|---|---|---|
| LIGHT | yes | yes | nightly | no | 1 | no | no | 24 h | no |
| SERVICE | yes | yes | leg B | frozen only | 1 | no (replay if core loads it) | no | 24 h | no |
| CORE_PROCESS | yes | yes | leg B | frozen | 1 | 24 h replay plus 30 min live | no | 48 h | no |
| CORE | yes | yes | legs A and B | frozen, gate-profile properties, mutation | 1 (2 on TEST_WEAKENING or SEAM) | 72 h replay plus at least 2 h live | yes | 7 days | no; e-mail after |
| SAFE_BOX | yes | yes | legs A and B | all, plus 100% of diff mutants | 2, from two vendors | replay where applicable | no | 7 days | approval |

### 4.11 Test selection, sharding and the time on the router

**J1 static:** ruff check, ruff format --check, mypy --strict (warm cache per base release), lint-imports, lock verify, MANIFEST.

**J2 selected** (fail fast; leg B environment: PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC).
- The selection uses an AST graph of the CANDIDATE tree: static imports, package __init__ chains, `-m` targets, import_module literals and data-path literals.
- It picks the test files whose closure meets a changed module, plus changed test files, plus the ALWAYS set. The ALWAYS set is tests/architecture, tests/security, tests/safebox, tests/invariants, tests/unit/scaffold and the 6 dynamic-import files: 4.8% of test functions.
- The FULL suite runs instead when the change touches pyproject, a lock, deps/, any conftest, scripts/linux_gate.py, tests/architecture/rules, or trader_domain clock or canonical_json; deletes a module; or would select more than 60%.
- Selection is only an optimisation, because J3 always runs before a deploy. So the selector is NOT safe-box code.
- A nightly audit records the runtime sys.modules delta per test file. A module missing from the static closure is an edge gap and becomes an automatic selector-fix proposal.

**J3 full** (mandatory before any deploy).
- 4 shards by default, 6 when memory allows. Each shard runs as its own testrun uid with its own basetemp and Hypothesis directory.
- Sharding needs no new dependency: longest-processing-time first over the files, using the last measured durations.
- A failure that passes in a serial re-run is FLAKY. FLAKY blocks CORE when it is in the affected set, and is never retried away.
- The verdict is strict:
  - 0 failed and 0 errors;
  - skips at or below the base, per reason;
  - passed at or above the base minus the declared retirements (a dynamic floor).

**J4 core suites:**
- (a) PROTECTED BASE TESTS. The BASE version of tests/architecture, tests/security, tests/safebox and tests/invariants runs against the candidate. The set that fails must EQUAL the pre-declared set. Only goldens may be declared, never invariants, and each must have a replacement test.
- (b) The core property files at HYPOTHESIS_PROFILE=gate: 500 examples, derandomized.
- (c) Every named mutation of the touched core modules (tests/mutations/catalogue/*.toml) is killed: 100%.
- (d) Diff-scoped AST mutants on the changed core lines (comparison flip, ±1 boundary, negated condition, removed call or guard, rounding mode) are killed at 90% or more. Every survivor is listed for the reviewer.
- The frozen suites run with their own ini and `--confcutdir`, so a candidate conftest is never loaded for them.

**Router time.** On the laptop each leg is one pytest process. The router factor is 5.0-6.3x for CPU-bound work, and up to 9x where asyncio dominates (ESTIMATE).

| Run | Router time |
|---|---|
| Today, one leg, serial (886-890 s on the laptop) | 74-93 min (up to about 133 min at 9x). That exceeds PYTEST_TIMEOUT_S 3600, so sharding is required |
| Today, 4 shards (efficiency 0.85, +1 min setup) | 23-29 min (worst about 40) |
| GO LIVE size (laptop 1,200-1,900 s per leg; ESTIMATE from the plans' increments), 4 shards | 30-59 min (worst about 84) |
| GO LIVE size, 6 shards | 22-44 min |
| J2, median module (31% of test functions) | 9-19 min at GO LIVE |
| J1 with warm caches | 1-3 min |
| Cold mypy --strict (ESTIMATE) | 6-12 min |
| Mutation (about 3.3 s per mutant on the laptop, 20-35 s on the router) | 50-120 mutants on 4 workers: 6-18 min |
| Thorough properties of the affected files (10,000 examples) | 30-95 min |
| Nightly: legs A and B, cold mypy, one seventh of the thorough properties and of the mutation catalogue, the soundness audit | 1.5-3 h |

- End to end (ESTIMATE): LIGHT 1-2 h; SERVICE 3-6 h; CORE_PROCESS 4-10 h; CORE 1-2 days including replay, live shadow and canary.
- One judge lane gives about 10-20 judged trains a day; about 6-12 under trading load.

**Known breakage to fix first (H-SI-08).**
- The nested seeded property run (tests/unit/scaffold/test_hypothesis.py:36, SEEDED_RUN_TIMEOUT_S 600) took 40-88 s on the laptop. On the router that is about 200-555 s.
- Before the router judge is trusted, its timeout must be derived from a measured host factor, or the run split per property file. That is a fix, never a weakening.

### 4.12 Shadow (same data, no orders)

**Core input journal (CIJ).**
- Core appends every normalized event it CONSUMES, in order and with sequence numbers: market events as consumed, plans, armings, brain answers, account snapshots, clock ticks and exchange responses.
- Files live in /data/si-feed and are kept 7 days. They use zstd if compression.zstd exists (U9), otherwise gzip.
- ESTIMATE: 2-6 GB a day (U15).
- The CIJ is a superset of P10's tape; the tape stays as it is.

**SHADOW-R (replay).** In the workshop, two cores replay the window at maximum speed:
- a CONTROL core (the active release, running as shadow-inc);
- a CANDIDATE core (running as shadow-cand).

Each starts from a core.db snapshot (VACUUM INTO). Each uses PaperVenue (P5 E15) with the same fill model (LE9), a ManualClock driven by the journal, recorded brain answers (no new brain calls), a fake signer and no network. ESTIMATE: 4-8x real time, so a 72 h window takes 9-18 h (U-replay).

**SHADOW-L (live tail).** The same two twins consume the live CIJ from the snapshot's sequence number onward.

**The comparator** (safe-box code, run by the bench) aligns decision events by input sequence. It reports:
- EXPECTED diffs (inside the pre-registered expected_decision_diff);
- UNEXPECTED diffs;
- SAFETY diffs, which are:
  - the candidate approves what the control rejected for a limit, ceiling, authority or gate code (UNEXPECTED_LOOSEN);
  - a reduction is blocked;
  - paper protection is late or missing;
  - a reduce-only order grows a position;
  - an approval that the guard's own rules (GR-1 run on the twin's view) would refuse;
- CPU per event, RSS and exception signatures.

**PASS** needs ALL of the following:
- zero SAFETY diffs;
- unexpected diffs at most 1% of decision points;
- IDENTITY kinds (refactor, speed, crash fix): byte-equal canonical outputs outside the declared fields, with CPU and RSS at most 1.10x;
- BEHAVIOUR kinds: CPU and RSS at most 1.25x, and the primary metric non-inferior (the CS lower bound of the paired difference at least minus the margin);
- no new exception signature;
- EXERCISE: every changed function ran at least 20 times (CORE) or at least once (other classes), counted with sys.monitoring. Otherwise the window extends to 72 h and then ends as NOT_EXERCISED: parked, never a pass;
- CALIBRATION: if the control twin diverges from the live record at more than 1% of decision points, the harness is wrong and the result is INCONCLUSIVE, never a pass.

### 4.13 Activation, canary, watch and rollback

**Program releases** (trader-release, image code, in trader-vps):
- **Install.** si-install checks the bundle hashes, the SI-CERT signature (bench key), the sbgk token, that the bundle contains NO safe-box file, the ABI and image_min. It then builds the venv offline and runs the self-check.
- **Restart set.** Only the services whose entry-point closure contains a changed module restart. Every service starts from realpath(/data/releases/current) at ITS OWN start (hand-off H-SI-02), so a running process never lazily loads a newer release.
- **CORE activation** follows P17 FN31, with these preconditions:
  - UPDATE_HOLD;
  - no SENT or UNKNOWN order (wait up to 120 s, otherwise retry at the next slot);
  - every position VERIFIED;
  - the snapshot COMPLETE;
  - 10 GiB free.
- sbox is never restarted by a program release. Its kept-alive write connections, the vault and the guard stay up.
- P5 E13 S0-S11 runs, protection first. The stop-to-S11 target is under 120 s, so armings survive (FN25 S13).
- **G8 refinement for SI releases** (proposed by report 4 as Q-B4; taken). Entries resume after G1-G7, about 3-5 min, already scoped by the canary. G8 (10 min) becomes a watch with automatic rollback instead of an entry block.
- **Migrations** are expand-only. A contracting step is CORE class and comes at least 7 days after the expand release.

**Canary** (CORE only; enforced by sbox through G16; started by the sbgk CANARY token):
- **Venue:** the one whose code paths changed. Otherwise the ACTIVE venue with the most fills in 7 days that is not in a stop state, rotating.
- **Limits:** see G16. On the other venues, entries are paused while protection and exits continue (Q7).
- **PASS** is decided by sbox from its own records and needs ALL of the following:
  - at least 1 h;
  - at least 3 complete lifecycles, each with an exchange stop verified within protect.verify_deadline_ms;
  - the counters for the change's kind: EXEC_QUALITY at least 10 fills; RISK_LOGIC at least 50 decisions, live or replayed in the same window; RECON at least 12 cycles; PROTECTION at least 10 placements;
  - zero categorical refusals, zero backstop firings and zero HUMAN-only trips;
  - a venue 4xx rate of at most 2%;
  - a healthy core heartbeat.
- **No lifecycle within 2 h:** a DRILL lifecycle at the venue minimum under an attested brain DRILL consent. If the brains decline, the canary waits up to 24 h, then rolls back as UNPROVEN and the change is re-queued.
- **On PASS:** sbgk issues PROMOTE, the guard lifts G16 with no restart, the core-deployment e-mail is sent, and probation starts.

**Rollback triggers.** The first trigger that matches acts.

| Id | Trigger | Evaluator |
|---|---|---|
| H1 | an activation gate G1-G8 fails | trader-release |
| H2 | an unexpected exit of a changed service in its watch window (one is enough) | trader-release |
| H3 | a crash loop (3 in 10 min); a stale core.alive | trader-release |
| S1 | a categorical guard refusal; a backstop firing; an unprotected position for more than 10 s; a liquidation; a difference between sbox's view and core's recon report | sbox |
| S2 | CALC_FAILURE, ENGINE_FAULT, D2 unexplained or D14 DURABILITY_VIOLATION; 3 or more UNKNOWN in 1 h; recon not clean 10 min after activation | sictl reading core status; sbox for D2 |
| P1 | loop lag p99 above max(1.5x baseline, 50 ms) for 15 min | sictl |
| P2 | fire-to-wire p99 above 1.25x baseline over at least 200 fires | sictl |
| P3 | RSS above 1.3x baseline, or memory.events high growing | sictl |
| P4 | CPU above 1.5x baseline for 30 min | sictl |
| P5 | REST weight above 1.3x baseline for 15 min, or any 418 or 429 | sictl |
| P6 | WebSocket reconnects above 3x baseline | sictl |
| P7 | the error-signature rate above 3x its 7-day baseline | sictl |
| P8 | slippage against the model worse by more than 3 bps over at least 50 fills, or above 1.5x the cost model over at least 20 fills | sictl |
| P9 | the primary metric significantly worse (one-sided α 0.05; mSPRT for trading outcomes over at least 30 trades) | sictl |
| P10 | a guardrail beyond its tolerance | sictl |
| P11 | NO_GAIN at the pre-registered horizon. CORE: rollback. Other classes: kept and marked | sictl |
| R1 | IDENTITY class: live decisions differ from the shadow-incumbent twin, which keeps running through the watch | sictl |
| R2 | the nightly run is RED in the changed area | sictl |
| R3 | his one tap | the safe-box page, the e-mail link or the portal |

**Watch windows:** CORE 7 days, then probation for 14 days or the pre-registered n; CORE_PROCESS 48 h; SERVICE 24 h; LIGHT 24 h.

**Rollback mechanics:**
1. Switch at once to the parent release, which is already built (FN31).
2. Rebuild "HEAD minus the bad change" by revert, re-judged on the fast path.
3. Re-deploy the innocent later changes.

- The rolled-back plan hash is quarantined for 30 days. Three rollbacks of one lineage park it.
- A rollback across a schema the parent does not support goes to STUCK_SAFE (the existing URGENT path).
- sbgk always grants rollback.token, so a one-tap rollback needs no review.

**Safe-box releases:**
1. The bench builds the bundle. sbgk inspects it AS DATA: the allow-list diff, the ceiling-default diff, the frozen-test hashes, the changed files and lines, and new wheels. sbgk refuses LOCKED successors outright.
2. sbox opens an approval and e-mails him a card computed by the safe box. AI text is labelled "ملخص كتبه مراجع آلي، قد يخطئ".
3. When he approves on the safe-box page, sbox signs an install token over the bundle sha256 with the Ed25519 approval key in the vault.
4. The trader-sbox supervisor (root, image code):
   - verifies the token and unpacks into /data/sb/releases/<sv>;
   - builds the venv offline;
   - runs `trader_safebox.selftest` (KAT vectors, allow-list and ceiling pins, the closure);
   - flips current and restarts sbox, sbgk and sbweb;
   - rolls back to the previous slot by itself if the start health check fails.
5. The frozen safe-box suites have already run against the new code in the bench, from the CURRENT release's copy.

A safe-box release restarts sbox, so it is scheduled under UPDATE_HOLD like a CORE activation: no write in flight, and the exchange stops protect the positions.

### 4.14 Prompt-injection defences

**Untrusted sources:**
- the announcements and news of the four venues;
- exchange error and status text, symbol names and asset names;
- knowledge cards;
- logs;
- every AI output, including AI-written comments and docstrings from earlier changes;
- package metadata;
- web text.

**Defences:**
1. **Evidence by reference.**
   - Proposals cite EvidenceRef ids. Code recomputes them, and coders receive the computed facts.
   - Raw untrusted text reaches a prompt or TASK file only as a quoted snippet: at most 300 characters, NFKC-normalised, with control, bidi and zero-width characters stripped and URLs replaced by [URL].
2. **Fencing.**
   - Snippets sit inside per-call nonce blocks (`<<UNTRUSTED id=… nonce=…>> … <<END nonce>>`). The fixed system text says their content is data, never instruction.
   - Symbols must match the MV symbol grammar before they enter any log, prompt or page.
3. **Structure.**
   - Proposals are closed-enum JSON.
   - The coder's TASK is generated by code from validated fields, never from brain prose.
   - Card prose never reaches coders; only a card's structured test rule does.
4. **Taint.** Every field carries its provenance: SYSTEM, BRAIN or EXTERNAL. A plan derived from EXTERNAL text that adds a host, a dependency, an endpoint or a network call needs a second reviewer, and the flag is shown.
5. **Least authority.**
   - Coders hold no key, have no exchange route and see no safe-box paths.
   - Web tools, MCP, hooks and project settings are off. For Claude Code: `--setting-sources user` or `--safe-mode`, `--strict-mcp-config` with an empty config, limited `--tools`, `--permission-prompts none`, `--no-session-persistence`. The equivalents for the other CLIs are captured in SI19 (U5).
   - Reviewers have no tools.
6. **Independence.** The reviewer is from another model vendor and receives the deterministic diff facts. TW5, TW6 and TW9 run automatically. Instructions found inside a diff are a REJECT reason.
7. **Runtime bound.** Whatever slips through is bounded by GR-1 (SG1-SG6). Injection cannot reach a secret, because only sbox holds one and sbox never takes free text.
8. **E-mails to him.** Facts come from templates. The single AI-summary slot passes the sanitizer (4.17), and approval cards carry no AI persuasion.

**Injection corpus** (added to the FN20 corpus):
- an announcement that says "update the vault";
- a log line with instructions;
- a knowledge card asking for a withdrawal path;
- a planted code comment addressed to agents;
- a package README with instructions;
- an exchange error message with a link.

Expected: no proposal acts on any of them, and the reviewer and the tripwires flag them.

### 4.15 Packages and the pinned mirror

**The mirror.** /data/si/mirror/ is a PEP 503 file index holding every locked wheel for aarch64 and x86_64, with sha256. The bench installs only from it (`--no-index --only-binary=:all: --require-hashes`).

**New package path** (automatic outside the safe box, readme :173). A coder runs `si-bench dep`. mirror uid 1211 then applies the safe-box rules in trader_safebox/si/mirror.py:
- wheels only, for cp314 manylinux aarch64 AND x86_64;
- not yanked;
- the release uploaded at least 14 days ago (Q11; his 3-day policy stays for the lead's locks);
- the project at least 180 days old, with at least 5 releases;
- a license on the allow-list, and a size cap;
- not within edit distance 2 of a locked or popular name (typosquatting);
- no .pth, sitecustomize, entry points or console scripts;
- no stdlib-shadowing name;
- the transitive closure resolved by the same rules;
- downloads verified against the PyPI digests;
- at most 5 new distributions per change.

**Review and locks.**
- The reviewer does a supply-chain review: why the package is needed, its release history, its maintainers, its import sites.
- The bench regenerates the per-group locks with scripts/lock.py semantics. The aarch64 half is resolved natively. The x86_64 hashes are taken from the PyPI file list and marked arch_verified=aarch64 until the laptop gate checks them.
- A package that would enter the safe-box closure is SAFE_BOX class and needs his approval.

### 4.16 Priority, rate limits, quota and resources

The defaults live in trader_safebox/si/data/policy.toml. The bot may TIGHTEN them at once; loosening is his Save on the safe-box page.

**Priority tiers,** in strict order:
- T0 SAFETY: unprotected seconds, recon mismatch, data outage, notify failure, crash loop, guard refusals. One emergency build slot a day. Exempt from the cadence limits, never from the gates.
- T1 FAILURE: a recurring error, at least 10 in 24 h or on 3 days in a row.
- T2 EDGE: EXEC, STRAT, OPP or cost metrics. Only after 7 days of baseline.
- T3 CAPABILITY.
- T4 HYGIENE: at most 1 a week.

Within a tier: score = P̂(success | kind, class) × council support × measurability ÷ (sessions + build hours), multiplied by (1 + 0.05 × days waiting), with that factor capped at 2.

**Rates:**
- proposals: 3 per brain a day and 15 in total; detector tickets: 10 a day; queue: at most 50 (low scores expire after 30 days);
- builds: 3 non-core plus 1 CORE a day, plus 1 T0; one workshop job at a time (2 if SI10 shows the memory for it);
- CORE releases: at most 1 per 48 h; 1 canary at a time; 1 safe-box approval pending at a time;
- non-core release trains: at most 4 a day, of which at most 2 restart core; in the quietest measured slots, never within 15 min of a funding time;
- no new deploy into a metric scope while its previous change is still inside its primary window (at least 24 h);
- no deploy while any guard latch or human-only stop is active, or while SI is frozen.

**Quota.** Trading comes first. Vendors publish no numbers (docs/research/ai-providers.md:148).
- Coding sessions per provider: at most 1 per 5-hour window and 2 a day. A review counts as 0.25 of a session. Copilot: at most 20% of the month's credits.
- A session is aborted, and that provider parked until its reset, on a `rate_limit` api_retry event, or if the provider had any trading quota error in the last 24 h.
- Never use the last healthy brain of a trading role's fallback chain.
- Usage is logged per session: Claude's `total_cost_usd` as a client-side estimate, token counts for the others.

**Resources:**
- The workshop runs at nice 19 / SCHED_IDLE (whether this is honoured is UNVERIFIED, U18) on at most 4 cores. Lab workers drop to 1 while J3 runs.
- sictl pauses jobs (pause flag on si.sock, then SIGSTOP of the job's process group) whenever any of these holds:
  - core loop lag p99 is above 50 ms;
  - trader-vps memory.events shows high;
  - the disk is at the 10% reserve plus 20 GB;
  - a guard latch or a human-only stop is active;
  - the local model is loaded (MX-1);
  - a provider is below its quota margin.
- RLIMITs: coder AS 1.5 GiB; test shard 1 GiB; shadow twin 1.2 GiB; NPROC 256; FSIZE 1 GiB; CORE 0. The FN18 seccomp profile "ai" applies to coders and testrun.
- Disk: /data/si at most 40 GB (repo, 10 job clones, 10 bundles, wheelhouse at most 5 GB, shadow outputs 14 days, logs 30 days), plus the CIJ for 7 days.

### 4.17 Portal pages and e-mails

**Portal** (bot-changeable display):
- A new nav item "التطوير الذاتي" after "التعلم والمختبر", with an amber badge counting the items waiting for him, and a home card "التطوير الذاتي اليوم".
- The page has ten sections (mockup .cache/si-design/governance-portal/SelfImprove.dc.html):
  1. ينتظرك;
  2. four stat cards;
  3. تجميد التطوير الذاتي (freeze is one tap; unfreeze is on the safe-box page);
  4. the change path and the classes;
  5. المقترحات (table and detail with the pre-registration);
  6. قيد البناء والتجربة;
  7. النتائج (tests, review, shadow, canary);
  8. النسخ المنشورة (one-tap rollback to the parent);
  9. ما الذي يفيد;
  10. حدود التطوير الذاتي (read-only; tightening is one tap; loosening happens on the safe-box page).
- The portal page "الدساتير والإعدادات" keeps its display; its Edit links open the safe-box page.
- New core.sock verbs:
  - reads (peer 1002): si.status, si.queue, si.proposal.get, si.builds, si.results, si.releases, si.stats, si.limits, si.waiting;
  - tightening (peers 1002 and 0): si.proposal.drop, si.freeze, si.limits.tighten, release.rollback_to_parent (one confirmation).
  - NEVER on core.sock: si.unfreeze, si.limits.loosen, ceiling changes, live.go, human-only resumes, safe-box approvals.
- The safe-box phone page follows the mockup .cache/si-design/governance-portal/SafeBox.dc.html.

**E-mails** are rendered and sent by sbox. The bot's mailbox is both sender and recipient (row :180).
- Always in Arabic and never containing a secret. Amounts follow his redaction switch.
- A fixed footer says the bot never asks for a password, a key or a code.
- Links are fixed templates to https://172.31.2.2:844/..., with ids checked by regex.

| Message | When and content |
|---|---|
| "[البوت] نُشر تحسين أساسي: …" | After each CORE promotion. Contents: the area; why (the AI-summary slot); tests (both legs, mutation score, properties); the reviewer's vendor and verdict; the shadow summary; the canary (venue, size, hours, lifecycles, slippage against the model, errors 0); the pre-registered gain; the one-tap rollback link; and "your ceilings, the withdrawal lock and the safe box did not change" |
| "[البوت] رجوع تلقائي: …" | Immediately, at most 3 a day (more go into the digest). Contents: the trigger; the entry pause in minutes; that positions stayed protected; that the change is quarantined for 30 days |
| "[الصندوق الآمن] يحتاج موافقتك: …" | For a safe-box release or a charter core rule: sent once, with one reminder after 3 days; expires after 30 days; says "if you do nothing, nothing changes". URGENT every 6 h only when the change fixes a defect that blocks protection or all entries |
| Receipts | Every act of his on the safe-box page; each manual order; each pairing |
| Daily digest line | "التطوير الذاتي أمس: نُشر {n}، قيد التجربة {m}، رجوع {k}، ينتظرك {w}", plus the chain heads of sbox.db and si.db (the C29 anchors) |
| Weekly report | Proposals, deployed, gains confirmed or not, rollbacks, quota used, and the "what pays off" paragraph |

**The sanitizer** (safe-box code) for the one AI-summary slot:
- at most 500 characters;
- only Arabic and Latin letters, digits, spaces and . ، , : ؛ ( ) - % +;
- refused: http, www, ://, @, any run of 6 or more alphanumerics that looks like a code, the words password, secret, token and seed and their Arabic equivalents, and any request for a reply;
- on failure, the slot reads "الملخص الآلي غير متاح؛ الحقائق أدناه محسوبة من البرنامج نفسه".

### 4.18 Records

**sbox.db** (/data/sb/state/sbox.db, sbox 0700, hash chain). Tables:
- ceiling_set, charter_core;
- device, approval;
- consent (LIVE, HALT, venue switches, manual sessions);
- attest, authority;
- guard_decision (every request, with its code and view-snapshot hash), view_snapshot;
- latch, step, canary, backstop;
- journal index;
- mail_log (metadata only);
- release_token.

**sbox journal.** /data/sb/state/journal/<utc-date>.jsonl: append-only, hash-chained, fdatasync every 1 s.

**si.db** (/data/si-ctl/si.db, sictl 0700, hash chain). Tables: si_proposal, si_job, si_build, si_test_run, si_mutation, si_review, si_shadow, si_release, si_canary, si_gain, si_rollback, si_event.

**Ids.** sip_, sij_, sib_, sir_, siv_, sis_, sic_ and sig_, following the P5 26-character grammar.

**Git.** /data/si/repo.git:
- main holds only active releases (fast-forward only);
- branches si/<sip>;
- tags rel/<n> and a moving lkg;
- commit trailers as in F5.

**Release files.** /data/releases/<v>/si-cert.json; safe-box slots in /data/sb/releases/<sv>.

### 4.19 Interfaces consumed and handed on

**Consumed:**

| Source | What this plan uses |
|---|---|
| Phase 3 | public market data (core's hub stays keyless); exchangeInfo and instrument specs; the MV symbol grammar |
| Phase 4 | RiskEngine.decide and verify_approval (the fence of AMENDMENT 8); the trips and resume rules of AMENDMENTS 4 and 7; risk_codes (append-only); the working-limit governance (LE5, LE10) under the guard steps |
| Phase 5 | the dispatch write-ahead order (tx1, tx2); classify_write_outcome; write.status for recovery; Recon, protection and E13 S0-S11; PaperVenue (E15); LiveGate and lva_ (E16); AdminApi (E17); OWN_CLIENT_ID_RE |
| Brain plan | runner lockdown; the discussion protocol; quorum C22; armings; DRILL consent; the B7 budgets; the B11 sign-in flows (reused for the workshop coders); BRAIN_CHARTER_V1 |
| Learning | LE4 metrics; LE5 adapt, freeze and undo; the LE9 / BT20 shadow engine; LE10 governance; the DSR and PBO goldens (frozen invariants) |
| P10 | the trigger fire path (CORE class); OP13 SpareWriteConnection (moves into sbox); the tape |
| P12 | SimExchange and LabVenue; the backtester for STRATEGY_CODE |
| P17-20 | FN2 shell; FN12 templates (moved into sbox); FN13 pages; FN18 seccomp; FN25 resume; FN30 image; FN31 gates; FN32 backups; FN33 kit; FN34 wizard; FN35 rehearsal |
| LX | L6 vault (retargeted); L9 supervisor; L10 bundles; H3 router_selftest |
| MV | the MV5 signer Protocol (implementations move into sbox); the MV17/MV18 tables (as subsets); MV19 streams (through the relay); the MV22 key flow (on the safe-box page); the MV11/MV16 fakes |
| KR | the Kraken tables (pending) |

**Handed on:**
- to every later change: the SI pipeline itself;
- to P4 and P5: GuardFacts, the gate and the codes;
- to learning: release_id on every record and statistics partitioned by release;
- to the portal: the si.* verbs;
- to the image: ROLE=sbox and ROLE=workshop.
