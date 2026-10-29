# Phase 7 and Phase 8 exit names: proposal for the user's approval

Status: PROPOSAL, not registered, not a user decision. Written 2026-10-29 by Claude 85437152,
lane P78, slice P78-1-docs (branch `claude/p7-p8-docs`). Nothing in tracked code changes because
of this file. After the user approves (or edits) it, the names are registered in
`src/trader/config/keys.py` (`PHASE_EXIT_NAMES[7]` and `[8]`) with tests, AR-P-07 and AR-P-08
list them, and the lead records his answer in `docs/spec/readme-answers.md` in the same commit
(AGENTS.md section 3). `keys.py` is a hot ROOT file: the registration waits for a lease or for
PR20/PR41 to merge.

## 1. Why the names have to be proposed

- `keys.PHASE_EXIT_NAMES` registers phases 1 and 4 only (`keys.py:142-147`), so
  `evaluate_phase_exit(7, ...)` and `(8, ...)` raise UNKNOWN_KEY today.
- The exit keys of the old AR-P-07 and AR-P-08 rest on gates the user voided on 2026-10-10
  (`docs/spec/RULES-PRECEDENCE.md`: provider-specific lockdown probes, the PRB-nn probe plan,
  soak requirements, the AP-40 terms gate and every architecture gate the master prompt does not
  state): `lockdown_violations` = 0 (counted by the PRB probes), `auth_soak_days` = 14,
  `prb15_thresholds_met` = true, `gemini_enabled_without_prb12` = false (the DISABLED Gemini of
  RD-Q-24, superseded on 2026-10-15 and 2026-10-23).
- No user decision gives replacements. As for Phase 4 (R14), the assistant drafts names from the
  binding sources and the user approves them in one question.

## 2. Sources the names are drawn from (nothing else)

| Source | What it requires |
|---|---|
| master prompt M§79 | first-run wizard step 5 "test Claude" and step 6 "test Gemini" |
| master prompt M§80 | Claude and Gemini connected independently; each shows Connected / Authentication Required / Unavailable / Rate Limited / Error; no secret in logs |
| master prompt M§84, M§85 | a phase passes its tests before the next one; no placeholder |
| RULES-PRECEDENCE, amendment of M§4 and M§80 (2026-10-15) | connect every provider through its official sign-in, on the user's responsibility; unmodified vendor tools; no rotation; terms status shown as a chip, never a gate |
| `docs/spec/gemini-priority-2026-10-23.md` | Gemini not DISABLED; real adapter, harness integration, isolation, tests and enablement |
| readme-answers 2026-10-15, row "Gemini works with the other brains, not alone" | at most one repair call per broken answer; a failed repair is an abstention for that round; the seat may fall back; no brain decides alone |
| readme-answers 2026-10-29 (two rows) | build, gate, review and merge now; the formal exit of phases 7 to 10 waits until phases 5 and 6 close; CLI downloads, subscription-quota calls (canary, acceptance cycle, quota and model captures) and enabling Gemini approved in advance; sign-ins and RouterOS steps BR0-BR5 are his own acts |
| brain plan B5 (`.cache/brain-design/PLAN.md:812-855`) | spec, parsers, S01-S26 fixtures with CAPTURED S01, S02, S10/S11; mutations M01-M04, M27, M31, M61, M68; GATE GREEN |
| brain plan B6 (`PLAN.md:857-946`) and AMENDMENT 6 (`:1565`) | runner, spawn through attestd and the IMAGE helper, PTY sign-in relay, slots, sweep, canary; fake-CLI S01-S26, T-S1..T-S7, property file 4; mutations M14-M29, M35-M37, M58-M68, M73; GATE (a) and (b) GREEN |
| brain plan B12 (`PLAN.md:1200-1234`) | on the router: both containers RUNNING; C8-C14 read-only subset; one cycle produces PREDICTION records from Claude, then Gemini; portal shows tiles, the pool and the discussion room; RouterOS log transitions only; market data unaffected |
| brain plan C24 (`PLAN.md:131`) | the runner never retries; Core may send ONE repair call for INVALID output only |

## 3. Form of the names

Each name is a boolean check, as for phases 1 and 4: it passes only when its recorded result is
exactly `True` (`keys.REQUIRED_EXIT_RESULT`). Counts, hashes, logs and mutation tables go to the
phase's evidence directory (like `.cache/continuation-20261024/phase4-acceptance-97e/`), never into
the boolean. Each phase also carries the three `COMMON_EXIT_NAMES`: `regression_green` (the strict
authoritative gate (a), both legs, on the exact integrated head), `docs_updated`, `user_approval`.

## 4. Proposed Phase 7 names (Claude, `claude_cli`)

| Name | Passes when | Source | Evidence | Who and where |
|---|---|---|---|---|
| `fixture_matrix_captured` | Every S01-S26 cell of `claude_cli` has a provenance, none is empty, and S01, S02 and S10/S11 are CAPTURED | B5 acceptance | `test_fixture_conformance.py` on the gated head | assistant; the B5 packet on main is re-verified, not re-authored |
| `runner_scenarios_pass` | S01-S26 run end to end through the runner with fake CLIs along the AMENDMENT 6 path (runner, attestd, IMAGE spawn helper), plus T-S1..T-S7, property file 4, the kill tests (grandchild, SIG_IGN, 10 MB stderr) and the sign-in relay fakes (phishing URL and password prompt refused, TTL expiry kills the group) | B6 tests, AMENDMENT 6 | test files and their pass counts on the gated head | assistant; touches P6/SafeBox files (attestd, spawn helper) owned by ROOT |
| `mutations_killed` | Every `claude_cli`-relevant mutation of B5 (M01-M04, M27, M31, M61, M68) and B6 (M14-M29, M35-M37, M58-M68, M73) turned RED and the tree was restored byte for byte | B5, B6 mutation lists | mutation table with RED logs and restore hashes | assistant, on a scratch copy |
| `arm64_spot_green` | The spawn, socket and PTY spot tests are appended to `ARM64_SPOT_TESTS` and `linux_gate.py arm64` passes with no skip | B6 "GATE (a) and (b) GREEN" | arm64 gate log | assistant (laptop Docker) |
| `m80_statuses_mapped` | Every classified `claude_cli` outcome maps to exactly one M§80 status; an unknown outcome is Error, never a guessed quota or sign-in | M§80; B5 evidence order | tests over S01-S26 | assistant; the display needs the Phase 9 provider book (PR31) and the portal tile (B11) |
| `secrets_absent_from_logs` | T-S1 poisoned world finds no planted secret in argv, environment, stdin, cwd, DEBUG logs or results; raw stdout and stderr are kept as sha256 only; the PTY ring and the pasted code never reach a log | M§80; B6 | tests on the gated head | assistant |
| `official_signin_connected` | On the router, Claude is signed in to its account home (ai-claude, uid 1101) only through the official `claude auth login` relayed by the portal (never `setup-token`, never an API key), and the status probe reads `authMethod` `claude.ai` | amendment of M§4 and M§80; B6; B12 user step 4 | journal extract (sign-in DONE_OK, status probe record), no credential content | the user signs in himself |
| `enable_with_chip_journaled` | The user enabled `claude_cli` in the portal with his plan's terms chip shown (NOT_ALLOWED for Claude Pro and Max), and the enable is journaled with that chip | amendment of M§4 and M§80; B7; B12 user step 5 | journal row | the user enables; assistant shows the evidence |
| `canary_pass` | After sign-in the canary `{"ok": true, "echo": "<nonce>"}` passes on the router; this is the action behind the portal "Test" button and the wizard step 5 "test Claude" | M§79 step 5; B6; B12 | journal extract | assistant runs it under the 2026-10-29 approval; wizard UI is Phase 20 (Kimi), the portal tile B11 |
| `router_cycle_predictions` | The B12 acceptance on the router holds for Claude: both containers RUNNING, the C8-C14 subset passes, one cycle produces Claude PREDICTION records, the portal shows tiles, pool and discussion room, the RouterOS log shows transitions only, market data is unaffected | B12 acceptance | journal extract, RouterOS log extract, C8-C14 output | user does BR0-BR5 and sign-in; assistant deploys through `sync_state.py deploy`; needs Phase 9 pool and cycle (PR31) and the B11 portal |

Proposed tuple (for `keys.py`, after approval):

```python
PHASE_7_EXIT_NAMES: Final = (
    "fixture_matrix_captured",
    "runner_scenarios_pass",
    "mutations_killed",
    "arm64_spot_green",
    "m80_statuses_mapped",
    "secrets_absent_from_logs",
    "official_signin_connected",
    "enable_with_chip_journaled",
    "canary_pass",
    "router_cycle_predictions",
)
```

## 5. Proposed Phase 8 names (Gemini, `agy_cli`)

Nine names repeat Phase 7's for `agy_cli` (`canary_pass` included); three are specific to Gemini:
`settings_applied`, `never_decides_alone` and `router_cycle_claude_then_gemini`, which takes the
place of Phase 7's `router_cycle_predictions`.

| Name | Passes when | Source | Evidence | Who and where |
|---|---|---|---|---|
| `fixture_matrix_captured` | As Phase 7, for `agy_cli` | B5 | as Phase 7 | assistant |
| `runner_scenarios_pass` | As Phase 7, for `agy_cli`, with the paste-code sign-in fake (only the code bytes plus "\r" written; a host outside accounts.google.com refused) | B6 | as Phase 7 | assistant |
| `mutations_killed` | As Phase 7, the `agy_cli`-relevant mutations | B5, B6 | as Phase 7 | assistant |
| `arm64_spot_green` | As Phase 7 | B6 | as Phase 7 | assistant |
| `m80_statuses_mapped` | As Phase 7, and in addition the quota and model-refusal cells (S13-S17, SYNTHETIC today) are CAPTURED, so Rate Limited is never guessed; until then a quota answer classifies as Error. This extra condition is the assistant's proposal beyond B5 (B5 only requires S01, S02, S10/S11), justified by M§80 "Rate Limited" and the user's 2026-10-29 approval of the quota captures | M§80; O2/B12 captures | fixture provenance on the gated head | user's subscription quota (approved 2026-10-29) |
| `secrets_absent_from_logs` | As Phase 7 | M§80; B6 | as Phase 7 | assistant |
| `official_signin_connected` | On the router, Gemini is signed in to its account home (ai-agy, uid 1102) only through the official agy login relayed by the portal (the user pastes the code from accounts.google.com; the program types no password) | amendment of M§4 and M§80; B6; B12 user step 8 | journal extract, no credential content | the user signs in himself |
| `enable_with_chip_journaled` | The user enabled `agy_cli` with the NOT_ALLOWED chip shown, journaled with that chip | amendment of M§4 and M§80; decision 2026-10-23; B12 user step 8 | journal row | the user enables (approved in advance on 2026-10-29) |
| `settings_applied` | Before each call the privileged owner applies the agy settings (`toolPermission` strict, `useG1Credits` false) and auto-update stays off on the installed pin (`AGY_CLI_DISABLE_AUTO_UPDATE=1` proven); no record claims telemetry is off unless a working mechanism is proven (the current schema ignores `enableTelemetry`) | B6 (`providers/gemini/prep.py` merge-write); `brain_catalog` recheck note | tests plus one router observation | assistant; attestd/IMAGE writer is ROOT territory |
| `canary_pass` | After sign-in the canary passes on the router; it is the only health check of agy (no status command) and the action behind wizard step 6 "test Gemini" | M§79 step 6; B6; B12 | journal extract | assistant under the 2026-10-29 approval |
| `never_decides_alone` | Tests show: a schema-breaking agy answer gets at most one repair call carrying the exact validator message; a failed repair counts as an abstention for that round only; the seat may fall back to the next brain for the role so the opportunity is not lost; no decision is ever produced with Gemini as the only brain, because the moderator decides after the debate rounds (readme-answers 2026-10-15) | readme-answers 2026-10-15; C24 | tests on the gated head | assistant; lives in the Phase 9 runtime (PR31 routing/runtime), so it depends on that lane |
| `router_cycle_claude_then_gemini` | The B12 acceptance on the router: one cycle produces PREDICTION records from Claude, then Gemini, with the rest of the B12 list (containers RUNNING, C8-C14, portal tiles, pool and discussion room, RouterOS transitions only, market data unaffected) | B12 acceptance | journal and log extracts | as Phase 7, plus Gemini's sign-in |

Proposed tuple (for `keys.py`, after approval):

```python
PHASE_8_EXIT_NAMES: Final = (
    "fixture_matrix_captured",
    "runner_scenarios_pass",
    "mutations_killed",
    "arm64_spot_green",
    "m80_statuses_mapped",
    "secrets_absent_from_logs",
    "official_signin_connected",
    "enable_with_chip_journaled",
    "settings_applied",
    "canary_pass",
    "never_decides_alone",
    "router_cycle_claude_then_gemini",
)
```

Order: Phase 8's exit is evaluated only after Phase 7's has passed (M§84), and both only after
phases 5 and 6 close (user, 2026-10-29: «أبني الحين، والإقفال الرسمي بعدين»).

## 6. The local model: one question decides whether Phase 8 has more names

- A. Keep it in Phase 8 (RD-Q-02 of 2026-10-09, "local model in Phase 8: yes"). This is the
  decision IN FORCE until the user answers otherwise. Then Phase 8 also needs local-model names,
  for example `local_role_limits_tested` (D-33: never the sole approver of a real entry;
  AI_LOCAL_ONLY drops risk-increasing tools) and `local_model_connected`, and Phase 8 waits for
  brain plan B14.
- B. (Recommended change; it awaits the user's answer and nothing moves before it) Close it with
  brain plan B14 inside Phase 9. M§84 names Phase 8 "Gemini provider" only; the adopted brain
  plan builds the local model in B14; and the user's answer of 2026-10-29 already closes Phase 9
  only with every provider, the local model included, wired into routing. Phase 8 then has
  exactly the twelve names above.

## 7. Not exit names (void or advisory)

`lockdown_violations`, `auth_soak_days`, `prb15_thresholds_met`, `gemini_enabled_without_prb12`,
every PRB-nn probe, any recorded terms acceptance or vendor reply (AP-40), PRB-12 (optional).
Confirming that Claude "extra usage" and agy G1 credits are OFF stays recommended (the former
PRB-02 credit check) and is not a gate; `settings_applied` covers the agy setting the program
controls.

## 8. Registration change, ready to apply after approval (hot file: lease first)

`src/trader/config/keys.py`, after `PHASE_4_EXIT_NAMES` (line 141): add the two tuples above, and
replace the mapping at lines 142-147 with:

```python
PHASE_EXIT_NAMES: Final = MappingProxyType(
    {
        1: (*PHASE_1_EXIT_NAMES, *COMMON_EXIT_NAMES),
        4: (*PHASE_4_EXIT_NAMES, *COMMON_EXIT_NAMES),
        7: (*PHASE_7_EXIT_NAMES, *COMMON_EXIT_NAMES),
        8: (*PHASE_8_EXIT_NAMES, *COMMON_EXIT_NAMES),
    }
)
```

Tests (in `tests/unit/config/test_posture_and_phase_gate.py`, beside the Phase 4 tests at
lines 106-136): `exit_names(7)` and `exit_names(8)` equal the tuples plus the common names in
order; an empty result set fails with every name missing; all `True` passes; each name omitted in
turn fails with exactly that name missing; a count such as `10000` in place of `True` fails;
`test_a_row_can_neither_pass_nor_fail_a_phase_gate` (`test_loader_fail_closed.py:560`) then covers
the new names automatically. The parametrized "phase without registered exit checks" test uses
phases 0, 2, 19, 20, 21 and -1, so it is unaffected. AR-P-07 and AR-P-08 then list the names
(the `docs_updated` part), and the lead adds the readme-answers entry in the same commit.

## 9. The question for the user (one question, Arabic)

> شروط إقفال المرحلتين ٧ (Claude) و٨ (Gemini) القديمة ملغاة (اختبارات PRB وفترات المراقبة وبوابة
> الشروط و«Gemini معطّل»). أقترح بدلها: ربط كل واحد عبر تسجيل دخولك الرسمي من البوابة، وظهور الحالات
> الخمس (Connected / Authentication Required / Unavailable / Rate Limited / Error) بلا أسرار في السجلات،
> ونجاح الـcanary، ودورة كاملة على الراوتر تُنتج توقعات Claude ثم Gemini، وGemini لا يقرر وحده أبداً
> (إصلاح واحد ثم امتناع ثم بديل)، مع اختبارات وطفرات وبوابة arm64 خضراء. انتبه: بهذه الأسماء الإقفال
> الرسمي للمرحلتين ٧ و٨ ينتظر أيضاً بناء دورة المرحلة ٩ (PR31) وشاشة البوابة (B11) ونشرها على الراوتر،
> والمرحلة ٨ تحتاج كمان التقاط نصوص نفاد الحصة ورفض النموذج من اشتراكك في Gemini (S13-S17، اصطناعية
> اليوم). والنموذج المحلي حسب قرارك RD-Q-02 في المرحلة ٨ وهذا هو الساري؛ أقترح نقله ليُقفل مع
> المرحلة ٩ (B14). توافق على الأسماء وعلى نقل النموذج المحلي؟

English, for the record: the old Phase 7 and 8 exit conditions are void. Proposed instead: each
provider connected through your official sign-in from the portal; the five M§80 statuses shown
with no secret in logs; the canary passes; one full router cycle produces Claude, then Gemini,
predictions; Gemini never decides alone (one repair, then abstention, then fallback); tests,
mutations and the arm64 gate green. Note: with these names the formal exit of Phases 7 and 8
also waits until the Phase 9 cycle (PR31) and the portal screen (B11) are built and deployed on
the router, and Phase 8 also needs the quota-exhausted and model-refusal texts captured on your
Gemini subscription (S13-S17, SYNTHETIC today). The local model is in Phase 8 by your decision
RD-Q-02, which stays in force; I propose moving it to close with Phase 9 (B14). Do you approve
the names and the move of the local model?
