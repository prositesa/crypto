# P7-S3 original native brain CLI channel component

Status: CACHE SOURCE PROPOSAL ONLY. No tracked source, commit, image, router,
provider, Windows product import/test, SSH session or native job was changed or
started. The packet's exact source base is VERSION
`81dd5fdb01092ad4d593bc51253680e5f6a1044a`.

This packet depends on the separate immutable `brain-role-acceptance/` binder
packet delivered to P6 by main notice `55655ca3a5406c16fa869589e3321756f988237f`:
`brain-role-cli-only.full-index.patch`, SHA256
`2b9fe6b6792811b7d0a422df6fa34eefa74a13d70177e8b18e643d6724b4aa20`.
That packet is not changed here. P6 owns adoption into the original source lane.

## Physical contract and finite extension

The existing production chain is `trader_release` intake/`NativeReleasePorts`
through the local authenticated Root control socket, original
`Supervisor._ReleaseRun`, the fixed IMAGE child, and
`brain_cli_install.install_from_intake`. The composition fix binds the original
brain role with `cli_only=True`; it grants no VPS observe/selfcheck right.

The new closed `brain-cli-installed` component extends
`scripts/linux_si9_root_control.py`'s existing release-native machinery. It uses
the same `_ReleaseTrees`, source/recipe courier, installed IMAGE context,
`_ReleaseRun` child/pipe/timer/EOF/reaper, `_RoleChildren` owner, and original
namespace cleanup. It adds only the finite brain `/data/bin` owned prefix and
its explicit Root/capability declaration. Existing `release-native-observe-hold`
remains undeclared and refused; existing native55 `cli-installed` source pins
and semantics are unchanged. No bootstrap, target, lock, raw SSH runner or
manual entry is added.

The actual requests are performed by a forked native deploy UID1003/GID1004
consumer with no groups, all capability sets empty and no-new-privileges set.
Its actual `/proc` birth, pidfd, UID/GID/caps are read while it is held at the
original ready/go boundary. The original NativeReleasePorts `_frame` verifies
the actual Root peer UID, pidfd lifetime, exact protected endpoint, bounded
one-frame response and EOF. A single original native120s timer bounds its poll.

The finite lifecycle is:

1. Construct the old unbound brain composition with its actual protected socket.
   The real deploy request is refused, no Root IMAGE job exists, and no target
   tree appears. Close that supervisor and endpoint.
2. Construct the bound original brain supervisor. Refuse actual observe and
   selfcheck requests. Submit the fixed CLI request, then submit the identical
   key again before retiring the original child. The observed `_ReleaseRun`
   object and native child PID must be identical. Same-key polls complete that
   child under its existing deadline; no second install is synthesized.
3. Require the actual Root reply and actual child UID0, wait0, EOF and reap.
   Independently measure the installed tree with the original Root policy and
   read/hash its physical ELF; compare the actual Root observation and prepared
   candidate tree digest.
4. Close the first supervisor and construct a fresh original supervisor.
   Require no retained run/result. The old-key poll is refused without creating
   a child; there is no automatic intake replay. An explicit same-bundle request
   under a new key must return `CLI_TREE_ALREADY_INSTALLED`, reproduce the same
   measured tree, and preserve the target/bin/binary physical dev/inode tuples.
   Its actual Root child must have a different native birth.
5. Verify the source census and payload again, retire all descendant ownership,
   seal/remove only the original pre-absent owned prefixes, and prove the original
   namespace gone. Cleanup errors retain the first operational exception and all
   independently attempted retirement debt.

The component does not start sshd, a provider, an account, a Core order flow or
an activation session. Existing native55's unchanged cancellation, foreign-tree,
tar, lock and failure-cleanup proof remains reusable for unchanged installer
inputs. The new component observes the added original transport/composition
boundary; it does not claim full Phase7 acceptance.

## Explicit synthetic fixture provenance

No production artifact is uploaded here. The real vendor artifact and tar are
separate release inputs and exceed this courier's existing bounded artifact
admission; this patch does not raise that bound or download anything.

The component prepares the same clearly synthetic128-byte ARM64 ELF header
pattern as the existing native55 fixture. It never executes that ELF. The
captured original builder and verifier produce/check the fixture tar and tree
candidate. Only the single original `_APPROVED` DATA value in a test-only
installed IMAGE copy is replaced with that fixture row. All installer functions
and the original source tree remain unchanged. The test-only context pins these
derived installed bytes. The report records original and derived installer
SHA256, artifact SHA256, tar SHA256, context SHA256, candidate/actual installed
tree SHA256 and `approval_row_replacements=1`. This is artifact preparation, not
an own-code origin/counterfeit/donor guard or production vendor approval.

Every staged IMAGE file keeps its real Dockerfile mode. In particular
`brain_account_homes.py` is0555, while `brain_spawn_helper.py` and
`brain_root_policy.py` are0644. The original `Dockerfile` mode assertions and
closed table are covered by the preparation test. No chmod normalization may be
used to turn a real consumer refusal into PASS.

## Known source contract collision; measure it before repair

On base81dd, `supervisor_image._release_cli_job` includes all four CLI helper
files in `_release_image_identity(extra_files=...)`, but that consumer calls
`_release_bytes(..., mode=0o644)` for every helper. The actual Dockerfile installs
`brain_account_homes.py`0555. This static contradiction is a concrete shared
source gap. The new component must first run with0555 and retain the actual
Root reply/child output and owned cleanup receipt. It can honestly stop with
that refusal (or an earlier actual failure); it must not emit a GREEN report.

P6 can then adopt a minimal original consumer repair supported by the measured
failure, retain hash/UID/ancestry/no-follow/size/race checks, and rerun only the
affected official acceptance. No consumer repair is included in this packet.
Other possible failures, including the existing whole-stat read comparison,
remain unasserted until observed. Native55 does not execute `_release_cli_job`,
so its GREEN cannot resolve this additional boundary.

## Static and Linux/native checks

`SOURCE_PACKAGE.json`, `STATIC_PROOF.json` and the full-index patch are the
authoritative final bytes. Preparation script files are history. Static checks
parse candidate bytes, use Ruff at their logical repository paths and strict
Mypy shadow files; they do not import or execute product/candidate code.
Apply checks use a separate CACHE-only Git index at the exact base and with the
external binder patch, leaving every actual worktree and normal Git index alone.

After owner adoption, ordinary clean commit and the one integrated source review,
the shared qualifier is the first Linux execution:

```powershell
C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py <exact-clean-P6-source> P7-BRAIN-CHANNEL-<head>-B --leg B --target x86 --base 81dd5fdb01092ad4d593bc51253680e5f6a1044a
```

Run the tool-selected required A subset under a fresh label when its original
pre-gate selects file-I/O tests. Preserve every affected importer. The new
preparation, router, refusal, source identity, finite selector and strict report
tests are causal checks inside that scope; none is a native Root/PASS assertion.
The required13-path import closure is an inclusion condition. Original
`all_public=False` still captures and rechecks every admitted public source blob;
it permits the existing denied/ignored-name filtering and does not reduce that
snapshot to13 reads. No packaging-time improvement is claimed.
Mutations of the admission/verdict boundary use the existing x86 process:
wrong UID/wait/EOF/reap, altered source/fixture pins, duplicate-job or restart
claims, and false production/activation/phase flags must fail the strict direct
tests. Do not run new router mutation jobs for source-independent predicates.

Only after registration has been adopted, source reviewed and required Linux
qualification is GREEN, the official next physical command is:

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py router-pytest --leg B --label P7-BRAIN-CHANNEL-<exact-head>-BASELINE --target test2 --root-control brain-cli-installed
```

Use it from that exact clean source, at most one P7 job on test2, respecting
the measured shared capacity. Do not hand-dispatch a hidden inner function,
relax namespace admission, alter a target or launch a second P7 native process.
The native receipt/archive must contain the actual first failure or success,
source-bound input identities, report, logs and verified owned cleanup. Archive
then remove only the original owned run through its official workflow.

`BRAIN_CLI_RESOURCE` observations read UTC through the captured original native
clock and fixed public `/proc/loadavg` and `MemAvailable` at the actual fixture
start and end, including failure. Missing diagnostic metadata is recorded and
does not refuse. These reads exclude the earlier host courier packaging time;
they are endpoint observations, not a peak-load or performance claim.

## Scope after this component

A GREEN here means only the finite physical brain CLI install channel, synthetic
fixture and explicit restart reconciliation. Report flags remain false for
`production_release_accepted`, `tree_pin_published`, `activated`, `executed`,
`phase_accepted`, and the runner also keeps `pytest_leg_accepted=False`.
The actual vendor artifact, approved signed measured pin, production SF1 export,
release admission, original installed VERSION/Core path and whole PAPER E2E
remain separate phase exits with their exact owners/evidence. Provider sign-in,
LIVE, paid requests, credentials and RouterOS changes remain user-only at the
existing ready step; no extra user-only gate is invented here.
