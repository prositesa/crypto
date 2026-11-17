# Mistakes ledger: what went wrong, what it cost, what now prevents it

This ledger lists the mistakes made on this project by Claude, Codex (Root and its helpers), Kimi Code and Gemini, taken from git history, HANDOFF, readme-answers and the shared memory notes. Every assistant reads it at session start, together with AGENTS.md. The binding rules stay in AGENTS.md section 4, and this file is their history and index. Add an entry in the same commit as the fix and its rule, following the lesson rule of 2026-11-07 ("Every error found becomes a written rule"). Entries are facts with sources. They are not meant to blame anyone.

Key: L<n> means lesson n in AGENTS.md section 4. Two different lessons are both labelled 17, so they are written "L17 (import graph)" and "L17 (refusal controls)". RA = docs/spec/readme-answers.md. mem = a note in the shared Claude project memory. PWL = the PARALLEL WORK LAW. Codex/Root = Codex 01a187fc (Root) and its team. Root helper = a named Codex helper. [event] marks something that was not a coding error.

## Entries by category

### Tests and gates

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-11-12 | Codex/Root | Two zero-delay waits in a fixed3 new cancellation loop violated existing lesson5 | Coherent PG8ea26ad9 refused before first native5 | Ruff and source review did not cover the separate loop guard | Exact two literals changed to1ms, assertions/product held; original literal guard plus current successor PG, no observed ARM-starvation claim | PR17449adb; test-yield-repair-v1 proofb1363294 |
| 2026-11-12 | Codex/Root and native5 preparation | Reused bounded outer inherited unpinned dynamic capture-source load and unbound saved AFTER bytes | Root source review refused before any native5 execution | Existing image-helper pin lesson not applied to inherited orchestration | Dedicated b9adc pins fullf344 before AST/exec and after, binds persisted AFTER to actual PG after_sha256; original05dd/prep17db preserved, shared tools unchanged | coherent-4744-v1/native5-caller-pin-repair-v1/REPAIR_PROOF.json64d28357 |
| 2026-11-12 | Codex/Root | New native-image orchestration dynamically extracted the source-capture helper without pinning its loaded bytes or binding expected AFTER bytes to the PG receipt | Independent source review caught it before execution; no image operation or test repeated | Gate pin mistaken for coverage of a separately executed helper | Pin actual loaded capture bytes before AST/exec and after; verify qualified AFTER hash before comparison; original helper retained | actual-build-preparation-v1/ORCHESTRATION_SOURCE_REVIEW.json58fa1484; repaired helperd49c29c5; residual60bc72c5 |
| 2026-11-10 | Codex/Root | Proposed Store-issued EOF read metadata from marketdata before checking AR-D-08-MD | UID preflight refused before any source edit or test; proposal held | Acyclicity considered without the stricter forbidden and indirect-import contract | Actual contract preflight plus existing architecture checks; same-package existing metadata owner only, no hidden upward lookup; invalid lease superseded | HANDOFF ed86011fd/60543fd2f; RECON_MARKETDATA_ORIGIN_PLACEMENT.json836d9d49 |
| 2026-11-09 | Codex/Root | Native-result recorder used a normal Win32 path for a known deep cache, then an undefined local name while repairing it | Cache-record preparation stopped; first result retained; no test/native repeated | Existing long-path rule and static-name check not applied to orchestration | Automated canonical containment plus long-path file API; checked_workflow runs Ruff F821 before dependent effects; existing result bytes compared before resume | _wf/codex-01a187fc/record_two_native_path_results.py; checked_workflow.py; 846c77c4e |
| 2026-11-09 | Codex/Root | HOST cost probe used system Python without project dependencies, then imported a World fixture whose transitive imports require Linux fcntl | Two host pre-import refusals; no native run, product edit, fake fcntl or runtime emulation | Dependency closure not read before choosing a host fixture | Workflow host probes use existing locked venv; this probe uses pure L0 captured DATA only and checks actual source import origin; Linux runtime tests remain official Linux-gate work | _wf/codex-01a187fc/host_market_primitive_cost_probe.py; primitive-cost-host-v1/RESULT.json |
| 2026-11-09 | Codex/Root | A target-port prep assertion assumed three literal purpose occurrences; actual source has four, and the first prepared file had already been written | Prep stopped; no test/native ran; original conflict stages retained | Count guessed before inspecting all immutable inputs | Automated prep now validates ALL source/AST inputs before either write and resumes from immutable saved conflict bytes without overwriting evidence | .cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/target-integration-v1; _wf/codex-01a187fc/resolve_price_target_port.py |
| 2026-10-09 | Claude | test_hypothesis.py limited a nested pytest run with `subprocess.run(timeout=...)` | On 2026-11-07 both TRAIN5R2 legs sat until the 3 h limit; rerun | The timeout kills only the child, and a grandchild kept the pipes open | L6 (run_bounded kills the whole session) | f1abe98bf, 6abc1f5f0 |
| 2026-10-23 | Claude | R11 mutation processes outlived their shells and ran in the same copies as the resumed run | Results after 13:59 contaminated; 103 + 99 mutants rerun | Child processes survived; no exclusive frozen copy | L6, L73 | bf62b6d17 |
| 2026-10-26 | Codex/Root | Used the reserved pytest name `request` in parametrize | Collection error; the uncollected tests had to be rerun | Parametrize names not checked | AGENTS `request` rule | 1092ab785 |
| 2026-10-27 | Codex/Root | Started a focused native run with a misspelled selector | Wasted run | Selector not checked against the frozen AST | AGENTS selector rule | 2ae9b1e0c |
| 2026-10-30 | Codex/Root, Kimi | PR20 foundation was never checked against whole-tree rules (exec.* keys not registered, binance_read scope, missing `__init__.py`, hypothesis seeds, mypy) | PR20-foundation-d41d1cf77 RED, 21 failures per leg; Claude repaired it | No whole-tree static or architecture check | PRE-GATE; L17 (import graph) | 8e6c76526, bd1b44d6c |
| 2026-10-30 | Claude, Codex/Root | Full-gate legs ran on a busy laptop with time limits shorter than the suite (PR20 at 86% at 7200 s; TRAIN5R3 and TRAIN6C at 87% at 3 h) | Several 2-3 h INFRA runs with no verdict; TRAIN5R3 cut at A 43911 and B 43779 of 49938 tests | Slow runs were taken for hangs; the 3 h limit had no margin | L9; 6 h limits (RA 2026-11-07); PWL 5 | 12e85f49a, 655e2b75e, 81ce6ab5f |
| 2026-11-05 | Codex/Root | Plain-string (not raw) regex in `pytest.raises(match=...)` | Ruff RUF043 turned TRAIN5R-dc3e7f6ee RED | No ruff on the changed file | L7; PRE-GATE | cc1213bc3, 966bbe112 |
| 2026-11-06 | Codex/Root | 1 s real-clock fill deadline in a functional test where the deadline was not what the test checked | TRAIN5R leg A RED; repair and a TRAIN5R2 rerun | The deadline expired under load | L4 | 0ddbe4e0c, 966bbe112 |
| 2026-11-06 | Codex/Root | The DB_WRITE_FAILED class was left undiagnosed by its owner: functional tests used the product's 500 ms writer wait on FULL-sync COMMIT | Every full gate RED for both assistants; the user moved the class to Claude | Product timeout used where it was not the test's subject | Test-authoring rule (1), FUNCTIONAL_JOURNAL_WAIT_MS | 9819196fe; RA 2026-11-06 |
| 2026-11-06 | Codex/Root | PRs put the 500 ms writer wait back into functional tests after the repair | Findings in the train 5/6 reviews; the user asked that it not happen again | Repaired rule not applied to new tests | Test-authoring rule (1); RA 2026-11-06 | a30b820d0 |
| 2026-11-06 | Codex/Root | Moved or split product code without running tests/hardening | Hardening mutants and H5 anchors broke; repairs 8152d2611, c6c0fd478 | The hardening tests pin exact source text | Test-authoring rule (2) | a30b820d0 |
| 2026-11-06 | Claude | SI8 change broke older pins (approve/static without `__init__.py`, the single-writer rule, a third pin) | TRAIN2-97276118d RED, 3 tests on both legs; another gate | Affected whole-tree tests not run | L17 (import graph); PRE-GATE | c25991149, e704227d0 |
| 2026-11-07 | Claude | Picked the train's focused legs by hand; tests/unit/paper was left out although PR141 changed the Store audit path | PR141's regression appeared only in the full gate (TRAIN6D RED) | Hand-picked focused set | L17 (import graph), L74; PRE-GATE | 3705cf9c6, 2df4637c9 |
| 2026-11-07 | Claude | Changed the safe-box file test_web_pins_leaf.py without updating its MANIFEST.toml row | TRAIN6E-f8bc009c9 RED (50317 passed, 1 failed per leg, about 3 h 15 min with the other owners kept off Docker); TRAIN6F rerun | Manifest row and its frozen test not checked | L33; PRE-GATE MANIFEST check | bbd6be7c6, 9cc1c52fe |
| 2026-11-09 | Claude | Hostile git controls for the image-census producer set one row to the literal 'ok' instead of running diff-index 0/1 | Root caught it in review; controls rewritten, no wrong result used | A control written as a statement, not an exercised case | L81; PRE-GATE literal-pass guard and --check-controls; mutants (equal != 0, diff-index without 1) turn the new controls RED | route-b/si9b_census_s1_controls.py 681d0f9c; v1 884f8796 kept as superseded |
| 2026-11-09 | Claude | New census tests passed on the Windows host (295) but called the real runner that asks git in a leg snapshot without .git, and a fake fs that did not create the Linux tmp-path ancestors | PRE-precond-a1a9-A/B RED (2227 passed, 28 failed, 23 errors each); fixture fix and rerun | Host pass taken as fixture qualification for the Linux legs | L80 | 38148d4c0; .cache/claude-85437152/si9/PRE-precond-a1a9 |
| 2026-11-07 | Claude, Codex/Root | Defects that cheap static checks catch (ruff, MANIFEST, sha pins, affected tests) were found only by full gates of about 3 h | Several 3 h REDs in one day | No mandatory pre-gate | PRE-GATE rule (pregate.py plus a focused leg with a receipt) | af493b8f5; RA 2026-11-07 |
| 2026-11-07 | Claude | The new H2-D1 guard on PR124 overlapped the torn-tail refusal and made mutant H2-M09 equivalent | Train 7 failure; router probes; fix 9b40645a9 | Mutants on the same refusal path not rerun | L46 | 1ffb21c81, 9b40645a9 |
| 2026-11-07 | Codex/Root | Import-graph check in a task worktree used the shared venv, which loaded the canonical checkout | Result came from the wrong source; redone | Working directory assumed to set module origin | L36 | 12b8884f8 |
| 2026-11-07 | Root helper (Recon) | An async test called a fixture whose helpers run asyncio.run | Setup bug, caught before the native run | Helper calls not traced | L41; pregate async-fixture check | c75b62835, 802ff9985 |
| 2026-11-08 | Claude | H3 canary asserted `__suppress_context__ is True`, which Claude's own PR119 removed | Train 8 focused leg A RED 1; fix 754353e3a; carrier 8b | Own change not run against tests/hardening | Test-authoring rule (2) | 72a538016 |
| 2026-11-08 | Claude | The pre-gate import graph did not resolve `from package import module` | test_prep_grok pin not selected | Not every import form was resolved | L53 | c5e542635 |
| 2026-11-08 | Claude | The pre-gate treated exec_static's AST digest as a whole-file sha256 pin | False pre-gate RED on the train 8 carrier | Every 64-hex literal taken for a file hash | L54 | 4f1e27889 |
| 2026-11-08 | Codex/Root | Test expected `[]` for an absent repeatable argparse option whose default is None | Preparation RED (1 PASS, 1 FAIL, 2 uncollected) | Expected value not taken from the parser defaults | AGENTS argparse rule | 64fe25acf |
| 2026-11-09 | Claude | SI9 focused legs ran Root's native packet list instead of the import-graph set | A test_sbx_si7 RED found later by the SI8 legs; fix b34786de5 and a rerun of 36 paths | Hand-picked focused set | L74 | bfc2103c6, b34786de5 |
| 2026-11-09 | Claude | SI9 test-oracle defects: SigBlk polled during rt_sigtimedwait; pipes left open, causing ResourceWarnings elsewhere; assertion on a fake's construction record; reliance on a helper's parents=True; text read as ascii | PRE-si9-cd7b-A/B RED 5+5; refrozen at 3a377af5f | Kernel and fake behaviour assumed, not measured | L70, L71, L72; UTF-8 rule | 752a666eb, 3ace40125, 921ebd700 |
| 2026-11-09 | Codex/Root | Parametrized refusal chose its operation inside `pytest.raises`; tests frozen without Ruff | Static preparation failure | Selection placed inside the raises block | AGENTS parametrized-refusal rule | 9b32e9b50 |
| 2026-11-09 | Codex/Root | Repo-wide unchanged-input check started one git process per file | Slow preparation interrupted; UNQUALIFIED | No batched comparison | AGENTS batched-git rule | 42c28970e |
| 2026-11-09 | Codex/Root | Added guards to a constructor already at its complexity limit, proposed a lint waiver, and read private fields without narrowing the type | Static preparation failure | Complexity limit not checked first | L23 extension | 832448fa3 |
| 2026-11-09 | Root helper (E11) | Ran the RUF100 autofix with a restricted `--select` | Valid noqa clauses deleted; recovery proof needed | Autofix ran with only part of the rule set | L23 extension | 0770d001d |

### Native and router testing

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-15 | unknown | Set a RouterOS container's restart-interval to 0s | Restart loop on the router | Syntax not checked for this RouterOS version | mem project_ai-trader-desktop (30s, /console/inspect, "run"/"do not run" labels) | memory note |
| 2026-10-24 | Kimi | Marked the O2 captures 1b/2/3 as blocked on the user's router-write permission | Captures waited on the user until they were run over SSH that day | The existing ssh-agent path was not used | RA 2026-10-24 "Router captures run by the assistants"; AGENTS Router SSH | 2008eb99a |
| 2026-10-28 | Codex/Root | Ran arm64 checks under emulation on the laptop; proposed lowering test leverage to 1x | ARM56 timed out at 5400 s (exit 137) and the 180 s retry was RED; the user refused 1x and banned emulation | Target hardware emulated | RA 2026-10-29 "Tests on the router itself"; AGENTS Testing on the router | 398bb352b, 6442a0fb8 |
| 2026-11-05 | Codex/Root | P0 RouterOS kit had 3 defects: /import line scope lost `:local tar`; run dir created 0777 and the parent changed; rollback P0_FOREIGN_MOUNT | The user's hand run aab47684 RED before LISTEN; manual restore; another run needed | RouterOS behaviour not measured | L75; block-scope wrappers in the kit NOTE.md | cc8e44de4 |
| 2026-11-06 | Claude, Codex/Root | Root's native SafeBox 36-test run started while Claude held trader-test | BUSY, zero tests run; queued again | One shared test container and no queue | TEST CAPACITY (RA WASTE-RULES-20261109) | 39b205748 |
| 2026-11-07 | Claude | A test waited for a reader thread by spinning on `await asyncio.sleep(0)` | train6c-arm RED (router only) | On arm64 the spin held the GIL (measured with thread dumps) | L5 | d4148d106, 65d1995e0, 241a77403 |
| 2026-11-07 | Claude | Stacked guessed fixes (5 s budget, warm-up read) before measuring the cause | train6c2-arm and rs-warm-arm also RED; guesses reverted; the user banned guessing | No dump or timing on the failing platform | L8; NO GUESSING rule | 904434b17, d6d6bb645, 241a77403 |
| 2026-11-07 | Codex/Root | PR142 shell fixture cut at the first repeated substring (an `unset` inside an `if`); on 2026-11-08 a fragment also matched a sibling heredoc | 28 train7-arm failures (exit 2 instead of 78) | Cut not anchored at a complete top-level command | L44 + extension | aaf03383a, 275ab3454, a256dcbbb |
| 2026-11-09 | Codex/Root | Hostile test replaced an inherited method with pytest setattr, which left an instance shadow | ROOT-OPERATING40-7BB-ARM RED (19 PASS, 1 fixture FAIL) | How setattr restores was not considered | AGENTS raw-namespace patch rule | e55a7f760 |
| 2026-11-09 | Codex/Root | Two dispatch-option errors: `--root-control` without `--leg`, and the unsupported `-s` | Both exited 2 before dispatch (UNRUN); reruns needed | Full command not checked against the frozen parser and allowlist | AGENTS special-variant and CLI-option rules | 29f230cf6, 9cf32ea69 |
| 2026-11-09 | Claude | ADV-12 control assumed, unmeasured, that DAC-capped Root can search /data and so expected ABSENT; the oracle correctly reported the actual EACCES as a refusal (raw log retained) | ROOT-SI9-ADV12-D856-R2-ARM-A INFRA; foreign layout kept with cleanup UNCONFIRMED; installed SI9 cases blocked | Precondition never measured | L75 | b2beedb94, 43f28e3e0, 0e5a91640 |

### Fixture and proof preparation

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-11-07 | Codex/Root | STATUS and LOGIN refusal controls lacked required budgets and selectors, so they could pass on an earlier refusal | Four MINOR review findings; native rerun | Controls changed more than the refused field | L17 (refusal controls) | a5ae7d17d |
| 2026-11-07 | Root helper (E11, P6) | Lookup fixtures used strings outside the AuditLog.rows_with_prefix grammar | P6 FIRST7: 6 PASS, 1 fixture FAIL; remedy run | Validator not read first | L18 | a5ae7d17d |
| 2026-11-07 | Codex/Root | Used re.sub with replacement strings that can contain Windows backslashes | Preparation refusal | re.sub treats backslashes in the replacement as escapes | L19 | a5ae7d17d |
| 2026-11-07 | Codex/Root | DATA fixture moved to another book with only its scope changed; IDs and lineage stayed foreign | Guard group: 9 PASS, 27 fixture FAIL; the fixture-only rerun gave 27 PASS | Bound IDs not regenerated | L22 | 6bbe53965, f2f1ef691 |
| 2026-11-07 | Codex/Root | Wrote source-proof preparation without reading the typed catalogue (anchors on non-RUN rows, origins assumed to be src only); multi-line code passed as shell-escaped commands | Preparation refusals | Contracts not read first | L23 | 6bbe53965 |
| 2026-11-07 | Codex/Root | Asserted object identity on DATA that the original API rebuilds | Root first36: 35 PASS, 1 fixture FAIL; remedy 1cbb935db | Constructor not read | L24 | 58554b6c7 |
| 2026-11-07 | Codex/Root | A two-runtime fixture called a directory-creating helper twice without exist_ok | FileExistsError setup failures | Helper not idempotent | L39 | 60d21b4d5, f8904f28c |
| 2026-11-07 | Codex/Root | Asserted identity on a Runtime property that builds a new facade on each access | Setup identity failure | Getter not read | L42 | e4c39f69c |
| 2026-11-07 | Codex/Root | A record identity derived from a real record kept that record's opaque venue and child IDs | Review OPEN1 | Identity validators not read | L43 | 12acc6677 |
| 2026-11-07 | Codex/Root | Downstream-policy test did not supply newly required upstream metadata; composite fixture changed book without rebuilding its paired facts | The test never reached what it meant to test | Fixtures not updated when contracts changed | L47 + extension | 179a1a58e, 07adb775a |
| 2026-11-08 | Root helper (E11) | A large setup batch shared the budget of the test subject; the seed writer timed out at 30 s | Native SYSTEM run cbeb RED during setup; rerun | Setup not given its own time bound | L49 | fb84c8897, a256dcbbb |
| 2026-11-08 | Codex/Root | Test Settings did not match the native Core audit, value and version rows | Native configuration scenarios needed fixture fixes | Fixture configuration had drifted | L58 extension | 3a3fd14a7, 11c343cf2, 15430a826 |
| 2026-11-08 | Codex/Root | Serialized fixture DATA with generic JSON, losing the exact Decimal form; converted a frozen dataclass with an invented asdict/JSON path | Source-review finding | Native type and codec not checked | L58 extension | 3a3fd14a7, c496bfba7 |
| 2026-11-08 | Codex/Root | A causal trace recorded every success of a frequently called helper | Event limit exceeded; result UNKNOWN; redone | Trace not limited to meaningful events | L60 | 4949c582e |
| 2026-11-08 | Codex/Root | Media-fault fixtures counted a trigger or setup refusal as the consumer rejecting damage | Not quantified | Trigger not proven and restored first | L62 extension | 4949c582e |
| 2026-11-08 | Codex/Root | Wrapped scalars and lists in object-only wrappers; used enum display names in SQL and assertions | Healthy assertions failed, or corruption fixtures selected zero rows | Codec and stored enum values not read | L62 extension | 4949c582e |
| 2026-11-08 | Codex/Root | A negative control passed through a later, unrelated refusal | False negative proof | The guard's own error not asserted | L62 extension | 3a3fd14a7 |
| 2026-11-08 | Codex/Root | A callback already on the Writer waited on that same Writer; a getter that makes a Writer call was invoked inside its own Writer | Risk of a self-wait | Captured connection not used; properties not traced as operations | L62 extension | 3a3fd14a7, a864c084c |
| 2026-11-08 | Codex/Root | A partial patch anchor displaced assertions when a test was added | Preparation failure; bytes preserved | Module prefix and end not checked | L62 extension | 3a3fd14a7 |
| 2026-11-08 | Codex/Root | An upstream supplier refusing damaged lineage was counted as downstream proof | Not quantified | Supplier and primitive errors not separated | L62 extension | a864c084c |
| 2026-11-09 | Codex/Root | Passed the global-only PY_UNWIND event to set_local_events | Failed diagnostic run, kept on record | Supported event mask not checked first | L60 extension | e0278cb3d |
| 2026-11-09 | Codex/Root | Took an error label or an unrelated age value as the failing check | Not quantified | Actual operands not observed | L60 extension | 83f8ba828 |
| 2026-11-09 | Codex/Root | Treated the market hub starting as the listing being ready | Not quantified | Starting the hub only schedules jobs | L60 extension | 158b08a7d |
| 2026-11-09 | Codex/Root | A negative test expected the execution refusal code for a retirement path, which has its own code | Wrong expected code in the test | Ownership boundary not traced | L60 extension | b9b29d3b2 |
| 2026-11-09 | Codex/Root | A reused command packet found its selectors by a fixed argv offset | Not quantified | Fixed-offset assumption instead of finding the `--` | AGENTS `--` separator rule | 6be3b59b2 |
| 2026-11-09 | Codex/Root | Validated a producer receipt against an assumed `exit` field instead of the real `returncode` | Not quantified | Receipt schema not read | AGENTS receipt-schema rule | 536791093 |
| 2026-11-09 | Codex/Root | Dependent native run native31 used an old financial-codec version | Interrupted after 2 PASS in 1430 s; UNQUALIFIED | Supplier hashes not compared with accepted fixes | AGENTS supplier-hash rule | e1c035b4b |
| 2026-11-09 | Codex/Root | A live-stream negative control took its baseline before a sleep | Unstable control | Baseline not taken right before the change | AGENTS live-stream rule | 44221dd6c |
| 2026-11-09 | Codex/Root | Checked the PaperMarket age/future refusal before the listing and order book existed | A clock tripwire failure remained | Producer prerequisites not set up | AGENTS PaperMarket rule | a6e3837d3 |

### Product correctness defects found by hardening, reviews and gates

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-30 | Codex/Root | Clock identity in Core, IMAGE and the supervisor included the /proc root's st_nlink, which counts every process on the kernel | On 2026-11-08 TRAIN7B-db48a8918 went RED; Claude repaired it by the user's decision | Unstable field used in an identity compared over time | L67; RA CLAUDE-FIXES-PROC-NLINK-20261108 | a86fae17a, 82ee79102, 93a20b739 |
| 2026-11-01 | Codex/Root | A drafted move of the status-execution check dropped the latest-event cancel admission after an await | Draft marked UNQUALIFIED_DRAFT_DO_NOT_ADOPT and reworked | Check moved across an await | L27 | .cache/p6-full-closure/status-current-slot-ownership-20261101 DISPOSITION.json |
| 2026-11-05 | Claude | Wrote the hardening defects (Recon H4-D1..D7, e-journal H2-D1) into HANDOFF for their owner instead of fixing them | Defects stayed unfixed; the user objected | Defects treated as the owner's work | RA 2026-11-05 "Fix the defects the hardening finds"; mem feedback_fix-dont-just-record | RA 2026-11-05 |
| 2026-11-06 | Codex/Root | Admin reads re-checked the whole audit chain inside a 500 ms budget; tested only with ManualClock and small data | Budget exceeded at production size | Read path not tested at real size | Test-authoring rule (3) | a30b820d0 |
| 2026-11-06 | Codex/Root | PR141: append_pending read a second audit row on every commit | test_delta_storage RED; TRAIN6D RED (A 50317 passed / 1 failed, B 50316 / 2) | Product regression | Detection: L17 (import graph) | be0d82ef9, 2df4637c9, d8d621d02 |
| 2026-11-07 | Codex/Root | Repeated fault metadata merged across different owners, tasks and jobs | Needed remedy 32 in Guard 6f43 | Deduplicated by debt instead of by occurrence | L13 | 872c0931f |
| 2026-11-07 | Codex/Root | Publishing a permission was not serialized with the in-memory reduction it allows | Not quantified | No final publication boundary | L14 | 7021c4ffc |
| 2026-11-07 | Codex/Root | R1: completed results were lost when a later handler was cancelled | Review finding; new 2+5 native qualification | Results not delivered before the next await | L25 | f2f1ef691 |
| 2026-11-07 | Codex/Root | R2: a finite batch did not recheck its captured owners after an await | Review finding | Ownership refusal sat inside the retry handler | L26 | f2f1ef691 |
| 2026-11-07 | Codex/Root | A new await made earlier guard checks in dispatch.py stale | Review OPEN1; another guard added | Guards not rechecked after the await | L27 | 58554b6c7, f2f1ef691 |
| 2026-11-07 | Codex/Root | Financial metadata reads waited on a lock held across FULL Store I/O | A liveness fix was needed | Publication not separated from the I/O lock | L29 | 78e6b2700 |
| 2026-11-07 | Codex/Root | Matching derived state was accepted as proof of the full QUERY observation | Source-review finding | Full selected evidence not bound | L31 | abeef27e9 |
| 2026-11-07 | Codex/Root | A reported flat position did not replace a derived POSITION_ABSENT row when the fields were equal | 22 new native controls | Decided by equal fields instead of row and audit linkage | L32 | 1751f8d9a |
| 2026-11-07 | Codex/Root | A corrected native UTC cut was compared with raw host UTC as an authority check | Review OPEN1; 5 controls | Raw host clock used | L35 | 8a5d47511 |
| 2026-11-07 | Codex/Root | A retained asyncio Task let SystemExit/KeyboardInterrupt escape; a close error could replace the first interrupt | Review OPEN findings; 13 + 6 native controls | Relied on Task.exception(); first interrupt not kept | L37 + extension | 60d21b4d5, f14ebb606 |
| 2026-11-07 | Codex/Root | Original-function fences compared against mutable class attributes; the same pattern recurred in a binding fence on 2026-11-08 | Review findings; class-replacement controls added | Originals not captured when the module loaded | L38, L59 | 60d21b4d5, 07af46739 |
| 2026-11-07 | Codex/Root | A fence covered only some of the methods used; the synchronous invalidate was missing | New refusal and positive controls | Methods used were not all listed | L40 | f14ebb606 |
| 2026-11-07 | Codex/Root | Census compared per-read monotonic and UTC timestamps as if they were stable state | Review OPEN1; fix e1f2d6294 | Stable state not separated from observation metadata | L45 | 98ce312f5 |
| 2026-11-08 | Codex/Root | Secret-free IMAGE defaults were tracked under the private runtime-config file name | Snapshot left them out; template fix | The private file name is filtered out as secret | L50 | a256dcbbb, 6c9794f2e |
| 2026-11-08 | Codex/Root | A missing observation, timeout or cancellation was taken as proof that a SYSTEM recovery journal operation was never sent | Not quantified | Unobserved outcome not kept | L56 | 07adb775a |
| 2026-11-08 | Codex/Root | Replay linked two durable facts to one FULL by equal pass hashes | Not quantified | Equal hashes taken as the same interval | L57 | 07adb775a |
| 2026-11-08 | Codex/Root | Optional enrichment could revoke authenticated primary DATA; a guard on a sibling variant was counted as coverage | Not quantified | Variants not joined to the issued work and its owner | L58 | 07adb775a |
| 2026-11-08 | Codex/Root | SYSTEM admission: cleanup could append before the HUMAN INTENT was validated; a new operation was registered before old ones were retired | Not quantified | Wrong order of steps | L61 | 4949c582e |
| 2026-11-08 | Codex/Root | A consumer of a new audited action was wired through an allowlist of action names | Not quantified | Full causal protocol not traced | L62 | 4949c582e |
| 2026-11-08 | Codex/Root | A valid older Source note from the same boot and fill was treated as a conflict | Not quantified | Current receipt not separated from the earliest reception | L62 extension | 3a3fd14a7 |
| 2026-11-08 | Codex/Root | The STOP note write did per-byte Python decoding inside its 500 ms deadline (PR158 path) | TRAIN7C-bc3d37391 RED (977 ms); decode-once fix | CPU work inside the deadline, plus a measured fsync stall | L63; fsync-stall rule | 23717b7b1, 119b94f60, a828e408a |
| 2026-11-08 | Codex/Root | Startup used a second journal facade or a readiness flag instead of the native SYSTEM recovery; cancellation controls relied on a broad exception type | Not quantified | Actors not bound to the captured journal | L64 + extension | a6245219e, 550e71192 |
| 2026-11-08 | Codex/Root | The MARKET quantity rule replaced the general LOT rules and could clamp a valid LIMIT order | Independent source-review finding | Order-type filters not kept apart | L65 | 10240043c |
| 2026-11-09 | Codex/Root | Price source and readers: DATA fields read through getters and mutable module aliases were not fenced; slots of native shells never issued were read | Not quantified | Incomplete fences | L59 extensions | c906bcb74, 2e1422fd1 |
| 2026-11-09 | Codex/Root | Retained source was fenced only at construction, not each time a fact was read | Not quantified | Fence only in the constructor | AGENTS "Recheck the retained source" rule | 6be3b59b2 |
| 2026-11-09 | Codex/Root | After a handler was invalidated, an old contract print could still be published, and field tampering was not refused | Not quantified | The full begin and complete transition was not checked | AGENTS native DATA invalidation rule | 9121a3285 |

### Merges, trains and PR hygiene

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-27 | Kimi | Left the Phase 17 RED open and started Phase 19/20 slices | A real RED stayed unfixed; the user ordered REDs fixed at once | New scope chosen over the repair | AGENTS "One PR, one goal"; RA 2026-10-27 | RA 2026-10-27 |
| 2026-10-30 | Claude | test_http host scanner had no trailing token boundary (`turn.completed` read as `turn.com`) | One TRAIN7 static failure | Prefix match | L51 | 96050b73a, a8b2d688b |
| 2026-10-31 | Claude | The trader-test 0.1.3 builder and its test compared against the changing deploy/router/sshd_config | One TRAIN7 static failure | Derived artifact compared with a moving source | L52 | 0f77cc70d, a8b2d688b |
| 2026-10-31 | Claude | Host pytest temp folder sat inside the worktree, so pytest-of-NSDAA trees went into pushed sync-wip 9ce5906ad; on 2026-11-09 `git add -A` committed pytest-of-<user> folders | Test temp trees on pushed refs; cleanup | Temp folder in the worktree; broad staging | L76 | 9ce5906ad; RA WASTE-RULES-20261109 |
| 2026-11-06 | Claude | MV21 and MV23 kept their own settings copies after PR95 registered the keys (MV23 refused 0 retries; MV21 kept its own trip defaults) | Train 6c review finding; follow-up fix | Copies with a narrower domain than the config | L10 | 1dce01c0d, 432830280, ffcb3e0c8 |
| 2026-11-07 | Codex/Root | PR142 changed tables and boundaries without their pins: 8 SCOPE-NET rows with no re-pin, an `array` import outside the safe-box allow-list, a docstring host | Part of the TRAIN7 x86 RED; repair handed to Claude | Pins not updated with the change | L53; PWL 2; PRE-GATE | a8b2d688b |
| 2026-11-07 | Codex/Root | PR142's newer Dockerfile and .dockerignore landed without updating PR136's COPY and provenance censuses or the counts that depend on them | Three train-only test_container_checks failures | Censuses not updated with their inputs | L48 + extension | fb84c8897, 6c9794f2e |
| 2026-11-09 | Claude | Assumed current main differed from the TRAIN7E carrier only in docs | Final MERGE ACK held: 25 non-doc inputs (9 production files) were missing; train 7f | Relied on memory instead of a measured diff | AGENTS carrier-qualification rule | 753351c5a, d5187e901 |
| 2026-11-09 | Claude, Codex/Root | Reran full gates on one train carrier after another (about 5 h each) | Hours of repeated gate time; the user objected | Many intermediate trains | FINAL TRAIN; RA ONE-FINAL-TRAIN-20261109, FINAL-TRAIN-DELTA-20261109 | d37042fe0, ccc09cba2 |
| 2026-11-09 | Claude, Codex/Root | Counted separate component passes as Phase 5/6 progress without one native end-to-end PAPER path | Misleading progress reports; phases stayed open for weeks | No end-to-end proof used as the measure | END-TO-END PATH FIRST; RA E2E-PATH-FIRST-20261109 | ccc09cba2 |

### Coordination between assistants and parallel work

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-18 | Gemini | [access limitation] Could not take part: a browser chat has no access to the repository or memory | No Gemini contribution in git | No real access | AGENTS §3 browser-chat rule | 73c9fc383 |
| 2026-10-19 | unknown | Sync run from generated Copilot checkouts copied the full cache and memory into them | Duplicate copies; work paused; fix 8d80d9c89 | Paths chosen from the checkout that ran the sync | AGENTS §3 "Linked worktrees", "Consolidation" | 8d80d9c89; RA 2026-10-19 |
| 2026-10-19 | Codex/Root | Used .codex paths as project memory | The user objected; decision restated | Tool paths taken as permission for a separate memory | AGENTS §3 shared memory; RA 2026-10-19 | ff3dceae8 |
| 2026-10-25 | Codex/Root | Ran Phase 5/6 work as a ten-minute recurring schedule instead of continuing directly | Heartbeat schedule paused | Scheduled instead of doing the work | RA 2026-10-25 "Continue directly" | a31e4944a |
| 2026-10-26 | Codex/Root | Counted messages queued to idle or finished agents as progress | Assigned work never ran | send_message reaches only running agents | AGENTS "Agent dispatch" | 5c06761f7 |
| 2026-10-29 | Kimi, Codex/Root | Claims went idle: Kimi stopped at its usage limit with PRs 26/27/29/33/36 open; Codex's PR28 claim showed no progress since 2026-10-27 | Claude took them over under the six-hour rule; Phase 6 moved to Codex | Usage limit; inactive claim | AGENTS six-hour takeover rule | RA 2026-10-29 |
| 2026-11-07 | Claude | Saw Codex's HANDOFF requests (source identity, producer API, PR119 freeze ACK) only when the user asked | Codex was blocked; the user objected | HANDOFF requests were not checked | AGENTS "Live coordination"; mem feedback_live-sync | 76e45017a |
| 2026-11-07 | Claude | watch_inbox.py --ack could mark a freshly fetched snapshot as read; a failed fetch looked like an empty inbox | Requests could be silently lost (found by Root) | ACK not tied to the batch actually read | L30 | 863effe74, 9ab96a130 |
| 2026-11-07 | Claude | An agent wrote E17 SIGNATURES.md in its isolated worktree, and it was not copied to the canonical .cache | Codex waited about 2 h | Output path not checked when the agent finished | L15 | 1fd1b7175, f47ea18d6 |
| 2026-11-07 | Codex/Root | Wrote a shared fixture rule only inside PR48; test rigs lost keyword-only parameters | Others could not see the rule until it moved to main | Rule kept in a feature branch | L16; PWL 4 | 207d01c4c |
| 2026-11-07 | Codex/Root | A catalogue port overwrote other owners' TARGET rows; the resulting failures were labelled "inherited" | Failures mislabelled | Whole catalogue replaced | L21 | a5ae7d17d |
| 2026-11-07 | Claude, Codex/Root | No one-writer leases and no cross-owner affected-test runs | Cross-owner REDs in the trains (PR136 vs PR142) | No rule in place | PWL 1-6 | af493b8f5, 1ffb21c81 |
| 2026-11-07 | Codex/Root | Gave new components to Claude while Claude was running a train | The user objected to overloading Claude; assignment withdrawn | Work not balanced | RA 2026-11-07 "Balance..."; mem feedback_lean-agent-use | 5d4e507ff |
| 2026-11-07 | Root helper (E11) | Started a diagnostic 4 minutes after Claude's exclusive TRAIN7 gate began | Put the exclusive gate's conditions at risk | HANDOFF messages crossed | PWL 5 | 92e002c14 |
| 2026-11-07 | Claude | Proposed removing the whole `.claude` directory from gate snapshots, which would drop the tracked .claude/settings.json | Caught before any change | Decided from the directory name | L28 | 894b178a9, 42dbdecdf |
| 2026-11-09 | Claude | Ran the inbox watcher detached (`&`, disown, output to /dev/null) | In effect, no watcher | Not run as a tracked job | L77 | ccc09cba2 |

### Evidence, receipts and HANDOFF accuracy

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-11-09 | Claude | Launched a workflow while the session's directory was a frozen receipt worktree; the agent committed there | Commit moved to its branch, the frozen W returned to its recorded head; Root's own W untouched | Agents inherit the coordinator's directory as their writable worktree | L78 | 87a3fb34c; c85-si9-dfdd restored to dfdd0edb4 |
| 2026-11-09 | Claude | The image-build identity probe ran a plain git status, which rewrote the W index, so the record said 'W changed' | Build run 1 kept UNQUALIFIED; run 2 repeated (same tar sha) | git status refreshes the index stat cache | L79 (GIT_OPTIONAL_LOCKS=0 for every identity probe) | route-b/IMAGE_BUILD_RUN1_NOTE.txt |
| 2026-10-17 | Claude | The cloud Kraken round-2 reviser was cut off, and the plan header claimed a round-2 log that did not exist | Round 2 reopened; every finding re-audited | Stopped without a handover; result claimed before it existed | AGENTS §5; HANDOFF rule; L55 | ccd0dac61 |
| 2026-10-24 | Codex/Root | Did not update HANDOFF after each resolved step | Confusion for the others; the user objected | Updates put off | AGENTS "HANDOFF is part of every completed step"; RA 2026-10-24 | 3d1eba406 |
| 2026-10-26 | Codex/Root | Ran L8 checks on a stale archive; the PowerShell script kept going after the proof failed | 4 FAIL + 1 PASS kept with no source credit; rerun | PowerShell does not stop on a native nonzero exit | AGENTS fail-fast and archive-identity rules | fe3ad29a2, 630b15ec4, 2ae9b1e0c |
| 2026-10-29 | Codex/Root | Three P7 proofs rested on wrong assumptions (older base f905, PR42's path not expected, too-specific traversal order) | Three UNQUALIFIED proofs | Wrong base; expectations too specific | AGENTS carrier-qualification rule | .cache/p7-claude-provider/continuation-20261029 |
| 2026-10-30 | Root helper (P6) | Wrote a READY / ruff PASS receipt after mypy had exited 1 | Wrong PASS receipt, renamed UNQUALIFIED | Exit code not checked | AGENTS fail-fast; PRE-GATE | .cache/p6-full-closure/installed-projection-v1 |
| 2026-10-31 | Claude, Codex/Root, Kimi | Kept finished, merged and historical entries in HANDOFF and AGENTS.md | The user ordered a purge; it happened again on 2026-11-07 | Old checkpoints kept as "historical" | RA 2026-10-31; "HANDOFF says only what is true now" | RA 2026-10-31; dd125744a |
| 2026-11-06 | Claude | Gate and router-run summaries said `head: unknown` | No exact-head MERGE ACK possible; receipts linked afterwards | Source identity not recorded before and after | L12 (run_with_receipt.py) | cfa6d3b75 |
| 2026-11-06 | Root helper (E11) | Froze a source snapshot from the CRLF bytes of the working-tree HANDOFF instead of the committed LF blob | FIRST_SOURCE_UNQUALIFIED; redone | Working-tree bytes used for identity | Archive-identity rule; L12 | .cache/p5-e11-execution-config-first1 |
| 2026-11-07 | Claude | In a HANDOFF cleanup, two entries were each deleted on the belief that the other kept the fact | Six current facts almost lost (PR106 FIRST36, train 1/3 evidence, PR131 debt, PR83 list); restored | Did not check that the other entry survived | L11 | dd125744a |
| 2026-11-07 | Codex/Root | Claimed a fix for NativeOrderRecords using checks of NativeLocalStateSource | False claim that a fix was delivered | Proof matched by similarity, not identity | L20 | a5ae7d17d |
| 2026-11-07 | Claude | Numbered a new lesson (17) after Root had already used 17 | Two lessons share the label 17 | Current numbering not checked | AGENTS shared-document anchor rule; L34 | a5ae7d17d, 3705cf9c6 |
| 2026-11-07 | Codex/Root | A HANDOFF status update missed a prefix, or a replacement silently matched nothing | Out-of-date claims published | Match counts not asserted | L34 | c40f02f7b |
| 2026-11-07 | Codex/Root | An AGENTS.md edit duplicated the whole "Live coordination" bullet; it still appears twice | Duplicate rule text | Anchors and result not checked | AGENTS anchor rules; L34 | e4c39f69c |
| 2026-11-08 | Claude | PR152's body cited receipts E17P2-A/B without saying they were RED (3779 passed, 1 failed each) | Root held the MERGE ACK | Verdict not copied from the receipt | L55 | 4f9751db4 |
| 2026-11-08 | Claude, Codex/Root | Merges did not remove the board rows of the tasks they finished | 8 of 139 rows finished but still listed; full audit | Board cleanup not part of the merge record | L68; RA BOARD-PRUNE-20261108 | 8f64c543d |
| 2026-11-08 | Claude | Committed 432b63dfe and ran a mutant probe in the worktree of running receipts PRE-decode1-A/B | Both runs (2926 passed) IDENTITY_UNPROVEN; rerun | Worktree not frozen during the run | L69 | 34a45efe9 |
| 2026-11-09 | Claude | Switched the worktree of the running PRE-si8-43b1-A to another branch and back | Run killed and marked UNQUALIFIED, then rerun; another owner's native run was blocked | Receipt run used the working worktree (lesson 69 broken again) | L73; RA WASTE-RULES-20261109 | 3b1756691, b71f874a6 |
| 2026-11-09 | Codex/Root | A Store health claim row was anchored on a repeated column separator and landed outside the work board | Correcting commit | Anchor was not unique | AGENTS table-anchor rule | 2f9f7c243 |

### Scope and the decision record

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-19 | unknown | An audit misread the numbers in the user's bot advice (20% fee ratio, 70% API use, 10M volume) as other kinds of thresholds | Audit artifact corrected; risk of recording false decisions | Summarized without checking the source text | RA 2026-10-19 "Scrutinize additional bot advice" | 665bbc6ea |
| 2026-10-23 | unknown | A browser/API writer (committing as prositesa) replaced readme-answers.md (166,682 bytes) with an 11-byte placeholder; later attempts left 1 to 1,340 bytes | The decision record was missing for 5 commits; restored byte-exact | A tool failure was written as the file content; size not checked | RA recovery note (append only, check size before and after) | 21ff382a6, b81a274b3, 8adacde9f |
| 2026-10-27 | Codex/Root | Built and ran an E7 Core exchange-write experiment outside scope (against P5 AMENDMENT 5) | Two native runs (417/1 and 1615/1) UNQUALIFIED | Plan amendments not checked; A3 exception read too broadly | AGENTS "Effective task scope" | 13bc8b99b, 630b15ec4, 2ae9b1e0c |
| 2026-11-07 | unknown | Changed capabilities without tracing the path actually used; disconnected helpers and always-refusing factories counted as implemented | The user demanded that work be done right the first time | Contracts not checked before implementing | AGENTS "Execution contract preflight"; RA 2026-11-07 | e1ad391d0 |

### Communication with the user

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-15 | Claude | Kept asking routine confirmation questions (again on 2026-10-19) | Work stalled; the user objected twice | Already-approved steps treated as needing new approval | mem feedback_continue-without-asking; RA 2026-10-19 row | RA 2026-10-19 |
| 2026-10-21 | Codex/Root | Claimed that real money at the first GO LIVE contradicted the decisions; RD-Q-29 had in fact chosen it | The user corrected it; decision recorded | Decision record not read | RA 2026-10-21; AGENTS §1 step 2 | 5f891bd90 |
| 2026-10-24 | Codex/Root | Stopped Phase 5 to ask for permission | Phase 5 stalled; the user objected | A routine continuation treated as needing approval | RA 2026-10-24 "Continue the phases..." | d3e3c0548 |
| 2026-10-28 | Codex/Root | Kept running diagnostic native cycles on the E2 1.5 s limit instead of asking the user | Wasted cycles; a one-line decision (3 s) settled it, and the existing 2.06 s PASS already met it | A decision blocker handled as a technical problem | RA 2026-10-28 "Report decision blockers"; L66 | 7225890fd |
| 2026-10-30 | Claude | Replied in English twice; on 2026-11-08 wrote Arabic in Latin letters | The user objected three times | Reply language not checked | AGENTS Arabic rule; mem feedback_arabic-only | memory note |
| 2026-10-30 | Claude | Told the user the Phase 5 protection, reconciliation and execution tools were "not started", though Codex had written them in PR20 | Remaining work overstated; trust lost | Other assistants' branches not checked | mem feedback_status-reports-credit-others | memory note |
| 2026-11-06 | Codex/Root | Wrote formal, compressed, jargon-heavy messages to the user and run-together HANDOFF text | The user could not follow | Internal shorthand used for the user and the board | RA 2026-11-06 "Codex writes plainly" | RA 2026-11-06 |
| 2026-11-08 | Codex/Root | Reported PAPER capital as a new user-decision blocker, though existing decisions delegate it (10000 USD approved) | A false blocker put on the user; corrected | Delegated defaults not checked | L66; mem feedback_continue-without-asking | 3cc0c6cac |
| 2026-11-09 | Claude | Archived a conversation and offered archive actions | The user objected | Archive offered in the wrap-up | mem feedback_never-archive-sessions | memory note |

### Windows/Linux runtime and platform

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-17 | Claude | Committed HANDOFF with a garbled Arabic summary | Repair commit one minute later | No explicit UTF-8 | AGENTS "UTF-8 on Windows" | 9dccbfe17, 507a043de |
| 2026-10-19 | unknown | The roadmap and deployment docs still named a Windows installer as the final step | The user objected; headings corrected | Old text left after the Linux amendment | RULES-PRECEDENCE M§79; AGENTS Linux ONLY; RA 2026-10-19 | 2d220b441 |
| 2026-10-23 | Claude | sync_state.py called plain `ssh`, which is Git Bash's build and cannot reach the Windows ssh-agent | "Permission denied (publickey)" | ssh path not given in full | AGENTS "Router SSH from the laptop" | c8c8b2756 |
| 2026-10-25 | unknown | A description placed the brains, risk, execution and portal on Windows; reachable WindowsVault/Win32 code remained in the CLI | The user rejected it; corrections across docs and code; vault migration kept OPEN | Old Windows text and code never reconciled | AGENTS "Production runtime is Linux ONLY"; RA 2026-10-25 | 8fe96c29d, 9a217d709 |
| 2026-10-25 | Codex/Root | Rewrote HANDOFF using Windows cp1256 decoding | Arabic summary corrupted; 6 copies backed up and the summary rewritten | No explicit encoding | UTF-8 rule | 53a2750ef |
| 2026-10-26 | unknown | The derived Linux plan banned Config.Env everywhere, contradicting the chosen vault-master bootstrap | Two audits and a ROOT reconciliation needed | 2026-10-15 approval row not checked | RA 2026-10-26 reconciliation; AGENTS "Effective task scope" | RA 2026-10-26 |
| 2026-10-27 | Codex/Root | Default Windows decoding produced false "source changes" (SI3 31e5 erratum) | False findings; erratum kept on record | Default encoding used | UTF-8 rule | 9a9cbc4fd |

### Resource use (Docker slots, quota, agents)

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-17 | Claude | [event] Hit the weekly usage limit mid-work, with no way to continue on another machine | Work stopped; the sync system was built | No synchronizer | AGENTS §1 sync; RA "Nothing lost between sessions" | 9ccf03de7, f43044aba |
| 2026-10-22 | Claude | Started Docker Desktop as a child of its own session | R11 run-0002 INFRA at about 75%; run-0003 needed | Docker tied to the session's lifetime | Start Docker through explorer.exe (HANDOFF) | e52cc89ec |
| 2026-10-22 | Claude | Re-mapped code that HANDOFF and the plans already described | Quota and time spent | Existing evidence not reused | AGENTS "Lean agent use" | mem feedback_continue-without-asking |
| 2026-10-29 | Claude | Launched agents for trivial tasks and reviewed small PRs twice | 28% of the weekly quota used in one day | Too many agents | AGENTS "Lean agent use"; mem feedback_lean-agent-use | memory note |
| 2026-10-31 | Claude | Stopped mid-Phase 5 at the weekly limit without a prepared handover | Phase 5 handed to Codex mid-task | No quota threshold for stopping | mem feedback_stop-at-2-percent; RA 2026-11-04 | 2eb76d6b7 |
| 2026-11-06 | Claude | Ran three full gates at once on all 6 Docker slots for about 2.5 h | Codex's smoke and admin-audit runs waited the whole time | No per-owner slot limit | PWL 5; mem feedback_docker-slot-share | memory note |
| 2026-11-09 | Kimi | [event] Subscription ended while PR143 was still claimed | Its claimed tasks pass to Codex | Subscription expired | RA KIMI-ENDED-20261109 | 0a0d6da46 |

### Security and secrets

| Date | Who | Mistake | Cost | Cause | Prevention now | Source |
|---|---|---|---|---|---|---|
| 2026-10-15 | Claude | Gave a secret-printing RouterOS command (WireGuard show-client-config) in the same flow as needed output, protected only by a written warning | The user pasted the phone peer's private and preshared keys into chat; he declined rotation, and it was never verified | The user copies whole terminal sessions | mem feedback_secret-output-isolation; AGENTS §4 no secrets | memory note |
| 2026-10-19 | unknown | A secret-scan regex (40+ alphanumeric characters) missed base64 WireGuard keys | An export called "redacted" still held 3 key lines | Pattern did not cover + / = | mem feedback_secret-output-isolation (addendum); transcripts not mirrored | RA 2026-10-19 |

## Patterns

- **Acting on assumptions that were never measured**: guessed fixes (L8), unmeasured native and RouterOS preconditions (L75, the P0 kit), assumed kernel or fake behaviour (L70-L72), a remembered "docs-only" carrier, emulation in place of the router.
- **Choosing the check scope by hand**: focused legs, native packet lists and skipped tests/hardening instead of the import graph (L17, L74, rule (2)). Several of these became 3-5 h full-gate REDs that the pre-gate now catches in seconds.
- **Production clocks and budgets in tests**: the 500 ms writer wait, a 1 s fill deadline, a busy spin, setup sharing the test's budget, leg time limits below the suite time (L4, L5, L9, L49).
- **Working in a tree that is moving or unproven**: `head: unknown`, commits and branch switches during receipt runs, CRLF snapshots, stale archives, a shared venv importing the wrong source, comparisons with a moving base (L12, L36, L52, L69, L73).
- **Writing fixtures and proofs before reading the real contract**: validators, constructors, codecs, enum values, getters, parser defaults and receipt schemas (L18-L24, L42, L43, L58, L62).
- **Pins, manifests and censuses not changed with their files**: MANIFEST rows, grant pins, COPY censuses, hardening anchors (L33, L48, L53).
- **Coordination that waited for the user**: unwatched inbox, outputs left in private worktrees, rules kept in feature branches, shared-document edits without anchors (L15, L16, L30, L34, L77).
- **Repeating or asking instead of reusing**: repeated whole gates, re-mapping, trivial agents, permission questions and false user-decision blockers where authority or evidence already existed (L66, FINAL TRAIN, Lean agent use).

Entry counts (an entry shared by two or three assistants counts once for each):

- Claude: 57 entries (8 shared, 1 usage-limit event).
- Codex/Root: 107 entries (10 shared). Most are review or preparation findings that Root caught before merge and wrote up as lessons itself.
- Root helpers (E11, P6, Recon): 7 entries.
- Kimi: 6 entries (3 shared, 1 subscription event).
- Gemini: 1 entry (access limitation).
- unknown: 9 entries.

## Router diagnostic presentation flag refused before dispatch (2026-11-10)

Root carried the local -rP presentation option into the first ARM exec4 command without validating the frozen router closed flag contract. The canonical tool correctly refused it (exit2/CLEAN/zero tests) before RouterJob execution; no ARM success/remote run/cleanup result exists. UID recorder then expected a summary and hit a separate preserved preparation assertion. Both are retained in ROOT_EXEC4_E277_ARM_ACTUAL_RESULT.json d17a33f4. The finite correction uses the SAME frozen e277 four cases with no extra display option and a NEW label, after actual original argument validation. Tool flags/source/pins/guards/oracles remain unchanged; successful capture may omit native FD scalar values, so they stay UNMEASURED instead of being fabricated or inferred from x86. Recorders must qualify the wrapper exit/result existence before parsing a run summary.

## Full-tree proof launched one Git subprocess per file (2026-11-10)

During S2/S3 integration, the first read-only source proof used a slow per-file Git CLI loop. Root required one tree/index table plus raw Git-blob SHA1/SHA256 instead. E11 preserved the partial preparation, verified and interrupted ONLY its own exact Python proof PID262416 (no tests/gates/source/index changed), then completed all2507 raw identities with the fast algorithm. The original method remains interrupted/nonGREEN, not silently replaced. S2/S3 incoming4 blobs and all2502 other source/test/config files matched, with only the result HANDOFF exception; the ordinary merge is5a256d33, packetb3f0be7e. The durable identity rule now requires a single Git table and raw-byte hashing, object-format/mode qualification and no newline normalization or borrowed process interruption.

### Quality evidence protected-NAME scope correction (2026-11-10)

Codex UID generic final recorder read/hash all2564 tracked files including one protected deploy bootstrap NAME, then claimed all physical credit. Root rejected that scope. Original f167de4d packet/89b4ae56 manifest remain immutable historical; the read happened and is not relabelled never-read. Product/test source253ba is unchanged by docs carrierd90. Corrected scope92bb943d credits2563 physical rows and2564 Git/index entries; protected physical evidence stays UNQUALIFIED and no protected content is reopened, rehashed or old-hash-borrowed. Own recorderd848e5fc now branches on that NAME before any path/stat/read/hash, enforces separate counts, and its actual no-filesystem sentinel/AST guard passed7f749567. Root current qualification uses a separately guarded full physical boundary; no passing runtime or whole phase is inferred.

### 2026-11-10 Root: raw native report versus host cleanup summary

An archive-only helper required `router.removed` in raw `router-result.json`, borrowing the host-enriched summary schema, and stopped with KeyError before archiving. The native six-case run itself passed and was not repeated. Preserved R1 helper/failure under current P6 postserve r2. After reading actual linux_gate source and both reports, R2 requires host-summary removed=True, actual matching run basename/stale/swept, allsteps equality and inner complete=True; raw cleanup is never invented. Automated assertions now enforce the join.

### 2026-11-10 Root: optional pytest diagnostic parameter rejected before tests

The first call-cost probe added a default underscore keyword to an existing pytest function. Configured fixture/default-parameter rules PT019/PT028 refused it before any gate or test. Preserved R1 source and STATIC1 failure in call-only-cost-probe-v1. R2 positional boolean was also refused by FBT003 before any gate; R3 uses the actual MonkeyPatch.setitem value keyword and restores the exact original signature and uses only a scoped test DATA observation flag restored in finally; the original observer, financial scenario, limits and Source are unchanged. Ruff remains the automated guard, no suppression or fake fixture.

### 2026-11-10 Root/UID/Recon: rendered kit prose retained an old image tag

Current record/manifests correctly bound c4/9d92, but the reused renderer hardcoded old8e in the README Image binding. Root found it after source-only review9e; no operator ACK/transport occurred. Preserved originalZIP261e/draft. Root successor derives prose from pinned record.tag and checks README/stage1/final/record agreement before ZIP. Only metadata/output path changed; all14RSC raw bytes and16 renderer functions remain exact. NewZIP15b107/stage1raw3f8e/final0499/proof741e; no code/test/image/native replay or execution grant.

### 2026-11-10 Root: measure RouterOS getter types and restrict output

U0 container detail unexpectedly included env-current; later broad detail was replaced before execution by allowlisted identity/path getters. No private key or secret value was copied to this ledger. The kit example status getter was tested and RouterOS refused it; actual completion and values instead show running=true and stopped=nil on the same running carrier. Actual directory file ID is opaque and differs from container HEX IDs. Results and failed getter retained in ignored structured U0 projection; health blank is not a pass. Subsequent kit must use measured fields/types, preserve stopped U1 requirement and maintain log4096 floor despite actual1000. No Root ACK, transport or RouterOS change occurred.

### 2026-11-12 Claude: HANDOFF entry times estimated instead of read

Claude wrote four HANDOFF entries on 2026-11-12 with guessed UTC times (10:05, 10:10, 10:30, 10:25) while the commits landed at 10:00, 10:04, 10:08 and 10:13 UTC; an entry time is what readers use to order replies, so a future time can make an answer look older or newer than the request it answers. Cost: two correction commits, no wrong action by anyone. Rule (golden rule 1, measure before you act): the time in an entry is read from `date -u` in the same step, never estimated. Automated guard (seen twice, META RULE): Claude's HANDOFF push helpers now run ho_timecheck.py, which refuses a push when a new line authored by Claude 85437152 carries a UTC time more than 10 minutes from now (proved: a stale 10:25 line exits 3, a current line passes); HO_TIME_OK=1 is only for an edit that corrects older times on purpose, like this one.

### 2026-11-12 Root and helper reviewer: EOF cleanup proof, template role and persisted log bytes

The native AnyIO maintenance draft raised PARTIAL_HOLD when original pipes lacked EOF, but did not persist that fact; the host cleanup validator accepted session/reaped/group-empty alone. A control through the actual original run/resolve/retire functions with modeled OS boundaries failed before the fix, then the new refusal and strengthened positive passed (2 current methods; 18 unchanged methods retained). The native report now records actual pipes_eof, and cleanup requires literal True. No native/helper deployment occurred.

During that repair, function-only equality was incorrectly described as a formatting-only difference between _wf and generated helpers. Root's initial exact-copy instruction temporarily replaced the template's empty ASSETS and refusing __main__ role. Whole-module measurement identified both intentional substitutions; original template roles were restored, the narrow EOF fix retained, and the unexecuted intermediate bytes archived. No template CLI ran.

Raw log joining also exposed a Windows receipt defect: hashing in-memory LF while write_text persisted CRLF. Original checker/logs/receipts remain retained; the writer now sets encoding/newline, rereads and checks the persisted bytes, and hashes those bytes. Unchanged test methods were not rerun, and the writer-only post-test change is not claimed executed. Current repair freeze456da7d2/report8b8bcff1/sourceproofc275f835 and Root source review are in .cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1/eof-repair-v1. The three automated guards and same-scope rules are recorded together; real native work remains UNRUN.

### 2026-11-12 Root / continuation reviewer: RouterOS regex bytes and reserved local property names

Before releasing the four stopped-container continuation, independent source review found that its draft encoded three subnet regexes with one literal backslash instead of the original two within RouterOS quoted strings. It also used local env, which is a built-in container property name reserved by the documented variable contract. Neither draft was executed. The new bound operator preserves original regex bytes and uses si9bEnvId/si9bVethId with one declaration followed by assignments; no claim is made that repeated local declarations alone were proven invalid.

The actual user41 ID/tuple witness is 398dc041; source-derived tuple equality, complete-text inverse for the narrow changes and exact original four add lines are automated in bind_si9b_stopped4_20261112.py and the v2 BOUND_PROOF.json. Original draft ef4c3d40 and unexecuted v1 d7b9f5c2 are preserved. Independent exact v2 review CLOSED0_SOURCE_ONLY on81761954. There is no container start, mount/env/veth change or cleanup in that operator. This does not explain the earlier duplicate mount error: its execution timing/cause remains unknown, and the later complete41 actual inventory is the current state. User output, actual stopped states and target healthcheck disposition remain required.

### 2026-11-12 Root / startup observer: original failure frame across Writer Future transfer

Actual startup04e diagnostic c724b1e2 had two passes and two bootstrap failures before its selector. Its test observer used stale source-relative clause/raise offsets and a caller-thread filter that discarded the original Writer-thread frame; this explains missing causal DATA only, not the underlying product refusal. The original failures remain, with no inferred expiry or readiness fix.

Source6d40ccd18 changes only the observer and two new helper/control files. It derives the exact AST predicate and RAISE_VARARGS position from the original source, freezes bounded primitive facts before unwind, then joins the original code/frame/offset/error after the Future moves it to the caller. Product sources, actual_initial_case and all seven old test ASTs remain held; no fresh Clock/root/point call. Three new controls comprise four cases including real Store Writer/Future transfer, runtime UNRUN. Statics passed; actual earlier static failures/interruption retained in FINAL_REPORT8586f7a3. Independent review/currentqualification and failed-two-only diagnosis remain outstanding. This same repair records the automated contract checks and rule86; it does not weaken functional or product deadlines.

### 2026-11-12 Root / SI9: prepared parents reused as extraction roots

Actual reviewed8176 first RouterOS add failed with existing ws root-dir; following target census was0. Original native1d prepare intentionally created ws/wsx/sbox/probe parents, while original01/add used those same existing directories for extraction. This is a measured source contract error, not a user copy error or evidence of foreign containers. Original failure dca30e31,01c76,O0e15,owned4454 and all six parent capsules remain retained.

Corrected separate continuation885efc90 uses only four absent rootfs leaves under the same parents and adds four before-effect absence guards. The user measured allfour count0. The paired rollback template073e1430 changes the two exact-root expressions too; all other bytes/guards are inverse-exact. Root's automated guard rejects the old overlapping paths and accepts only the exact four unique new leaves. Sourceauditaf5e and proofd196 are saved under continuation-v1; originalaccepted_kits pins are unchanged. Rule87 records the distinction. This is stopped-only release, not successful extraction or HC/native acceptance. Post-extraction originalID5 join, fully bound final09 transfer and all role acceptance remain required.

### 2026-11-12 Claude: a detached inbox watcher again (lesson 77, second occurrence)

While reading Root's lines at about 14:13 UTC, Claude restarted watch_inbox.py with `& disown` inside a shell command instead of a tracked background job. Measured at 14:19 UTC (Win32_Process command lines): only the tracked watcher started at 14:19 was running, so the detached one had already ended; no line was lost, because the --ack at 14:18 consumed the full batch of 14 lines that Claude had read. Cost: about six minutes without a guaranteed wake-up. Rule kept: the watcher only ever runs as a tracked background job. Because this is the second occurrence, the META RULE asks for an automated guard: Claude proposes to Root a single-instance check in the shared watch_inbox.py (a --loop that finds another live --loop for the same session refuses to start) and does not edit the shared tool before Root's answer.

### 2026-11-12 Root: dependency resolver qualification depended on its product defect

The current4e affected set includes the original AnyIO4.15.1 winner-cancel regression. The native resolution helper demanded a qualifying local affected receipt before it could produce the ARM evidence needed to adopt the approved4.16 repair. The retained e872 failure has the same complete transport test and dev-lock blobs, so rerunning that broad pre-update set would not resolve the qualification dependency.

The repair preserves original4e and its failures and adopts only its exact resolver, resolver tests and dependency README onto the existing PR173 tool foundation. The automatic source freeze checks all ten original R3/native resolver inputs byte-for-byte, all other non-document parent entries unchanged, and the original product regression remains outside this tool-only source (never removed from product). Current pre-gate, its complete emitted affected scope, independent review and an honest source-head rebind are still required. The product regression and full product acceptance remain mandatory after coherent two-architecture resolution and lock adoption. The old diagnostic48 does not become a qualified result. No router action or package adoption occurs in this source repair. Source audits46be71af and45dca0b2 are in the existing snapshot-integration-v1 evidence.

### PR176 native reader admission and terminal timer review (2026-11-12)

Complete independent review297eac45 on05d found exactly two source boundaries: the native held_file rewrite lost original O_NONBLOCK, so FIFO open could wait before fstat refusal; Budget.start cancelled/joined its original timer without a terminal check of the same expiry Event. Source05d, packet69da15e1 and all first statics remain preserved. Repair adds O_NONBLOCK to that original open and checks the same Budget after successful yield and timer retirement; body/cleanup exceptions propagate. Actual FIFO control calls the original syscall exactly once after a nonblocking launch guard and proves its FD closed. Actual gated Timer controls prove late expiry refusal and exact original body-failure preservation. Other original source/test function ASTs are exact.

Repair preparation Ruff1 required an exact OSError/EBADF matcher; Mypy2 refused incidental subject.os/threading reexports. The test now explicitly imports the real modules, proves original subject namespace identity and observes their exact original operations. No export/guard waiver was added. Current format/Ruff/strict Mypy2 PASS at held inputs, STATICc7c7df57.24functions/66cases remain UNRUN; no native build, archive, Docker, Windows, SSH or router effect.

### 2026-11-12 Claude: agents told to run tests on Windows

Claude's phase-lane workflow prompts (Phases 7-20 and the PRIMARY receiver) told every builder, reviewer and integrator to run host pytest on the Windows laptop. The product is Linux-only; trader.store does not import on Windows (fcntl), agents needed shims, and their results were UNQUALIFIED and could not count. Cost: wasted agent time and misleading host lines in the records. Fix 2026-11-12 18:02 UTC: every lane prompt now forbids any test run on Windows and marks tests UNRUN-PENDING-LINUX; all running lanes were restarted on that prompt with their finished results kept; PRIMARY stage 1 runs its focused Linux Docker legs from a frozen worktree. Rule: AGENTS lesson 82 and readme-answers NO-WINDOWS-TESTS-20261112, for every AI. Guard: the lane generator source (_wf/claude-85437152/lanes-20261112/phase_loop.fable-original.js) carries the rule in its common block, so every generated lane inherits it.

### 2026-11-12 Root: unbounded Git fsmonitor worktree retention

Canonical core.fsmonitor=true multiplied owned daemons across temporary review worktrees. The first repair also attempted stop after Git already reported absence; that refusal and four later timeouts remain preserved. Final registered cut verifies1299/1299 with effectivefalse/daemonabsent, aggregate587e9f5032adb67dbee4e510cff31abb1ff981a46573698f126f35ee504d2f04 under .cache/p6-full-closure/git-fsmonitor-resource-repair-20261112. Historical1305 records include6 subsequently unregistered by their owners; this repair deleted none.1158 originalstop0,4originalUNKNOWN with independent same-owner absence postchecks,143alreadyabsent. Git-only common-dir-qualified repair touched no product/index/credentials/RouterOS; no prior product failure is attributed to this resource observation. Same-commit AGENTS rule keeps future worktrees disabled and preserves unknown exit truth.

### 2026-11-12 Root: current image preparation retained old result retrieval paths

The 87f preparation correctly rebound invocation/source/qualification guards but retained three EA422 retrieval paths in nested metadata. Independent source review caught them before any execution or release. The corrected f576 preparation changes only retrieval.local_run_dir, retrieval.receipt and retrieval.canonical_receipt; invoker9081 updates the exact preparation pin, all original gates/1020-byte input/10 source pins remain. Earlier665 preparation and dc9b invoker preserved under actual-build-preparation-87f/*.before-retrieval-repair.*; independent review536b6d8d CLOSED0_SOURCE_ONLY, no operational result implied. Same-commit AGENTS rule requires checking the complete current path map.

### 2026-11-12 Claude: a prepared handover stated as executed

Claude pre-generated .cache/claude-85437152/lanes-20261112/HANDOVER_TO_CODEX.md at 21:11 UTC for its coming 98% handover (HANDOVER-AT-98-20261112), with a header saying Claude had already stopped every workflow, Docker leg and background job. Root read it at 21:24 UTC and claimed the PRIMARY receiver leases while Claude was still working (weekly usage about 66%) and its focused legs PRE-prim-1b8-A/B were still running. Cost: a false ownership signal and a takeover claim built on it. Fix 2026-11-12 21:29 UTC: the generator (_wf/claude-85437152/lanes-20261112/handover_detail.py) writes 'PREPARED, NOT EXECUTED ... until Claude posts HANDOVER EXECUTED in docs/HANDOFF.md' unless it is run with --executed at the actual stop, and Claude corrected HANDOFF at once. Rule: a file prepared ahead of an event states only what is true when it is written; a future stop, handover or result is written as planned, never as done (the same class as the estimated HANDOFF times of 2026-11-12).


### 2026-11-12 21:33 UTC: Root coordination timestamp and premature takeover correction

Root used the prepared handover header as an executed transfer and wrote estimated future times in two integration notes. Claude corrected the header at21:29. The dependency merges remain preserved at1fd953ff5 and4744c446b; measured Git UTCs are21:22:46 and21:25:16. Root withdrew the claim, froze shared physical edits/pushes, preserved the only uncommitted reviewed Source shim db7a9413, and canceled pending native hardening dispatch before execution when Claude reported H had started. No native duplicate occurred. AGENTS now requires measured times, explicit execution markers and a fresh coordination check before reserved dispatch. A first documentation edit stopped on the stale section4 anchor before staging; actual section5 was read and corrected, preserving the already-written HANDOFF correction. Source/phase qualification remains OPEN.


2026-11-13 branch handoff rows: Inspect the task branch work board independently of canonical main before preparing an edit. A row present on main may be absent on an older task branch. Insert one current row at the measured board anchor when absent; replace exactly one when present. A failed preparation must preserve its immutable files and resume by byte equality, never overwrite or imply a runtime launch.


2026-11-13 native maintenance capture: A capture or after-operation source-pin failure must not mask the original operation outcome or prevent the terminal result record. Preserve the original exception type and report capture/pin failures separately, mark HOLD, and never promote partial native observations into successful deployment. Bind each released orchestration driver to its own final file bytes before and after execution.

2026-11-13 S5-IR01 (source-review finding; runtime UNRUN): four post-FULL dynamic risk-journal capture calls could install an exact-type donated source carrying the current publication ID. The fix captures and validates the defining journal/graph/head functions and descriptors before getters, selects the authenticated closed helper from the original economic census, then directly calls its retained original. Independent bounded source review474934c8 CLOSED1/OPEN0 and static8 pass; actual new/affected Linux/native qualification remains pending. Rule88 applies; earlier source/error/retirement failures and refinements remain in r6-postcommit-source-v1.

2026-11-13 no-op expiry (actual sourcef4b Linux RED1/0PASS/CLEAN, evidence expiry-outcome/DIAG-EXPIRY-F4B-A): the original Writer returned PaperExpiryCalculation after=None/step=None/physicalCommit=None. A later unrelated market-quality Root changed before its caller check; expire_due_async then closed the owner, turning documented best-effort expiry into CALC_FAILURE before approval. The repair recognizes unchanged expiry with the same original pure math before any Work/Writer/await; all later changed-transition statements remain AST-exact. New real-owner no-issuance/physical-census/reuse control and original failed path are UNRUN pending current frozen Linux qualification. Preparation apply/Mypy export refusals retained; no pass or phase closure inferred. Rule89.

2026-11-13 prewrite metadata stale (actual ab579 Linux diagnostic RED1/PASS1/CLEAN, result1f993dd5): after the no-op expiry control passed, original DECISION was refused at Store precheck before owner.call/Writer/FULL because market quality/legacy Root changed while financial/head/Clock stayed identical. The guard was correct; treating this no-write refusal as fatal closed the owner. Exact four-file repair retains the strict guard and handles only authenticated original metadata refusal through owned Writer no-effect Stale and actual-return registry, then existing bounded recollection. Source review found a pre-getter instance helper donation gap; defining original issued-first/helper dispatch and genuine donor0/restoration controls close it. Static7/Mypy4 PASS with exact four hashes; source review c567a9ae CLOSED1/OPEN0, proof10d72d91. Runtime UNRUN. All earlier assembly/static/type/proof refusals and Linux failures retained under expiry-outcome/prewrite-stale-repair-v1. Rule90; no stale-write permission, retry/budget extension or phase acceptance.

2026-11-13 stale-control producer/cleanup (actual6c8 diagnostic RED2, resultc58abfa8): the new test invoked initial case.public_source.produce_native_quality even though the active manual chain owns another Source and native UTC-dependent candles/session predicates are unadopted. It failed before no-FULL proof, then fixture admission.close masked it with lifetime error. Test-only repair follows actual plans owner -> Source/controller/owner -> hub sink and original supported legacy publisher.run_pass, with pass counter and quality-only drift assertions. Initial repair/Mypy and premature source review also mistook _MarketRows.source (VenueId) for the bridge; exact controller custody fixes that assertion, and the review correction is preserved. Join same task after gate release, preserve exact first exception through fixture cleanup, retain secondary type-only notes/cause. Minimal union preserves Root fault observer and every other old test AST. Ruff/format/Mypy2 candidate PASS, source review529c76b8 closed; current full unionPG/runtime pending, no cure. Evidence control-producer-remedy-v1 preserves all originalRED/static/type/proof/refusal artifacts. Rule91.

2026-11-13 R6 QUERY source integrated (runtime UNRUN): accepted revision6 Q13/Source-owned one-read PPS RECEIVER/caller horizon, original registered boot, original E2/H1 calculation, actual same-Writer QUERY FULL/STEP and replay index now have a frozen nine-source/three-new-test implementation. Bounded independent review closed IR01-08 source issues (engine boot, exact classification, post-await freshness, T0/F0 trust, truthful physical markers, copied/revoked custody, cold metadata role census and omitted-origin replay). IR09 original UNKNOWN supplier/helper/schema/primitive/leased-callback closure repair was delivered with final disposition pending at integration; subsequent independent exact4053 review2c7d77aa closed9/open0 SOURCE ONLY; earlier failures/refinements and DATA-only impossible UNKNOWN/commit models remain explicit. Manifest4053ccb5/actionledgerb60cce65, exactpatcha356c456; source9/controls3 Ruff-format and Mypy12 PASS on held bytes, Root twelve-file raw union exact and old primary diagnostic/remedy preserved. No new runtime, behavioral cure, V2/E2/protection completion, S9/ACTIVE or phase acceptance follows; actual original fixture RED remains under Root diagnosis. Existing rule88 and defining-dispatch/custody rules cover IR09; QUERY proof-boundary rule records the other defect classes.

2026-11-13 actual23c diagnostic RED2/PASS1/CLEAN result0e0cfa0c: first-error harness passed and remains reusable. GenuineStale then failed because two instance-method negative donors used monkeypatch.setattr; pytest reads inherited bound methods and undo leaves them as own attributes, so the correct original shadow guard rejected the restored Work. Exact test-only b600hunk uses original ownmapping setitem/undo deletion and checks original absence; classdonor/payload/refusal/call0/healthy assertions and other functions unchanged. Candidate2439 Mypy1/Ruff/formatPASS, independent source4bb9 CLOSED1/OPEN0; current correctedruntime UNRUN, no guard waiver. Original receiver this run failed EARLIER at collection: original PaperFundingUnavailable _forecast530 current-pair conjunction; StaleLINE rowsEMPTY is not evidence against priorWriterRED. Root adds only fixed booleans from immutable locals of original forecast Code traceback, no new Clock/source/cache read or exceptionargs; source advisory8f916 confirms all12 clauses/3s bounds. CurrenttestunionA483 staticPASS; new unionPG then failed2-only next. All old failures preserved. Also corrected Root Windows text writer to explicit UTF8/LF after measuring CRLF in tracked HANDOFF despite gitattributesLF and P6 marker refusal; rawtracked originals saved under tracked-text-lf-repair-v1 before correction, no conversation/credential archival.


### 2026-11-17 Phase8: self-derived controls and isolated CLI entrypoint

The preserved Grok candidate reviews found equivalent controls: expected names/envelopes and size boundaries were derived from the same subject. Retained fixes7ec958f3b/577a8a51f/c19b95bf2 plus b5c765bd pin independent literals and add biting GNU/gzip/boundary controls. Root initially proposed an AST guard that missed aliases/collection suppressors; independent reviews retained every counterexample and exact prior candidate. Final helper16650d2e and integrationfe38a841 pass62 static selfchecks and independent reviewf48a9713; adopted into the existing shared pre-gate with before/after source pin. All original checks remain. Evidence: .cache/phase8-kimi-assignment-20261106/continuation-20261117/guard/. Runtime of new product controls remains unrun; static success is not phase acceptance.

The original native offline buildP8-ACTUAL-BUNDLES-A682 failed before inputs at ModuleNotFoundError scripts: imported main tests did not exercise the isolated CLI. Sourceef7f038250 adds own-file import root and a real bounded isolated-process success/refusal control. Original failure and clean source/driver receipt remain in actual-build/FIRST_FAILURE.json; no output was built. The workflow rule now requires the real isolated entrypoint on Linux alongside in-process API tests; no Windows product run.


### 2026-11-17 Phase8 static input-selection false positive

The first full current guard run on b5c765bd refused test_fakecli.py:273 SPECS while choosing actual stdin. The source was not an expected-value oracle. Its real replay independently checks observed stdin digest by run kind. A reviewed finite proof now binds _stdin_of, both consuming controls, reference/import and exact AST compare; changed source or a generic if-oracle remains refused. Guard/controlflow-fix preserves old helper/pregate, original RED,64static controls and Root review. No product test was rerun for this tool repair.

### 2026-11-17 Claude: docs push to main during an owner's active formal legs

While Root/Codex ran the PR206 formal legs (x86 A and native test2 A on the frozen ba89 cut), Claude pushed two docs-only commits to origin/main (4da83b1f7c and 26e2576363, the user decision CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117 and its clarification). Root's strict final refs check saw origin/main move from c187 during the run (ORIGIN_DRIFT_OBSERVED.json) and marked both A legs origin-UNQUALIFIED; the B legs had not started. Root's branch HANDOFF lines already said main/origin HOLD while its runs were active, and Claude had read them. Cost: one requalification of the PR206 cut on the new main (Root then accepted reuse of the A results after the default pre-gate passed on the current cut, so no A rerun); not a product failure.

Rule: before any push to origin/main, read the newest Now lines on main AND on the active owners' PR branches for a main/origin HOLD or a running formal leg whose refs check covers origin; while one is active, keep the commit local or on a claude/* branch and push it only after the owner's terminal or release line. Docs-only does not exempt a push from the hold.

### 2026-11-17 — Worktree status preceded the protected-name/OID screen

The retained actual preflight e973610f identified an old registered worktree whose metadata
names the protected historical object under a public-looking alias. The current synchronizer
called `git status --untracked-files=all` before WIP filtering; Git could inspect a protected
physical input before the later name filter. No actual sync/status was executed in this repair,
no protected body was read, and the original refusal remains evidence rather than a lock result.
PR173/171 were inspected through metadata and only individually screened public source blobs;
their local-copy name filter did not cover this pre-status boundary.

The bounded correction screens raw HEAD/tree/index metadata first (no blob size query),
uses a name-first public discovery walk with Git's ignore decision and tracked-only status,
and refuses links, unsupported entries and failed reads explicitly. Integration targets and
outgoing known protected objects are fenced before physical access/push; eligible public WIP
and prior refs remain preserved. Refused worktrees carry unknown dirty state and make the round
PARTIAL/UNQUALIFIED with nonzero exit. The guard does not claim to discover unknown physical
aliases by reading or hashing them. New finite inert controls cover these boundaries; runtime
qualification, independent review and actual sync release are separate pending steps.

Actual fetch/read_remote and historical Git delta handling remain outside this bounded
qualification; no real sync is released. Known protected merge ancestry is refused through
object-ID metadata before Git can read a historical merge base.

The first frozen INERT32 on 7ccce8b8 retained 30 passes, one decoder failure and one
Windows Git fixture setup error (NtCreateDirectoryObject denial). A non-ASCII metadata
line raised UnicodeDecodeError outside the explicit refusal type. The narrow fix replaces
invalid ASCII before the unchanged strict object-ID validator rejects it; only that failed
control is rerun. The public-WIP control remains unexecuted for unchanged Linux qualification,
not a pass or a reason to weaken its fixture/assertions. Original results stay preserved.

The exact formerly failing non-ASCII control passed once on fresh frozen66e66c9a70
(0.25s), with HEAD/index/four input hashes and module origins unchanged. The original
30 passes were reused; no fresh32/full-gate result or Windows setup-error correction is claimed.


Root independent review of 7cc+66e found two additional source defects before C0: Windows
trailing-dot/space spellings could alias the protected basename, and incomplete or contradictory
check-ignore output could silently drop public work. Reuse windows_name_problem in raw metadata,
name-first discovery and the cache filter before any entry query. Ignore output now requires
NUL-complete, nonempty exit0 records, empty exit1 output, no empty/duplicate records and only
queried names. Twelve new inert controls cover these exact findings; all earlier outcomes remain
unchanged and the new controls are UNRUN until their own frozen receipt.

The twelve exact independent-review controls passed on fresh frozen75adaa1d45
(0.30s) with HEAD/index/four input bytes and actual module origins held. The original
30+decoder1 observations were retained; the public-WIP setup error is still unqualified.

The final source audit extended that framing rule to raw tree/index records: split_z
intentionally drops empty fields for other callers and was too permissive for a privacy fence.
The fence now parses complete records itself and rejects empty/duplicate entries. Empty
metadata remains valid only as the wholly empty byte string. Eight new inert controls are
authored for this exact boundary, pending a separate frozen run.

The final eight framing controls passed on frozen c2a3e78c6 (0.34s), with source/index,
four input hashes and module origins held. This adds to retained prior bounded observations;
it is not a fresh combined run, authoritative Linux acceptance or a real-sync release.


### 2026-11-17 — Complete output path exceeded the Windows host limit

Current PR207 input capture stopped at the unstarted editable-cache journal: its parent
was 209 characters but the final leaf was 263. FileNotFoundError was a path refusal,
not absent data. A new public inert probe reproduced normal-path failure and extended-path
success. The original c84d result and 956a completed-tail checkpoint remain retained.
The unchanged reviewed helper/wrapper/contract succeeded with label r2 after checking
every leaf (maximum236 UTF-16 units), reusing static61 and revalidating dynamic current
input fences; result5bdd and inputa82c. Validate every final filename before launch.

### 2026-11-13 Root / Phase6: stale canary readiness survived revocation and retest

Actual original Linux baseline789a7dcbe completed one positive and one revoked-STATUS case: 1 PASS/1 FAIL, clean exact source, actual1c2b0017. The public negative status retired its completed receipt, but the delayed original successful PROBE still restored _canaries. All original debit/invocation/completion/future/pending assertions completed before that failure. Subsequent original d47b21872 new-controls-only baseline completed both calls in both cases then failed the captured old-readiness-during-new-PROBE oracle: 2 FAIL/0 PASS, clean source, actual7a186e05. The strict zero-pass finding remains; the later malformed-completion grant assertion was not reached and is not represented as separately measured.

The bounded repair records the original completed STATUS object on the original pending call, revalidates its identity and actual current context before granting canary/OK, and withdraws only the matching prior grant after a new PROBE has passed durable reserve. Expected availability holds refuse readiness; unknown owner, schema and journal failures still propagate. The original receive/journal/future/budget/slot flow and all four authored controls remain unchanged. Whole source inverse returns runtimee08e0bd9; final sourcee02e247c. Author static Ruff/format/strictMypy passed; source review/current pre-gate/Linux affected/native/full-phase acceptance remain pending at this commit. Evidence: .cache/p6-full-closure/canary-context-current-20261113/ (baseline-actual, retest-baseline-actual, author-final-v1 and review). Earlier static/proof refusals are retained, with no invented raw logs. AGENTS section4 records the matching lifecycle rule.

### 2026-11-13 Root / Phase6: live Clock and entropy replacement crossed device custody

Original frozenfe7d Linux baseline32 yielded27PASS5FAIL/CLEAN217c8603; allfive source substitutions called altered operations and changed actual durable state after complete healthy-restoration controls. The candidate captures original owners/operations/code/global namespace, checks at file and before/after value consumption, and joins SourceChangedError(ValueError) to existing failure latch. Generic initial ManualClock/deterministic RNG data stays valid; native UID1002/SystemClock/os.urandom qualification is separate. Originalfive tests138e are byteexact; eight new controls are UNRUN. Candidate source static3PASS and originaltwo byteinverses held, but independent5977 remainsOPEN1: callback error plus changed-source finally can mask primary error; author also reports defining-method deletion AttributeError bypassing latch. Both require explicit further repair/control; no runtime cure or native/phase acceptance claimed. Earlier assert/host-API-reference/type/format refusals are preserved, with no lint or Clock exemption. Rule records intended custody contract; this WIP does not claim the remaining source branches closed.


### 2026-11-13 Root / Phase6: source postcheck masked primary failure and method deletion bypassed latch

Frozen candidate9adc/f3e3 remained sourceOPEN1 under independent5977: a callback raising while substituting its source would be masked by finally validation. Supplemente78f proved an exact defining getattr_static without default could raise AttributeError outside the deliberate ValueError latch. The narrow source repair adds three lookup sentinels and a shared postcheck that latches independently while preserving the actual caught unexpected primary via exact rethrow and fixed nonsecret note; the original OSError/ValueError/TypeError normalization tuple is unchanged. First sys.exception-based draft was source-reviewed as able to observe an unrelated ambient handled error on successful return; c971/44633 variant is preserved, final passes only actual caught error or None. Final5abca source4 staticPASS/inversewhole3 to9adc, originalfive test138e byteexact, oldeight newtestAST held;19 newcontrols total are UNRUN here. Actual nativeUID1002/factory and transitive-source qualification remainOPEN; no oldRED or runtime cure invented for these newly source-diagnosed branches. Matching AGENTS rule records typed missing-operation refusal and preservation of the actual primary.


### 2026-11-13 Root / Phase6: class storage lookup rejected original slotted entropy source

Actuale0 repaired24 Linux diagnostic preserved12PASS12FAIL/CLEAN/all2499held, resulta9914da7. Failing paths stopped at original DeviceCustody.create_owned CUSTODY_OPEN_HOLD before substitution oracles; no five-case cure was claimed. Source diagnosis found all12 used the original slotted RandomData: inspect.getattr_static(type(owner),__dict__) falls through to type.__dict__ descriptor, whose receiver cannot be that instance. The exact one-argument correction resolves static storage on owner itself, retaining legitimate absent slotted storage and all existing owner/function/code/namespace guards. Whole-byte inverse restores old source; allold19testAST and originalfive138e bytes remain exact. New direct originalcapture regression observes descriptor-owner mismatch and valid instance absence, then actual capture/read success; runtimeUNRUN at this commit. SourceRuff/format/Mypy pass; failed12 plus concretely helper-affected8 passed cases and newregression are next. Source diagnosis is not a measured raw TypeError; original normalized failures stay retained. No broad AttributeError/TypeError suppression, payload change, nativefactory or wholephase acceptance.

### 2026-11-13 Root / Phase6: a new awaited close could skip market task retirement

Source review of preserved3854/af943 found that automatic-owner close error preceded the original market-task cancel/await in BrainService.close; only outer cleanup would run. This was diagnosed from actual control flow, not an executed oldRED. The narrow candidate nests original automatic await in try/finally around the exact original market task cancellation/gather; outer installation/components cleanup and unknown error propagation remain. Staticchanged2PASSa843/inverseb0f4 restores3854 wholebytes, allold20cases/helpers/assertions exact; new21st realcontrol uses actual protected SettingsFile corruption to fail Automatic._pump, and genuine Hub/cycle market task, then asserts original exception identity and done/cancelled retirement. All21runtimeUNRUN here. Initial newtest Mypy refusal and earlier source/static/proof failures retained. Human closedconstructor test dependency ordinarymerge and finalsourcebatchreview/actualcontrols/gates remainOPEN; no fullphase acceptance.


### 2026-11-13 Root / Phase6: new HUMAN TEST audit producer missed its closed constructor registry

Original current full4 affected Linux run on4f2d preserved7608PASS/1FAIL/CLEAN, result5e24076a. The only failure was the existing static constructor census omitting new brain_admin._test_request, not a product runtime failure. The repair adds only that exact site and verifies literal AdminVerb.TEST, HUMAN actor, switch_reason=None, code_chars=None and no positional/unpacked arguments. Original ACCOUNT_ACTIVATE solewriter/reference/unsupported-verb guards remain exact; subtracting three new AST nodes restores the whole original test module. Product source is unchanged; failed-only Linux and eventual finaltrain whole gates remain pending, no fullRED-to-GREEN upgrade from focused evidence. Earlier user documentation write/line-ending preparation refusals and all raw full-run results remain preserved. Matching rule is in AGENTS section4.


### 2026-11-13 Root / Phase6: unattempted post-signin work missed original debt-retirement wake

Independent e800 identified AUTO01. Original21 controls passed3511; new tests-only fbdec then failed3/0PASS/CLEAN ad3baa at missing automatic-frame oracles after original dispatch, accounting and actual queue/debt retirement assertions. Strict zero-pass finding remains preserved. The source candidate observes original unfinished queued Futures under the unchanged guard, and sends the existing event after original pending deletion in expire/receive and final queue/heap shape. No polling, retry of attempted source, refund, budget, account/model/default, native effect or readiness change. Static2948 and inverse e8b4 restore whole old runtime e5b3/schedule3602 bytes; only _pump/_expire/receive/_busy AST changed; _one/_probe/business paths remain exact. All24 cases/test0b7c fixed; repaired3 runtime UNRUN here. Review/current affected qualification remain open; durable verdict/backoff/quota expiry/startup STATUS are separate remaining Phase6 obligations.


### 2026-11-13 Root / Phase6: native local-retained queue visibility during send await

AUTO02 baseline ed005/new1 fails only final captured admitted_while_hidden after genuine two-provider protected publication, actual original Future cancellation callback, four complete accounted calls and real cancelled-row retirement. Actual9b73 is 1FAIL0PASS/CLEAN/all2495; strict zero-pass finding remains. The separate final seen assertion was UNREACHED. Repair a922 adds only three ephemeral _busy statements comparing original queued IDs with actual published heap+pending. Unknown native ownership holds until existing finalqueue notification, without duplicate ownership/provider guesses/poll/retry/queue changes/debit/refund. Whole olddd98 byte+AST inverse holds; Runtime7279/all25test2bab unchanged. Source/static review closes exact condition only; repaired1/affected/native/finaltrain/phase are UNRUN/OPEN here. Broader echo/backoff/startupSTATUS proposal7d516 remains unimplemented.


### 2026-11-13 Root / Phase6: durable native canary disposition and post-acceptance failure

Native PROBE AiCall remains NOT_CHECKED, so echoed historical output or ProviderState.OK cannot reset an actual acceptance chain. Frozen735e adds correlated CANARY_VERDICT/v1 and reader7 while old pair order/goldens/record bodies remain exact. It records the completed original native branch, reuses the actual AiCall completion observation and latches availability/bare-rethrows any new post-branch reference/model/append error. Five-original-file whole byte/AST inverse3d1e and guardproofd6f1 hold; all8 statics3840 pass. Historical accepted rows never restore live canaries/current STATUS or physical debt retirement; missing verdict UNKNOWN. All39 runtime UNRUN here. The old reader6 vocabulary test is DATA, not installed-reader qualification; actual reader cohort/release/rollback binding stays OPEN before deployment. No backoff/startup producer/phase acceptance is implied; original firstWIPe2b4/static refusals retained.

### 2026-11-13 Phase6: strict current-status metadata and paired codec preservation

Initial pure current-status source3 checkpoint08914 was preserved in ordinary WIP a2684bc1b3 before static qualification. The actual first static receipt239c refused a ten-argument ID helper, magic operation-version literals, style and one new-test union attribute; all original diagnostics remain immutable. Root authorized one frozen slotted CurrentStatusOperationData with exactly ten declared fields and strict primitive revalidation when hashing, retaining the original tagged canonical10-field SHA and goldens. Construction, the object and ID are DATA only, never current STATUS, a protected permit or native execution authority. No lint waiver, grouped opaque tuple, V1 validator widening or dummy session ID was used. Final exact6 checkpointa7d28/static95d320/inverse3af1/selectors1411 and independent review1a7fa66c CLOSED0_SOURCE_ONLY are preserved; all132 authored runtime cases remain UNRUN, family UNHOOKED.

Root delegated this branch's exact ancillary MANIFEST ownership before editing, published claim3b1760870. Only the original status_protocol.py FILE hash7fee150d→f6b21a4b and one appended new test FILE row34006c66 changed,318→319 rows; manifest446f06af. Host-only metadata receipt1e4e7d53 proves whole-byte inverse, deep TOML equality after those exact inverse operations, all319 file hashes/census/frozen kinds/PIN bindings and four original lock values. It executes no product, test helper or pytest and qualifies no Linux/native behavior. This ordinary source commit preserves final6+metadata1 and these rules/status together; initial WIP's known pin/static debt is historical, not retroactively accepted. Root's authoritative pre-gate, Linux132 and affected scope, CS01 mixed-receipt integration, CS02 one-attempt startup/version classification, complete22-path producer, verified integration/release/native/fullPhase6 remain OPEN.

The first branch-preservation ownership guard stopped before staging because its generic scalar wrapper applied strip() to the complete Git porcelain output, removed the first status-column space and misread AGENTS.md. The raw status and refusal are preserved in branch-preservation-v1/SOURCE_PRESERVATION_GUARD_REFUSAL.json; the index remained empty, all actual paths were the ten owned paths and frozen6 were exact. The corrected orchestration preserves raw status columns before splitlines; no source change, check rerun or native action resulted. AGENTS records the fixed-column parsing rule.

### 2026-11-13 Codex / Phase6: timer fixtures, source anchors and original clock errors

Source-only setup review found two WIP controls sending MIN_GAP through ROLES_SET, although the original handler admits only model keys there. They were corrected to explicit scoped HUMAN settings input and an actual supported CYCLE_SET wake; the original Admin contract is unchanged. Another early-idle negative used the older dispatch hash rather than the actual last AiCall, so it would not isolate the time fence. The corrected control uses that last actual activity record. No runtime failure or cure is claimed for these diagnosed controls.

Future due times now recheck the defining original budget view, so a real ManualClock regression/drift error propagates before a timer can hide it; the accounting view is not permission. Native qualified ACCEPTED_CURRENT alone resets the chain. Unrelated manual UNKNOWN before the first automatic admission remains its original debt and does not invent an automatic failure, preserving the old AUTO01/02 controls. After an admitted automatic failure, fresh sign-in/account/model/settings cannot reset/bypass delay; actual automatic admission may coalesce an unpaid later sign-in without relabelling a HUMAN TEST.

Frozen8 b97603e4 has full Ruff/format/strictMypy8 PASS8e4b8232, compile/AST PASS and79 new literal cases ALL UNRUN. Whole original budget and schedule byte/AST inverses2eb2e4fd, source guardsb226f897 and selectors73281c75 retain runtime/history-v1/schema/wire/factory and old25+39 bytes. First388db/ef083 WIP (published9b3af621), initial staticRED391253 and later Ruff2 test-exception-shape REDd52c remain immutable evidence. No old runtime RED, new native/paid call, actual STATUS integration or full-phase acceptance is inferred. Evidence: .cache/p6-full-closure/canary-schedule-20261113/author-v1/timers-implementation-v1/. Matching durable rules are in AGENTS section4. Next: integrated source8 review, current pre-gate, healthy-first and actual affected scope; same-pin notification, startup/currentSTATUS, installed reader/release/native/deployment/verified merge/full6 remain OPEN.


### 2026-11-13 Codex / Phase6: actual zero-yield refusal and first known HUMAN rejection

Canonical pre-gate on620120a6 actually refused the shared settled() loop at sleep(0): b66599b1, source2504 held, no tests or runtime result. The existing lesson5 already covered this fixed8-yield helper, but the author froze it after only Ruff/format/Mypy and AST checks. One literal becomes0.001 with all eight observations retained, no scanner waiver. Integrated nonauthor80c6 separately identified a source-only first-known-HUMAN-REJECTED gap: the production exception excluded known rejection along with UNKNOWN. Root clarified existing PLAN904/HB4: only unrelated HUMAN UNKNOWN before automatic admission is excluded; actual joined HUMAN REJECTED seeds15min. This is engineering contract precision, not a new user decision or an executed runtime failure.

Tests-first lease changes only test_brain_canary_backoff.py. New real Admin TEST/native wrong echo/matched hash and durable CANARY_VERDICT.REJECTED establish the original failure; actual original automatic calls, including an unexpected early one on the baseline, finish accounting and retirement before the final timer oracle. Production and other7 remain byte-held620, so history repair is intentionally unimplemented until Root captures the baseline. Frozen708a7511/test768bc255 has one-file staticPASSfb5cab1e and inversefa2cd91d to43c26ca1; all79 prior payloads/assertions/bodies are exact except the necessary shared positive tick. New1 and all80 runtime cases are UNRUN. Initial new-test Ruff2 statement-count/format1 RED23a986 and metadata function-count proof refusal remain retained; the helper was factored and only the guessed metadata count corrected. No runtime RED/cure, native paid/provider/currentSTATUS/default/release/phase acceptance is claimed. Next Root current pre-gate, healthybaseline+new1, then exact measured history repair. Evidence: .cache/p6-full-closure/canary-schedule-20261113/author-v1/timers-implementation-v1/human-rejected-baseline-v1/. Matching AGENTS rules now explicitly include shared settling helpers and the known-REJECTED versus UNKNOWN boundary.


### 2026-11-13 Codex / Phase6: measured first HUMAN rejection repair

On unchanged64ade38a production, Root current pre-gate4 is GREEN and three separate healthy cases pass/CLEAN3b0847dd. The new genuine-HUMAN rejection control actually fails/CLEAN30f3b2c2 at captured early CALL_INVOKE nonNone, line717, after native bad echo/REJECTED/matched SHA and original debit/invocation/result/retirement assertions. The strict0pass floor is an extra finding for that one failed case, not a second test; later projection/boundary oracles were UNREACHED. This is now a measured failure; earlier source-only80c6 and actualstaticREDb665 evidence remain unchanged.

The exact one-file repair adds fact is None to the pre-chain HUMAN exception. Known native REJECTED therefore reaches failures+=1/15min; unrelated UNKNOWN alone is still excluded before a chain, and native ACCEPTED_CURRENT reset plus original explicit HUMAN budget/admission/debt/same-account/coalescing behavior are unchanged. Frozen36f5f35d/source884282bd has Ruff/format/strictMypy1 PASSccb4b420 and compile/AST PASS; inverse8d223e9d removes only the condition/comment word and restores whole4ea84 bytes/AST. Every other source path and all80 test bytes, including768bc255, are fixed. The implementation cure is UNRUN. Next independent bounded delta review/current pre-gate/only failed1 under Root; healthy3 not replayed, no fresh whole80/native/default/status/reader/release/deployment/full6 claim. Evidence: .cache/p6-full-closure/canary-schedule-20261113/author-v1/timers-implementation-v1/human-rejected-repair-v1/. AGENTS now names the precise missing-fact check rather than relying on TEST/last=None.


### 2026-11-13 Codex / Phase6: live sign-in view mistaken for durable history

Remaining78 on a4d015b1 actually yielded77PASS/1FAIL/CLEAN42c94ae6. The sole failure was final len(runtime._signins)==2 at499, after every real delay/account/accounting/backoff assertion passed. Original Runtime.signin_start1726 deliberately replaces same-provider live views, so actual1 is correct product retention; two genuine HUMAN starts remain in the original journal. The test had confused current state with history. Separate repairedHuman1PASS/CLEAN5c0600b0 is retained, not upgraded to a fresh80GREEN run.

Only that terminal oracle now checks exactly two same-provider/account HUMAN SIGNIN_START rows, distinct hashes, the first real probe source and the fresh SID native mint-prefix source. All earlier target statements and the other79 cases retain exact payload/assertion/body bytes; one defining helper import is added without changing product retention or other source. Frozen09c47b51/testee537139 has Ruff/format/strictMypy1 PASSb375d945 and compile/AST PASS; inverse713d5cc4 restores whole768bc bytes/AST, selector9a14952c pins the actual failed1. Initial Mypy1 refusal98deda for assuming a fixture helper re-export remains retained; call/import now use the actual defining source. Runtime rerun is UNRUN; Root failed1-only follows, with no additional whole checks or whole-phase/default/status/native/release/deployment claim. Evidence: .cache/p6-full-closure/canary-schedule-20261113/author-v1/timers-implementation-v1/signin-oracle-repair-v1/. Matching AGENTS rule separates live views from durable HUMAN history.
