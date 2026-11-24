# P7-S3: bind the actual brain Root release channel

Status: CACHE SOURCE PROPOSAL ONLY. No tracked source, image, provider, router or
frozen tree was changed. Base is clean pushed VERSION
`81dd5fdb01092ad4d593bc51253680e5f6a1044a`. All six base files are byte-identical
to their original6680 inputs. Current P6 source custody is the named VERSION/shared
IMAGE owner, recorded in main notice `ec0869f29`; P7 supplies this cache packet
for that owner's adoption, review and qualification.

## Actual first gap and bounded change

The production route already exists:

`trader_release._cli_native_result` -> `NativeReleasePorts.cli_install` ->
`release.cli-install` -> original `Supervisor._ReleaseRun` ->
`supervisor_image._release_cli_job` -> `brain_cli_install.install_from_intake`.

The standalone installer `install` command remaining HELD is not a missing route.
The missing composition is the brain role: `run_brain_services` listens without
binding the release channel, and the original binder accepts VPS service names
only. The separate brain owns its own `/data/bin` and `/data/releases`; a successful
install into VPS storage does not prove brain installation.

Extend the same binder with keyword `cli_only=True`, validate the existing
`_brain_role_shape`, and call it in `run_brain_services` before `listen`. Only
the existing CLI operation and its same-key poll are allowed in that mode.
VPS default binding and observe/selfcheck behavior are unchanged. No new listener,
controller, ledger, peer permission, account, provider call or install authority is
introduced. KERNEL_SHA and its existing native test pin move with the kernel.

## Lifecycle and proof boundaries

- The existing deploy ForceCommand parses `cli-install claude_cli 2.1.292` and
  reads a bounded binary stdin bundle. The current native peer allowset remains
  Root/deploy; the port still requires its responder's actual UID0 and pidfd,
  endpoint custody, bounded frame, EOF and one native timer.
- One original `_ReleaseRun` owns fixed IMAGE argv, child/group,120s deadline,
  native birth/UID, pipes, EOF, descendants, reap and retirement. A same-key poll
  observes that run; another key is busy. This packet does not change those bodies.
- Root reads the fixed deploy-owned intake once, validates approved tar/artifact
  bytes, installs under its actual lock and atomic no-replace path, fsyncs, and
  independently measures the final tree. Only complete original Root output gives
  installed metadata. Installed does not mean activated or executed.
- On supervisor restart there is no intake watcher or automatic resend. A lost
  transport result remains unconfirmed. Read actual installed state; a later
  explicit request of the same approved bundle remeasures the existing immutable
  target and returns `CLI_TREE_ALREADY_INSTALLED`, while a differing target refuses.
  No terminal service-wide UNKNOWN_HELD latch is added.
- Failure before publication cleans the owned temporary tree. Interrupted final
  publication retains real disk truth; native55's existing cancellation, cleanup,
  same-tree idempotence and foreign-target controls remain unchanged. Approved
  release/pin rollback remains with the original signed release owner; this packet
  grants no arbitrary deletion/current-link activation or rollback command.

## Packet and actual next commands

`SOURCE_PACKAGE.json` records each base/target blob and SHA256. The authoritative
patch is `brain-role-cli-only.full-index.patch`; `candidate/` contains its exact
formatted target bytes and `before/` its immutable originals. Original preparation
scripts are history; final target bytes/manifest are authoritative.

Read-only `git apply --check` passed on actual clean81dd. The P6 owner can adopt:

```powershell
git apply --check C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-acceptance/brain-role-cli-only.full-index.patch
git apply C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-acceptance/brain-role-cli-only.full-index.patch
```

The mutation command above belongs only in the owner's claimed source checkout;
the packet itself was never applied to that checkout. After an ordinary clean
commit and the existing integrated review, use the original shared qualifier:

```powershell
C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py <exact-clean-P6-source> P7-BRAIN-CLI-<head>-B --leg B --target x86 --base 81dd5fdb01092ad4d593bc51253680e5f6a1044a
```

Run the tool-selected A command with a fresh `...-A` label only when that exact
pre-gate selects a nonempty file-I/O subset. Every affected importer is retained;
the small nodes below are causal diagnostics, not a replacement qualifying scope.

New Linux causal nodes (currently UNRUN):

- `test_cli_release_transport.py::test_brain_cli_channel_binds_the_existing_brain_role_graph`
  (two graphs, original fixed argv). Original binder cannot admit either graph;
  this observes admission DATA only, not real Root or IMAGE readiness.
- `::test_brain_cli_binding_refuses_a_vps_graph_before_enabling_release`.
- `::test_brain_cli_channel_never_grants_vps_release_operations` (observe/selfcheck).
  Mutant: remove the CLI-only operation restriction; the forbidden original child
  boundary is then reached instead of the closed refusal.
- `::test_brain_cli_channel_reuses_its_existing_owned_request_and_poll`.
- Existing `test_brain_runtime_policy.py::test_root_composer_publication_fences_listener_and_any_service_construction`
  now proves CLI-only binding occurs before listen/serve, including SSH-only held
  composition. Mutant: omit the IMAGE binder call; its event contract becomes RED.

## Next original native fixture, after native55 succeeds

Native55 already consumes the original producer bytes and installer, observes
actual root/file ownership, and proves same-tree reinstallation without executing
a provider. Its current report explicitly has all of
`production_release_accepted`, `tree_pin_published`, `activated`, `executed` false.
Do not run it again for the binder: none of its eleven source inputs changes here.

The remaining physical-channel witness must use the existing governed role courier
and original release-native fixture (`scripts/linux_si9_root_control.py`:
`_ReleaseTrees`, `_release_install_context`, `_release_image`,
`_release_consumer_start`, `_release_poll_observe`, `run_native_release`). That
fixture already installs the exact IMAGE libraries into an owned namespace and
starts the actual Supervisor/receiver, unlike ordinary protocol DATA tests.

The bounded adaptation should create the brain-role SSH declaration, call the
actual new binder, send the existing fixed CLI request over the real local socket
as deploy1003, and use the same actual Root release child/reaper. Supply the
existing approved bundle as data. Required observed results: measured installed
tree; refusal of VPS-only operations; same owned request/poll without a second
child; actual cancellation/EOF/reap; restart followed by explicit same-bundle
physical reconciliation. Preserve all owned namespace/foreign-prefix safeguards
and official archive/cleanup. No provider/account execution belongs in this test.

This is a concrete original-fixture extension required before dispatch; there is
currently NO closed official command for that new physical witness. The current
`--root-control cli-installed` selects only native55, and
`release-native-observe-hold` is VPS metadata-only. Do not relabel either result or
execute an unregistered root fixture by hand. The original courier/runner source
owner must adopt its fixed closed entry and exact inputs first; then P7 uses
official `router-pytest --root-control <adopted-closed-case> --leg B --target test2`
with a receipt, load-at-read and owned cleanup.

## After physical brain install

Retain the Root-returned actual installed-tree digest. The offline candidate pin
is not a replacement measurement. Current signed Claude decider pin is empty, so
the installed-provider observer correctly skips it. Activation/SF1 production
composition is a separate original P6 owner task; see that task's cache packet.
Once the measured pin is in an approved signed release, the existing no-signin
path is BrainInstallationOwner -> sealedFD3 -> `coordinate_installed` -> actual
local VERSION -> protected `providers.json` -> Core retained installed snapshot.

The eventual official portal sign-in/account/canary session and any final required
RouterOS container/mount changes remain the user's acts at their existing ready
step. No additional user-only approval flow is invented by this packet.
