# Phase 6 map: ChatGPT provider and the shared harness (read-only)

Written by Claude 85437152 / win-naji on 2026-10-29 (~17:15 local). Read-only on git and on every
worktree; this file is the only write. Base: `origin/main` = `49bafc04c` ("docs: stop ROOT and hand
off all unfinished work to Claude", 17:00). Before that the base was `568a33b1a`; the only change
between them is Codex's stop/handover text in `docs/HANDOFF.md` and `docs/spec/readme-answers.md`.

---------------------------------------------------------------------------------------------------

## 0. Bottom line

- Phase 6 is OPEN. None of its formal exit exists: no `PHASE_EXIT_NAMES[6]`
  (`src/trader/config/keys.py:142-147` registers phases 1 and 4 only), no
  `docs/evidence/phase-6/report.md`, no `phase_gate` row.
- Eleven bounded PRs that the board labels Phase 6 are merged and frozen: PR13, PR19, PR21, PR22,
  PR23, PR32, PR35, PR37, PR38, PR39, PR40. They are parts. None of them is the phase.
- One Phase 6 PR is still open: PR25 (`codex/p6-supervisor-runtime`, DRAFT, head `101593c92`, 86
  commits ahead of main and 403 behind, last touched 2026-10-27 04:07, GitHub `CONFLICTING`). The
  conflicts are only `AGENTS.md`, `docs/HANDOFF.md` and `pyproject.toml` (checked with
  `git merge-tree`); every code file merges cleanly.
- A real ChatGPT call cannot run yet. Under brain AMENDMENT 6 the path is
  core link server -> runner -> attestd -> root spawn helper -> `codex` as `ai-codex` in a brain
  container. Today: the core link server is only in PR31 (Claude's P9 lane); the runner has no
  `__main__` and no concrete transport, and its attest client accepts `GROK_CLI` and `DECISION`
  only (`src/trader_harness/supervisor/attest_client.py:236,244,254`); attestd has no concrete
  `ExecutionPort` (`src/trader_safebox/attestd/server.py:39`); the helper entry point is HELD
  (`deploy/router/brain_spawn_helper.py:902-909`, `_main` raises "IMAGE root policy loader is not
  installed"); the image has no brain role (B10 not started); the codex pin has
  `tree_sha256 = ""` (`src/trader_safebox/attestd/data/deciders.toml:50`).
- Codex's handover (`49bafc04c`, `.cache/continuation-20261024/p5-e15-paper-venue-v1/root-user-directed-claude-handoff-20261029.json`)
  covers Phase 5 only (PR41/PR20). It says zero ROOT checks are running. It names no unfinished
  Phase 6 edit. The Phase 6 board rows still name ROOT Codex 01a18144 / 01a16a93 as owner; by
  readme-answers 2026-10-29 ("Claude takes every phase from 5 to 20") they are Claude's now.
- No Phase 6 work is unpublished: every P6 branch equals its origin, every P6 worktree is clean,
  and every P6 `sync-wip` snapshot is an older draft that the branch tip already supersedes
  (section 3).
- Can Phase 6 close fully now? No. Real code is missing (runner, attestd extensions, helper policy,
  brain image role, PR25 not merged), the exit names are undefined, and the deployment needs the
  user's router acts and his ChatGPT sign-in.

---------------------------------------------------------------------------------------------------

## 1. What Phase 6 must deliver, and which parts of the old exit are void

Sources: `docs/README.md:219`; `docs/ARCHITECTURE.md:356` (AR-P-06); master prompt M84
(`docs/spec/master-prompt.md:256`, "6 ChatGPT provider"), M79 (`:241`, wizard step 4 "test
ChatGPT"), M80 (`:244`, each provider shows Connected / Authentication Required / Unavailable /
Rate Limited / Error); `docs/spec/RULES-PRECEDENCE.md:21-22`; brain plan
(`.cache/brain-design/PLAN.md`) B6 `:857-946`, B10 `:1094-1136`, B13 `:1236-1253`, AMENDMENT 6
`:1565-1579`; readme-answers 2026-10-24 "Leave Phase 5, start Phase 6" (Phase 6 = brain plan wave
2.1, `codex_cli`, task B13). (M84 = master-prompt section 84, and so on.)

| README / AR-P-06 item | What it means today (AMENDMENT 6) | State on main |
|---|---|---|
| `Gateway` | split into the runner (`src/trader_harness/supervisor/`), attestd (`src/trader_safebox/attestd/`) and the core link server (`src/trader/sys/service/brain.py`, PR31 only) | partial; no call can run |
| native Linux IMAGE/supervisor (ARCHITECTURE still says "Job Object supervisor", stale Windows text) | L9 supervisor/image (PR25), B10 brain role, IMAGE root spawn helper | supervisor/image only in PR25; helper kernel on main, entry HELD; B10 not started |
| environment allow-list | `trader_domain.brain_specs.render_env` (B5), attestd `spawn_profile._check_environment`, helper `_invocation` | built; one-way parity with the B5 forbidden prefixes still open (P78-2 R4) |
| init-report assertion | under the no-tools lockdown design: the L0 static probe (version and tree digest equal the pin; account dirs checked with `lstat`) plus the lockdown watch (codex: any `command_execution`, `file_change`, `mcp_tool_call` or `web_search` item kills the call, brain plan `:429-433`) | lockdown parsers built (PR13); tree digest pin empty for every CLI; static probe not wired to a runner |
| `Shim`, `ToolGateway` (MCP) | superseded: the CLIs run with tools disabled and return structured JSON (brain plan 5.2); no shim package exists | needs a recorded mapping in the docs (no decision text yet) |
| Evidence Pack v1 | `src/trader_domain/brain_pack.py` (B2) | DONE on main |
| injection fixtures | `tests/unit/brain/test_outputs.py:966-1034`, `tests/unit/brain/test_output_properties.py:59-191` | DONE on main |
| PRB-06/08/09/18, stub-MCP lockdown probe | provider-specific lockdown probes and the PRB-nn plan | VOID as product rules (`RULES-PRECEDENCE.md:22`) |
| VP-02, VP-04, VP-14 | MCP shim probes (`docs/research/runtime.md:598-600`) | VOID with the shim and by `RULES-PRECEDENCE.md:22` |
| key `lockdown_violations` = 0 | counted by the void PRB probes | must be re-expressed (fake-CLI lockdown tests, plus zero `PROV.LOCKDOWN_VIOLATION` in the router run) |
| key `auth_soak_days` = 10 | soak requirement | VOID (`RULES-PRECEDENCE.md:21`); if the user keeps it, it is CALENDAR: 10 days after the ChatGPT sign-in on the router |
| `regression_green`, `docs_updated`, `user_approval` | common exit names (`keys.py:140`) | open; `user_approval` is the user's act |

Consequence: Phase 6 needs new exit names, drafted the same way as the Phase 7/8 proposal
(`.cache/claude-85437152/p7-p10/P78-1-docs/exit-names-proposal.md`), approved by the user and
registered in `keys.py` with tests. The M80 "Rate Limited" status matters for ChatGPT: no codex
quota text is captured, so a codex quota event classifies as CLI_ERROR ("Error"), never "Rate
Limited" (HANDOFF history line, Kimi 2026-10-24 "PHASE 6 CODEX CORPUS DELIVERED").

---------------------------------------------------------------------------------------------------

## 2. Who owns what now

- User, 2026-10-29 (readme-answers last section): Claude owns phases 5-20, including ROOT's phase 5
  and 6 work, PR20, PR25, PR41 and every Codex branch, worktree and sync-wip snapshot.
- Codex `49bafc04c`: "ROOT and three agents inactive, zero running checks. All unfinished ROOT5/6
  ownership released". Its "exact next step" is the Phase 5 PAPER bridge (PR41). Nothing for P6.
- `origin/codex/p5-e15-paper-venue` `28eeee8c7` (17:01) "release ROOT claims and retain exact Claude
  handoff": Phase 5 only.
- The P6 board rows (HANDOFF lines 129-133, 165-172, 178-218, 242, 272-274 on `49bafc04c`) were not
  re-assigned by Codex. They still say ROOT / Codex01a18144 or Codex01a16a93. Claude should rename
  the owner column when it next edits HANDOFF.
- Kimi Code: idle since 03:03; its only Phase 6 work (PR13) is merged.

---------------------------------------------------------------------------------------------------

## 3. Branches, PRs, worktrees and snapshots (read on 2026-10-29 after `git fetch origin`)

| Branch | PR | State | vs main | Worktree | sync-wip snapshot |
|---|---|---|---|---|---|
| `kimi/p6-chatgpt-provider` `5f2213c5f` | #13 MERGED `83587ae7d` 2026-10-26T02:48Z | done | 0 ahead | `.claude/worktrees/kimi-p6-chatgpt`, clean | 2026-10-26 01:25, older draft, nothing unique |
| `codex/p6-sf1-read` `ff9c30fc7` | #19 MERGED `4d8fa9420` | done | 0 ahead | none (`.codex/worktrees/p6-sf1-read` is an empty marker dir) | HANDOFF-only draft |
| `codex/p6-b6-link` `1973fa0cd` | #21 MERGED `8a0e631d1` | done | 0 ahead | `.claude/worktrees/codex-p6-b6-link`, clean | older AGENTS/HANDOFF draft |
| `codex/p6-b7-journal` `c7cb82db1` | #22 MERGED `78ad0db99` | done | 0 ahead | `.claude/worktrees/codex-p6-b7-journal`, clean | HANDOFF-only draft |
| `codex/p6-core-service` `e184efbb1` | #23 MERGED `3c7258f76` | done | 0 ahead | `.claude/worktrees/codex-p6-core-service`, clean | older HANDOFF and one-line test draft |
| `codex/p6-safebox-vault-recovery` `b262fe364` | #32 MERGED `b2299675f` | done | 0 ahead | `.codex/worktrees/p6-safebox-vault-recovery/CRYPTO`, clean | HANDOFF-only draft |
| `codex/p6-si2-allowlist-recovery` `d0888b8a3` | #35 MERGED `49565bb6a` | done | 0 ahead | `.codex/worktrees/p6-si2-allowlist-recovery/CRYPTO`, clean | HANDOFF-only draft |
| `codex/p6-si4-signing-keys` `360a996cb` | #37 MERGED `111bdd569` | done | 0 ahead | `.codex/worktrees/p6-si4-signing-keys/CRYPTO`, clean | HANDOFF-only draft |
| `codex/p6-si5-admission` `aaa48a9dc` | #38 MERGED `005a7bf50` | done | 0 ahead | none | 2026-10-28 20:22 mid-merge state (conflict markers in `scope_sb.py`); superseded by tip |
| `codex/p6-si4-sealed-intake` `fd447e185` | #39 MERGED `b5e76355a` | done | 0 ahead | `.codex/worktrees/46dd/CRYPTO`, clean | identical to tip |
| `codex/p6-si4-approval-key` `9e8114219` | #40 MERGED `b7ec52711` 2026-10-29T03:24Z | done | 0 ahead | `.codex/worktrees/p6-si4-approval-key/CRYPTO`, clean | first draft of `approve/keys.py` (docstring "Phase6" vs main "Phase 6"); superseded |
| `codex/p6-supervisor-runtime` `101593c92` | #25 OPEN DRAFT | open | 86 ahead / 403 behind | none (`.codex/worktrees/p6-supervisor-runtime` is an empty marker dir) | 2026-10-27 00:46 draft of the release-dir cleanup; the tip has it (`trader_release.py:311-313`, `CLEANUP_IDENTITY_REFUSED`) |

Local branch heads equal their origin for all twelve. `sync-backup/win-naji/codex/p6-*` refs exist
for b7-journal and safebox-vault-recovery only; both are older. Method for the snapshot column: the
first parent of each snapshot is an ancestor of the branch tip; every file the snapshot changed was
compared with the tip and with main; the only differences are older drafts of files the tip later
committed (or HANDOFF text).

PR25 content (`git diff origin/main...origin/codex/p6-supervisor-runtime`, 32 files, +11,038):
`deploy/router/{supervisor.py, supervisor_image.py, trader_release.py, release_manifest.py,
wrappers.sh, bootstrap.toml, health.sh, Dockerfile, entrypoint.sh, sshd_config, README.md}`,
`scripts/container_checks.py`, `scripts/deploy/build_bundle.py`, `src/trader_domain/brain_work.py`,
`src/trader/config/bootstrap.py` (dashboard host), `src/trader/admin/ctl/virtual_account.py`,
tests under `tests/unit/deploy/`, `tests/unit/brain/test_work.py`, and three AGENTS.md rules
(effective-scope preflight, fail-fast check orchestration, selector checks). `brain_work.py` is
also in PR31 with the same blob `49c7e5ab` (commits `8fe27e00d`, `3ba84c822` are ancestors of
both), so whichever PR merges first, the other then matches. PR25 has no brain role, no attestd
or brn/ai uid rows, and no C8-C14 checks (`container_checks.py` has C1, C3_*, C4, C4_ROLES, C5-C7).

PR25's own last state (commit `101593c92`): L10 "activation and native broker composition remain
HELD" (`trader_release.py:2`); L9 "IMAGE caller/PID1/TLS/wrappers/health/registry/release/full L9
gates/deploy OPEN"; "RuntimeStore/schema producer still OPEN; actual E4 core v1 / paper v2 / market
None, never invented 0/1".

---------------------------------------------------------------------------------------------------

## 4. HANDOFF Phase 6 rows, decoded (main `49bafc04c`)

Reading key for the dense text: `A39949+B39949` = Linux gate leg A and leg B, 39,949 tests each;
`0other` = no fail/error/skip; `ARM2880` = arm64 spot run; `CLOSED0` = review closed with zero open
findings; `FROZEN` = closed tree, no new commits; `canonicalFF` = the laptop's main fast-forwarded
to the merge; `treeexact` = merge tree equals the tested tree; `qualified` = an old result reused
after proving its inputs did not change (not a fresh run). 8-hex strings are evidence or file
hashes, not commits, unless the row says MERGED (for example `source6e0967e1` in the worker-identity
row is not a commit on any ref).

| Line | Row | What it really means |
|---|---|---|
| 129 | P6 SI2 retained allowlist recovery | PR35 merged `49565bb6` 2026-10-28T16:27Z. The SafeBox allow-list rows for four venues and the canonical request builders (`venues/*`, `data/allowlist/*.json`). Full gate A/B 39,949; 88 mutations killed. Complete as a component. |
| 130 | P6 SI5 peer/frame prerequisite | PR38 merged `005a7bf5` 2026-10-28T19:21Z. Only kernel peer admission at accept (`gate/admission.py`, `gate/peers.py`) and bounded `gate.write` framing (`gate/conn.py`). A/B 40,145; 44 mutation trials. The sbox process, listener, journal, signing, sending, status, clock, rates, protection and service are NOT built. |
| 131 | P6 SI4 venue signing and key custody | PR37 merged `111bdd56`. Four venue signers and `KeyManager` (keys made inside the box, opaque signer). A/B 40,059; 44 mutations. |
| 132 | P6 SI4 approval-key producer | PR40 merged `b7ec5271` 2026-10-29T03:24Z. Ed25519 approval-key custody (`approve/keys.py`). A/B 40,234. Activation, pairing, CA, service, release and deploy still open. |
| 133 | P6 SI4 sealed HMAC intake | PR39 merged `b5e76355` 2026-10-29T00:15Z. One-use sealed intake of HMAC keys (`vault/intake.py`). A/B 40,217; 72 finite obligations. Key check/save/activation/pairing/backup/CA/deploy open. |
| 165 | P6 L10 bundle and manifest | PR25 only. Release receiver repair (empty unfinished release stage) 11 PASS; native ARM run binds `/data/releases` to 1003:1004 mode 0755; reviews closed. Open: SSH ForceCommand end to end, release producer, schema ranges, broker, activate/rollback, router. |
| 166 | P6 L9 native image controls | PR25 only. OCI attestation subject binding fixed (9 PASS); earlier strict OCI 35 PASS kept. Open: integrated batch, full C1, C1-C7, whole L9 gates, deployment. |
| 167 | Brain logical worker identity | `brain_work.py` in PR25 and PR31, not main. 66 distinct cases qualified (65 + 1 after a fixture fix), not one fresh run. No scheduler, wire, journal or runtime use yet. It is a Phase 9 input carried by PR25. |
| 169 | P6 L9 image, PID1 and wrappers | PR25 only. Wrapper key-descriptor fix; real Core in the ARM image with 4 key cases; C6 (kill -9 during vault writes, 50 times) and C7 (NEXT key rotation) qualified. Open: Store schema producer (P5 E4), SSH, release broker, activation, router, C5 calm restart. |
| 170 | P6 L9 Linux service supervisor | PR25 only. Supervisor kernel: 11 fresh + 34 retained = 45 cases; review closed. Open: full image, C1-C7, gates, deploy. |
| 172 | P6 B8 frozen candidate role-card source reuse | On main (`1b4bd733` is an ancestor of main). 30 PASS. Role cards are candidates, not activated. Full B8 is the P9 lane (PR31). |
| 178 | Core L8 public Linux service | PR23 merged `3c7258f7` 2026-10-26T18:01Z (`src/trader/sys/service/*`, `trader_domain/health_wire.py`). A/B 37,885; ARM 1,881. Done as a component. |
| 182 | Phase6 B6 authenticated core link client | PR21 merged `8a0e631d`. The runner-side link client (`supervisor/link.py`). Full B6 open. |
| 183 | Phase6 B7 actual Core journal append and replay | PR22 merged `78ad0db9`. Core brain journal and provider-state replay (`agent/brain/journal.py`, `providers_state.py`). The rest of B7 (link server, provider book, budgets, admin verbs) is in PR31. |
| 185 | Phase6 Grok S09 owned-fault fixture and adapter | PR13 merged `83587ae7`. Grok's "tool enabled" scenario handled through the owned-fault path. A/B 37,041. |
| 188 | Phase6 authenticated attestd fault client and normalization | In PR13. Runner attest client, deny-only (faults). Grok only. |
| 191 | Phase6 bound negative CallFault transport | In PR13 (`attestd/call_fault_execution.py`). Fault path only. "Production factory / UID 1120 client" still open. |
| 195 | Phase6 Grok tool observer and owned-pipe kernel | In PR13 (`attestd/tool_watch.py`). 88 PASS. |
| 197, 199 | SF1 final review; SF1 verified READ kernel | PR19 merged `4d8fa942` (`src/trader_safebox/fsio.py`, read and write). A/B 37,133. |
| 198, 203 | Grok S09 clarification; next disjoint plan | planning records, closed. |
| 218 | Phase6 IMAGE privileged spawn helper | `deploy/router/brain_spawn_helper.py` kernel merged via PR13; entry HELD. |
| 242 | Phase 6 B13 provider programming | PR13 merged. Codex slice (spec, parsers, 28 fixtures, `providers/chatgpt/prep.py`) and Grok slice. "Six trader logins are not runtime readiness." |
| 272-274 | B6/SI6A protocol/profile; B5 subset migration; SI6A server and slots | attestd `protocol.py`, `spawn_profile.py`, `server.py`, `slots.py`, `data/deciders.toml`; `brain_specs` is now a pinned subset of `deciders.toml`. Positive backend "stays synthetic". |
| Now lines (SI3) | P6 SI3 separate vault | PR32 merged `b2299675` 2026-10-28T12:09Z (`src/trader_safebox/vault/*`), under Q-SI3-1/A3 (separate SafeBox vault beside the Core vault until SI9; no shim, no cross-import). |

---------------------------------------------------------------------------------------------------

## 5. Task map: done and remaining

Dependency classes: CODE (a component not on main; named with branch/PR), MERGED (on main, not a
blocker), FORMAL-ONLY (only an earlier phase's formal exit; no longer a blocker by readme-answers
2026-10-29), CALENDAR (wall time), USER-ACT (router command, sign-in, key entry, approval, paid step).

### 5.1 Done (on main, frozen)

| Part | Where | Merge |
|---|---|---|
| ChatGPT `codex_cli` spec, JSONL parser with item-type lockdown, login-status parser, fail-closed uncaptured texts | `trader_domain/brain_specs.py`, `brain_cli.py` | PR13 `83587ae7` |
| codex fixture corpus S01-S26 + K01/K02 (CAPTURED S01, S02, S10, S11, S24; S25 not applicable) | `tests/fixtures/brain/codex_cli/` (28 files) | PR13 |
| `providers/chatgpt/prep.py` (lstat-only `CODEX_HOME` 0700, `auth.json` 0600/0400, `MAX_PARALLEL = 1`) | `src/trader_harness/providers/chatgpt/` | PR13 |
| Grok slice (spec, parsers, corpus, S09 owned fault) | same files, `providers/grok/` | PR13 |
| attestd protocol, spawn profile table, server, slots, tool watch, fault execution; `deciders.toml` | `src/trader_safebox/attestd/` | PR13 |
| B5 subset migration | `trader_domain/brain_specs.py` | PR13 |
| IMAGE root spawn helper kernel (staging, setpriv/prlimit, process group, RSS poll, deadline, fd handoff) | `deploy/router/brain_spawn_helper.py` | PR13 |
| Runner pieces: link client, env preflight, attest client (Grok/DECISION only), runner admission and prompt guard | `src/trader_harness/supervisor/{link,env,attest_client,runner}.py` | PR13, PR21 |
| Core brain journal and provider-state replay | `src/trader/agent/brain/{journal,providers_state}.py` | PR22 |
| Core Linux service (L8: read-only verbs, heartbeat, selfcheck) | `src/trader/sys/service/` | PR23 |
| Evidence Pack v1, output schemas, injection fixtures (B2); role-card candidates (B8 part) | `trader_domain/brain_pack.py`, `brain_outputs.py`, `agent/brain/prompts.py` | earlier merges, `1b4bd733` |
| SF-1 verified read and atomic write | `src/trader_safebox/fsio.py` | PR19 |
| SafeBox SI0 skeleton/wire, SI1 guard kernel, SI2 allow-list, SI3 vault, SI4 signers/keys/intake/approval key, SI5 peer/frame | `src/trader_safebox/` | `f5e474cf6`, Phase 4, PR35, PR32, PR37, PR39, PR40, PR38 |

### 5.2 Remaining

| Id | What | Where | Deps (class) | Blocked now? |
|---|---|---|---|---|
| P6-R1 | Finish and merge PR25: merge main into the branch (resolve `AGENTS.md`, `docs/HANDOFF.md`, `pyproject.toml`; main's package-data list is a superset), affected tests, full Linux gate A/B + tools, ARM spot, container checks C1-C7 under arm64 emulation (gate c), OCI batch disposition, one integrated review, verified merge | PR25 `codex/p6-supervisor-runtime` | main (MERGED) | No |
| P6-R2 | Finish L10: activation through `control.sock` with health wait and automatic rollback, broker composition (HELD), SSH ForceCommand end to end, rollback refusal by schema, prune | `deploy/router/trader_release.py`, `release_manifest.py`, `scripts/deploy/build_bundle.py` | P6-R1; CODE: the P5 E4 store schema producer (`src/trader/store/repos/`, `runtime.py`, `writer_thread.py`; only on PR20 `codex/p5-e2-order-state`) for the "supported schema ranges" | Yes (P6-R1, PR20) |
| P6-R3 | Architecture and gate (P78-2 R13): enforce PRV-02 / SCOPE-PROVCRED (remove the deferred row `tests/architecture/rules/contracts.py:695-701`; the literal set must add `antigravity-oauth-token`), refactor the prep modules that hold credential literals (`chatgpt/prep.py:31`, `grok/prep.py:21`, `claude/prep.py:27`, `gemini/prep.py:23`), AR-B-11-SPAWN contract, ARM64 spot list (`scripts/linux_gate.py:185`), a root-native gate step for `test_brain_spawn_helper --root-native` | `tests/architecture/rules/`, `pyproject.toml`, `scripts/linux_gate.py` | MERGED; coordinate with PR46 (Claude P7/P8 lane) for the claude/gemini prep files | No |
| P6-R4 | attestd extensions: R1 non-attested run kinds (FORECASTER, PROBE, STATUS, VERSION); R2 `CallOutput` reply with sealed memfd and closed pre-spawn fault codes; R3 per-profile rows (status/version/login/logout argv, account entries, schema placement S1 or S2, stderr cap) with `DECIDERS_PROFILE_SHA256` in the same commit; R4 env-prefix parity with B5; R8 owned-pipe drainer, answer extractor, rendered-prompt count; R7 sign-in relay frames (`attestd/signin.py`, new) | `src/trader_safebox/attestd/`, `tests/safebox/attestd/` | MERGED. The codex login rows wait for a real device-auth screen capture (USER-ACT: his sign-in) | No (except codex login rows) |
| P6-R5 | Root helper production: R11 `RootPolicy` (resolve, `verify_tree`, render) from the SF-1-verified table, accept loop, uid table 1101-1109/1120/1131-1139; R5 account-entry check; R6 PTY sign-in launch and Remove; R9 orphan sweep; R10 agy settings writer | `deploy/router/brain_spawn_helper.py` | P6-R4 (R3 rows), P6-R6 (supervisor brain table) | Yes |
| P6-R6 | B10 image role brain: `entrypoint.sh` ROLE dispatch, ai/brn/attestd users and the `brainrun` group, `/data/bin` root 0755, supervisor brain table, `health-brain.sh`, `trader-release cli-install / cli-activate / cli-list`, `scripts/deploy/build_cli_bundle.py`, `linux_gate.py deploy --target brain`, container checks C8-C14 and C-AT1..C-AT3, read-only link/sbrel mount, approval pin `/data/brain/trust/approval.pin` and `trader-brain trust-repin` | `deploy/router/`, `scripts/` | P6-R1 (CODE: supervisor/image/release exist only in PR25); USER-ACT: the P0 two-container socket probe (brain plan 3.4, ROADMAP BR-O1 "needed before B10/B12"; UNVERIFIED whether run); USER-ACT: approval of the codex CLI bundle download (B10 per-download rule; the 2026-10-29 approval names Claude and agy only) | Yes |
| P6-R7 | Runner (R12): lift the GROK-only and DECISION-only limits, concrete `CallPort` over `attestd.sock`, `__main__` with process_guard, reason mapping, no retry, sign-in client and post-sign-in sequence, T-S1..T-S7, property file 4 (runner half), S01-S26 end to end with fake CLIs (UID 1000 gate) and the root-native leg | `src/trader_harness/supervisor/` (new `__main__.py`, `signin.py`), `tests/unit/brain/` | P6-R4 (R1, R2, R7); P6-R3 for the root-native leg | Yes |
| P6-R8 | Core side of a call: the `brain.sock` link server, provider book, budgets, canary gate, admin verbs (rest of B7) | `src/trader/sys/service/brain.py` and siblings, `src/trader/agent/brain/` | CODE: PR31 `codex/p9-ensemble` (the P9 lane, owned by Claude, DRAFT) | Yes (not on main) |
| P6-R9 | ChatGPT provider end to end: codex in the runner and attest client; fake codex S01-S26 through runner, attestd and helper; codex CLI bundle and its `tree_sha256` pin (`deciders.toml:50`, `brain_specs`); device-auth login rows (today empty hosts and a never-matching code regex, fail-closed); quota strings S13/S14 (today CLI_ERROR); M79 step 4 "test ChatGPT" and the M80 statuses | `brain_specs.py`, `brain_cli.py`, `deciders.toml`, fixtures | P6-R4..R7; USER-ACT: bundle download approval, his ChatGPT sign-in in `/home/ai/codex`, a paid dedicated ChatGPT subscription (readme-answers 2026-10-24: he subscribes near the end); CALENDAR/USER-ACT: a real quota event for the quota text, or his decision to keep the fail-closed "Error" status | Yes |
| P6-R10 | Attested authority (SI6A rest): `guard/authority.py` (registration rules of SI 4.7), `gate/attest.py` (the sbox `attest.sock`, peer 1120), frozen `tests/invariants/test_attest.py`, C-AT1..C-AT3 | `src/trader_safebox/` | CODE: the SI5 sbox process and the SI6 guard view (on no ref at all); P6-R6. Needed only if the Phase 6 exit includes attested FINAL/RISK/BULL/BEAR kinds; FORECASTER/PROBE/STATUS do not need it (P78-2 R1) | Yes |
| P6-R11 | SafeBox SI5 rest: `gate/{server,websock,rootsock,http,senders,weight,clock,journal,listenkey,relay}.py`, `sbx.py`, `ledger.py`, `selftest.py`, bench | `src/trader_safebox/gate/` | MERGED SI1/SI2/SI4/peer-frame; CODE: P5-E6 FakeBinance (`tests/contract/venue/test_fake_*.py`, PR20 only) for its loopback tests; Bybit/OKX loopback fakes (MV11/MV16, not found on any ref). `.cache/ROADMAP.md:340` slots it before P5-E7: a Phase 5 prerequisite that the board labels P6 | Partly (FakeBinance on PR20) |
| P6-R12 | SafeBox SI6: guard view, permissions, backstops B1-B4, canary (`guard/{view,market,leverage,funding,backstops,canary,facts}.py`, `consent/permissions.py`) | `src/trader_safebox/` | P6-R11; CODE: MV11/MV16 fakes. ROADMAP `:342` places it before P5-E8 | Yes |
| P6-R13 | SafeBox SI4 rest: backup key (X25519 from tvk1 via HKDF; not found on main), `CertAuthority` (`approve/tls.py`, made inside sbox at SI9), activation and pairing | `src/trader_safebox/vault/`, `approve/` | backup key: MERGED only; CA: SI9 (CODE + USER-ACT RouterOS); activation: SI8 | Backup key no; CA yes |
| P6-R14 | SafeBox SI7, SI8, SI9 (ceilings/consent/notary, sbweb page, trader-sbox container and switch-over) | `src/trader_safebox/`, `deploy/router/` | ROADMAP `:356-360`: with P5-E16..E19; SI9 needs his RouterOS act. Not Phase 6 by M84 | Yes (outside the Phase 6 exit unless the exit names add it) |
| P6-R15 | Docs and exit names: rewrite AR-P-06 (`ARCHITECTURE.md:356`) and `README.md:219` to the AMENDMENT 6 parts (Gateway -> runner + attestd + core link server; Shim/ToolGateway superseded by the no-tools lockdown; Job Object -> native supervisor); draft `PHASE_EXIT_NAMES[6]` from M79 step 4, M80, B6/B10/B13 and AMENDMENT 6; register in `keys.py` with tests; readme-answers row in the same commit | `docs/`, `src/trader/config/keys.py` | draft: none; registration: USER-ACT approval; `keys.py` is also touched by PR31 (+2 lines) | Draft no; registration yes |
| P6-R16 | Router deployment: L11 trader-vps image 0.2.0 (import, start, DEPLOY_KEY, vault key set at `/container/shell`), B12 trader-brain container (BR0-BR5), CLI bundles via `trader-release cli-install`, his ChatGPT sign-in, canary, one read-only cycle; router files only through `scripts/sync_state.py deploy` | router | P6-R1, R2, R5-R9; USER-ACT: every RouterOS command, the vault key entry, the sign-in; Q12 "sign out the trial CLIs in trader-vps before the vault key" vs the 2026-10-25 sign-ins (UNVERIFIED, P78-2 U7) | Yes |
| P6-R17 | Formal exit: authoritative gate `scripts/linux_gate.py gate --label TASK` GREEN on main, ONE integrated independent review of all P6 parts, mutation sets (B6 M14-M29, M35-M37, M58-M68, M73; B10 M82-M84; B13 per provider), `docs/evidence/phase-6/report.md`, `phase_gate` rows, `user_approval` | repo | all of the above; USER-ACT approval; CALENDAR only if `auth_soak_days` = 10 is kept | Yes |

Real Phase 5 links (everything else in Phase 6 does not depend on Phase 5):
- P6-R2 needs the E4 store schema producer from PR20.
- P6-R10 needs SI5/SI6, which the ROADMAP schedules as Phase 5 prerequisites (SI5 before P5-E7,
  SI6 before P5-E8), and the SI5 tests need FakeBinance (P5-E6, PR20).
- Nothing in Phase 6 waits for the formal exit of Phase 5 (FORMAL-ONLY, no longer a blocker).

---------------------------------------------------------------------------------------------------

## 6. What the formal exit needs (checklist)

1. Exit names for Phase 6 drafted, approved by the user, registered in `keys.py` with tests
   (P6-R15). Suggested content: the codex static probe passes against the pinned bundle (version
   and tree digest); S01-S26 end to end through runner, attestd and helper with fake CLIs;
   T-S1..T-S7 GREEN; container checks C1-C14 (and C-AT if attested kinds are in scope); zero
   `PROV.LOCKDOWN_VIOLATION`; the M80 status shown for ChatGPT; M79 step 4 "test ChatGPT" passes on
   the router; the mutation sets killed.
2. PR25 merged (P6-R1), L10 finished (P6-R2), B10 built (P6-R6), helper policy (P6-R5), attestd
   extensions (P6-R4), runner (P6-R7), architecture/gate (P6-R3), core link server merged from PR31
   (P6-R8), codex end to end (P6-R9).
3. `regression_green`: the authoritative full gate on main after the last merge.
4. `docs_updated`: AR-P-06, README:219, the AI_PROVIDERS codex row, HANDOFF, memory.
5. Required deployment: trader-vps image 0.2.0 and the trader-brain container on the router, via
   `sync_state.py deploy`, with the user's RouterOS acts and sign-in (P6-R16).
6. `user_approval`: the user's own act.
7. `auth_soak_days` = 10 only if the user keeps it (void today).

---------------------------------------------------------------------------------------------------

## 7. Proposed slices (order)

1. P6-S1: PR25 update and merge (P6-R1). Unblocks B10, L10 and the worker identity in PR31.
2. P6-S2: architecture and gate (P6-R3), with PR46 for the claude/gemini prep literals.
3. P6-S3: attestd R1 + R3 + R4, then R2 + R8, then R7 (P6-R4).
4. P6-S4: B10 brain role, supervisor brain table, C8-C14 (P6-R6), after P6-S1.
5. P6-S5: helper R11 + R5 + R9, then R6 + R10 (P6-R5), after P6-S3 and P6-S4.
6. P6-S6: runner R12 and codex in the attest client, fake codex S01-S26 end to end (P6-R7, part of
   P6-R9), after P6-S3.
7. P6-S7: merge the core link server of PR31 (P9 lane) so core can send calls (P6-R8).
8. P6-S8: finish L10 (P6-R2) once the PR20 store schema reaches main.
9. P6-S9: docs and the exit-name proposal (P6-R15); ask the user once, together with the bundle
   download approval, the P0 probe, the RouterOS steps and the sign-in.
10. P6-S10: router rollout L11 + B12 with his acts, codex canary and one read-only cycle (P6-R16).
11. P6-S11: exit report, full gate, integrated review, `user_approval` (P6-R17).

SafeBox SI5/SI6 (P6-R11, P6-R12) belong to the Phase 5 dependency queue; the SI6A attested
authority (P6-R10) follows them only if the Phase 6 exit includes attested kinds.

---------------------------------------------------------------------------------------------------

## 8. UNVERIFIED

- Whether the P0 two-container socket-identity probe (brain plan 3.4) was ever run on the router.
  No HANDOFF line records a result.
- Whether the 2026-10-24 "install all agreed AI providers" answer covers a laptop-built codex CLI
  bundle download for `/data/bin` (B10 asks a per-download approval; the 2026-10-29 answer names
  Claude and agy).
- The Q12 order (sign out trial CLIs in trader-vps before the vault key) after the 2026-10-25
  sign-ins.
- Whether MV11/MV16 (FakeBybit/FakeOKX) exist anywhere under other names; not found by file name.
- Which image the router's trader-vps runs today (HANDOFF only says 12 registered deploy files
  match).
- Whether the combined tree (PR25 merged into current main) passes the architecture rules added
  since 2026-10-27 (403 commits of drift); not run (no gate in this read-only task).
- The SI1 "adoption" debt in old Phase 4 history lines; the SI1 files are on main and Phase 4 is
  merged, but no single row states SI1 accepted.
