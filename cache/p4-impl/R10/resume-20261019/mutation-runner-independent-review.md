# R10 mutation runner independent read review — final closure

Reviewer: `/root/venues_review`, same canonical R10 claim, 2026-10-19. Result: **no remaining read-review blocker for preparation and subsequent separately recorded execution of the frozen runner**. This is not mutation or whole-phase acceptance.

| File | Final SHA256 |
|---|---|
| run_r10_mutations.py | 1854c7c7eb086a2e504791a58c2efe95c50c5366439d7d58c299f192f6d2acf8 |
| r10_mutation_exec_common.py | ce6680a69239ca2285c1a0934820f70de7daaa6de720ec4d263573275be405d4 |
| r10_mutations_inner.py | e0be445df5232c9fcdfa78f13d404334c8811daf1794a2cef5d52e38d9d8f32d |
| r10_mutation_pytest.py | cb6bc21a2d3d53e3a3c4a267b39f55bcae1adc6d7df9507ad571e540ce77c2d5 |
| r10-mutation-catalogue-design-v4.json | 56f1b80198f88bdcec5540bda06ef2ca95f188ec3cc2abc37a735a3dc5495331 |

The complete initial four-file review and historical findings remain in `mutation-runner-independent-review-before-fixes.md`. The owner preserved original bytes in `mutation-runner-history/initial-static-0001` and the intermediate repair in `mutation-runner-history/repaired-before-walk-0001`. I read both full coordinated repair diffs and independently confirmed the final five hashes above. The owner's final in-memory compile-only receipt is `mutation-runner-static-repaired-final.json`.

## Findings closed by the exact repair

- Each child command starts a new Linux process session. A timeout kills the whole process group and drains/waits before source restoration or another edit. Drain is bounded at ten seconds; uncertainty aborts the run instead of advancing. Timeout remains infrastructure failure, with no kill credit.
- Mutable reports now use a same-directory temporary file and atomic replacement. The host catches missing, malformed and wrong-schema inner reports in its finalizer, records the reason and emits its own receipt independently. Host success additionally requires the expected terminal inner status; a partial checkpoint cannot masquerade as completed execution.
- Before every pytest child, bytecode cleanup is confined to `/work`; the request records removed paths and zero remaining bytecode. The child checks zero bytecode before target imports and after tests, and the parent requires both proofs. Inherited no-write settings cover normal D3 descendants. Canonical and installed-image bytecode are untouched.
- Canonical inventory is now the Git inventory union a strict complete src/tests walk, with gate-generated directories/bytecode excluded and explicit pruning-policy equality. All three directory walks now re-raise enumeration `OSError`; unreadable or too-long paths stop rather than silently yielding a partial inventory. Symlink/nonregular/out-of-root inputs remain refused.

## Retained guarantees and independently checked scope

Canonical and harness mounts remain read-only. Only new evidence paths and disposable `/work`, `/scratch`, `/tmp` are writable. The exact existing image ID, Linux/amd64 identity, lock bytes, Python3.14.8, installed package checks, bundle/catalogue/code hashes and full canonical inventories are required. There is no image build, pull or network fallback.

All 45 unique runnable selector groups must pass before any mutation. The exact unchanged R9 classifier bodies require complete matching case/skip inventories and assertion-only exit1 failures against a green baseline; new collection-identity/runtime/import/hash/profile proofs add fail-closed checks. The 58-row catalogue has 56 runnable rows and two reviewed equivalents that receive zero kill credit. Before repairs, independent SHA reads verified all279 catalogue-pinned inputs against v4 with zero mismatch, and all were in Git inventory;378 ignored src/tests paths were generated cache/bytecode only. The repaired inventory additionally covers future ignored genuine fixtures.

Children deliberately omit `-I`, with controlled private `PYTHONPATH`, hash seed and UTF8 environment; D3's own seed0/1/4242 controls therefore retain their intended semantics. Each scoped edit is pinned by original and complete mutant SHA, and private restoration plus whole-tree comparisons remain required. Automatic assertion kills are only candidates: the primary-oracle failure still needs independent human/agent disposition, and `mutation_acceptance_complete` remains false in runner receipts.

## Limits / exact next step

No prepare, image inspection, Docker command, baseline, mutant, timeout experiment, cleanup fault injection, router call, canonical edit, commit or sync was performed by this reviewer. The repaired runner has compile-only evidence, not runtime acceptance. Root should freeze the authoritative canonical checkpoint, prepare using this exact v4 catalogue hash and an explicit existing image ID, review the resulting immutable bundle hash, then execute the frozen bundle launcher. Actual green baselines, every mutant disposition, canonical/private restoration, runtime/infrastructure results and the whole R10 phase gate remain required.
