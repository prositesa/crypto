---
name: feedback_errors-become-rules
description: "Every defect class found (gate, review, router, cleanup) gets one short rule in AGENTS.md section 4 in the same commit as its fix, so no assistant repeats it"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-14T03:58:33.351001+00:00
---

When I or Codex find a class of error (a RED gate cause, a review finding, a router-only failure, a cleanup slip), write one short rule for it in AGENTS.md section 4 ("Lessons" list after the three test-authoring mistakes) in the same commit as the fix, and tell Codex in HANDOFF. Read that list at session start before writing tests or running gates.

**Why:** 2026-11-07 the user said «هاذي المشاكل والأخطاء اللي تكتشفونها تعلموها عشان ماتعيدونها» after a day of avoidable REDs (1 s functional deadline, sleep(0) spin starving a thread on arm64, a nested subprocess hang, guessed fixes before diagnosis, full gates too slow under load). Recorded in readme-answers 2026-11-07; first list is AGENTS.md section 4 items (4)-(11).

**How to apply:** fix → add the rule → commit both together. Diagnose with evidence (stack dumps, timings on the failing platform) before changing code; never stack guesses. Related: [[feedback_fix-dont-just-record]], [[feedback_docker-slot-share]].

**Added 2026-11-07 evening (user, binding until phase 20):** before any merge-supporting gate run `_wf/claude-85437152/pregate.py <worktree>` and the focused leg it prints (GREEN with a receipt); never guess a fix («ممنوع التخمين»): measure the cause first and state it; follow the parallel-work law in AGENTS.md section 4 (one writer per file, the changer runs every owner's affected tests, trains only, notices before shared-infrastructure changes, full gates run alone).

**2026-11-13 retained lessons:** Python-only replay and ancestry scans need the original Writer budget checkpoint even if later SQL is budgeted. Keep the complete exact-one-match scan after an early candidate; public/model selector controls do not establish native receiver authority. Strict Pydantic copies must preserve typed nested dataclass fields (`getattr`), not feed `model_dump()` dictionaries back into an exact-type contract. The concrete rules and original failures/results are in the existing PRIMARY branch's AGENTS.md, mistakes-ledger and HANDOFF (PR181); phase acceptance remains separate from bounded diagnostics. Discover source paths with `rg --files`; inspect the actual evidence producer's filenames before reading logs. Active `OUTER.*` outputs acquire `ROOT_OUTER.*` names only when archived.


**2026-11-13 host preparation lessons:** Source transformation proofs must use uniquely anchored original fragments and compare the complete reconstructed candidate bytes; repeated shared except clauses cannot identify a reverse replacement uniquely. Parse workflow Python before execution and fail before mutations. JavaScript raw templates still need nested literal backticks escaped or omitted; a parser/template refusal before tool invocation supplies no product or PR result. Preserve the refused workflow/output before correcting it.

**2026-11-13 native ownership and continuity lessons:** A retained public entrypoint also needs its replaceable native selector/helper definitions captured. Cleanup must preserve the first original error with secondary causes and still attempt every owned row and original owner cleanup. Explicit authenticated denial grants no work and proves no cleanup: genuine terminal, pipe EOF and original session close are separate facts; generic EOF or malformed transport is never evidence of revocation. Verify recovery through the actual production factory/restart call path, not only a direct recovery unit call. Closed-family bool guards do not narrow legacy callers statically; use exact native class checks before old-only fields, never a fake SID.

**2026-11-13 source and artifact preflight:** Compare current canonical amendments with the actual inherited task-branch bytes before sealing a pin. Preserve both and the exact Git delta; reconcile the same filename only after qualification, never strip text or repin to satisfy a check. Cache/evidence belong to the canonical CRYPTO owner: use resolved absolute canonical paths when reading them from temporary worktrees, and inspect actual JSON keys/producer paths before selecting fields. The detailed source findings, original failures and qualification limits stay in existing AGENTS, mistakes-ledger and HANDOFF; this shared note is durable guidance, not another current work board.

### Phase6 source and fixture follow-through, 2026-11-13

Private read bindings check the complete actual instance delegate surface, including static methods, before resolving a bound method. Direct module-owned field builders need producer-declared EOF code/namespace origins before constructor or binding; a bind-time snapshot can adopt an earlier mutation. Keep that guarantee finite. The independent review of the portal closed the two source findings only after explicit producer1 ownership and genuine pre/post-bind restoration controls.

Capability AST checks must prove control flow, frame provenance and awaited failure cleanup, rather than merely find expected statements. Exercise predicate neutralization, later frame replacement and dropped-await variants through the original scanner/context guard. Preserve old controls and distinguish direct pure-AST invocation from pytest, whole acceptance and real native UID proof.

Fixture repairs preserve product rules: follow actual Admin activation prerequisites, restore absent instance keys through the original namespace mapping, and read automatic jobs from their actual owner. An untransferred pipe writer must retire before joining its reader; only that reader closes its read descriptor. Preserve the first failure and unknown native debt. A cleanup-negative control must first prove grant/session/request reachability; keep the original earlier preflight budget when shortening only cleanup. Earlier pre-subject failures remain failures.

Later answers2b73 were an exact EOF append, explicitly qualified against3a before same-path reconciliation. SIGNIN-AT-P7-P8-ACCEPTANCE defers real provider sign-ins/Kimi renewal and signed-in captures/canaries/L0-L1 real-account probes; never ask early or call those BLOCKED tasks GREEN. This changes no private IPC field, root permission, risk limit or gate. Current task states and exact next actions remain in the existing HANDOFF; do not repeat old GREEN without a changed, failed or concretely unresolved input.

### Phase6 reply schemas and evidence boundaries, 2026-11-14

Fixture bridges preserve the original disjoint output/refused schemas. Output SHA and terminal fields cannot be demanded or fabricated for a pre-start no-descriptor refusal. Delegate the original decoder/read_output/report consumer and retain unknown authentication/version. Assert authoritative enum identity, including its actual namespace, rather than invent a bare reason string. Failed cleanup or an exception before the real report leaves debt held.

A sanitized public codec error cannot by itself prove a size guard was reached. Validate the genuine native message through the original adapter, measure its actual canonical payload, exercise the original inner cap, then independently assert the exact public sanitization and unchanged full rows. Preserve schema, payload, limit and other test oracles.

Read the evidence producer's actual JSON schema before extracting selectors: a full catalogue of typed rows is different from a plain selector array. Identify HANDOFF summary bullets by unique task text, never a shared numerical count. Guard refusals must precede tracked writes and retain their evidence. When an original test report lacks positive node IDs, keep that field absent/false and label frozen-scope-minus-failed membership as derived evidence; do not invent an original pass-ID log. Current source, receipts and remaining work stay in the existing HANDOFF.

### Phase6 fixture source closure and VERSION history, 2026-11-14

Qualify the fixture's complete changed DATA against the actual declaring-source global bindings before the first healthy subject. A global role expectation may already be sealed at import, before the fixture patches it. A scoped test-only companion may adapt only the explicitly claimed known ROLE DATA entry from the validated original operation tuple, retaining function/raw/code/all other binding identities and nested restoration. It grants no pristine production closure or actual UID1001/1002/1003 acceptance. Keep native cohort proof separate. The HTTP original failure and repaired1+uncollected73 receipts remain source-specific; no synthetic combined74 receipt or original positive-ID log.

A VERSION consumption key identifies the original qualified transition instance, including its original accepted/retired/new-accepted witnesses. A global stable-pair key would suppress a legitimate later repeated transition after rollback. Clean same-install baselines map back to the same original witnesses and cannot mint another event. Any older unresolved same-provider lifetime remains HOLD; a nearer retired baseline cannot hide it. Semantic consume replay rejects a baseline already retired. Historical source parsing closes syntax/types/UID/hash/row ordering/caps without claiming current freshness or requiring old CLI text to match current compiled specs. These are source-review/design constraints; current implementation/review/runtime status belongs in HANDOFF.

Normalize CRLF only for parsing shared HANDOFF, preserve existing line endings and unrelated owners, and use fresh unique task text/CAS before edits. Inspect a targeted-delta JSON schema before treating it as the earlier full-contract schema. Preparation/parser refusals have no product result and remain saved before correction.

An original sync exit0 can still report skipped inputs and refused mass deletions. Record partial mirror status, preserve its safety filters, and verify selected public evidence by its named sync-state blob/hash before claiming it mirrored. Never use allow-deletions or break another lock merely to obtain a green synchronization label. Ordinary code/docs push verification is separate from ignored evidence and shared-memory mirroring.

### Phase6 import purity and property origins, 2026-11-14

The actual HTTP normal leg found a lost package-plan declaration and a bare import-time validation call. The repair retains exact immutable fallback response operands and qualifies them through the original declaring-source guards in real owner construction before fields/native effects; it does not hide the import-time call in an assignment. Actual failed2/new3/changed-input3 passed8 on72c; the old12608PASS2FAIL whole receipt stays RED. Repeating the three concretely affected prior passes is legitimate changed-input verification, not a fresh whole-gate pass.

A same-class property can execute a substituted getter while returning the original Clock. Retain/check the original descriptor, fget and CodeType before the first binding/snapshot getter, and use zero-foreign-call pre/post-bind controls. This is a confirmed source-review lesson; current Clock repair,154 unrun controls and native reader8/rollback/default obligations stay in existing HANDOFF. No runtime/native approval comes from static or review evidence.

### Phase6 native fixture and repeated guard follow-through, 2026-11-14

Bind repeated safety checks to exact owned roles, order and adjacency, including after awaited cleanup. Healthy-first missing/moved/neutralized controls must preserve raw capability findings; a matching total call count alone is insufficient. The measured predecode/postcleanup repair passed its failed/new/changed-predicate scope on Linux; the original whole receipts remain unchanged.

Prepare installation release/catalog DATA before its first genuine ACCEPTED baseline. Reuse the sole bound original account owner; detach synthetic sessions through the original Runtime after the subject, rather than inventing native registry membership, rebinding an owner or adopting changed history. Unsupported capability controls use a genuine compiled unsupported provider with its original HUMAN/Admin prerequisites. Restart checks preserve the exact business prefix/projection and explicitly assert any new original ACCEPTED/RETIRED rows. The actual failed11 plus three changed manifest guards passed separately; this supplies no native cohort/default or whole-phase proof.

A repaired manifested test updates only its explicitly claimed FILE digest in the same source commit; retain every other row, kind, order, lock and pin. Inspect actual branch cardinality and typed task markers before workflow preparation: VERSION and portal branches can have different manifests, and source scope can advance from29 to30. A saved preparation refusal is not a product failure or gate pass. Source-only default-DATA proofs and documentation companions retain their exact source identities; do not retag earlier runtime receipts or repeat unrelated passed scopes.

Current task heads, receipts, remaining reader8/cohort/default/early portal obligations and exact next steps remain in docs/HANDOFF.md. Public health DATA availability is separate from an original-declaring codec/model binding; add a narrowly claimed defining-module companion when needed, preserve old wire bytes/semantics, and never capture a mutated donor at first consumer import as an original.

