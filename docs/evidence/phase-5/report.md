# Phase 5: order management and reconciliation — acceptance report

Status: **OPEN**. Owner: Claude 85437152 / win-naji (readme-answers 2026-10-29, "Claude finishes
Phase 5; Kimi Code takes Phase 6"). This is the report skeleton. It records what is already true
on `main` and lists every exit item that is still open. No Phase 5 `phase_gate` row, no phase
pass, no runtime readiness and no router deployment is claimed. An item counts as passed only
where this report names its actual result; every other item reads **OPEN**.

Sources: `docs/ARCHITECTURE.md` AR-P-05 (owner of the exit names), AR-DEMO-02 (the SIM cases),
the Phase 5 plan `.cache/p5-design/PLAN.md` (tasks E0-E19, hardening H1-H5, verifier V,
acceptance of sections 9, 10 and 15, AMENDMENT 5), readme-answers rows "Phase 5 plan and its
defaults (2026-10-15)" (U1-U13 taken with the recommended defaults) and "Tests on the router
itself, never emulated" (2026-10-29).

## 1. Exit checks

The names are registered in `src/trader/config/keys.py` (`PHASE_5_EXIT_NAMES`, then the three
common names) and checked by `tests/unit/config/test_posture_and_phase_gate.py`. They are names
only: the registry holds no key for them, a config row naming one is refused, and only a
`phase_gate` row (`name`, `passed`) can record a result. A result passes only as the boolean
`true`; recording a measurement (0 duplicates, `live_writes_enabled` false, a case count) fails
closed. The first four come verbatim from the AR-P-05 exit cell; the rest are the plan's own
acceptance on top of it and make the gate stricter, never weaker.

| Exit name (`phase.05.exit.<name>`) | Passes when | Source | Status |
|---|---|---|---|
| `duplicate_orders` | 0 duplicate exposure-carrying orders in every campaign, kill test and H1 run | AR-P-05; E19; H1 | OPEN |
| `unprotected_after_recovery` | 0 positions without verified protection after any recovery | AR-P-05; E19; H2 | OPEN |
| `live_writes_enabled` | false: the transport spy on the PRODUCTION wiring (after SI9 the safe-box gate's egress spy) sees zero non-GET requests to any non-loopback origin | AR-P-05; E19; AMENDMENT 5 | OPEN |
| `required_sim_contracts` | every SIM case of AR-DEMO-02 for this phase passes (the BX-PROBE-02, 03, 04, 06, 09, 10, 11, 13 campaigns and the BX-PROBE-16 clock case) | AR-P-05; AR-DEMO-02; E19 | OPEN |
| `categorical_gate_refusals` | 0 categorical safe-box gate refusals in every campaign | AMENDMENT 5, E19 | OPEN |
| `p_file_limits` | P-file 1 (E2) under 3 s and P-file 2 (E11) at or under 3 s at the dev profile, examples never lowered | E2, E11; user 2026-10-28 «اعتمد ٣ ثوانٍ» | OPEN |
| `router_arm64_green` | the arm64 legs of E4, E5, E7-E9 and E16-E19 GREEN on the router (trader-test), never emulated | plan section 3; readme-answers 2026-10-29 | OPEN |
| `container_checks_green` | container checks of E16-E19, C1-C4 with core.sock and tool.sock (H3), C-SB1..C-SB10 GREEN | plan sections 3, 9, 10; AMENDMENT 5 | OPEN |
| `hardening_h1_pass` | H1 duplicate-order adversary done, including through gate.write (spare-connection reuse, refused-then-resent, a GUARD.RATE retry racing the original), every defect fixed with a regression test, at least 8 new mutations | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h2_pass` | H2 unknown-state recovery adversary (kill -9 loop at 200, power-cut model, lying flush, CP-SBX, CP-PWR, write.status UNKNOWN across a boot-id change) done | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h3_pass` | H3 write-path containment adversary and secret canary done, with the gate adversary (envelope mismatch, parameter smuggling, a write smuggled as a read, unicode and encoding tricks, oversize frames, peer spoofing as vps root with uid 1012, mail.send imitating a safe-box e-mail, timing) | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h4_pass` | H4 reconciliation drift adversary, with sbox view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders: convergence within 3 passes, never flatten on drift | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h5_pass` | H5 mutation round: every M5-01..M5-94, F-01..F-07, H1-H4 and safe-box gate mutation killed, at least 25 new | plan section 10; AMENDMENT 5 | OPEN |
| `verifier_v_pass` | V: strict gate on x86_64 twice, arm64, container, the thorough exit, the scope scan, report matches code, and the scan "no signer, no vault and no listenKey in any core module; core sends no signed or non-GET request to an exchange host" | plan section 10; AMENDMENT 5 | OPEN |
| `user_acceptance_checks` | the user-run acceptance checks of section 15 (section 6 below) | plan section 15 | OPEN |
| `regression_green` | the authoritative gate GREEN on the final Phase 5 source | AR-P-00 | OPEN |
| `docs_updated` | owner documents and this report match the code | AR-P-00 | OPEN |
| `user_approval` | the user approves closing Phase 5 | AR-P-00 | OPEN |

## 2. Already on `main`

| Delivery | Merge | What it holds |
|---|---|---|
| E0 guardrails | PR #14, `32df6e5ed` (2026-10-25) | execution and reconciliation guardrails |
| E1 vocabulary | PR #15, `2ece3f739` (2026-10-25) | execution types, native venue ports, user events |
| Durable keyless execution foundation | PR #20, `6d57d4ed0` (2026-10-30 05:42 UTC) | E2 L0 machines, dispatch plan and journal model; the pure E3 reconciliation model (`trader_domain.recon_model`); E4 store; E5 `EmergencyJournal`, volatile journal and emergency configuration; E6 FakeBinance (tests only); the keyless E7 write transport; most of E8 (`trade_endpoints`, `trade_face`, the `license` modules); E10 VenueCore and SimExchange; part of E11 (`execution/dispatch.py`, `oms.py`, `rate.py`). Per-task acceptance (a `P5-E<n>` gate GREEN) is **OPEN** for every task in this row |

E0 and E1 carry the acceptance runs recorded for them in HANDOFF; this skeleton does not
re-assess them.

The SafeBox foundation PRs on `main` (#32, #35, #37, #38, #39, #40, Codex branches named `p6-`)
are inputs to SI0-SI5 of AMENDMENT 5. Whether they meet the SI0-SI5 acceptance for Phase 5 is
**OPEN**; this report does not assess it.

### PR #20 verification (actual results)

Merge `6d57d4ed0` has parents `f4043f95f` (main with PR #54) and `937d309f7` (the PR head). Its
tree `75b79d8ffdbc31da3b4d6b5a371aade4847c7a4f` is byte-identical to the PR head tree.

- Authoritative x86_64 gate `PR20-foundation-95e558529` (strict, Python 3.14.8, image
  `trader-linux-test:c4c2f8cdce5c`), on the PR source merged with main at `95e558529`:
  verdict **RED**. Legs A and B each **43381 passed, 1 failed**; the failure was
  `tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8` (ENC-3 in
  `scripts/linux_gate.py`, a line from the router runner PR #50, not PR #20 code). Tools all
  exit 0: ruff, format (1340 files), mypy (1313 files), 32 import contracts kept, locks OK.
  Summary SHA256 `792d1bbe60d2bf79a8eff725fe5e58460810f41c2933ca974c42a321c5a25d49`.
- The ENC-3 line was fixed on main by PR #54 (`f4043f95f`). The merged tree differs from the
  gated tree only by that line and documents. Focused re-runs on the final tree,
  `pr20-final-A` and `pr20-final-B` (`tests/architecture`, `tests/unit/scaffold/test_linux_gate.py`,
  `tests/unit/scaffold/test_linux_gate_router.py`): **1596 passed** in each leg, GREEN.
  SHA256 `0f61d78a6df249297ea8f3b2a987ba4b0919a58b1735fcf9abda41acca821a6c` (A),
  `b69b86dd6c8aaa7e4a75e4b1d3bb55d5957a8ebebdc4922b63070b3cf3ec4edd` (B).
- Native arm64 on the router test container (trader-test, `trader@172.31.0.3`, aarch64,
  Python 3.14.8), `pr20-arm-95e5585`, leg B only, suites `tests/unit/execution`,
  `tests/unit/store`, `tests/unit/recon`, `tests/unit/sim`, `tests/contract/venue`,
  `tests/unit/adapters/binance`: **3002 passed, 0 failed**, GREEN (4577.5 s).
  SHA256 `63ba2a9ad7280cb597232ec805c3d2a890fd9fa8a1b118ba946ea477777b8135`.
- Copies of these summaries: `.cache/claude-85437152/p5-exit/pr20-evidence/` (the originals are
  in the `c85-pr20` worktree's `.cache/linux-gate/<label>/run-0001/`).

What this does **not** prove: no authoritative gate is GREEN on the merged PR #20 tree (the
whole gate was RED, the final tree has focused results only); the router run covered leg B of
six suites, not the arm64 spot list or leg A; nothing above is a Phase 5 exit result.

## 3. In open draft PRs (not merged, not counted)

| PR | Branch | Content |
|---|---|---|
| #41 | `codex/p5-e15-paper-venue` | E15 PaperVenue. Gate `PR41-e15-373b126d9` RED (19 failures per leg) and a router run with 3 failures; fixes pushed, re-runs recorded in HANDOFF. No GREEN result yet |
| #52 | `claude/p5-e11-engine` | E11-a: one Binance request builder, `ExecEngine`, CLAIMED_NOT_SENT, P-file 2 |
| #49 | `claude/p5-si5-gate` | SI5: sbox gate server, venue IO, sockets, verbs |
| #55 | `claude/p5-e16-control` | E16: LiveGate, GO LIVE package, STOP LIVE, emergency mode, 7.7 procedures |
| #56 | `claude/p5-si6` | SI6: guard view, G2 permissions, backstops B1-B4, canary |
| #57 | `claude/p5-mv17-trade` | MV17/MV18: Bybit and OKX trade faces behind VenueLicence |
| #58 | `claude/p5-e12-protection` | E12: protection, Guard jobs, settings writes |
| #59 | `claude/p5-e9-streams` | E8 recon reads and E9 user stream over the SafeBox relay |
| #60 | `claude/p5-e14-tools` | E14: GTX TTL, IOC/FOK, capped IOC, TWAP, failover |

Status of each: **OPEN** until merged with its gate result recorded here.

## 4. Not started

E13 (Recon runtime and the start recovery sequence S0-S11), E17 (AdminApi on core.sock, service
composition, minimal ctl, manual intake), E18 (tool.sock PAPER intake), E19 (campaigns, real
SIGKILL tests, `tests/sim/test_exit_keys.py`, the RC-FT01 request-log golden), SI7-SI9 (SI9 needs
RouterOS commands the user runs himself), H1-H5, V. All **OPEN**.

## 5. Retained results and known debts

- The emulated arm64 results stay RED as recorded (the ARM56 timeout and the 180 s attempt);
  per readme-answers 2026-10-29 the laptop never runs emulated arm64 again, and every arm64 leg
  of this phase runs on the router.
- `scripts/linux_gate.py` has no `container` command yet (its commands are `gate`, `pytest`,
  `tool`, `arm64`, `router-pytest`, `router-gate`, `run`); how the container checks of E16-E19
  run on the router is **OPEN**.
- trader-test has no root, so the UID peer broker tests (`tests/safebox/gate/test_admission.py`)
  cannot run there yet; `container_checks_green` depends on a way to run them. **OPEN**.
- PR #41 review major: full-state persistence grows with history (`paper.py`, `venue.py`);
  tracked debt before long PAPER runs. **OPEN**.
- Unverified facts carried to the GO LIVE package (plan section 17, AR-DEMO-02): proven only
  against documented behaviour, never against the exchange with an order.

## 6. User acceptance checks (plan section 15, after V)

None has run. Each is **OPEN**.

- `ssh deploy@172.31.0.2 status` shows core RUNNING with the recon state.
- The portal shows his real account from the user-data stream (needs U1 and the container key).
- `trader-ctl core recon` shows MATCH against his real account.
- STOP LIVE and Emergency Stop answer and write audit rows (no-ops on a flat account).
- GO LIVE shows the 8 items and answers "locked until all phases pass".
- PAPER orders from the early brain appear in `trader-ctl core orders` (U3 yes); the portal never
  shows a paper balance as his account.
- U13 router measurements, user-run and read-only: clock offset and round trip from inside the
  container, NVMe fsync p99 under `/data/selftest`, time from power restore to RUNNING.

## 7. Commands for the remaining verification

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P5-E<n>
C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label P5-E<n>-ARM
C:/Python314/python.exe -I scripts/linux_gate.py router-gate --label P5-V-ROUTER
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P5-V
```

Hardening tasks use the labels `P5-H<n>`. Results are recorded here as they arrive; none of the
above has a Phase 5 exit result yet.
