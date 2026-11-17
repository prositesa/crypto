# Native installer Root-control proposal

**UNQUALIFIED, CACHE-ONLY, NOT ADOPTED.** No shared tracked files or the frozen
worktree were edited. `proposed/` contains four implementation/test files and
`patches/` contains their reviewable diffs against `original/`. `baseline.json`
records untouched source bytes and origins. No branch/worktree/HANDOFF was made.

## What is implemented

- One named `cli-installed` case, accepted only as a B-labelled single native job,
  with no caller pytest arguments, command, import path or payload selector.
- Reuses the original strict installed-role root-owned courier, captured source
  and payload manifests, native target checks, lock, one operation timer,
  subreaper, uncertainty fence and namespace cleanup protocol. Does not enter
  the cached venv or ordinary root pytest route. Existing defaults remain.
- Full source-byte pins for the exact 55-control fixture and ten required project
  imports. The original fixture function is called unchanged with real pytest.
  A closed import finder admits only that project import closure; the project
  directory never enters `sys.path`. No `pytest.main`, conftest, plugin discovery,
  site initialization, `.pth` execution or arbitrary project module is admitted.
- Five exact locked pure-wheel ZIP payloads provide real pytest dependencies.
  They are inspected/hash-checked and imported directly, never installed. Fixed
  cache location: `native-control/wheels/<exact filename>`. Missing means refusal.
  `wheel-lock-evidence.json` links every name/hash back to the preserved lock.
- Child is fixed system Python `-I -S -B`, root/aarch64/Python3.14.8 only, under
  the existing native timer and descendant owner. No vendor CLI is executed.
- Journals one generated `/run/brain-cli-install-fixture-<8hex>` name BEFORE child
  creation, then constrains the original tempfile name generator to exactly it.
  Records actual root-created inode before returning it to the original fixture.
  Success requires original fixture cleanup, exact55 report, ECHILD, two independent
  checks of the recorded path's absence, source/payload before-after identity, and
  normal protected courier retirement. No global `/run` sweep is performed.
- Failure retains the existing uncertainty fence/lock and journal. An unknown
  post-mkdir inode is recorded as debt, never guessed safe for deletion. The
  proposal does not claim unattended recovery of an interrupted failed job.
- Strict output grammar rejects added/missing controls, booleans masquerading as
  integer outcomes, product acceptance flags and wrong source/native identity.
- Seven focused pure tests cover selectors, changed source pins, missing/changed
  wheels, strict result tampering, closed project imports, canonical manifest refusals,
  and independent literal contract pins. They are authored,
  **not executed**. `check_static.py` only parses AST/hashes and never imports tests.

## Checks actually performed

Python AST parse passed for all four proposal files. Literal parameter names have
no pytest-reserved `request`. Ruff check passed (zero diagnostics) against each
logical repository path using stdin, so normal repository per-file settings apply.
Ruff format touched cache copies only. `static-evidence.json` records exact hashes.
Prior raw-cache-path lint failures are preserved in `ruff-before.txt` and intermediate
JSON, not relabelled as acceptance. No pytest, Docker, router, network request,
package installation, native product probe, activation or vendor execution ran.

## Concrete remaining work / restrictions

1. **Source refresh completed:** frozen source `10e4d2f89a342df962dc9592c120db443d112292`,
   tree `3eaaee21f8809d335fb97ecd2d8f406454349420`, is clean and matches the
   literal repair's current source-proof and candidate hashes. The helper now pins
   fixture `ce2576801aa00edce6a0c12a500b8a861683ba9137e646e250312281e2764953`.
   Its native55 function AST is unchanged. The original frozen `6fd22da8...` /
   fixture `0c14dc39...` bytes remain in `original/`; updated fixture bytes are in
   `current-source/`. Source closure still matches all eleven current pins.
2. **Owner release required:** live gate/rootcontrol ownership is P6/Claude.
   Root alone may reconcile this proposal onto the eventual shared source after
   owner release. Diffs target preserved gate `5b8ddaeb...` / rootcontrol
   `03330c91...`, not any subsequently modified version.
3. **Payload missing:** none of the five pinned wheel files is present at the
   closed cache payload location. No download/installation was attempted.
4. **No execution evidence:** the pure tests, native import closure (including
   pytest9.1.1 ZIP imports on Python3.14.8), journal/pipe/cancellation failure paths,
   and original native55 still need meaningful execution. Static GREEN is not
   native qualification. Run only affected/new scope under the authorized runner.
5. **Review debt:** integrated independent review remains. In particular inspect
   original tempfile naming wrapper, full import graph, root-created report inode,
   forced cancellation retained-fence behavior and proof of ECHILD before fence
   retirement. The original existing timer/proc/transport rules remain authoritative.
6. **Component only:** even a later native55 GREEN is supplemental installer
   acceptance, not Phase7 completion, production install, release pin, activation,
   live authorization, or whole pytest gate acceptance.

## Suggested next sequence (not executed)

Once the shared owner releases scripts, reconcile/adopt four files and HANDOFF together; execute focused
pure tests on approved Linux development runner; stage exact locked wheel artifacts;
freeze updated source+payload; use the added fixed `router-pytest --leg B
--root-control cli-installed` on trader-test only; independently review failure and
cleanup evidence; preserve result/source identity and exact next acceptance debt.

## Bounded proposal review update

The source review covers the new closed selector, strict courier reuse, root-owned
manifest/source/payload import custody, pinned pure wheels, original native55
fixture, temp namespace journal, original timer/subreaper, retained stale lock/fence,
strict component-only result grammar and failure retirement. It is source-only;
no claims about successful root execution follow from it.

Resolved proposal-only findings: canonical manifest key/duplicate/source-hash checks;
root0700 base/payload FD-to-path identity before/after checks; cache source/wheel
validation failures enter the bounded INFRA summary; ambiguous writer close transfers
ownership before close so a replacement timer FD cannot be closed by stale number.
The pure tests include malformed canonical payloads. Native failure-path qualification
and independent final review remain required, as recorded above.

Independent reviewer additionally found and verified fixes for first-error preservation
through all new cleanup boundaries. Original errors/cancellations remain primary and
carry retirement-debt notes. Current self-oracle guard `d01b18e0` returned `[]` on the
exact seven-test proposal `51575bf5...` (`native-review-self-oracle.json`); no test or
product modules were imported. This supplements AST/Ruff and does not replace native
execution. Final source hashes are recorded in `static-evidence.json` and the separate
reviewer's report; do not use older intermediate proposal hashes.
