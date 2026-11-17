# Hunk: `CODEX_SPEC` correction in `src/trader_domain/brain_specs.py`

One patch for the coordinator (Root) to apply after the Phase 5/6 qualification, by the hunk route
of `docs/HANDOFF.md` on `origin/main`: ANSWER 2026-11-12 18:51 UTC TO CLAUDE (Root: HELD files
come as additive hunks in lane evidence) and the answer of 2026-11-12 18:56 UTC (Phase 8 lanes
8b/8c take the same hunk route). Nothing here is applied, tested or accepted.

## Current coordination, 2026-11-17

This hunk still does not authorize editing the Phase 5/6-owned `brain_specs.py`. The target
base and result blobs below are immutable historical identities; check the actual destination
before applying. Root's retained lane `e3d88f4e0` has x86 A/B 9,621-pass receipts, which do not
apply this hunk or accept its future target. Codex corpus follow-up keeps captured streams,
uses empty status/version stdin, and leaves account-control exit-1 integration with Phase 6.
Root owns current-main integration, the actual affected scope, and the final native checks.

## Identity

| Item | Value |
|---|---|
| Patch | `brain_specs.py.patch` (this folder), 3,589 bytes, sha256 `f7e72658040f458de95711bdfc310c9e01cd669bc68d9deeebdd89d57ccb2acc` |
| Target | `src/trader_domain/brain_specs.py` |
| Base commit | `origin/main` `d8243a266400b89af3eb83dbeb48189ebd9e82ab` (made from it) |
| Base blob | `372aea0426885f11ffddc8130b262805e4a6aab2` (sha256 of the bytes `49d63c91ef349d281b2d1457435e59b7347c5bd8d41768a6bda9342a09794c0a`) |
| Current base (round 3) | `origin/main` `9702e44ca1bd66cfc6c22f97b9ea6df8de054816`, blob `372aea0426885f11ffddc8130b262805e4a6aab2`: the patch applies there (see "Round 3 re-measurement") |
| Same blob also on | `origin/main` `6485e752e` and `715900d76`, lane base `be4aaacf3`, lane heads `eb3c22cc4` and `4ddafd9be` |
| Result blob | `d6378206f4a613299a4b4adeb564cb4008681d84` |
| Hunks | 4: `@@ -667,8 +667,8 @@`, `@@ -715,9 +715,11 @@`, `@@ -735,8 +737,11 @@`, `@@ -749,8 +754,10 @@` |

Round 2 (review finding on `brain_specs.py:670`) added the first hunk. The round-1 patch had
3 hunks, 2,810 bytes, sha256 `8f6c6d66d3cd08d13781deb04bccba07fa510d066f8e4ee2155586b5d97524fe`,
result blob `72c1f35dc21a232d5dd2cc96f184ad824eaab863`. The last three hunks are unchanged byte
for byte; only the `index` line and the new first hunk differ.

## What it changes

The source pointer of `CODEX_ERROR_TEXTS` row 2 (base :670-671) and the `CODEX_SPEC` region
(base lines 716-753):

0. `CODEX_ERROR_TEXTS` row 2, the CAPTURED dead-token row (pattern
   `workspace routing discovery unauthorized \(401\)`, `NOT_SIGNED_IN`): its `source` named
   `case2-exec-success.txt (2026-10-24: ...`; it now names
   `case2-exec-dead-token.txt (2026-10-24T13:32Z: ...`. The word "the" moves from the end of
   :670 to the start of :671 so both lines stay within 100 characters (98 and 100); the
   concatenated text is otherwise unchanged. The pattern, reason, provenance and `resets` are
   unchanged.
   Measured cause: in `.cache/brain-design/captures/codex/`, `case2-exec-success.txt`
   (sha256 `98cc700d...`) holds 0 lines with "workspace routing discovery unauthorized" and 0 with
   "token_revoked"; `case2-exec-dead-token.txt` (sha256 `2687ec35...`) holds 13 and 5, and is the
   file fixture s10 cites. The dead-token file's own header still reads
   `# codex_cli capture: case2-exec-success`, started 2026-10-24T13:32:26Z, and both files carry
   the mtime 2026-10-24 18:03:46 local (+0300). So the 13:32Z dead-token stream was saved as
   `case2-exec-success.txt`, row 670 was written against that name in `2d9dc1dc9`
   (2026-10-24 16:47 +0300), and at 18:03 local the stream was renamed to
   `case2-exec-dead-token.txt` while the 14:30Z success stream took the old name. Without this
   hunk the patched spec would name `case2-exec-success.txt` as the success stream twice
   (entry 1 and the docstring) and as the revoked-token 401 text once (row 2).
1. `unverified` entry 1 (base :718-721, "the JSONL event and item shapes of a SUCCESSFUL call: not
   captured ..."): now states that O2 case 2, rerun 2026-10-24T14:30Z
   (`case2-exec-success.txt`, fixture s01), CAPTURED the success shape, and keeps open what is
   still open: that capture ran with the `-o` answer-file pair AMENDMENT 6/PC2-19 removed from
   `CODEX_ARGV`, and no reasoning item was seen. The fail-closed sentence and `(B13)` stay.
2. `unverified` entry 6 (base :738-739, "the schema enforcement of --output-schema: not
   captured ..."): now states that O2 case 3 (`case3-exec-schema-unsatisfiable.txt`, fixture s02)
   CAPTURED that `--output-schema` constrains the answer (n limited to 0..9, a 4-digit n asked,
   n=0 answered, exit 0), so a schema-valid answer can still miss the prompt and core validates
   and grounds every answer (B2).
3. The `CODEX_SPEC` docstring (base :750-753): adds the 13:32Z dead-token call and the 14:30Z
   success and schema-constrained calls, each exit 0 with one agent_message answer.

The other six `unverified` entries (`login_url_hosts`, `code_regex`, the sign-out command,
quota and throttle texts, the sandbox and musl segfault, `tree_sha256`), `CODEX_ERROR_TEXTS`
row 1 (case4) and every other byte of the file are unchanged. The capture facts were read from
the capture headers in `.cache/brain-design/captures/codex/`, from line counts of fixed strings in
those files, and from the fixtures' `provenance`/`source`/`derivation` fields; no capture text
containing an account value is copied.

## Why the file is not edited directly

`src/trader_domain/brain_specs.py` is changed on 11 open `codex/p5-*` branches, so under the
parallel work law (one writer per file) this lane does not edit it:

`codex/p5-live-runtime-inputs`, `codex/p5-native-async-publication`,
`codex/p5-native-contract-price`, `codex/p5-native-order-machine`,
`codex/p5-native-paper-clock`, `codex/p5-native-paper-funding`,
`codex/p5-native-paper-issuer`, `codex/p5-native-paper-plans`,
`codex/p5-native-reconciliation-runtime`, `codex/p5-store-health`,
`codex/p5-system-startup-recovery`.

Measured with `git diff -U0 origin/main...<branch> -- src/trader_domain/brain_specs.py`: each of
the 11 changes only line 66 (`DECIDERS_PROFILE_SHA256`). Ten of the branch heads carry exactly the
base blob `372aea042`; `codex/p5-native-async-publication` carries `9b2170e80`, which differs from
the base only at line 66 (another `DECIDERS_PROFILE_SHA256` value). The patch regions (base
667-674 and 715-756) are disjoint from line 66. Re-measured in round 2 with `git rev-parse
origin/codex/<branch>:src/trader_domain/brain_specs.py` on all 11: the same ten carry `372aea042`
and `codex/p5-native-async-publication` still carries `9b2170e80`. Re-measured again in round 3
(2026-11-13) the same way: unchanged, ten carry `372aea042` and
`codex/p5-native-async-publication` (head `fb29ff70b`) carries `9b2170e80`; the open-branch file
list of the round still names `src/trader_domain/brain_specs.py` on all 11.

## Read-only validation done for this record (static, no test)

- The patch was made from a scratch copy of the base blob; the tracked `brain_specs.py` was never
  modified (`git status --short` empty, the file's blob still `372aea042` afterwards).
- `git apply --cached --check` against a scratch index (`GIT_INDEX_FILE` in the session scratchpad,
  `git read-tree d8243a266`): passes. Against a scratch index of
  `origin/codex/p5-native-async-publication` (blob `9b2170e80`): passes. Control: the reverse check
  (`-R`) against the base index fails ("patch does not apply"), as it must.
- The patched scratch copy parses with `ast.parse`; it was not imported or executed.
- `ruff check` and `ruff format --diff` (ruff 0.16.10, project configuration, through
  `--stdin-filename src/trader_domain/brain_specs.py`) on the patched copy: no finding, no
  formatting change; every new line is ASCII and at most 100 characters.
- A static AST and `ast.literal_eval` check of the patched `CODEX_SPEC.unverified` mirrors
  `tests/unit/brain/test_specs_codex.py:263-268` and `tests/unit/brain/test_specs.py:424-427`:
  8 entries, each names `(B<n>` or `O2`, and `login_url_hosts`, `code_regex`, `tree_sha256`,
  `quota` and `sandbox` all remain; every other `CODEX_SPEC` keyword and every other top-level
  statement compares equal to the base. Its mutant controls turn it RED: the step marker removed
  from the new entry 1, the word `sandbox` renamed, and the `tree_sha256` entry dropped from
  `CODEX_SPEC`.
- The base file has no literal sha256 or blob pin anywhere on `origin/main` (`git grep` of both
  values: no match), and `tests/hardening` does not name it.

Round 2 (the 4-hunk patch), the same way and again static only:

- The patch was generated with Python `difflib.unified_diff` (n=3) plus the git `diff`/`index`
  header. Control: the same generator run on base -> round-1 result reproduces the committed
  round-1 patch byte for byte (2,810 of 2,810 bytes equal) before the row-2 change is added.
- `git apply --cached --check` passes against scratch indexes of `d8243a266` and of
  `origin/codex/p5-native-async-publication`; the reverse check (`-R`) against the base index fails
  at `brain_specs.py:667`, as it must. Applying the patch to a fresh scratch copy of the base blob
  gives blob `d6378206f4a613299a4b4adeb564cb4008681d84`, byte-identical to the generated file.
  `git apply --numstat`: 16 insertions, 9 deletions (round 1: 14 and 7).
- `ast.parse` of the patched copy succeeds (not imported, not executed). `ruff check` and
  `ruff format --diff` (ruff 0.16.10, run from the worktree so the project configuration applies,
  through `--stdin-filename src/trader_domain/brain_specs.py`): no finding, no formatting change.
  Controls from the same directory: the naive one-line replacement (a 102-character :670) fails
  `ruff check` and `ruff format --diff`; an extra space after `+` on :670 fails `ruff format --diff`.
- A static AST check (scratch `astcheck.py`, `ast` and `ast.literal_eval` only) of base, round-1
  result and candidate: the candidate differs from the round-1 result only in the
  `CODEX_ERROR_TEXTS` statement; both rows remain; row 1 is unchanged; row 2 keeps its pattern,
  reason and provenance; its source equals the base source with exactly
  `/case2-exec-success.txt (2026-10-24:` replaced by `/case2-exec-dead-token.txt (2026-10-24T13:32Z:`;
  both patterns still match the lines `tests/unit/brain/test_specs_codex.py:240` and `:246` use;
  the file names exactly the three capture files `case2-exec-dead-token.txt`,
  `case2-exec-success.txt` and `case3-exec-schema-unsatisfiable.txt`; no new line is over 100
  characters or non-ASCII. Mutant controls turn it RED: the round-1 result itself (stale row 2,
  4 RED checks), " the" dropped from :671 (source no longer the exact replacement), and the naive
  102-character :670 (line length).
- Consumers of the row, read from source: `tests/unit/brain/test_specs_codex.py:237-253` reads
  the codex rows' pattern, reason, provenance and `resets`, and only asserts that `source` is
  non-empty; `tests/unit/brain/test_specs.py:411-414` does the same for the Claude and Agy rows;
  the runtime `brain_cli._match_row`/`_anchored` (`brain_cli.py:1213-1235`) uses pattern, reason,
  `resets` and the row index only. No test or pin reads the `source` text.
  `DECIDERS_SUBSET_SHA256` covers binary, version, `tree_sha256`, argv, env, `prompt_via`,
  `system_via` and `model_pattern` only (`brain_specs.py:71-74`), not `error_texts` or
  `unverified`.
- The tracked `brain_specs.py` was not modified (`git status --short` shows only files under this
  evidence folder; `HEAD:src/trader_domain/brain_specs.py` is still `372aea042`).

Round 3 re-measurement (2026-11-13), the patch bytes unchanged (3,589 bytes, sha256
`f7e72658040f458de95711bdfc310c9e01cd669bc68d9deeebdd89d57ccb2acc`):

- Base: `origin/main` `9702e44ca1bd66cfc6c22f97b9ea6df8de054816`, whose
  `src/trader_domain/brain_specs.py` is blob `372aea0426885f11ffddc8130b262805e4a6aab2`, the
  patch's base blob. The lane head `4ddafd9be` carries the same blob.
- `git read-tree 9702e44ca` into a scratch index (`GIT_INDEX_FILE` in the session scratchpad;
  `git ls-files -s` there shows `372aea042` for the target), then
  `git apply --cached --check` of the patch against that index: exit 0, it applies.
- Control: the reverse check `git apply --cached --check -R` against the same index fails with
  exit 1, "patch failed: src/trader_domain/brain_specs.py:667" and "patch does not apply", as it
  must on the unpatched base.
- `git apply --numstat`: 16 insertions, 9 deletions.
- The patch applied with `patch -p1` to a scratch copy of blob `372aea042` (taken with
  `git cat-file blob`) gives `git hash-object` `d6378206f4a613299a4b4adeb564cb4008681d84`, the
  recorded result blob (no object written).
- Against a scratch index of `origin/codex/p5-native-async-publication` (`fb29ff70b`, blob
  `9b2170e80`): `git apply --cached --check` exit 0.
- The worktree's own index and tracked files were not touched (separate `GIT_INDEX_FILE`).

These checks are static. They are not test evidence.

## Tests the coordinator runs on Linux after applying

`tests/unit/brain/test_specs_codex.py` is the direct test of this change: its
`test_what_is_still_unverified_is_named_with_the_step_that_settles_it` stays satisfied, since
`login_url_hosts`, `code_regex`, `tree_sha256`, `quota` and `sandbox` remain and every entry
names its step; its `test_the_anchored_texts_and_their_reasons` stays satisfied by the row-2
change, since the pattern, reason, provenance and `resets` are unchanged and the source stays
non-empty. The file differs between the two bases, so the lines do too: on `origin/main`
`9702e44ca` (blob `a39e430bc`) the two tests are at lines 263-268 and 233-253 (the pattern lines
at :240 and :246); on the lane head `4ddafd9be` (blob `14a41f89d`, after `04066f8f0` added the
conflicting-status test) they are at lines 293-298 and 263-283 (:270 and :276).
`tests/unit/brain/test_specs.py:424-427` (the same blob on both) applies the same step rule to
every spec. Under AGENTS lessons 17 and 74 the focused legs are the pre-gate's full import-graph
affected set of the applied change (it imports `trader_domain.brain_specs`), plus
`tests/architecture`, `tests/hardening` and `tests/safebox/frozen`, on both x86 legs and both
router legs, each with a source receipt. All of them are UNRUN-PENDING-LINUX.

## Commands (from a clean, detached worktree of the target base)

```sh
# 1. confirm the base blob, then check and apply
git rev-parse HEAD:src/trader_domain/brain_specs.py   # expect 372aea0426885f11ffddc8130b262805e4a6aab2
sha256sum docs/evidence/phase-8/hunks/codex-copilot/brain_specs.py.patch
# expect f7e72658040f458de95711bdfc310c9e01cd669bc68d9deeebdd89d57ccb2acc (3,589 bytes)
git apply --check docs/evidence/phase-8/hunks/codex-copilot/brain_specs.py.patch
git apply docs/evidence/phase-8/hunks/codex-copilot/brain_specs.py.patch
git hash-object src/trader_domain/brain_specs.py      # expect d6378206f4a613299a4b4adeb564cb4008681d84
git diff --stat                                       # expect 1 file, 16 insertions, 9 deletions

# 2. commit with an explicit path, then the static pre-gate on that clean tree
git commit -m "<message>" -- src/trader_domain/brain_specs.py
C:/Python314/python.exe -I _wf/claude-85437152/pregate.py <worktree> --base <base sha>

# 3. Linux only, from a dedicated detached worktree of that commit (lesson 73): the x86 legs on
#    the affected paths the pre-gate prints (they must include tests/unit/brain/test_specs_codex.py)
C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label> pytest --leg A --label PRE-<label> -- <printed affected paths>
C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label> pytest --leg B --label PRE-<label> -- <printed affected paths>

# 4. then the router legs on the same paths (target named in HANDOFF, never trader-vps)
C:/Python314/python.exe -I scripts/linux_gate.py router-pytest --leg A --label <label> -- <printed affected paths>
C:/Python314/python.exe -I scripts/linux_gate.py router-pytest --leg B --label <label> -- <printed affected paths>
```

The matching test docstrings, which said the success stream is not captured, are already
corrected on the lane by `04066f8f0` (merged into the lane by `dade7087f`):
`tests/unit/brain/test_specs_codex.py:1-10` and `tests/unit/brain/test_cli_parsers_codex.py:1-12`
now say the success and schema streams are CAPTURED. On `origin/main` they keep the old text until
the lane merges. They are not part of this hunk.
