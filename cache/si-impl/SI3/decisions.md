# SI3 blocker decisions: TMP-SB-L6, the TW2 closure (ctypes, pydantic), the duration clock seam

Author: Claude session 85437152 (task SB-SI3-DEC), 2026-10-23. Revision 2 (after the review of
revision 1, sha256 d459767793c231259efd4c6333dca752473775309a85b68cdbdd5b7a1c5fe913). Board row
"Linux SAFE BOX foundation (existing SI3/SI7)": docs/HANDOFF.md:5570 on main 8e8db1fe, :5878 on the
PR #4 branch HEAD 54653567 and in the worktree.

Moving tree: during this revision the lead committed lane B (f803a9ad: MV5, MV6, KR0) and HANDOFF
updates, so main moved from d2e4f9ee to 8e8db1fe and HEAD from d2015158 to 54653567. Every tracked
line below is re-pinned to main 8e8db1fe and HEAD 54653567.

Location: the task names C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/decisions.md. The working copy
and all evidence are in the worktree's .cache: relative paths "evidence/..." mean
C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI3/evidence/,
and ".cache/claude-85437152/..." means that worktree's .cache. A worktree .cache is not mirrored by
sync-state (AGENTS.md section 2), so the lead copies the evidence/ folder (and this file, if the
engineer's report says the copy failed) to the base .cache/si-impl/SI3/.

Status: DECISION PAPER ONLY. No tracked file, MANIFEST row, grant, plan text or memory was changed.
Nothing here is adopted. Every option of conflict (a) that keeps the plan's own design needs a
LOCKED act or a plan-level exception that only the user can grant, so (a) goes to him (section 7).
(b) and (c) are recommendations to the root (lead). No recommended default changes an INVARIANT
node, a ceiling or the 5 s flock budget (section 6).

## 0. What was read (pins) and how lines are cited

| Source | sha256 (prefix) | Note |
|---|---|---|
| .cache/si-design/PLAN.md ("si") | b0d39253a6cef7c3 | |
| .cache/linux-design/PLAN.md ("linux") | e6e503bad214e0a9 | |
| .cache/linux-design/result.json | 74670db1d2d8f175 | equals the pin in the duration design JSON |
| .cache/p5-design/PLAN.md ("p5") | 363d75676d806340 | |
| .cache/ROADMAP.md | cb8b4d07051f42a1 | |
| .cache/si-design/linux-vault-key-20261021/native-duration-composition-prerequisite-design-r11-v1.json ("design JSON") | 4fbcd44381a2b903 | equals the pin in native-duration-prerequisite-v1/packet.json |
| tests/safebox/frozen/test_boundary.py | 1b006ea993b7548e | the same on main, HEAD and worktree; equals the design JSON pin |
| src/trader_safebox/data/MANIFEST.toml | a939ffa1fa72391d | unchanged; equals the design JSON pin |
| tests/architecture/test_tripwires.py | main 32e66d6d, HEAD = worktree c273e5db | HEAD's copy came with f803a9ad (Kraken lane) |
| tests/architecture/rules/scope.py | main 55a36c95, HEAD = worktree a8ad7f61 | as above |
| tests/architecture/rules/contracts.py | main c618a4a5, HEAD = worktree 54e0b0b1 | as above |
| tests/architecture/test_import_contracts.py | main cf0434ec, HEAD = worktree 6abe8922 | as above |
| pyproject.toml | main 83454d8b, HEAD = worktree f528ec22 | as above |
| src/trader/admin/ctl/entry.py | main = HEAD 32993c1b, worktree d5064c58 | uncommitted edits of another lane (busy) |

The .cache plans are read from C:/Users/NSDAA/CRYPTO/.cache (the shared cache). Tracked files are
read in the worktree and with `git show` at main 8e8db1fe and HEAD 54653567 (PR #4 branch; main is
an ancestor of HEAD). Where main and HEAD differ, both line numbers are given ("main :x, HEAD :y").
For the files above HEAD equals the worktree, except entry.py.

## 1. His question: a container, or Python inside RouterOS? (answer in Arabic)

سؤالك: هل البرنامج داخل حاوية (Container) في المايكروتيك، أم يعمل بميزة بايثون في RouterOS v7؟

الجواب: خطتنا **حاوية**. لا نستخدم أي بايثون داخل RouterOS نفسه.
- البرنامج يعمل داخل حاوية لينكس على راوترك CCR2116، بحزمة الحاويات (container) في RouterOS 7.
  الحاوية بصيغة صور Docker (صورة OCI)، لكن RouterOS هو الذي يشغّلها، وليس برنامج Docker.
- اليوم: حاوية واحدة اسمها trader-vps (العنوان 172.31.0.2). صورتها تُبنى على اللابتوب من صورة
  python:3.14-slim-trixie الرسمية لمعالج ARM64، ثم تُستورد إلى الراوتر كملف tar، لأن الراوتر
  لا يبني الصور بنفسه.
- لاحقاً: الخزنة والمفاتيح تنتقل إلى حاوية مستقلة اسمها trader-sbox (في المرحلة SI9). وتأتي أيضاً
  trader-brain وtrader-workshop في مراحلهما (trader-brain من خطة العقل، ولم تُنشر بعد). كل واحدة
  حاوية منفصلة بعنوانها وذاكرتها.
- على حد علمي لا يشغّل RouterOS بايثون بنفسه؛ لغة سكربتاته خاصة به. بايثون يعمل فقط داخل
  الحاوية، وهي لينكس كامل (Debian). لا يذكر أي ملف من ملفات خطتنا تشغيل بايثون داخل RouterOS.

Evidence: docs/spec/readme-answers.md:112 ("a Linux container on RouterOS 7"), :114 (container
package 7.24.5, device-mode container: yes), :115 (python:3.14-slim-trixie to build the container
image), :183 (the brain plan's SECOND container trader-brain); docs/HANDOFF.md main :1955, HEAD
:2263 ("NEXT actual-router launch + isolated ai-dsh/trader-brain deployment"); AGENTS.md section 3
(container trader-vps, trader@172.31.0.2); si:288 and :292-297 (4.1 "Where everything runs (router
CCR2116, RouterOS containers, nvme1 only)", the four containers; trader-workshop is NEW in the SI
plan); si:924 (IMAGE: "the router has no OCI build"); linux:460 ("buildx linux/arm64"); linux:680
(`/container/add file=usb1/trader-vps-0.2.0-arm64.tar ...`). A grep of both plans, readme-answers
and HANDOFF for RouterOS next to Python finds nothing.

## 2. Conflict (a): how the program reaches the vault before SI9

### 2.1 Evidence

| # | Where | What it says |
|---|---|---|
| a1 | si:1844 | SI3 Files: "src/trader/admin/vault/ becomes a thin shim (temporary grant TMP-SB-L6, pinned in contracts and tripwires)" |
| a2 | si:1850-1851 | the TMP-SB-L6 test fails once the SI9 switch-over marker exists; mutation "TMP-SB-L6 kept after the switch-over" |
| a3 | si:260-263 (C29) | until SI9 "core and the root wrappers load it in-process through ONE temporary import grant (AR-SB-01 exception TMP-SB-L6)"; the edge is trader* to trader_safebox, which is AR-SB-02 (a4), so "AR-SB-01" at :262 is a slip; :263 "the interim holds no extra risk" |
| a4 | si:966 (TW3), si:1591 (law 5) | AR-SB-02 "(the temporary grant TMP-SB-L6 is pinned and removed in SI9)"; "Nothing in trader* imports trader_safebox. The only exception is the temporary grant TMP-SB-L6, until SI9." |
| a5 | linux:790 (LX AMENDMENT 6); its source si:2955-2956 (6.C hand-off text) | "L6 builds the vault as trader_safebox/vault (SI3) with the temporary grant TMP-SB-L6." |
| a6 | test_boundary.py:1 | `# FROZEN: invariant` |
| a7 | test_boundary.py:179-186 | test_ar_sb_02: `assert "ignore_imports" not in contract` (:185; comment :184 "TMP-SB-L6 (si-design C29) does not exist yet: no import of the safe box is ignored"); `assert contract["allow_indirect_imports"] is False` (:186) |
| a8 | si:922 (LOCKED row), si:977 | LOCKED includes "removes or changes an INVARIANT frozen test" and "adds a verb, a peer or a mail recipient field to the safe-box data tables (data/peers.toml, egress.toml)"; path "possible only through the lead at the root shell, after a new decision in chat". :977: "Removing or changing an existing AST node in them is LOCKED. Adding new test functions (AST-additive only ...) is SAFE_BOX." |
| a9 | pyproject.toml AR-SB-02: main :534-542, HEAD :571-579 | `allow_indirect_imports = false`; comment (main :539-540, HEAD :576-577) "The temporary grant TMP-SB-L6 (si-design C29) does not exist yet; LX L6 adds it as a pinned row and SI9 removes it." |
| a10 | si:923 | the AR-SB contracts are SAFE_BOX class |
| a11 | importers of trader.admin.vault (worktree) | admin/ctl/app.py:32, entry.py:33-35, exchange.py:131-133, real_wiring.py:58-61, market_wiring.py:27, market_observe.py:50, market_history.py:58, market_render_history.py:27. Once trader.admin.vault imports trader_safebox, each of them reaches the safe box indirectly, and indirect imports are checked (a7, a9) |
| a12 | linux:312 | L6 edits admin/ctl/entry.py:28,61 (main = HEAD: import :28, `WindowsVault()` :61; worktree :35 and :85). entry.py is on the do-not-touch list now |
| a13 | .cache/ROADMAP.md:234 | the SI3 row says "with the temporary grant TMP-SB-L6" |
| a14 | tests/architecture/test_import_contracts.py: main :124-128, HEAD :126-130 | test_no_contract_ignores_an_import, parametrized over every ContractSpec: `assert "ignore_imports" not in configured`. A CORE test, separate from the frozen one |
| a15 | tests/architecture/rules/contracts.py AR-SB-02 ContractSpec: main :312-324, HEAD :342-354 | pins the options and `allow_indirect_imports: False`; si:1844 says the grant is "pinned in contracts and tripwires" |
| a16 | si:516, si:517 | "No verb signs arbitrary bytes or returns a secret, a signature, a signed query, a listenKey or a session." "The verb and peer matrix of sbox.sock, sbgk.sock, attest.sock and web.sock ... are DATA (trader_safebox/data/peers.toml and egress.toml) ... Adding a verb, a peer ... is LOCKED (4.9)." |
| a17 | src/trader_safebox/data/peers.toml:1-3 | "The verb and peer matrix of every socket of the safe box ... adding a socket, a peer, a verb or a quota row is LOCKED (si-design 4.9)" |
| a18 | src/trader/admin/vault/vault.py:115 | the Vault Protocol: `def fetch(self, name: str) -> Secret` |
| a19 | si:258 (C28), si:964 (TW1), si:967 (TW4) | "program bundles never contain trader_safebox files"; TW1 "in every program bundle the safe-box files ... are ABSENT"; TW4 "the main wheel contains no trader_safebox/" |
| a20 | si:2100, si:2118-2122 | SI9 already has `trader-vault import-legacy` (moves the trader-vps vault data into sbox's vault); at SI9 core switches to SignedVenueClient, the shim and TMP-SB-L6 are removed, ctl signed reads go through gate.read |
| a21 | si, linux | no plan text names an interim vault socket, socketpair or pipe channel (grep of "socketpair", "vault.sock", "interim": si C29 :260 and :263, :1446, :2116, :3596, :3606 (disk guard and start-script interims), and linux:414 (a socketpair in the core.sock tests)) |

### 2.2 Options

**A1. The plan's shim (TMP-SB-L6).** trader.admin.vault re-exports trader_safebox.vault;
pyproject AR-SB-02 gets pinned `ignore_imports` rows (one per shim edge).
- Class: LOCKED (an existing AST node of an INVARIANT file, a7-a8), plus SAFE_BOX (the AR-SB-02
  rows, a10; the MANIFEST sha of test_boundary.py), plus CORE with TEST_WEAKENING (a14 must allow
  the pinned rows for AR-SB-02, and the a15 spec must pin them: two reviewers, si:925, :947).
- Who: only the user, by a new decision in chat; the lead edits the frozen file at the root shell.
- Checked (scratch tree .cache/claude-85437152/si3-dec/a1-tree, one row
  `ignore_imports = ["trader.admin.vault -> trader_safebox.vault"]` added to a copy of pyproject):
  test_boundary.py `-k ar_sb` gives 1 failed (:185), 2 passed; test_no_contract_ignores_an_import
  gives 1 failed ([AR-SB-02]), 21 passed. The real tree: 36 passed (both files).
- The smallest LOCKED edit: replace :185 by "the ignore list is a subset of a pinned constant
  TMP_SB_L6_IGNORES", and add (AST-additive, SAFE_BOX) the SI3 marker test of si:1850, which
  requires an empty list once the SI9 marker exists.
- At SI9: the pyproject rows go, and a14 and a15 are restored (CORE). test_boundary.py keeps the
  "subset of a constant" form (the marker test keeps the list empty), or a second LOCKED act
  restores :185.
- Also: (1) AR-SB-03's vault clause (TW3 si:966; P5-E0 si:2851, p5:2162) is not in pyproject yet
  (main :555, HEAD :593 forbid only cryptography and smtplib; direct imports only, main :559, HEAD
  :597). If P5-E0 writes it against trader_safebox.vault and leaves the shim package out of the
  sources (as the legacy holders are today, main :521-523 and :556-558, HEAD :558-560 and
  :594-596), no exception is needed. Any other wording needs one, and an `ignore_imports` row there
  is barred by test_boundary.py:196 (INVARIANT): a second LOCKED act. (2) Until SI9 the program
  bundle carries trader_safebox, against C28, TW1 and TW4
  (a19); C29 is the plan's exception, and the future frozen TW1 bundle check and TW4 test must carry
  the same pinned exception when they are written.
- For: the smallest code change; the plan's own design (C29, LX AMENDMENT 6, ROADMAP:234); the
  vault runs inside core and ctl, whose composition roots call L6's process_guard first
  (linux:305, :346), so PR_SET_DUMPABLE 0 keeps working with no ctypes in the box (section 3).
- Against: the first change ever to an INVARIANT file; a CORE TEST_WEAKENING change; a14 and a15
  were changed by the Kraken lane during this task (f803a9ad) and the open KR0 lead decisions touch
  the architecture tables again (section 5); core holds tvk1 and the exchange secrets until SI9 (as
  L6 already planned: linux:448, :791; si:263).

**A2a. A process boundary started by core** (the computed task's wording). The core composition
roots start `python -I -m trader_safebox.vault --vault-key-fd N` and pass fd 3 through without
reading it; the child serves the Vault Protocol to core.
**A2b. The same child started by the root side.** The LX-L9 supervisor and root wrappers
(linux:447, :458) start it; core and ctl receive a connected channel instead of the key fd.
- Class: needs his decision, on the same footing as A1. The child serves the Vault Protocol,
  including `fetch(name) -> Secret` (a18), to core and ctl. A channel of safe-box code belongs in
  the verb and peer matrix of "every socket of the safe box" (a17); adding a socket, verb or peer
  there is LOCKED (a17; si:922; si:517). Kept out of the tables it is an unlisted box interface.
  Either way a box verb returns a secret, against si:516. No plan text puts an interim vault channel
  outside that matrix (a21); C29 permits only the in-process load (a3).
- Also CORE with PERMISSION_WIDENING (si:925; TW7 si:970: an e-mail line): the core-side client
  imports `socket` (NETWORK_MODULES, scope.py main :108, HEAD :117; rule SCOPE-NET, main :607,
  HEAD :782), so it needs a SCOPE-NET row, or must use only os.read and os.write on the inherited
  fd, pinned by a static test that the client imports nothing from NETWORK_MODULES. A2a also needs
  `subprocess` in core: SCOPE-PROC (PROCESS_MODULES, main :142, HEAD :151), a restricted rule that
  the tripwire refuses as NEW (scope.py:29-30); no SCOPE-PROC row exists in
  tests/architecture/rules/*.py today (grep). The box side needs an SB_GRANTS SCOPE-NET row if it
  imports socket (tests/architecture/rules/scope_sb.py:25 is empty; the scope law covers
  trader_safebox through test_tripwires.py main :79 and :142, HEAD :81 and :150). L6 allows
  "EXACTLY one row" and "no grant other than the one row" (linux:325, :356), so L6 is amended.
- What it does NOT give: core still receives the decrypted exchange secrets through `fetch` until
  the signers move into the box (SI4 code, SI9 switch-over, a20). Only tvk1 leaves core. The channel,
  the core-side client and (A2b) the root start are removed or retargeted at SI9 (si:2118-2122): this
  interim work is thrown away like A1's shim.
- A2b's root start (section 3.3, B2): before SI9 the child's code would come from the deploy-owned
  release tree (linux:440 "releases: deploy 0755"; :458 runs /data/releases/current/venv/bin/python),
  so uid 1003 could plant code that runs as uid 0 before the drop. C28 and TW4 (a19) leave open
  where box code lives before SI9. A2b therefore also needs a root-owned image path for the box code
  (IMAGE), and it replaces the planned `setpriv --reuid` start of linux:447 for that child.
- A2b's gap: L7 (ROADMAP #35, :236; linux:358-361) deletes WindowsVault, while ctl reaches the
  vault only through the L9 wrappers (ROADMAP #37, :238): no ctl vault path between L7 and L9.
- A2a's dumpable state: corrected from revision 1. Core holds no capabilities, so if the image's
  interpreter is exec-only (mode 0711) the child's exec gets dumpable = suid_dumpable (section 3.2,
  S1, S4b, S5). With a readable interpreter it stays dumpable (R0).
- For: tvk1 leaves core before SI9; test_boundary.py is untouched.
- Against: a LOCKED act or plan-level exception anyway, plus si:516; more work than A1 (a channel
  protocol for the Vault verbs, SAFE_BOX code under the two-vendor rule; L9 changes; a new uid in
  si:294, linux:435 and linux:794); new grants; ARM start cost unmeasured. Not recommended: it needs
  his decision like A1 and costs more.

**A3. The program keeps its own vault until SI9 (RECOMMENDED DEFAULT).** L6 is built as
linux:302-356 wrote it, in src/trader/admin/vault (CORE): vaultkey, fileformat, filevault,
vault_commands, process_guard, with its one SCOPE-CRED row (linux:325). The box vault (SI3: the 13
cache parts as trader_safebox/vault) is built and tested in tests/safebox but no trader* module
imports it and it runs nowhere before SI9. Both read and write the one L6 file format, pinned by one
known-answer file that both suites read (a data file, not an import). At SI9 `trader-vault
import-legacy` (a20) moves the data into sbox's vault, and the core vault is deleted where si:2120
removes the shim. SI4's box parts are built for SI9 as planned; until SI9 the program keeps its
current KeyManager (keypairs.py, b7).
- Class: CORE (the core vault, L6 as designed) and SAFE_BOX (the box vault, SI3), plus lead plan
  amendments (section 9). Not LOCKED: no INVARIANT node, no box socket, verb or peer, no contract
  exception.
- For: AR-SB-01, AR-SB-02 and AR-SB-03 hold with no exception (the P5-E0 vault clause names
  trader_safebox.vault, which nothing outside the box imports); C28, TW1 and TW4 (a19) hold from the
  start; test_boundary.py, a14 and a15 stay as they are; at run time it equals A1 until SI9 (core
  holds tvk1 and the secrets, as C29 and L6 already accept, si:263, linux:448); dumpable 0 through
  core's in-process process_guard (linux:305, :346).
- Against: the vault code exists twice until SI9 (a CORE copy for the program and a SAFE_BOX copy
  for the box, each reviewed in its class); format drift is guarded only by the shared known-answer
  file; more work than A1; the lead reverses the SI design's resolution C29 and LX AMENDMENT 6; the
  L6 tests stay in tests/unit instead of moving to tests/safebox/vault (si:1845).

**Rejected:**
- R1, a dynamic import in the shim (importlib.import_module or `__import__`). The core scope rule
  SCOPE-DYNAMIC catches it (scope.py docstring main :76-78, HEAD :85-87; `_dynamic_project_findings`
  main :621, HEAD :796-818; trader_safebox is a project package, tests/architecture/rules/
  imports.py:40). Checked (evidence/r1/r1_dynamic_shim.out): a literal `import_module` and a
  literal `__import__` give SCOPE-DYNAMIC "imports 'trader_safebox.vault' by name"; a computed name
  gives "import name is not a literal"; a plain import gives no scope finding (the contracts see
  it). R1 would need a SCOPE-DYNAMIC grant row that hides the edge from import-linter: a widening
  against law 7 (si:1602 "Never widen a table to make a test pass") and AR-SB-02. Revision 1 said
  nothing in core would catch it; that was wrong.
- R2, an intermediary top-level package that trader* imports. The chain trader* to it to
  trader_safebox is still an indirect import (a7, a9), and "a new top-level package means SAFE_BOX"
  (si:918).
- R3, an outside composition root: a new top-level package outside trader* that imports both
  trader* and trader_safebox.vault and injects the vault. AR-SB-02 passes by its letter, but the
  program process loads the box exactly as A1 does (C28, TW1 and TW4 still need A1's exception), and
  the package exists only to keep the edge outside the contract's sources: the evasion that law 7
  (si:1602), R1 and R2 refuse. It also needs the same AR-SB-03 exception as A1, and "a new top-level
  package means SAFE_BOX" (si:918).

### 2.3 Recommended default

A3. Until he answers, nothing changes: no shim, no `ignore_imports`, no edit of test_boundary.py,
a14 or a15, no grant. SI3 adoption stays blocked anyway (slot #34 after P4-V, ROADMAP.md:233-234;
entry.py busy). He may choose A1 instead: it saves the duplicate vault code at the price of opening
his lock once (section 7). A2a and A2b are not offered as defaults: they need his decision like A1,
keep si:516 broken until SI9 and cost more. Cache work that every option needs can go on: the
transaction owner, rotate, backup and restore with the 10 generations, crash and kill -9 tests.

## 3. Conflict (b): the TW2 closure (ctypes for prctl; pydantic)

### 3.1 Evidence

| # | Where | What it says |
|---|---|---|
| b1 | linux:305 | L6 process_guard.py under src/trader/admin/vault: "prctl PR_SET_DUMPABLE 0 through ctypes, RLIMIT_CORE 0, umask 077" |
| b2 | linux:346 | "Both composition roots call process_guard first." |
| b3 | test_boundary.py:55-69 | the STDLIB allow-list; :55-57 "Absent on purpose: ctypes, pickle, marshal, ...". The exclusion is enforced by the AST test :108-118 only. The run-time test :148-157 checks that no trader* and no other third-party module loads; for the standard library it checks membership only (:154-157 "the allow-list binds the safe box's own imports (the test above), not those") |
| b4 | si:953, si:965 | REACH_AROUND lists ctypes; TW2: the closure is exactly {itself, the stdlib allow-list, cryptography, websockets}, "sbox also refuses to start if sys.modules holds anything else" |
| b5 | si:2095 | SI9 puts "setpriv as LX-L9 :447 (--no-new-privs, --bounding-set=-all, ...) and the LX-L6 process_guard (PR_SET_DUMPABLE 0, RLIMIT_CORE 0, umask 077)" in the IMAGE files of trader-sbox; linux:447 starts services under `setpriv --reuid --regid ... --no-new-privs --bounding-set=-all --inh-caps=-all` |
| b6 | test_boundary.py:53-54 | THIRD_PARTY = {cryptography, websockets}; LOCKED_DISTRIBUTIONS = {cffi, cryptography, pycparser, websockets}: no pydantic |
| b7 | src/trader/admin/vault/keypairs.py:85, :145 | `from pydantic import ...`; `class KeyRecord(BaseModel)` (KeyManager) |
| b8 | secret.py:34, vault.py:22, src/trader/config/__init__.py:21-26 | Secret and the Vault Protocol import trader.config.secret_scan; the package `__init__` imports bootstrap, errors, keys, registry, rows and settings, which import pydantic. Measured (Windows .venv, `python -I`): importing trader.config.secret_scan alone loads pydantic |
| b9 | cache tree held-auth-reader-v1/source/src/trader_safebox/vault/ | no pydantic, ctypes or trader* import (grep); its own secret_scan.py, secret.py and scrub.py; dataclasses |
| b10 | linux:354 | must not change "the Vault Protocol, Secret, KeyManager behaviour and Masker" |
| b11 | si:1857 | SI4 moves KeyManager into the box as vault/keys.py |
| b12 | ctypes outside the box today | barred for the Phase 3 paths (PHASE_3_BARRED_MODULES, scope.py main :134, HEAD :143), for the venue adapters (pyproject AR-D-06-WS :435-441 and -MV :499-505 on main and HEAD; -KR HEAD :543-549, from f803a9ad) and for trader.config (tests/unit/config/test_static_rules.py:26); not for trader.admin |

### 3.2 Probe: when does an exec leave the process non-dumpable? (new evidence; scratch only)

Revision 1's step 3 and the earlier probes disagreed: sb-si3-dec step 3 (setpriv, exec-only 0711
interpreter) gave dumpable 1, while probe-v1 P5 (`preexec_fn` drop, a 0711 copy in /tmp) and
probe-v2 G2 (`preexec_fn` drop, the interpreter 0711 in place) gave dumpable 0 with /proc/self/mem
owned by 0. Revision 1 read CapPrm/CapEff only after the exec, which does not show the state at the
execve. Probe v3 runs every start shape against both targets and reads the capability sets before
the exec where the launcher is Python.

Files: evidence/probe-v3/start_shapes_probe.py (sha256 cbfc695150113dc7),
evidence/probe-v3/guard_probe.py (23d0b33c7b5bf35d, the probe-v2 copy), result
evidence/probe-v3/amd64-result-v3.json (af98cce71e70c72a; stderr empty). A throwaway container:
image python:3.14-slim-trixie sha256:a2b82f3c4855 (amd64), `--pull never --network none`, the probe
folder mounted read-only, run as root; kernel 6.6.87.2-microsoft-standard-WSL2,
/proc/sys/fs/suid_dumpable = 0, core_pattern a pipe; Docker's default capability set (CapBnd
a80425fb, which has CAP_DAC_OVERRIDE but not CAP_DAC_READ_SEARCH); setpriv from util-linux 2.41.5.
The interpreter is /usr/local/bin/python3.14; "in place" is that file at 0711, "copy" a root-owned
0711 copy in /tmp. Uid 1010.

| Case | Start shape | Target | CapEff at execve | Child dumpable | /proc/self/mem owner |
|---|---|---|---|---|---|
| R0 | fork, setgroups/setresgid/setresuid (no keep-caps), exec | readable 0755 | 0 | 1 | 1010 |
| S1 | as R0 | 0711 in place / copy | 0 | 0 / 0 | 0 / 0 |
| S1b | subprocess.Popen(user=, group=, extra_groups=[]) | 0711 in place | (not printed) | 0 | 0 |
| S2 | setpriv --reuid --regid --clear-groups --no-new-privs --bounding-set=-all --inh-caps=-all (linux:447), exec | 0711 in place / copy | (not printable) | 1 / 1 | 1010 / 1010 |
| S3 | setpriv as revision 1's step 3 (no capability flags) | 0711 in place | (not printable) | 1 | 1010 |
| S4a | keep-caps, setresuid, CAP_DAC_OVERRIDE raised in the effective set, exec | 0711 in place | 0x2 | 1 | 1010 |
| S4b | keep-caps, setresuid, effective set left empty (CapPrm a80425fb), exec | 0711 in place | 0 | 0 | 0 |
| S5 | the S2 setpriv line, then `/usr/bin/env` execs the interpreter | 0711 in place / copy | 0 at the second exec | 0 / 0 | 0 / 0 |
| S6 | as uid 0: setpriv --no-new-privs --bounding-set=-all,+setuid,+setgid --inh-caps=-all, exec; then the uid drop inside the Python process | readable 0755 | before the drop: uid 0, CapEff c0, NoNewPrivs 1 | 0 after the drop | 0 |

The stdlib-only start check (guard_probe.py: RLIMIT_CORE 0, umask 077, refuse euid 0, refuse unless
suid_dumpable reads "0" and /proc/self/mem is owned by uid 0): S1 "OK", S2 "REFUSE process is
dumpable", S5 "OK", S6 (drop, then check) "OK".

Meaning:
- An exec leaves the process at dumpable = suid_dumpable when the exec'ing process cannot read the
  program file. An effective DAC capability at the execve lets it read, so the protection is lost
  (S4a against S4b: same uid, same permitted set, only the effective set differs). Copy or in place
  makes no difference (S1, S2, S5).
- setpriv execs with dumpable 1 here (S2, S3; revision 1's step 3), whatever its capability flags.
  This matches setpriv keeping its capabilities across its own uid change until its execve, as
  S4a shows for a keep-caps process (its binary carries the messages "keep process capabilities
  failed" and "activate capabilities"; setpriv's source was not read in this session). Revision 1's
  row 3 ("CapPrm/CapEff 0") was read after the exec and is withdrawn.
- One capless exec after setpriv restores the protection while keeping every linux:447 flag (S5).
- A process that changes its own uid gets suid_dumpable (S6; revision 1 step 4).
- The router's kernel, its suid_dumpable and core_pattern, and the capability set RouterOS gives a
  container are NOT measured.

Why it matters: per the core(5) manual page (not re-checked on the web in this session),
RLIMIT_CORE is ignored when the host pipes core dumps to a program, while a non-dumpable process
produces no core dump at all; dumpable 0 also blocks same-uid ptrace and /proc/<pid>/mem.

### 3.3 Options for ctypes

Until SI9, under A3 and A1, the vault runs inside core and ctl, and L6's process_guard (trader.*
code, ctypes allowed there, b12) sets PR_SET_DUMPABLE 0 in-process after start (probe-v1 P2, probe-v2
P2b: dumpable 0, /proc/<pid>/mem owned by 0). The options below are for the sbox process from SI9 on
(and for A2a/A2b before SI9).

- **B1 (the computed task's suggestion): prctl in the IMAGE supervisor, RLIMIT_CORE 0 and umask in
  the box.** A flag set before an ordinary exec does not reach the box process (probe-v1 P3:
  dumpable 1; S2, S3). Running the box inside the supervisor's process would put supervisor modules
  in sys.modules, against TW2's start rule (b4). Rejected as stated.
- **B6 (RECOMMENDED for SI9): an exec-only interpreter in the IMAGE and a capless final exec.** The
  image installs the interpreter root:root 0711. The supervisor keeps linux:447's setpriv line and
  adds one capless exec between setpriv and the interpreter (for example `/usr/bin/env`, S5), or
  drops the uid with the stdlib `subprocess.Popen(user=, group=, extra_groups=[])` (S1b; then
  `--no-new-privs` still needs a setpriv step). The box's composition root runs the stdlib-only start
  check first (guard_probe.py shape; os and resource are allow-listed, test_boundary.py:63-64).
  - Class: IMAGE (interpreter mode, supervisor line) and SAFE_BOX (the start check). Not LOCKED;
    TW2 unchanged; no ctypes; no Python runs as root.
  - For: keeps every setpriv flag of linux:447 and si:2095; the box refuses to start rather than
    run dumpable (G_S2 refuses).
  - Against: depends on the router's suid_dumpable, like B2; every capless exec of the image's
    interpreter becomes non-dumpable (no core dumps, no same-uid debugging): wanted for sbox,
    harmless for the rest; a venv made with `--copies` cannot copy a 0711 interpreter, so the
    release venvs must link it (a container check).
  - Tests at adoption: a check in scripts/container_checks.py (linux:431) that the interpreter mode
    is 0711 and /proc/<sbox pid>/status is owned by uid 0; a Linux-only subprocess test of the
    start check's refusals (euid 0; a fake suid_dumpable file holding "2"; a dumpable start).
- **B2 (fallback if B6 is not possible): a root start and an in-box uid drop.** As uid 0:
  `setpriv --no-new-privs --bounding-set=-all,+setuid,+setgid --inh-caps=-all`, exec the box; its
  first statements drop with os.setgroups, os.setresgid and os.setresuid (stdlib os, :63), then
  RLIMIT_CORE 0 (`resource`, :64) and umask 077 (S6).
  - Class: IMAGE and SAFE_BOX. Not LOCKED.
  - Against: the box's Python runs as uid 0, with CAP_SETUID, CAP_SETGID and owner rights on every
    root-owned file, until the drop. Its code must be root-owned and writable by no other uid. In
    trader-sbox that is the safe-box slot /data/sb/releases/<sv> (si:1535), installed by the root
    supervisor (si:2098); trader-sbox has no deploy uid (si:296). Before SI9 (A2b only) the code
    would come from the deploy-owned release tree (linux:440, :458): refused unless the box code
    moves to a root-owned image path. It also replaces setpriv's `--reuid` for this one process.
  - Tests at adoption (Linux-only, run as root in the gate container): after start,
    /proc/<pid>/status Uid and Gid lines all equal the box uid and CapEff is 0;
    /proc/<pid>/limits "Max core file size" is 0 0; the child reports umask 0o077; the status file
    is owned by uid 0 when suid_dumpable is 0; refusals (started as non-root; started without
    CAP_SETUID so that setresuid fails) exit with a fixed code before any key read.
- **B3: add ctypes to the TW2 allow-list** (test_boundary.py:58-69). LOCKED (an existing AST node;
  :55-57 says ctypes is absent on purpose) and a REACH_AROUND flag (si:953). Not recommended. It
  becomes his question only if the router's suid_dumpable is not 0 (at 2 the process is still
  dumped, root-owned or into a piped handler; the start check of B6 requires "0").
- **B4: a compiled helper or an extra package in the box.** A binary outside the hashed manifests is
  LOCKED (si:922), and a new package is a DEP change. Rejected.
- **B5: drop PR_SET_DUMPABLE and keep RLIMIT_CORE 0 and umask only.** Weaker than L6 (linux:305)
  on a host that pipes core dumps. It loosens no ceiling, but it loses a protection, so it would
  need his consent. Not recommended.

In every option the router measurement is needed before SI9: lead, read-only, gate r with SI10:
/proc/sys/fs/suid_dumpable and /proc/sys/kernel/core_pattern, and the container's capability set.

### 3.4 Pydantic

Recommended default: own dataclass copies inside the box, which is already the state of the cache
tree (b9). When SI4 moves KeyManager into the box (b11), its pydantic KeyRecord (b7) gets a
dataclass twin whose stored bytes and refusals equal today's, proven by golden records made with
the current model (b10). Adding pydantic to the box would change THIRD_PARTY and the lock rows
(b6): LOCKED plus DEP. Rejected. No user question.

## 4. Conflict (c): the narrow clock rule for src/trader_safebox/_duration.py

### 4.1 Evidence

| # | Where | What it says |
|---|---|---|
| c1 | si:1843 | SI3 Files: "src/trader_safebox/vault/*, with its own secret-scan copy and its own clock seam" (the computed task cited :1845; the line is :1843) |
| c2 | tests/architecture/rules/clock.py:1-19, :26, :57, :77-101 | the host clock is read in exactly one module, CLOCK_MODULE = "src/trader_domain/clock.py" (:19); HOST_CLOCK_READS holds "time.monotonic_ns" (:26); SLEEPS = {"time.sleep"} (:57); scan_host_clock (:77-101). Identical on main, HEAD and worktree (cc0a016f) |
| c3 | tests/architecture/test_tripwires.py, test_no_host_clock_read_outside_the_clock_module | main :104 (32e66d6d), HEAD :112 (c273e5db, from f803a9ad; the PR copy at d2015158 had 055cfffe). The core architecture test, not the frozen safe-box test_tripwires.py named at si:977 (that one does not exist yet) |
| c4 | pyproject.toml:167-178, :180-181 | TID251 banned-api ("time.monotonic_ns" at :173, "time.sleep" at :174); per-file-ignores hold only "src/trader_domain/clock.py" (:181). Same lines on main, HEAD and worktree |
| c5 | pyproject AR-SB-01: main :526-531, HEAD :563-568; test_boundary.py:170-176 | the box imports no trader*, so it cannot use trader_domain.clock |
| c6 | test_boundary.py:66 | "threading" and "time" are on the TW2 allow-list: the conflict is the CLK policy, not TW2 |
| c7 | .cache/linux-design/result.json, research[1].report line 131 and line 139 | "fcntl.flock(LOCK_EX\|LOCK_NB) with retries for 5 s, else VaultBusyError"; "The generation, not the clock, orders versions" |
| c8 | docs/ARCHITECTURE.md:74 | AR-E-01: one monotonic `Timers` deadline heap; "No module owns a sleep loop (M§61)" |
| c9 | si:567 | PLAT-20: guard timers and persisted timestamp comparisons use the exchange-corrected UTC |
| c10 | native-duration-prerequisite-v1/packet.json; frozen-candidate6/src/trader_safebox/_duration.py (44b848be, 28 lines) | status "CACHE6_SOURCE_STATIC_PREPARATION_COMPLETE_EXPLICIT_POLICY_PROPOSAL_NOT_ACCEPTED". `VAULT_LOCK_WAIT_NS = 5_000_000_000` (:14); the one read `time.monotonic_ns()` in `_monotonic_ns` (:18-19); `_wait_ns` refuses a non-int or a value outside 0..5 s (:23-24) and waits on a fresh threading.Event that nothing sets (:27-28) |
| c11 | native-duration-prerequisite-v1/diffs/ | clock.py +66 lines (a policy wrapper that compares the whole module's AST with a pinned source and discharges exactly one CLK-1 finding; the raw scanner is unchanged; `if label != NATIVE_DURATION_MODULE`); test_tripwires.py: the one scanner call swapped and one new non-vacuity test; test_clock_rule.py additive; pyproject +2 lines (per-file TID251 for that one path). The only removed lines in all four diffs: 2 import lines and the one scanner call |
| c12 | design JSON "decision_needed_from_root" | "Approve or reject this explicit duration-only architecture/source scope before granting a candidate." |
| c13 | evidence/clock-c7/ and evidence/clock-c7-r2/ | the candidate's own tests leave 4 of 7 policy mutants alive; three pinning tests kill all 7 (4.3 condition 7) |
| c14 | si:1881 | SI5's files include src/trader_safebox/gate/clock.py: a second box module that will need the host clock |

### 4.2 Options

- **C1: approve the narrow amendment.** Recommended (4.3).
- **C2: reject; count retries with fixed Event.wait slices and read no clock.** Each wait can return
  late (design JSON "return_bound"), so 5 s becomes a lower bound only: in effect the budget is
  loosened and cannot be verified. The design JSON also says "No retry count substitutes for
  elapsed duration". Rejected.
- **C3: reject; a kernel deadline with signal.setitimer(ITIMER_REAL, 5) and a blocking flock that a
  raising SIGALRM handler interrupts.** No clock read and only allow-listed modules (signal, fcntl),
  but the timer and handler are process-global and main-thread only; they clash with any other
  SIGALRM user and with an asyncio loop in the same process (core's process under A1 or A3 before
  SI9; the safe-box page process sbweb is an asyncio server, si:817); an exception raised at an
  arbitrary point can leave the owner's fds and lock half cleaned up. Not recommended.
- **C4: reject; core injects its clock through a structural Protocol.** Contradicts "its own clock
  seam" (c1); after SI9 there is no core to inject it; the design JSON: "A request-supplied
  clock/callback is not safebox-owned authority". Rejected.

### 4.3 Recommendation to the root: APPROVE C1, with these conditions

1. Exactly one path and the exact AST shape of frozen-candidate6 (44b848be); no directory or
   pattern exemption; the raw CLK scanner and every existing CLK unit case stay byte-exact. The
   candidate's own tests do not enforce this alone; condition 7 does.
2. The budget stays the constant 5_000_000_000 ns, refused above (c10;
   frozen-candidate6/tests/safebox/test_duration.py:39 pins it, :55 refuses 5_000_000_001). It is
   not configurable and is not a config key. Nothing in this approval raises or loosens it.
3. Review it as TEST_WEAKENING (two reviewers): the CLK tripwire now discharges one finding, and the
   reviewers judge the wait of condition 6. The new box files go through the SAFE_BOX path with
   their MANIFEST rows in the same task (si:1593).
4. Rebase before adoption: the candidate's test_tripwires.py preimage is 32e66d6d (= main), while
   HEAD has c273e5db (f803a9ad, Kraken lane); its pyproject preimage 83454d8b equals main, while
   HEAD has f528ec22. Re-apply the diffs onto the then-current HEAD after the open KR0 decisions
   settle, then re-run the focused tests and the condition 7 mutations.
5. Only trader_safebox.vault.* may import trader_safebox._duration, so the helper never becomes a
   guard or timestamp clock (PLAT-20, c9). Adopt tests/safebox/test_duration_importers.py
   (AST-additive, SAFE_BOX, MANIFEST row in the same task). Draft and scratch run:
   evidence/importers/test_duration_importers.py and run_importer_mutants.py on a scratch copy of
   src/trader_safebox plus the candidate and a two-module stand-in vault: baseline 2 passed; killed
   (1 failed, 1 passed each): wire.py `import trader_safebox._duration`; codes.py
   `from trader_safebox import _duration`; wire.py `from ._duration import ...`; a new
   guard/clock.py `from .._duration import ...`; the package `__init__` `from . import _duration`;
   every vault importer removed (non-vacuity) (evidence/importers/result.json). Dynamic imports in
   the box are already refused by test_boundary.py (:70, :95-99, :108-118).
6. The wait, said plainly. `_wait_ns` waits on a fresh threading.Event that nothing sets (c10
   :27-28): in effect a sleep that CLK-3 does not see (SLEEPS = {"time.sleep"}, clock.py:57). The
   owner's flock(LOCK_NB) retries for 5 s (c7) then form a bounded poll loop. AR-E-01 says "No module
   owns a sleep loop (M§61)" (c8), and pyproject.toml:174 says "No sleeps for synchronisation: wait
   on an event, a deadline or an injected Clock": an Event that nothing sets meets that wording but
   not its purpose. The approval admits this one bounded poll wait (at most 5 s, only
   in the vault's lock acquisition, no service timer), and the TEST_WEAKENING reviewers judge it as
   such. The root records the policy in docs/ARCHITECTURE.md next to AR-E-01 and in HANDOFF. This
   departs on purpose from the design JSON, whose precise_rule_amendment_proposal.architecture_prose
   says "Root records the decision/claim in existing answers/HANDOFF" and whose
   proposed_future_exact_paths.root_documentation_and_inventory_only lists
   docs/spec/readme-answers.md: readme-answers records the user's decisions (AGENTS.md section 3),
   and this is the root's. If the root follows the JSON, its row must say "root decision, not the
   user's".
7. Pin the policy wrapper with the three tests of evidence/clock-c7/test_duration_policy_conditions.py
   (the exact source is flagged at five other paths; only a string docstring is stripped; the read
   moved off its return line is flagged), and register M1-M7 as SI3 scratch mutations under
   .cache/si-impl/SI3/. Evidence on a scratch tree with the candidate applied: without these tests
   M1 (path loosened to a "/_duration.py" suffix), M2 (a "safebox/_duration.py" suffix), M3 (the
   duplicate or missing read check removed) and M4 (the docstring strip accepts any leading
   expression) SURVIVE, and M5-M7 are killed (clock-c7/result-without-c7.json); with them all 7 are
   killed (result-with-c7.json). Re-run in this revision with the same results
   (clock-c7-r2/result-without-c7.json, 76 s; result-with-c7.json, 68 s).
8. Approval is policy only, not evidence. The ARM RED stays RED: arm64-A-SCOPE "seconds": 301.385
   (native-duration-prerequisite-v1/arm-single-runtime/epoch-1792654839615281300/arm64-A-SCOPE/receipt.json)
   and 303.059 s (scope-stage-runtime-RED-completed-root-review-v1.json, status
   "ROOT_COMPLETED_SCOPE_STAGE_RED_ZERO_COMPLETION_CREDIT"); no retry, no raised 300 s budget, no
   partial credit. Adoption still needs slot #34 after P4-V (ROADMAP.md:233-234) and gates (a) and
   (b) GREEN (si:1840).

Scope of the approval: _duration.py only. SI5's gate/clock.py (c14) will need its own host-clock
rule, which SI5 names in its own task (law 7, si:1602); condition 5's importer list changes only
there.

## 5. How the three interact

- (a) with (b): under A3 and A1 the vault runs in core until SI9, and core's in-process
  process_guard keeps it non-dumpable. Under A2a or A2b the child's start shape decides it (section
  3.2): capless exec of a 0711 interpreter (A2a, or B6) gives suid_dumpable; setpriv straight to the
  interpreter gives 1. From SI9 on every option meets the gap in si:2095, so B6 (or B2) and the
  router measurement are needed in any case.
- (a) with (c): none. _duration.py is box-internal in every option; under A3 the core vault needs
  its own wait, which reads the clock through trader_domain.clock like any core code.
- Busy files: every option needs src/trader/admin/ctl/entry.py (uncommitted edits of another lane,
  busy). A1 also needs tests/architecture/test_import_contracts.py, tests/architecture/rules/
  contracts.py and pyproject.toml; C1 needs test_tripwires.py and pyproject.toml. Those files carried
  uncommitted Kraken-lane edits when this task started and were committed in f803a9ad during it;
  the open KR0 lead decisions (HANDOFF HEAD :144-146: a mechanism for Kraken SCOPE-STREAM grants)
  touch the scope tables and the tripwires again. Nothing can be implemented now, whatever he
  answers.

## 6. Check against the acceptance rule (INVARIANT, ceilings, 5 s)

| Option | Changes an INVARIANT node | Loosens a ceiling or technical maximum | Changes the 5 s budget | Needs his decision | Status here |
|---|---|---|---|---|---|
| A1 shim | yes (test_boundary.py:185; :196 too if the AR-SB-03 clause needs an ignore) | no | no | yes (LOCKED) | his option 2, not the default |
| A2a, A2b | no | no | no | yes (a box channel and verb: LOCKED once listed, a17, si:922; a verb that returns a secret, si:516) | not recommended |
| A3 | no | no | no | no (lead plan amendment) | RECOMMENDED DEFAULT |
| R1, R2, R3 | no (they evade instead) | no | no | - | rejected |
| B1 | no | no | no | no | rejected (does not reach the box process) |
| B6 | no | no | no | no | RECOMMENDED for SI9 |
| B2 | no | no | no | no | fallback |
| B3 | yes (test_boundary.py:58-69) | no | no | yes (LOCKED) | not recommended |
| B4 | no; a binary outside the manifests is LOCKED (si:922) | no | no | yes | rejected |
| B5 | no | no; but a protection is lost | no | yes | not recommended |
| Pydantic copies | no | no | no | no | RECOMMENDED DEFAULT |
| C1 | no | no | no (fixed constant, refused above) | no (root) | RECOMMENDED |
| C2 | no | no | yes in effect (5 s becomes a lower bound) | - | rejected |
| C3, C4 | no | no | no | - | not recommended / rejected |

No recommended default changes an INVARIANT node, a ceiling or the 5 s budget. A1 and B3 change an
INVARIANT node; they are put to the user (A1) or left for him if ever needed (B3), not chosen here.

## 7. Question for the user (Arabic, plain and short)

**Q-SI3-1 (قرار مقفل، لا يقرره أحد غيرك):**

خزنة المفاتيح الجديدة مكتوبة داخل «الصندوق الآمن». قبل المرحلة SI9 (حين ينتقل الصندوق إلى حاويته
الخاصة) يحتاج البرنامج خزنة يستعملها. عندنا طريقتان:

1. **(الافتراضي)** لا نفتح أي قفل. البرنامج يستعمل خزنة خاصة به حتى SI9، ثم تُنقل البيانات إلى
   خزنة الصندوق. شغل أكثر: كود الخزنة يُكتب نسختين حتى SI9.
2. نفتح قفلك مرة واحدة: نعدّل الاختبار المقفل ليسمح للبرنامج باستعمال خزنة الصندوق مباشرة حتى SI9.
   شغل أقل، وهي طريقة الخطة الأصلية، وينفذه المسؤول بنفسه. لكن نص الاختبار المقفل يبقى معدّلاً بعد
   SI9 (أو نحتاج فتح القفل مرة ثانية لإرجاعه).

في الطريقتين يبقى مفتاح الخزنة وأسرار المنصات داخل البرنامج حتى SI9 كما هو مخطط، ولا يتغير أي حد من
حدود المخاطرة ولا مهلة الخمس ثوانٍ للخزنة.
درسنا طريقة ثالثة (تشغيل الخزنة كعملية مستقلة)، لكنها أيضاً تفتح قفلاً وتجعل الصندوق يُخرج أسراراً،
فلا نقترحها.

أيهما تختار؟ اكتب 1 أو 2. إن لم تجب نبقى على 1.

ملاحظة (ليست سؤالاً): في الطريقتين نحتاج لاحقاً، قبل SI9، قراءة رقم واحد من الراوتر
(suid_dumpable)، يقرؤه المسؤول من اللابتوب. لا يُطلب منك شيء الآن.

## 8. Other findings for the lead (not decided here)

- si:262 says "AR-SB-01 exception TMP-SB-L6"; the edge is AR-SB-02 (si:966, si:1591, pyproject
  main :539-540, HEAD :576-577). A slip to fix in the plan.
- si:2095 (SI9): a prctl in the supervisor does not survive the exec, and setpriv straight to the
  interpreter leaves the box dumpable (3.2). Amend it to B6 (or B2).
- The take-over map says lead action L-2 (SI rows in ROADMAP) is not done, but .cache/ROADMAP.md
  holds SI0 to SI28, SI6A and BR-AUTH (for example :234, :243, :256, :296, :313). L-2 looks done;
  the lead should check it and close it.
- HEAD's pyproject (f803a9ad, Kraken lane) adds "trader.adapters.kraken" to the AR-SB-03
  source_modules (HEAD :590). That makes the contract stricter, but si:923 puts the AR-SB contracts
  in the SAFE_BOX class; the lead should confirm the route (law 5, si:1594, lets safe-box files
  follow the normal lead flow before GO LIVE, while the user's two-vendor rule is unsettled).
  test_boundary.py:189-196 checks a subset of sources and still passes.
- NEW: HEAD 54653567 (f803a9ad) adds VenueId.KRAKEN in src/trader_domain/venues.py, and the
  matching src/trader_safebox/wire.py hunk is held for SAFE_BOX review (HANDOFF HEAD :151-158). Until
  it lands, tests/safebox/test_wire_parity.py fails 4 tests (the wire's Venue and LadderStep scope
  lack KRAKEN): observed on Windows and on Linux leg B in this task (section 10); a scratch copy of
  the earlier PR HEAD d2015158 is green (404 passed). HANDOFF HEAD :141-143 reports leg B "5,541
  passed, only ledger IMP-3" for f803a9ad; the lead should reconcile the two (perhaps that run had
  the held wire.py hunk applied).
- The computed task cited HANDOFF:5519, si:1845 and "the PR branch (c273e5db)"; the places are the
  board row at HANDOFF main :5570 and HEAD :5878 (when the task started: main :5555), si:1843, and
  c273e5db was then the worktree's uncommitted file (the PR commit had 055cfffe); f803a9ad has since
  committed it.
- Revision 1's report called d459767793c23125 the hash "before the final one-line edit to C3", but
  revision 1 as left hashes to exactly d459767793c231259efd...: the label was wrong. Its C3 text
  (si:817 sbweb is an asyncio server) was re-checked and stands; revision 2 re-pins (section 10).

## 9. After his answer (nothing below is done now)

- Record his answer in docs/spec/readme-answers.md in the same commit as the work it changes
  (AGENTS.md section 3). Draft row, to be filled with his exact words: "| SI3 vault access before
  SI9 (2026-10-2x) | <his words> | A3: the program keeps its own L6 vault (src/trader/admin/vault)
  until SI9; the box vault is built for SI9; test_boundary.py, AR-SB-02 and the contract tests
  unchanged (no TMP-SB-L6) |", or the A1 equivalent.
- If 1 or no answer (A3): the lead amends si:260-263 (C29), :966, :1591, :1841-1845, :1850-1851
  (the TMP-SB-L6 test and mutation become "the core vault is removed at the SI9 marker"), :2120,
  :2851 and :2956; p5:2162; linux:790; ROADMAP.md:234; the comments at pyproject HEAD :558-560,
  :576-577, :594-596 (main :521-523, :539-540, :556-558) and tests/architecture/rules/contracts.py
  HEAD :82-85 (main :78-81) when next touched (AR-SB lines are SAFE_BOX bytes, si:923); adds the
  shared known-answer test to both suites; si:2095 to B6; the router measurement (3.3) as a gate (r)
  item.
- If 2 (A1): the LOCKED edit of 2.2 at the root shell; the SI3 marker test AST-additively in the
  same task; test_import_contracts.py (main :124-128, HEAD :126-130) and the AR-SB-02 ContractSpec
  (main :312-324, HEAD :342-354) changed as CORE TEST_WEAKENING (two reviewers); the pyproject
  AR-SB-02 rows (SAFE_BOX); MANIFEST rows in the same task; the P5-E0 AR-SB-03 vault clause written
  against trader_safebox.vault with the shim outside its sources (or a second LOCKED act on :196);
  the TW1 bundle check and TW4 written with the pinned exception; at SI9 the rows removed and the two
  CORE files restored; si:2095 to B6.
- If he asks for the separate process (A2b) instead: it is LOCKED or a plan-level exception (2.2);
  the lead amends si:260-263, :294 (uid table), :516-517, :966, :1591, :1841, :1844, :1850-1851,
  :2120, :2851, :2956; p5:2162; linux:305 (process_guard's home), :311 (the vault `__main__` with
  `--vault-key-fd N`), :325 and :356 (grants), :346, :399-403 (L8 core `--vault-key-fd N`,
  process_guard first, vault.assess), :435 and :794 (the new uid), :437 (vault directory owner),
  :447-448 (core no longer gets fd 3), :458, :790-791; peers.toml (LOCKED); ROADMAP.md:234; plus the
  root-owned image path for box code before SI9 and the L7-to-L9 ctl gap.

## 10. Checks run for this revision

- Windows (worktree at HEAD 54653567, .venv Python): `pytest tests/safebox
  tests/architecture/test_import_contracts.py`: 408 passed, 4 failed in 31.96 s; the 4 are
  tests/safebox/test_wire_parity.py (section 8). The same before the lane B commit: identical counts
  (36.13 s). The same two paths on a scratch copy of the earlier PR HEAD d2015158 (git archive,
  .cache/claude-85437152/si3-dec/head-tree): 404 passed in 30.77 s. The AR-SB pins
  (test_no_contract_ignores_an_import plus test_boundary.py): 36 passed in 0.62 s.
- Linux leg B (`scripts/linux_gate.py pytest --leg B`, worktree snapshot at HEAD 54653567 with
  scope.py a8ad7f61, test_tripwires.py c273e5db, pyproject f528ec22; Python 3.14.8, x86_64):
  focused tests/safebox and tests/architecture/test_import_contracts.py: 408 passed, 4 failed (the
  same 4 wire-parity tests), 29.8 s of pytest, 48 s in all; broad tests/architecture and
  tests/safebox: 979 passed, 5 failed, 144.1 s of pytest, 162 s in all: the 4 wire-parity tests and
  tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries
  (windows.py IMP-3 for pywintypes, win32cred, win32crypt; fingerprint 035b2369, a known ledger item
  in scripts/linux_ledger.json, removed by L7). Logs: evidence/linux-r3/. A run before the lane B
  commit gave the same counts (evidence/linux-r2/).
- A1 contract check (scratch .cache/claude-85437152/si3-dec/a1-tree): 1 failed (:185), 2 passed;
  1 failed ([AR-SB-02]), 21 passed (2.2).
- R1 scope check: evidence/r1/r1_dynamic_shim.py and .out (2.2).
- Probe v3: section 3.2 (run twice; the second run, on the final probe file, is the one pinned).
- Clock policy mutations, re-run: section 4.3 condition 7.
- Importer test and mutants: section 4.3 condition 5.
- ruff check and ruff format --check (project config) and mypy --strict (also with --platform
  linux) on the four new scratch scripts: clean.
- No tracked file changed; no git write; no router, account, model or e-mail action.

## 11. Revision 2: how each review finding was resolved

| # | Finding (short) | Resolution |
|---|---|---|
| 1 | blocker: A2b labelled "Not LOCKED" against si:516-517 and peers.toml:1-3 | accepted. A2a and A2b now need his decision (2.2, 6); A3 is the default; the Arabic question is rewritten and no longer says nothing is thrown away or that core never sees secrets |
| 2 | probe step 3 contradicts probe-v1/v2 | accepted. Probe v3 (3.2) explains it (capabilities at execve), adds B6 and the guard check, and corrects the A2a dumpable claim |
| 3 | C1 pins: M1-M4 survive | accepted. Condition 7 restored with the mutation evidence, re-run in this revision |
| 4 | A2b/B2 root start: deploy-owned code as root; setpriv flags lost | accepted. B2 and A2b "Against" say it; B2 keeps --no-new-privs and a bounding set of setuid and setgid (S6); the code must be root-owned |
| 5 | grant comparison lopsided | accepted. A2a and A2b list SCOPE-NET (or os.read/os.write plus a pin), SCOPE-PROC for A2a, the box SB_GRANTS row and linux:325/:356 |
| 6 | A2b amendment list incomplete | accepted. Section 9 lists the lines |
| 7 | b3: the run-time test does not enforce the ctypes exclusion | accepted. b3 corrected |
| 8 | condition 6: an unacknowledged poll wait; departs from the design JSON | accepted. Condition 6 rewritten |
| 9 | A1 leaves out AR-SB-03's vault clause | accepted. A1 "Also" and section 9; the outcome depends on how P5-E0 words the clause, stated both ways |
| 10 | paper in the worktree .cache; sha label | accepted. The header says where the evidence is and who copies it; the engineer's report says whether this file reached the base .cache; section 8 corrects the sha label |
| 11 | A1 also changes a CORE test and the contracts pin | accepted and reproduced (2.2, a14, a15, section 5 busy list, section 9) |
| 12 | step 3 measured capabilities after the exec; B6 missing | accepted. Same as 2; B6 recommended for SI9; si:2095 amended to B6 (or B2) |
| 13 | A2b plus B2 costs understated | accepted. Same as 4 and 5; the L7-to-L9 ctl gap added |
| 14 | R1 rejected for a wrong reason | accepted and reproduced (R1 restated) |
| 15 | Arabic texts inexact | accepted. Section 1 and section 7 rewritten |
| 16 | smaller imprecisions (grant documents, ctypes bans, :21-26, design JSON, sha) | accepted. Grant documents: the restricted rows cite ARCHITECTURE AR-P-02 or AR-P-04 and SECURITY ids (scope.py HEAD `_PHASE_2` :542, rows :582-585, :617-636, :711-726; main :375, :415-418, :450-469, :543-551); the Phase 2 block records the user's approval as readme-answers RD-Q-01 (HEAD :548, main :381) and the keypairs row also cites RD-Q-28 (HEAD :627, main :460); L6's planned row cites readme-answers rows by name (linux:325); b12; b8; condition 6; section 8 |
| 17 | missing tests for the defaults | accepted. Importer test drafted and mutated (condition 5); B6 and B2 tests specified (3.3); the A2b client pin specified (2.2) |

## 10. ANSWERED 2026-10-23: Q-SI3-1 = 1 (A3: the program's own vault until SI9; no lock opened). Recorded in docs/spec/readme-answers.md.
