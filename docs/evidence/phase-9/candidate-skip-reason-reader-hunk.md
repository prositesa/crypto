# CANDIDATE skip_reason EPISODE_TAKEN: reader-revision hunk (BLOCKING)

Status: **PROPOSED, NOT APPLIED**. Written by the Phase 9 lane, branch
`claude/p09-candidate-gate-fix-r4d`. That branch continues `claude/p09-candidate-gate-r3b` at
`b1abee73e`, which is based on the lane head `d7ba4fbbc`. `brain_records.py` and
`test_record_v2.py` belong to Root/Codex. This lane does not edit them; it follows path (b) of
the round-3 review (`rereview:p09:r3:p09-candidate-gate-r3b`).

## What widens

- `brain_ensemble.SkipReason` gains `EPISODE_TAKEN` as its seventh member, appended last.
  `candidates.gate_pools` gives it to a later horizon that the gate would admit when its
  symbol's one episode of the cycle is already taken by an earlier horizon. `brain_ids.episode_id_of`
  has no horizon.
- `CandidateRecord.skip_reason: SkipReason | None` (`brain_records.py:838`) therefore widens
  the closed value domain of the durable CANDIDATE/version1 record. The kind and the version do
  not change.

## Why it blocks

- A reader built before this slice validates such a line against its own six-member
  `SkipReason`. The pydantic enum error becomes `ChainError` BAD_RECORD in `_record_of`
  (`brain_records.py:1719-1724`).
- `BrainJournal` turns any error on restore into `JournalBrokenError` / JOURNAL_BROKEN
  (`journal.py:155-162`). One EPISODE_TAKEN line therefore disables the brain of an old reader,
  and a rollback across it is HOLD.
- `RECORD_READER_REVISION` 6 and `record_capability_sha256()` (`brain_records.py:1609-1638`)
  identify a reader by its kind/version pairs only. The widening changes neither of them, so no
  capability check can tell a reader that knows EPISODE_TAKEN from one that does not.

## Measured inputs (2026-11-12, at `b1abee73e`)

- `git grep -n record_capability_sha256` matches only its definition
  (`src/trader_domain/brain_records.py:1631`). It has no consumer and no literal pin, so adding a
  field to its hashed object breaks no test.
- `RECORD_READER_REVISION == 6` is pinned once, at `tests/unit/brain/test_record_v2.py:69`.
- The coordinator's open-branch file list shows the three-dot diff of 11 open branches touching
  `src/trader_domain/brain_records.py`:
  - codex/p5-live-runtime-inputs
  - codex/p5-native-async-publication
  - codex/p5-native-contract-price
  - codex/p5-native-order-machine
  - codex/p5-native-paper-clock
  - codex/p5-native-paper-funding
  - codex/p5-native-paper-issuer
  - codex/p5-native-paper-plans
  - codex/p5-native-reconciliation-runtime
  - codex/p5-store-health
  - codex/p5-system-startup-recovery

  The same 11 branches touch `tests/unit/brain/test_record_v2.py`.
- Base blobs of the hunk, the same at `d7ba4fbbc` and `b1abee73e`:
  - `brain_records.py`: `4d0a98f3dc274d6624bbc82e3718628b0ad1278a`
  - `test_record_v2.py`: `63cd162e4a2f16e7ef3aa82017c69c50527f96cb`

## The proposed hunk

All of this goes in ONE commit by the owner of `brain_records.py`. Lesson 6 applies: the pin
moves with its file.

```diff
--- a/src/trader_domain/brain_records.py
+++ b/src/trader_domain/brain_records.py
@@ -1606,9 +1606,10 @@
 """The model of every record kind; a kind without a model is a test failure."""
 
 
-RECORD_READER_REVISION: Final = 6
+RECORD_READER_REVISION: Final = 7
 """Closed-kind reader revision, not a native release/readiness fact.
 
+Revision7 also reads CANDIDATE/version1 skip_reason EPISODE_TAKEN.
 Revision5 also reads AI_INVOCATION/version2, the explicit P6 Core context.
 Revision4 also reads BRAIN_ADMIN/version2 (brain.account.add with its vendor plan).
 Revision3 also reads CYCLE_STARTED/version2 with original pool policy.
@@ -1629,11 +1630,13 @@
 
 
 def record_capability_sha256() -> str:
-    """Identity of compiled closed kind/version pairs; no release/rollback authority."""
+    """Identity of compiled closed kind/version pairs and of the closed CANDIDATE/version1
+    skip_reason values; no release/rollback authority."""
     return canonical_sha256(
         {
             "reader_revision": RECORD_READER_REVISION,
             "kind_versions": tuple(sorted((kind.value, version) for kind, version in RECORD_PAIRS)),
+            "candidate_skip_reasons": tuple(sorted(reason.value for reason in SkipReason)),
         }
     )
 
--- a/tests/unit/brain/test_record_v2.py
+++ b/tests/unit/brain/test_record_v2.py
@@ -66,7 +66,7 @@
     assert type(read_entry(entry.line()).record) is BrainAdminRecordV2
     assert RECORD_PAIRS[RecordKind.BRAIN_ADMIN, 2] is BrainAdminRecordV2
     assert RECORD_PAIRS[RecordKind.BRAIN_ADMIN, 1] is BrainAdminRecord
-    assert RECORD_READER_REVISION == 6
+    assert RECORD_READER_REVISION == 7
     legacy = BrainAdminRecord.model_validate(
         {k: v for k, v in account_add(v=1).items() if k != "plan"}, strict=True
     )
```

- `SkipReason` is already imported at runtime by `brain_records.py` (line 100, from
  `trader_domain.brain_ensemble`). The hunk adds no import.
- The values are hashed sorted, so the capability names the domain and not its declaration
  order. The order is pinned separately by the lane test below.
- After this hunk, any later change to the domain also changes `record_capability_sha256()`,
  even if the revision is forgotten.
- How it was made: the hunk was produced with `diff -u` on scratch copies of the two blobs.
  `ruff format --check` with the project configuration passes on the changed copies. Nothing
  was applied or run: the test of the hunk is UNRUN-PENDING-LINUX.

## BLOCKING obligation

1. No release may compose `candidates.CandidateBook` into a deployed runtime until this hunk,
   or an equivalent reader-revision bump covering CANDIDATE/version1 skip_reason EPISODE_TAKEN,
   is on main. "Compose" means any composition that writes CANDIDATE records to a journal that a
   released reader restores.
2. The bump and its pin move (`test_record_v2.py:69`, 6 to 7) land in the same commit.
3. A runtime that has written an EPISODE_TAKEN line is never rolled back to a revision-6 reader.
   That rollback is HOLD.
4. `tests/unit/brain/test_candidates.py` pins the exact `SkipReason` members and their order
   (`SKIP_REASONS`, `test_the_skip_reason_domain_is_pinned_and_an_appended_member_turns_it_red`).
   Its named mutant `skip-reason-appended` appends one member and turns the pin RED. The next
   widening therefore also has to pass through a reader revision.
5. Owners:
   - Root/Codex own the edit to `brain_records.py` and `test_record_v2.py`.
   - Until it lands, the Phase 9 lane coordinator carries this obligation in the lane record.
