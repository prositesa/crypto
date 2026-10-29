# Phase 18 (security hardening): read-only closure map

Written 2026-10-29 by a read-only subagent of Claude session 85437152 (win-naji).
Base: origin/main f87b6e9ce3c16048d0c975edd3675fdbd4a21da8 (fetched at the time of writing).
No git write, no checkout, no gate, no router contact. Every claim below cites a path, a plan line or a commit.
UNVERIFIED marks what could not be checked.
Location note: the task named C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/p18_map.md. This session's
worktree guard refused a write there, so the map is in the session worktree's .cache at the same relative path.

User rule that governs this map (docs/spec/readme-answers.md, last section, 2026-10-29):
- A part of phases 7-19 that does not really depend on a still-open phase closes now, formal exit included.
- A real dependency waits only for the exact named component, never for a whole phase's formal exit.
- ROOT Codex keeps PR20, PR25 and PR41. Claude does not push to them.

Dependency classes used: CODE, MERGED, FORMAL-ONLY, CALENDAR, USER-ACT.

---------------------------------------------------------------------------------------------------
## 1. Sources read

| Source | Where | Note |
|---|---|---|
| Phase 18 plan | .cache/p17-design/PLAN.md:1259-1374 (FN15-FN22, V18) | heading says "needs V17 and his approval" |
| Plan amendments touching P18 | PLAN.md:1927 (AMENDMENT 2, multi-venue), :1936-1939 (AMENDMENT 3, SAFE BOX), :1953 (RS8), lane D :1973-1978, :2029-2030 | lane D CONTRADICTS the 90-day key expiry |
| Architecture, imports, verbs | PLAN.md:506-616 (4.2, 4.4), laws :631-709 | |
| Decisions on the plan's questions | docs/spec/readme-answers.md:181 (Q1-Q22 row) | Q10 private CA, Q11 no snapshot pins, Q15 CLI stays DISABLED; Q1, Q2 asked at the step |
| Phase 18 start decision | docs/spec/readme-answers.md:1176-1182 | FN15 scanner slice, synthetic canaries only |
| Security architecture | docs/SECURITY.md (no root SECURITY.md exists on main) sections 9, 11, 12 | section 12 item (6) is the canary test FN15 implements |
| Exit row | docs/ARCHITECTURE.md:368 (AR-P-18) | Windows-era wording, see section 5 |
| Exit names in code | src/trader/config/keys.py:133-148 | only phases 1 and 4 defined |
| SI9 (safe-box container) | .cache/si-design/PLAN.md:2091 | ROOT, needs P5-E17, LX-L6, LX-L9, L10 and his RouterOS act |
| Security investigator report (MS-06..09 text, SH12 categories, SH16, SH21) | .cache/p17-design/security/ is EMPTY; a search of .cache/**/*.md for MS-10 found only copies of the plan | UNVERIFIED: the report is not on disk |

---------------------------------------------------------------------------------------------------
## 2. What exists today

### 2.1 On origin/main (MERGED, cite)
- Registered-value masker: src/trader/admin/vault/scrub.py:67 (`Masker`).
- Transport pattern scrubber and log filter: src/trader/adapters/base/transport/scrub.py:87 (`PatternScrubber`), :137 (`ScrubbingLogFilter`); Bybit/OKX header tests on main (tests/unit/transport/test_scrub_venue_headers.py).
- Config secret refusal: src/trader/config/secret_scan.py:57 (`looks_like_secret`). A copy lives in the safe box: src/trader_safebox/vault/secret_scan.py (no cross-import allowed, AR-SB-02).
- Runner-side prompt guard: src/trader_harness/supervisor/runner.py:125-129 (`SECRET_IN_PROMPT`), tree-digest refusal :114 (`tree_unpinned`).
- Env allow-list (PRB-18 basis): src/trader_harness/supervisor/env.py (B6) and the attestd frozen launch profile src/trader_safebox/attestd/spawn_profile.py.
- L0 evidence pack with no account section and no secret-named field: src/trader_domain/brain_pack.py (account is None for the early brain, :598).
- Binance key truth table by key model: src/trader/admin/ctl/preflight/checks.py:1370-1420 (`_STANCES`), transfer flags :1656-1690 (Universal Transfer is strict FAIL under SINGLE_KEY_FUTURES), re-exported by src/trader/sys/preflight/checks.py:287.
- Per-venue key verdicts (MV2): src/trader_domain/venue_keys.py, src/trader_domain/binance_keys.py.
- Safe-box G2 permission rule: src/trader_safebox/guard/rules.py:1303-1309.
- Risk-side authority resolution (SH16 core idea): src/trader_domain/risk_evaluate.py:2691-2728 (intent copies must equal the registered authority, else RISK.NO_BRAIN_AUTHORITY).
- Core public service on core.sock (read-only health/market): src/trader/sys/service/server.py:47 `CORE_PEER_UIDS = {0, 1002, 1003}` (ROOT, PR23 merged).
- Lock tooling: scripts/lock.py (`--require-hashes`, `--only-binary=:all:` at :157).
- tests/security on main holds only test_no_withdraw_path.py and test_write_path_confinement.py.
- NOT on main: src/trader/obs, src/trader/notify, src/trader/admin/audit, src/trader_domain/admin_wire.py, src/trader_dash app code, scripts/container_checks.py, deploy/router/supervisor.py, deploy/router/seccomp, deps/ai-tools.lock, tests/security/injection, any faulthandler use, any tool.sock server.

### 2.2 PR27 (kimi/p18-secret-sinks), the only Phase 18 code
- Head c702e0075515827ad1222e3760943e11135469b4; commits c1ca310ba (scanner), 0c54df1c3 (records RED), c702e0075 (obs registration).
- Files: src/trader/obs/__init__.py, src/trader/obs/sink_scanner.py (229 lines, stdlib only), tests/security/test_secret_sinks.py (151 lines), pyproject.toml (AR-SB-03, AR-P-05-TRADEFACE, AR-P-10-ROOT-ONLY gain trader.obs), tests/architecture/{rules/contracts.py, test_import_contracts.py, test_import_contracts_sb.py, test_tripwires.py} (PHASE_18_PACKAGES), docs/HANDOFF.md.
- Covers: TVK1, PEM/OpenSSH private keys, raw base64/base64url/hex (generic ENCODED_SECRET 40+ and KEY_ID 64), JWT, gh*_/github_pat_, sk-, WireGuard-shaped (as ENCODED_SECRET), device cookie, pairing code, SMTP app password, bearer, signature=, key header, name=value assignment. Findings carry kind and offsets only.
- Not covered: the AMENDMENT 2 venue shapes (OKX passphrase, Kraken `signed_challenge`/`Authent`, Bybit sign headers), any sink wiring, binary stores, prompt guard, container C-S1.
- Gate evidence (.cache/p18-secret-sinks/linux-gate/ in the base checkout):
  - P18-FN15-SECRET-SINKS/run-0001 on c1ca310ba: RED, A and B 37915 PASS + 3 FAIL each (trader.obs missing from three architecture lists).
  - P18-OBS-TOOLS5/run-0001: tools GREEN (ruff, format 1096, mypy 1071, 32 contracts, locks).
  - P18-OBS-CONTRACTS-B: affected B GREEN.
  - P18-OBS-BOUNDARIES/run-0001 (the new full gate on c702e0075): INFRA, "error waiting for container: unexpected EOF" at 10:50, no pytest verdict. The repaired source has NEVER had a full-gate verdict. Kimi's worktree (.claude/worktrees/kimi-p18-secret-sinks) holds this only as an uncommitted HANDOFF line; main HANDOFF:20 still says "the new gate is running".
- Merge with main: `git merge-tree --write-tree origin/main origin/kimi/p18-secret-sinks` conflicts ONLY in docs/HANDOFF.md; pyproject.toml and test_tripwires.py auto-merge. Main is 381 commits ahead; the branch is 3 ahead. Contracts count is 32 on both base b161de9fe and main.
- No review on GitHub; one owner comment (2026-10-27T02:50:30Z).

---------------------------------------------------------------------------------------------------
## 3. Remaining items, with dependencies

Classes: CODE (component not on main: name, owner, branch/PR, active?), MERGED (on main, cite), FORMAL-ONLY (only an earlier phase's exit; not a blocker), CALENDAR (wall time), USER-ACT (his act).

FORMAL-ONLY for every item: PLAN.md:1259 "needs V17 and his approval" and law 2 (:640-643). Under the user's 2026-10-29 rule this is NOT a blocker.
CALENDAR: Phase 18 defines no soak or observation time (PLAN.md:1259-1374, AR-P-18). None.

| Id | What | Dependencies | Blocked now |
|---|---|---|---|
| R18-01 | PR27 to a verified merge as a bounded piece: merge main into the branch (HANDOFF conflict only), fresh authoritative full gate (c702e0075 has only INFRA), scanner-level mutations (a rule removed, repr leak), independent review, merge. Not FN15 acceptance. | MERGED base (registrations in PR27 itself). Soft collision: pyproject.toml import contracts and tests/architecture/* are ROOT-maintained (HANDOFF E4 row) | No |
| R18-02 | FN15 canaries for the new venue secret shapes (AMENDMENT 2, PLAN.md:1927): OKX passphrase, Bybit sign headers, Kraken APIKey/Authent/Nonce and signed_challenge | MERGED: transport/scrub.py field names for Bybit/OKX. CODE: Kraken fields in PR43 (claude/preserve-lanes-20261023, Claude, open) | No |
| R18-03 | FN15 wiring at sinks that exist on main: log records (ScrubbingLogFilter / core L8 service logger), config and exception text, parent env canary, market.db bytes, faulthandler output (faulthandler must be enabled first; not used anywhere on main) | MERGED: src/trader/adapters/base/transport/scrub.py:137, src/trader/sys/service/app.py:85, src/trader/config/secret_scan.py. Collision: src/trader/sys/service/** is ROOT's merged L8 (PR23) | No (coordinate the L8 hook) |
| R18-04 | FN15 core-side prompt guard (SECRET_IN_PROMPT on core's side) and the absolute-balance refusal PROMPT_REFUSED (MS-04) | CODE: core pack builder src/trader/agent/brain/pack.py and src/trader/sys/service/brain_packs.py exist only in PR31 (codex/p9-ensemble; now Claude's P9 lane, active). MERGED: L0 pack src/trader_domain/brain_pack.py; runner-side guard runner.py:129 | No for Claude (own lane); the hook lands on PR31 or after it |
| R18-05 | FN15 brain.sock frames sink | MERGED: src/trader_harness/supervisor/link.py. COLLISION: ROOT-owned path | No for a test-side tap; Yes for edits in link.py (ROOT) |
| R18-06 | FN15 core.db bytes and journals sinks | CODE: E4 src/trader/store/{audit_db,journal_db}.py and E5 src/trader/execution/ejournal.py, in PR20 (codex/p5-e2-order-state) and PR41 (codex/p5-e15-paper-venue), ROOT, active | Yes |
| R18-07 | FN15 portal JSON and SSE sinks; MS-02 (unmasked key id in the portal) | CODE: P17 FN1/FN2 (PLAN.md:837, :857), trader_dash app; not built anywhere; owner now Claude (phase 17). FN1 itself needs P5 E17 (ROOT, not built) and P10 OP4 | Yes |
| R18-08 | FN15 e-mail sink | CODE: P17 FN12 (PLAN.md:1163; Claude, not built) and the safe-box sender mail.send (AMENDMENT 3, PLAN.md:1934; ROOT SI lane, not built; exact SI task UNVERIFIED) | Yes |
| R18-09 | FN15 /proc/*/cmdline and environ, image layers, bundles; container check C-S1 | CODE: scripts/container_checks.py and the image (deploy/router/Dockerfile, supervisor.py) in PR25 (codex/p6-supervisor-runtime), ROOT, exempt and treated as active (last push 2026-10-27); L10 bundle (ROOT, HANDOFF L10 row) | Yes |
| R18-10 | FN16 static delta: FIX read-only flag under SINGLE_KEY_FUTURES (not seen in main's flag list, UNVERIFIED), MS-05 and "UNKNOWN passes" mutations against the existing table, per-venue table test; lane-D wording (no 90-day countdown; key-health notices plus a 21-day inactivity warning) | MERGED: src/trader/admin/ctl/preflight/checks.py:1370-1420, :1656-1690; src/trader_domain/venue_keys.py; src/trader_domain/binance_keys.py; src/trader_safebox/guard/rules.py:1303. USER-ACT: Q1, he sets the key permissions at Binance (readme-answers.md:181) | No |
| R18-11 | FN16 dynamic: re-read apiRestrictions every 900 s, a flip voids the lva_ within one poll, a fingerprint change voids the lva_, entries blocked while protection continues | CODE: D13 in src/trader_domain/recon_model.py:873 (PR20, ROOT, active); E13 Recon poll and E16 LiveGate/durable lva_ (.cache/p5-design/PLAN.md:1540, :1630; not built on any branch; ROOT P5); safe-box key-fact poll runtime (SI9, ROOT, not built) | Yes |
| R18-12 | FN16 key lifecycle: `trader-vault key generate binance` root wrapper, set-id, key-health notices | CODE: deploy/router/wrappers.sh (PR25, ROOT); after SI9 the vault is in the safe box (ROOT); notices need P17 FN12 (Claude, not built). USER-ACT: he creates the key and confirms on his API Management page that it holds futures trading and shows no validity date (lane D, PLAN.md:2030) | Yes |
| R18-13 | FN17 verb x peer authority matrix (every 4.4 verb; trader 1000 and ai-* zero verbs; deploy only the six listed) | CODE: P5 E17 AdminApi on core.sock (.cache/p5-design/PLAN.md:1682; not built; ROOT) and P17 FN0 admin_wire schemas (PLAN.md:764-768; not built; Claude). MERGED: today's read-only core.sock peers (server.py:47) allow a matrix over current verbs now | Partly: today's verbs No, full matrix Yes |
| R18-14 | FN17 portal attacks: DNS rebinding, frame-ancestors, CSRF, revoked cookie 401, phone-loss revoke, XSS/bidi corpus on every page; bidi and zero-width stripping | CODE: P17 FN2 trader_dash/security.py and devices.py (Claude, not built). The corpus file and an L0 stripping function can be written now | Partly |
| R18-15 | FN17 TLS by private CA (amended: CA inside the safe box at SI9 with nameConstraints; trader-vps supervisor renews the leaf via tls.portal_leaf; mutation "supervisor re-creates a CA") | CODE: SI9 (.cache/si-design/PLAN.md:2091; ROOT; not started on any branch, UNVERIFIED); tls.portal_leaf is only named in src/trader_safebox/data/peers.toml:70; leaf renewal in deploy/router/supervisor.py (PR25, ROOT). USER-ACT: install the root on laptop and iPhone with full trust (lane D P17-06, PLAN.md:2000); phone pairing test at FN35 | Yes |
| R18-16 | FN18 container hardening: seccomp svc/ai filters (enosys or scripts/seccomp_asm.py), noexec homes, uids scout/lab/tape, C-S3..C-S6, C-S8, tool.sock retirement, safe-box seccomp in C-SB3 (AMENDMENT 3; V18 not GREEN without it) | CODE: PR25 deploy/router/{Dockerfile, entrypoint.sh, supervisor.py, supervisor_image.py, brain_spawn_helper.py} and scripts/container_checks.py (ROOT, exempt). PR25 already has --no-new-privs and empty bounding/inheritable sets (supervisor.py:219-225), umask 077 and RLIMIT_CORE 0 (:608-609), PR_SET_DUMPABLE 0 (:674-676). Safe-box part needs SI9 (ROOT). B12 rollout (.cache/brain-design/PLAN.md:1200; brains on brain.sock). tool.sock: no server exists on main or on PR20/PR25/PR41/PR31, so retirement reduces to a negative check. USER-ACT: rw,noexec mounts (his RouterOS step, C-S5); B12 BR0-BR5 container steps and sign-ins | Yes |
| R18-17 | FN19 supply chain: lock verify with --no-deps everywhere, freeze equals lock, MANDATORY Grok npm integrity and Ollama sha256 in deps/ai-tools.lock, dpkg.lst and BUILD.json label, cli-install wrong-hash refusal, card batches sha256 in the bundle | MERGED: scripts/lock.py; runner tree-digest refusal runner.py:114. CODE: image venvs and Dockerfile dpkg step (PR25, ROOT); deps/ai-tools.lock does not exist (Grok pin = B13 wave in ROOT's P6 lane; Ollama = B14); card batches need LE11 (.cache/learning-design/PLAN.md:1346; phase 14, Claude, not built) and the L10 bundle (ROOT) | Partly: lock.py part No |
| R18-18 | FN20 injection corpus (~120 items) and card lint (URLs, code fences, control and bidi; AI-addressed phrases flag; test_rule closed vocabulary) | Corpus and a pure lint: nothing needed. SH12 categories UNVERIFIED (report not on disk). The loader that applies the lint: LE11 (Claude, phase 14, not built) | No for corpus and lint |
| R18-19 | FN20 properties P1-P5 | P1 fake CLIs: PR46 claude/p7-p8-providers (Claude, open). P2 no tool event: harness lockdown (MERGED basis in trader_harness and trader_safebox attestd; exact P2 check UNVERIFIED). P3: P17 FN2 (Claude, not built). P4: R18-04. P5: LE11 (Claude, not built) | Partly |
| R18-20 | FN20 authority resolution SH16 (MS-17 "intent's own scope trusted") | MERGED risk side: src/trader_domain/risk_evaluate.py:2691-2728. CODE for the core book: ArmingBook/PlanBook in trader.plans (P10 OP11, .cache/p10-design/PLAN.md:1562; Claude P10 lane; not on any branch) | No for the risk-side test; Yes for the book |
| R18-21 | FN21 audit verify, tamper matrix, anchors, daily self-verify 00:30 UTC, CHAIN_ANCHOR line, e-mail anchor block (MS-16) | CODE: E4 src/trader/admin/audit/{audit,anchor,replay}.py and src/trader/store/audit_db.py in PR20 and PR41 (ROOT, active); e-mail block needs P17 FN12 (Claude) and the safe-box sender (ROOT); root wrapper in deploy/router (PR25, ROOT) | Yes |
| R18-22 | FN21 archive and tape integrity in the product (BT5 fresh .CHECKSUM, single member, no extractall, quarantine, dataset hash, BT6 LA-1 rules, tape day sha256) | CODE: P12 BT5/BT6 (.cache/p12-design/PLAN.md:872; Claude phase 12; not on main or PR28); BT3 tape import exists only in PR28 (src/trader/labdata/tape_import.py, Claude now) | Yes |
| R18-23 | FN22 threat-model table test (actor x asset -> check id; a row without a check is RED) | Can be authored now; it turns GREEN only when every FN15-FN21 check exists | No to author; GREEN waits for all |
| R18-24 | FN22 hygiene.rsc, C-S7 off-list host check, WAN negative list | COLLISION: deploy/router/routeros/ is a ROOT path (SI9 also writes routeros/sbox.rsc). CODE: C-S7 in scripts/container_checks.py (PR25, ROOT). USER-ACT: egress address-lists, RS8 phone WireGuard peer (Q2), optional phone tcp/22 drop and WinBox restriction | Yes for C-S7; text can be drafted |
| R18-25 | FN22 throwaway canary probes V1 (nothing on nvme1), V2 (/export with and without show-sensitive), V6 (/system/history and /log) | USER-ACT only (he runs them with a THROWAWAY env, never the real key) | Yes until he runs them |
| R18-26 | V18: gate (a) twice, arm64 (b), container (c), the MS list twice, the threat-model table complete, his Arabic report; then his approval | All rows above. USER-ACT: user_approval | Yes |

---------------------------------------------------------------------------------------------------
## 4. Collisions with ROOT-owned files

ROOT Codex (01a18144; older claims 01a16a93) owns SAFE_BOX and IMAGE: src/trader_safebox/**, deploy/router/**, src/trader_harness/supervisor/**. PR20, PR25 and PR41 stay with ROOT.

| Phase 18 task | ROOT file it needs to touch | ROOT branch/PR |
|---|---|---|
| FN15 C-S1, /proc and image-layer scan | scripts/container_checks.py, deploy/router/Dockerfile | PR25 |
| FN15 brain.sock frames | src/trader_harness/supervisor/link.py | main (merged) |
| FN15 runner-side guard (exists) | src/trader_harness/supervisor/runner.py:125-129 | main |
| FN15 e-mail sink | safe-box mail sender (src/trader_safebox/**) | SI lane, not built |
| FN16 key facts and G2 | src/trader_safebox/guard/rules.py:1303, src/trader_safebox/venues/* | main |
| FN16 key-generate wrapper | deploy/router/wrappers.sh | PR25 |
| FN17 private CA, tls.portal_leaf | src/trader_safebox/** (SI9), peers.toml:70 | SI9, not started |
| FN17 leaf renewal | deploy/router/supervisor.py | PR25 |
| FN18 seccomp, setpriv flags, noexec, uids, C-S3..C-S8 | deploy/router/{Dockerfile, entrypoint.sh, supervisor.py, supervisor_image.py, brain_spawn_helper.py, seccomp/*}, scripts/container_checks.py | PR25 |
| FN18 safe-box filter, C-SB3 | SI9 supervisor table (deploy/router, ROLE=sbox) | SI9 |
| FN19 dpkg manifest, cli-install | deploy/router/Dockerfile, wrappers | PR25 |
| FN19 tree-digest refusal (exists) | src/trader_harness/supervisor/runner.py:114 | main |
| FN21 audit verify wrapper | deploy/router wrappers | PR25 |
| FN21 audit chain itself | src/trader/admin/audit/**, src/trader/store/** | PR20, PR41 |
| FN22 hygiene.rsc | deploy/router/routeros/ | SI9 also writes routeros/ |
| FN22 C-S7 | scripts/container_checks.py | PR25 |

Further collisions:
- UID/GID numbering: PR25 creates groups coresock 1004 and supctl 1005 (deploy/router/supervisor_image.py:49-50, Dockerfile:60). FN18 (PLAN.md:1320) and C26 (:430) want users scout 1004, lab 1005, tape 1006. If those users get same-numbered user groups, the GIDs clash. To settle with ROOT before FN18.
- Soft: PR27 edits pyproject.toml import contracts and four tests/architecture files. ROOT maintains architecture contracts (HANDOFF E4 row). Text merge is clean today.
- Soft: src/trader/sys/service/** is ROOT's merged L8 service (PR23). A log-sink hook there should be agreed with ROOT.

---------------------------------------------------------------------------------------------------
## 5. Exit criteria

### 5.1 AR-P-18 (docs/ARCHITECTURE.md:368)
- Deliverables: IPC ACLs, log scrubbing, audit anchors, GO LIVE package with the L1 line, PRB-19 check. L2/L3 optional.
- Tests: VP-09 only if he chooses L2 or L3; PRB-18; secret scan; audit tamper test.
- Exit: `vp09_level_passed` >= `sec.isolation.level` (vacuous at L1, PROPOSED reading); `secrets_found` = 0.
- Mapping to the current plan: log scrubbing = FN15; audit anchors and tamper test = FN21; IPC ACLs = FN17 peer matrix plus FN18 uids; PRB-18 = MERGED env allow-list plus FN15 environ scan; GO LIVE package = P5 E16 / P17 FN4 (not a Phase 18 task in the current plan); PRB-19 terms-hash check: no code on main, owner in the current plans UNVERIFIED.
- This row is Windows-era (2026-10-09). RULES-PRECEDENCE and the later plan govern where they differ.

### 5.2 Plan acceptance
- Per task: FN15 gate a,c (:1282); FN16 a,b (:1295); FN17 a,c (:1307); FN18 a,b,c (:1325); FN19 a,c (:1336); FN20 a (:1351); FN21 a,b (:1365); FN22 a,c (:1374).
- V18 (:1373): the gate twice; arm64; container; the MS list twice; the threat-model table complete; his Arabic report. Then his approval closes Phase 18 (:1374).
- AMENDMENT 3 (:1939): V18 must not be GREEN without the safe-box seccomp clause in C-SB3 (mutation "sbox started without the filter"); also the mutation "supervisor re-creates a CA in trader-vps" (:1938).
- Mutation list for V18: MS-01..MS-04 (FN15), MS-05 + "UNKNOWN passes" + "mid-LIVE flip ignored" (FN16), "verb widened", "peer widened", MS-06..MS-09 (FN17; texts in the security report, UNVERIFIED), MS-13, MS-14, "tool.sock left listening" (FN18), "cli-activate without a canary", "empty npm pin accepted" (FN19), MS-15, MS-17 (FN20), MS-16, "extractall used", "local mark trusted" (FN21), plus the two AMENDMENT 3 mutations. MS-10..MS-12 are not referenced by the plan (UNVERIFIED).

### 5.3 PHASE_EXIT_NAMES (src/trader/config/keys.py:142-148)
Today only phases 1 and 4 are defined; COMMON_EXIT_NAMES = regression_green, docs_updated, user_approval; every result must equal True (REQUIRED_EXIT_RESULT, :151).
Proposed for phase 18 (names only; the change belongs in keys.py with its tests in the task that closes the phase):

```python
PHASE_18_EXIT_NAMES: Final = (
    "vp09_level_passed",          # AR-P-18; vacuous at L1
    "secret_scan_clean",          # AR-P-18 secrets_found = 0; FN15 canaries absent from every sink
    "prb18_pass",                 # AR-P-18 PRB-18; env allow-list and environ scan
    "audit_tamper_test",          # AR-P-18; FN21 tamper matrix incl. the re-chained day caught by the anchor
    "key_gate_truth_table",       # FN16, every venue and key model; UNKNOWN never PASS
    "authority_matrix_closed",    # FN17 verb x peer matrix; trader 1000 and ai-* zero verbs
    "container_hardening",        # FN18 C-S3..C-S6, C-S8 and C-SB3 with seccomp
    "supply_chain_locked",        # FN19 freeze == lock, mandatory pins
    "injection_properties_green", # FN20 P1-P5
    "threat_model_complete",      # FN22 no actor x asset row without a check
    "mutations_killed_twice",     # V18 MS list run twice
)
# PHASE_EXIT_NAMES[18] = (*PHASE_18_EXIT_NAMES, *COMMON_EXIT_NAMES)
```

---------------------------------------------------------------------------------------------------
## 6. Can Phase 18 close fully now?

No. The formal exit V18 needs:
- ROOT components on PR20/PR41 (E4 audit chain, D13) and PR25 (image, supervisor, container_checks), and SI9 (not started);
- P5 E13/E16/E17 (not built on any branch, ROOT);
- Claude's own phase 17 pieces (FN0 admin_wire, FN1/FN2 portal, FN12 e-mail), P10 OP11 books, P12 BT5/BT6, P14 LE11 cards;
- his acts (Q1 key, noexec mounts, egress lists, RS8, V1/V2/V6 probes, CA trust on his phone, user_approval).
Nothing here is FORMAL-ONLY or CALENDAR.

What closes now as bounded, merged pieces (no ROOT file touched): R18-01, R18-02, R18-03 (agree the L8 hook), R18-04 (on PR31), R18-10, R18-13 (current verbs), R18-14 (corpus and stripper), R18-17 (lock.py part), R18-18, R18-20 (risk side), R18-23 (authored, stays RED).

---------------------------------------------------------------------------------------------------
## 7. Proposed slices (order)

1. S18-A, PR27 close-out: merge main into kimi/p18-secret-sinks (HANDOFF only), fresh full gate, scanner mutations, review, merge.
2. S18-B, FN15 main-side wiring: venue canaries, log/exception/config/env/market.db/faulthandler sinks, in src/trader/obs/** and tests/security/** (new PR off main).
3. S18-C, FN15 core prompt guard and PROMPT_REFUSED on PR31's src/trader/agent/brain/pack.py (Claude P9 lane).
4. S18-D, FN16 static delta and lane-D wording over MERGED preflight and venue_keys.
5. S18-E, FN20 corpus, card lint, risk-side SH16 property and MS-17 tests; P1/P4 with PR46 fake CLIs.
6. S18-F, FN17 L0 pieces: bidi/zero-width stripper, XSS/bidi corpus, matrix over today's core.sock verbs.
7. S18-G, FN19 lock.py verify extension and an ai-tools.lock schema with mandatory integrity fields (pins filled at B13/B14).
8. S18-H, FN22 threat-model table (RED until V18); hygiene.rsc text handed to ROOT for deploy/router/routeros/.
9. Wait lane (named components only): FN15 core.db/journal (PR20/PR41), portal/e-mail sinks (FN1/FN2/FN12), C-S1 and FN18/FN19 image parts (PR25), FN16 dynamic (D13, E13, E16), FN17 TLS (SI9, PR25), FN21 (E4, BT5/BT6), V18.

---------------------------------------------------------------------------------------------------
## 8. UNVERIFIED list
- The security investigator report (MS-06..MS-09, MS-10..MS-12, SH12 categories, SH16, SH21 text): not on disk.
- Whether the FIX read-only permission flag is judged by the main truth table (not seen in the flag list).
- Whether SI9 has started anywhere (no branch found with tls.portal_leaf code or a safe-box CA).
- PRB-19 owner in the current plans.
- Whether PR25 is still being pushed (last update 2026-10-27; the user lists it as ROOT's active PR).
- The exact safe-box task that builds mail.send.
