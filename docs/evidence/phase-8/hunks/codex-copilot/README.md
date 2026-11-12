# Hunk: `CODEX_SPEC` correction in `src/trader_domain/brain_specs.py`

One patch for the coordinator (Root) to apply after the Phase 5/6 qualification, by the hunk route
of `docs/HANDOFF.md` on `origin/main`: ANSWER 2026-11-12 18:51 UTC TO CLAUDE (Root: HELD files
come as additive hunks in lane evidence) and the answer of 2026-11-12 18:56 UTC (Phase 8 lanes
8b/8c take the same hunk route). Nothing here is applied, tested or accepted.

## Identity

| Item | Value |
|---|---|
| Patch | `brain_specs.py.patch` (this folder), 2,810 bytes, sha256 `8f6c6d66d3cd08d13781deb04bccba07fa510d066f8e4ee2155586b5d97524fe` |
| Target | `src/trader_domain/brain_specs.py` |
| Base commit | `origin/main` `d8243a266400b89af3eb83dbeb48189ebd9e82ab` |
| Base blob | `372aea0426885f11ffddc8130b262805e4a6aab2` (sha256 of the bytes `49d63c91ef349d281b2d1457435e59b7347c5bd8d41768a6bda9342a09794c0a`) |
| Same blob also on | `origin/main` `6485e752e`, lane base `be4aaacf3`, lane head `eb3c22cc4` |
| Result blob | `72c1f35dc21a232d5dd2cc96f184ad824eaab863` |
| Hunks | 3: `@@ -715,9 +715,11 @@`, `@@ -735,8 +737,11 @@`, `@@ -749,8 +754,10 @@` |

## What it changes

Only the `CODEX_SPEC` region (base lines 716-753):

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
quota and throttle texts, the sandbox and musl segfault, `tree_sha256`) and every other byte of
the file are unchanged. The capture facts were read from the capture headers in
`.cache/brain-design/captures/codex/` and from the fixtures'
`provenance`/`source`/`derivation` fields; no capture text containing an account value is copied.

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
the base only at line 66 (another `DECIDERS_PROFILE_SHA256` value). The patch region (716-753) is
disjoint from line 66.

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

These checks are static. They are not test evidence.

## Tests the coordinator runs on Linux after applying

`tests/unit/brain/test_specs_codex.py` is the direct test of this change: its
`test_what_is_still_unverified_is_named_with_the_step_that_settles_it` (lines 263-268) stays
satisfied, since `login_url_hosts`, `code_regex`, `tree_sha256`, `quota` and `sandbox` remain and
every entry names its step. `tests/unit/brain/test_specs.py:424-427` applies the same step rule to
every spec. Under AGENTS lessons 17 and 74 the focused legs are the pre-gate's full import-graph
affected set of the applied change (it imports `trader_domain.brain_specs`), plus
`tests/architecture`, `tests/hardening` and `tests/safebox/frozen`, on both x86 legs and both
router legs, each with a source receipt. All of them are UNRUN-PENDING-LINUX.

## Commands (from a clean, detached worktree of the target base)

```sh
# 1. confirm the base blob, then check and apply
git rev-parse HEAD:src/trader_domain/brain_specs.py   # expect 372aea0426885f11ffddc8130b262805e4a6aab2
sha256sum docs/evidence/phase-8/hunks/codex-copilot/brain_specs.py.patch
# expect 8f6c6d66d3cd08d13781deb04bccba07fa510d066f8e4ee2155586b5d97524fe
git apply --check docs/evidence/phase-8/hunks/codex-copilot/brain_specs.py.patch
git apply docs/evidence/phase-8/hunks/codex-copilot/brain_specs.py.patch
git hash-object src/trader_domain/brain_specs.py      # expect 72c1f35dc21a232d5dd2cc96f184ad824eaab863
git diff --stat                                       # expect 1 file, 14 insertions, 7 deletions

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

When the patch lands, the lane can also correct the matching test docstrings
(`tests/unit/brain/test_specs_codex.py:6-9`, `tests/unit/brain/test_cli_parsers_codex.py:3-5`),
which still say the success stream is not captured; they are not part of this hunk.
