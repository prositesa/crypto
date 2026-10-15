# Step 1b - configuration: deferred keys, accepted engineering bounds, departures

Date: 2026-10-09. Owner: configuration area (`src/trader/config/`), review fixes F6, F13, SWSC-02 and SWSC-11. Scope: what the Step 1b registry deliberately does not hold, the numeric bounds that no document id fixes, and the places where the code departs from the wording of a document. Every statement here is checked by a test in `tests/unit/config/` (named in each section); a statement that no test checks says so.

## 1. Why this file exists

`keys.py` registers the Step 1b subset of the documented keys. An unregistered key is refused as unknown (fail closed, DP section 6: "unknown keys rejected"). Before this file nothing listed the rest, so a default that a user answer fixes had no home in anything executable: the phase that adds `exec.entry.resting_allowed` could have written the old default (false) and no document or test would have named the user's answer (RD-Q-33, EXECUTION EX-34: resting limit entries are allowed from the start, so the key defaults to true).

## 2. Deferred keys (key, owner phase, default, source id)

Source: `trader.config.deferred.DEFERRED_KEYS`. The table below is generated from it (`render_markdown_table()`); `test_the_evidence_table_is_the_rendering_of_the_code` fails if the two differ. To regenerate, run `.venv/Scripts/python.exe -c "from trader.config.deferred import render_markdown_table; print(render_markdown_table(), end='')"` and paste the output between the markers.

What the tests (`tests/unit/config/test_deferred_keys.py`) hold true:

* every row is refused as unknown (`Registry.resolve`, kind `UNKNOWN_KEY`) until `keys.py` registers it, and once registered its default equals the row's default (a registered `exec.entry.resting_allowed` must default to true; the test types that answer-bound default in again from `spec/readme-answers.md`, so deleting the row does not remove the check);
* each row lies in a GL 2.14 namespace of class H with AI reach NEVER (a phase that registers the key will not meet "no GL 2.14 namespace row covers the key");
* every key named in the EXECUTION section 13 table and in the DEPLOYMENT_DESKTOP section 6 key table is registered, or listed here, or an open family listed here (the two documents cannot gain a key that nothing lists).

The owner phase is PROPOSED: it is the first phase whose deliverable column in ARCHITECTURE section 9 names the component that reads the key. That phase's Design step confirms or moves it. `Answer` names the user answer (`spec/readme-answers.md`) that fixes or limits the row (RD-Q-33 fixes the default of `exec.entry.resting_allowed`; RD-Q-29 makes `protect.preplace.enabled` inert; RD-Q-19 takes the second factor away from `runtime.dash.stepup_validity_s`); it is empty where only the document's own proposed default applies ("proposed default - to be calibrated by evidence", GL 0.1 rule 4).

<!-- deferred-keys:start -->

| Key | Owner phase | Default | Answer | Source |
|---|---|---|---|---|
| `exec.intent.ttl_s` | 5 | 60 |  | EX section 13, GL 2.11 |
| `exec.intent.max_revisions` | 5 | 3 |  | EX section 13, GL 2.11 |
| `exec.risk.max_verdict_age_ms` | 5 | 5000 |  | EX section 13, EX-03 (the report wait stays below the shim deadline) |
| `exec.report_wait_ms` | 5 | 8000 |  | EX section 13, EX-03 (the report wait stays below the shim deadline) |
| `exec.http.write_timeout_ms` | 5 | 10000 |  | EX section 13, BX-CFG-02 |
| `exec.settle_window_ms` | 5 | 5000 |  | EX section 13, BX-CFG-04 |
| `exec.indeterminate.recheck_ms` | 5 | 1000 |  | EX section 13, BX-CFG-04 |
| `exec.indeterminate.max_wait_s` | 5 | 60 |  | EX section 13, BX-CFG-04 |
| `exec.retry.entry_attempts` | 5 | 0 |  | EX section 13, BX-CFG-06, BX-CFG-07 |
| `exec.retry.reduce_only_attempts` | 5 | 3 |  | EX section 13, BX-CFG-06, BX-CFG-07 |
| `exec.retry.backoff_ms` | 5 | [200, 400, 800] |  | EX section 13, BX-CFG-06, BX-CFG-07 |
| `exec.resp_type.market_ioc_fok` | 5 | "RESULT" |  | EX section 13, BX-CFG-06, BX-CFG-07 |
| `exec.entry.resting_allowed` | 5 | true | RD-Q-33 | EX section 13, EX-34; USER DEPARTURE 2026-10-09: resting limit entries are allowed from the start (the earlier default was false) |
| `exec.entry.gtd_s` | 5 | 900 |  | EX section 13, EX-34 (GTD must exceed 600 s) |
| `exec.entry.remainder_policy` | 5 | "CANCEL_AFTER_FIRST_FILL" |  | EX section 13, EX-34 (GTD must exceed 600 s) |
| `exec.stop.loosen_policy` | 5 | "REFUSE" |  | EX section 13, EX-50 |
| `exec.tp.kind` | 5 | "REDUCE_ONLY_LIMIT" |  | EX section 13, EX-50 |
| `exec.close.method_default` | 5 | "MARKET" |  | EX section 13, EX-50 |
| `exec.close.limit_ttl_s` | 5 | 30 |  | EX section 13, EX-50 |
| `protect.verify_deadline_ms` | 5 | 3000 |  | EX section 13, BX-CFG-12 |
| `protect.working_type` | 5 | "MARK_PRICE" |  | EX section 13, BX-CFG-12 |
| `protect.price_protect` | 5 | false |  | EX section 13, BX-CFG-12 |
| `protect.trigger_stall_ms` | 5 | 3000 |  | EX section 13, BX-CFG-12 |
| `protect.backstop.enabled` | 5 | true |  | EX section 13, BX-CFG-12 |
| `protect.backstop.breach_hold_s` | 5 | 5 |  | EX section 13, BX-CFG-12 |
| `protect.replace.max_gap_ms` | 5 | 2000 |  | EX section 13, BX-CFG-12 |
| `deadman.enabled` | 5 | false |  | EX section 13, BX-CFG-14 (the dead-man switch stays off, BX-DC-15) |
| `deadman.countdown_ms` | 5 | 120000 |  | EX section 13, BX-CFG-14 (the dead-man switch stays off, BX-DC-15) |
| `deadman.heartbeat_s` | 5 | 30 |  | EX section 13, BX-CFG-14 (the dead-man switch stays off, BX-DC-15) |
| `exec.journal.db_timeout_ms` | 5 | 500 |  | EX section 13, EX-16 (the timeout stays far below protect.verify_deadline_ms) |
| `exec.journal.db_retry_s` | 5 | 30 |  | EX section 13, EX-16 (the timeout stays far below protect.verify_deadline_ms) |
| `exec.ejournal.prealloc_mb` | 5 | 16 |  | EX section 13, EX-15, EX-18 |
| `exec.ejournal.spare_files` | 5 | 1 |  | EX section 13, EX-15, EX-18 |
| `exec.ejournal.retain_days` | 5 | 90 |  | EX section 13, EX-15, EX-18 |
| `protect.preplace.enabled` | 5 | true | RD-Q-29 | EX section 13, EX-63, EX-64; inert: the armed stop cannot be proven without a demo account, so it stays UNPROVEN |
| `protect.preplace.max_lead_ms` | 5 | 2000 |  | EX section 13, EX-63, EX-64 |
| `protect.watch.emergency_after_s` | 19 | 120 |  | EX section 13, EX-66 (read by ctl watch) |
| `protect.watch.resume_grace_s` | 19 | 60 |  | EX section 13, EX-66 (read by ctl watch) |
| `protect.watch.sweep_interval_s` | 19 | 300 |  | EX section 13, EX-66 (read by ctl watch) |
| `recon.poll_s.api_permissions` | 5 | 900 |  | EX section 13, EX-75, EX-76, BX-PROBE-15 (recon.* is requested of RC, section 15) |
| `exec.perm.poll_enabled` | 5 | true |  | EX section 13, EX-75, EX-76, BX-PROBE-15 (recon.* is requested of RC, section 15) |
| `exec.perm.unknown_alert_s` | 5 | 3600 |  | EX section 13, EX-75, EX-76, BX-PROBE-15 (recon.* is requested of RC, section 15) |
| `paper.latency.*` | 13 | none fixed |  | EX section 13, section 11; the document fixes no literal and marks it UNCALIBRATED (latency measured on this PC, fees read from the account, no seed for the rest) |
| `paper.fee.*` | 13 | none fixed |  | EX section 13, section 11; the document fixes no literal and marks it UNCALIBRATED (latency measured on this PC, fees read from the account, no seed for the rest) |
| `paper.impact.coefficient` | 13 | none fixed |  | EX section 13, section 11; the document fixes no literal and marks it UNCALIBRATED (latency measured on this PC, fees read from the account, no seed for the rest) |
| `paper.queue.ahead_factor` | 13 | none fixed |  | EX section 13, section 11; the document fixes no literal and marks it UNCALIBRATED (latency measured on this PC, fees read from the account, no seed for the rest) |
| `paper.fault.rate` | 13 | none fixed |  | EX section 13, section 11; the document fixes no literal and marks it UNCALIBRATED (latency measured on this PC, fees read from the account, no seed for the rest) |
| `paper.seed` | 13 | none fixed |  | EX section 13, section 11; the document fixes no literal and marks it UNCALIBRATED (latency measured on this PC, fees read from the account, no seed for the rest) |
| `sim.*` | 5 | none fixed |  | EX section 13, section 11 (SimExchange); the document fixes no literal and marks it UNCALIBRATED |
| `runtime.autostart.enabled` | 19 | true |  | DP section 6, DP 8.1 |
| `runtime.restart.interval_s` | 19 | 60 |  | DP section 6, DP 8.1 |
| `runtime.restart.count` | 19 | 3 |  | DP section 6, DP 8.1 |
| `runtime.heartbeat.interval_s` | 19 | 10 |  | DP section 6, DP 8.1 |
| `runtime.heartbeat.alert_after_s` | 19 | 120 |  | DP section 6, DP 8.1 |
| `runtime.power.gap_detect_s` | 19 | 30 |  | DP section 6, DP 8.1 |
| `runtime.backup.interval_h` | 19 | 6 |  | DP section 6, DP 8.1 |
| `runtime.backup.keep_daily` | 19 | 14 |  | DP section 6, DP 8.1 |
| `runtime.backup.encrypt` | 19 | true |  | DP section 6, DP 8.1 |
| `runtime.backup.dir` | 19 | none fixed |  | DP section 6, DP section 9; the document names no default; the installer chooses the directory |
| `runtime.dash.session_idle_timeout_min` | 17 | 30 |  | DP section 6, SC-14.2 |
| `runtime.dash.token_bytes` | 17 | 32 |  | DP section 6, SC-14.2 |
| `runtime.dash.stepup_validity_s` | 17 | 120 | RD-Q-19 | DP section 6, SC-14.2; SC-14.2 marks it NOT_APPLICABLE (no second factor); DP section 6 still names it as the validity of the second typed confirmation |
| `runtime.audit.anchor_interval_min` | 18 | 60 |  | DP section 6, SC-14.2 |
| `runtime.log.max_file_mb` | 18 | 50 |  | DP section 6, SC-14.2 |
| `runtime.log.keep_days` | 18 | 30 |  | DP section 6, SC-14.2 |
| `runtime.disk.min_free_gb` | 20 | 20 |  | DP section 6, DP 8.3 (health checks) |
| `runtime.mem.system_reserve_gib` | 20 | 10 |  | DP section 6, DP 8.3 (health checks) |
| `notify.large_loss_r` | 17 | 1.0 |  | DP section 6 (notification thresholds are R multiples, so they never touch the dollar benchmarks, INV-17) |
| `notify.large_profit_r` | 17 | 3.0 |  | DP section 6 (notification thresholds are R multiples, so they never touch the dollar benchmarks, INV-17) |
| `notify.coalesce_s` | 17 | 60 |  | DP section 6 (notification thresholds are R multiples, so they never touch the dollar benchmarks, INV-17) |
| `notify.critical_repeat_s` | 17 | 900 |  | DP section 6 (notification thresholds are R multiples, so they never touch the dollar benchmarks, INV-17) |
| `notify.offpc.test_max_age_d` | 17 | 30 |  | DP section 6 (notification thresholds are R multiples, so they never touch the dollar benchmarks, INV-17) |
| `notify.alive.interval_h` | 17 | 0 |  | DP section 6 (notification thresholds are R multiples, so they never touch the dollar benchmarks, INV-17) |
| `ui.default_book` | 17 | none fixed |  | DP section 6; the document's default is a rule, not a literal: the highest running book |

<!-- deferred-keys:end -->

Not listed (a stated limit, not a claim of completeness): the key tables of RISK_PORTFOLIO, AI_AGENT, AI_PROVIDERS, MARKET_INTELLIGENCE, LEARNING_RESEARCH, RECONCILIATION, TOOLS and ARCHITECTURE. Their names stay refused as unknown until the owning phase registers them; no test compares those documents with the registry. The table is not a second registry: it is documentation that the tests keep honest, and `Settings` never reads it.

## 3. Accepted engineering bounds (code rule: no magic numbers)

The code rule allows a numeric constant only with a cited document id or as a configuration key. The bounds below are named constants (or pattern quantifiers) that no document fixes: each only stops an absurd or hostile input and none changes a documented behaviour. They are an accepted deviation from the rule, recorded here so that it is a decision and not an omission (review finding F13). `tests/unit/config/test_engineering_bounds.py` checks that each row names a real constant, that the stated bound equals its current value (a changed constant fails the test until this table is updated), and that the id appears in the module that defines it.

| ID | Constant | Bound | What it bounds |
|---|---|---|---|
| EB-01 | `trader.config.registry.MAX_VALUE_JSON_CHARS` | `65536` | length of the JSON text of a config row value; far above any registered value |
| EB-02 | `trader.config.bootstrap.MAX_BOOTSTRAP_BYTES` | `65536` | size of `bootstrap.toml`; far above any installer output |
| EB-03 | `trader.config.keys.MAX_TEXT_CHARS` | `256` | length of a free-text key value (identifiers and paths) |
| EB-04 | `trader.store.constants.HOLDER_RECORD_MAX_BYTES` | `4096` | bytes of the diagnostic record read back from a writer-lock file |
| EB-05 | `trader.config.bootstrap.RELEASE_RE` | `{0,63}` | length of the release label (64 characters in all); the label becomes a directory name |
| EB-06 | `trader.config.keys._SYMBOL` | `{3,20}` | length of a symbol; the character class is the document's (GL 0.5, D-31) |
| EB-07 | `trader.config.keys._ENUM_NAME` | `{1,31}` | length of an enum-style name in a list value |
| EB-08 | `trader.config.keys._TARGET_NAME` | `{1,40}` | length of a credential target name (also the family pattern of `sec.target.*`) |
| EB-09 | `trader.config.keys._QUOTE_ASSET` | `{2,10}` | length of a quote asset code |
| EB-10 | `trader.config.bootstrap.LONGEST_FILE_NAME_CHARS` | `40` | margin for the longest file name behind a configured directory (longest known: `market.db-shm`, 13) |
| EB-11 | `trader.config.secret_scan.LONG_TOKEN_MIN_CHARS` | `40` | an alphanumeric run this long is refused as a possible secret (a Binance key is 64; the longest identifier in the documents is 36) |
| EB-12 | `trader.config.secret_scan.MAX_TREE_DEPTH` | `8` | container nesting of a config value or of `bootstrap.toml`; the deepest registered value is a list of strings |
| EB-13 | `trader.store.constants.WRITER_LOCK_RETRY_INTERVAL_NS` | `1000000000` | pause between two attempts of the waiting writer lock (`WRITER_LOCK_ATTEMPTS` = 10). Until the Linux port (task L3, 2026-10-15) EB-13 was `LOCK_REGION_OFFSET` (1048576), the offset of the locked byte of the Windows lock; it left with that lock, because `flock` locks the whole sidecar |

Not in the table, because a document or a standard fixes them: `MAX_SAFE_INT` (RFC 7493), `SQLITE_INT_MAX` (SQLite C API), `DASHBOARD_PORT_MIN` and `DASHBOARD_PORT_MAX` (RFC 6335 section 6), `TCP_PORT_MAX` (RFC 9293), `PATH_MAX` and `NAME_MAX` (`<linux/limits.h>`), `SUN_PATH_MAX` (unix(7); the Linux port, task L5, 2026-10-15, replaced `WINDOWS_MAX_PATH` of Win32 by these three), `WIZARD_STEPS` (DP section 3), `PHASE_COUNT` and `LIVE_LOCK_PHASE` (M section 84, AR-D-04), the defaults of the registered keys (each cites its source id). No test scans for further unsourced constants; the table lists the bounds known after the review.

## 4. Departures from the wording of a document

1. **Phase exit checks are not config keys (SWSC-02).** ARCHITECTURE AR-P-00 calls the exit keys `phase.<nn>.exit.<name>` class H keys "= true"; the first Step 1b registry did register the eight Phase 1 exit keys with default true. A config key cannot say "not passed", so a fresh `Settings` and the committed `config/settings/defaults.export.toml` reported `phase.01.exit.user_approval = true` while `gates.md` records `user_approval` as NOT RUN and `docs_updated` as PARTIAL. The registry no longer holds those keys. The exit NAMES and the required result stay in code (`keys.PHASE_EXIT_NAMES`, `keys.REQUIRED_EXIT_RESULT`, `keys.phase_exit_key_name`), `evaluate_phase_exit(phase, results)` compares recorded results with the requirement, and the recorded results belong to `phase_gate` rows (AR-P-00: "results go to `phase_gate`"; AR-S-11). The name `phase.01.exit.<name>` is refused as unknown. `phase.live_requires` stays a class H key: it is a required phase count (default 19, never lower, RD-Q-03), not a result. Tests: `test_defaults.py` (no gate-state value in `Settings` or in the export), `test_loader_fail_closed.py::test_a_row_can_neither_pass_nor_fail_a_phase_gate`, `test_posture_and_phase_gate.py`. Open for the ARCHITECTURE owner: AR-P-00 still reads "class H" and should say that the exit names are code and the results are `phase_gate` rows. Later phases whose exit value is a number (`stream_soak_h` = 48, `property_cases` = 10000) take the same path: the required value is code, the measured result is a row.
2. **Names that look like a secret are redacted (F8, SWSC-10).** The module contract says a message never contains the offending value. Key names were echoed. `ConfigIssue` now redacts a key that matches a secret pattern when it is built (`***`, SECURITY section 12), so every raiser is covered (TOML key, unknown registry key, config row key, family name). A name that does not look like a secret is still echoed so that a typo stays findable; a secret that the pattern scanner does not recognise (shorter than 40 characters, no marker) would still be echoed as a name. Tests: `test_secret_names_and_depth.py`, `test_bootstrap.py`.
3. **Path and port rules (SWSC-11)** are text rules; what a text rule cannot see is listed in section 5.

## 5. Not done in this step (and why)

* Linux port (task L5, 2026-10-15; the product is Linux only): the Windows bullets below are history. The kernel's ephemeral port range is read from `/proc/sys/net/ipv4/ip_local_port_range` and `ip_local_reserved_ports` through a reader the caller injects (`bootstrap.read_ephemeral_ports`, judged by `refuse_ephemeral_port`); the paths are absolute POSIX text in canonical spelling, compared exactly, never under `/home/trader` (the AI tools' home); symbolic links, bind mounts and the disk under a path are the Store's checks (`trader.store.database_file`, `trader.store.volume`).
* `netsh int ipv4 show excludedportrange` is not run: this package starts no process (scope law, `test_no_banned_import`). `bootstrap.parse_excluded_port_ranges` and `refuse_excluded_port` are the pure half; the Phase 20 preflight runs the command and calls them. The ranges change after a reboot (Hyper-V, WinNAT, Docker), so a check at install time is not a check at start.
* Canonical-path comparison (`GetFinalPathNameByHandle`: junctions, symbolic links, `subst` drives, a OneDrive known-folder redirect under another name) needs the file system and belongs to the Phase 20 preflight. The text rules refuse what they can see: 8.3 aliases (`NAME~1`), the extended-length prefix spelling, device names, trailing dots and spaces, the listed sync-folder names.
* The sync-folder and device-name lists are heuristics over path text. On this PC `CONIN$`, `COM` with a superscript digit, `COM0` and `LPT0` open as ordinary files behind a directory prefix (probed 2026-10-09); they are refused because Microsoft's naming rules and Python's `ntpath.isreserved` list them and a Windows version or tool that treats them as devices must not be able to redirect a database path.
* No key of another document is listed (section 2). The owner phases of section 2 are proposals.
