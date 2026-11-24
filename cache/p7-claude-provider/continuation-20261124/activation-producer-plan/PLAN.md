# Minimal original P7 activation producer

Status: **DESIGN ONLY; production implementation/qualification/native acceptance OPEN**.
Source contracts are frozen at VERSION `81dd5fdb01092ad4d593bc51253680e5f6a1044a`.
The adjacent source-contracts JSON records18 files, exact Git blobs/function anchors,
and the named producer search over six current carriers. No product module was
imported, no key was read and no runtime job was started.

## Concrete result

This is not a missing call to `create_signed_export` alone. The actual missing
authority is the original SafeBox Root **confirmed-slot/start-check/export** owner.
The current IMAGE bootstrap wheel/census, `INIT_BASIS`, bound FileVault/sbox.db and
`bootstrap_bound` deliberately do not confirm a release or permit signing it.
`build_sbox_bootstrap.distribution` does not retain the original installed USTAR
release archive required by the export wire contract. Calling the signer directly
from a test, laptop script, or brain installer would therefore invent confirmation.

Implement the following through the existing P6/SI9 Root ownership. P7 may prepare
the bounded data pin and disjoint CACHE patches after the owner claims the paths.
The release-channel binder proposal remains the acceptance helper's separate task;
this plan does not modify or duplicate that controller/transport.

## 1. Join the approved pin with actual installation; do not transmit new authority

The current IMAGE allowlist already fixes Claude2.1.292's expected installed-tree
SHA256 to `4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238`.
`install_tree` hashes the actual published tree and refuses a different result.
Its report honestly says `installed_tree_measured=true`, `activated=false`,
`executed=false`. Current SafeBox `deciders.toml` still has an empty Claude pin.

Prepare a source change setting **only Claude's** `tree_sha256` to that already
approved expected value, with its own MANIFEST row and the existing pinned-subset
consumer/hash updates. This approves an expected digest; it must never claim that
the physical tree was measured. Preserve all other provider pins/UNKNOWN states,
UIDs1131/1101, version/argv/model/no-tools/account policies and real budgets.

At runtime the two independent inputs meet in the existing RootPolicy:

1. The original authenticated brain CLI-only release channel installs the approved
   bundle and obtains the actual physical tree digest.
2. The original signed SafeBox export supplies the approved expected table pin.
3. `RootPolicy.installed_providers`/launch checks measure the installed `/data/bin`
   tree against that signed pin. A candidate/offline digest or install DATA reply
   alone never selects a provider.

This avoids a new brain-to-SafeBox pin writer, a private-key bridge, or a runtime
mechanism that signs whichever digest an installer sends. The actual install result
and matching physical recheck remain required acceptance evidence.

## 2. Give the original Root slot owner real installed bytes and confirmation

Add one IMAGE owner, proposed `deploy/router/sbox_release.py`, composed into the
existing `run_sbox_services` startup path, not a second supervisor. This owner holds
the actual Root lifecycle/operation flock and retains the installed slot/child.
It consumes a protected, byte-qualified **original SafeBox release archive** from
the normal frozen build context. Extend the existing context/bootstrap build to
retain that bounded deterministic USTAR plus exact embedded/separate MANIFEST and
its governed source identity. A generated bootstrap source census is not a release
approval, and a tar regenerated later from mutable installed paths is not the
original installed archive.

For first delivery, source/release eligibility comes from the already authorized,
qualified exact-source release train and Root's protected IMAGE input. The owner
must not add a public `approved=true`, arbitrary path/hash, or a diagnostic fixture
as an authority substitute. Future SafeBox replacement/rollback continues through
the existing SI4.13 token/judge/consumed-id/high-water rules; this first-install seam
must not become a side route around them. The exact initial release identifier and
archive are generated/bound by the governed build, not chosen by an RPC caller.

The owner implements the existing `/data/sb/releases/STATE` slot protocol:

- Hold the original slot-operation lock; read actual confirmed/previous/pending/tries
  and retain the selected directory/archive descriptors with real UID/mode/no-follow
  protection. No runtime counterfeit/function-origin guards are proposed.
- Install the qualified source offline into an owned staging slot, perform real
  manifest/dependency/venv checks, fsync, publish the immutable slot, durably write
  pending/tries and switch current in the required order.
- Before starting, consume pending tries as the original protocol requires. Start
  the actual existing SafeBox child under its original UID, isolated key intake and
  Root-held init metadata; retain actual birth/pidfd/group ownership.
- Perform the original local start check: current manifest/archive agreement,
  selftest, authenticated vault open, existing sbox.db chain, actual listener binds
  and local sbweb response. `sbox_health.py`'s status word, process existence or
  `bootstrap_bound` alone is insufficient. Implement a bounded original native
  health query/observation through the actual owner; no exchange/provider request.
- Only that successful check may durably set confirmed/previous/pending. Only this
  post-confirmation point, and a real automatic return to the confirmed parent,
  schedules step8 export. A failure before it never reaches signing.

Use a distinct explicit bounded IMAGE start-check policy, measured on current Linux
and native source before choosing the production value. Do not borrow an unrelated
call/journal/sign-in deadline. Functional tests wait with
`FUNCTIONAL_JOURNAL_WAIT_MS`; nested health/build children have their own bounded
sessions and retained actual retirement evidence.

## 3. Compose the existing vault signer inside SafeBox; reserve a real sequence

Add one SafeBox owner, proposed `src/trader_safebox/attestd/export_owner.py`, reached
through the existing native root.sock admission/FD transport. Extend
`gate/rootsock.py`'s existing `serve_root_init` descriptor pattern into the normal
native server composition, since the ordinary `RootHandler(args)` mapping
does not carry an accepted native lease or held descriptors. Claim the narrowly
required peer-table/server/sbx/ledger/MANIFEST changes with their current owners
before editing. Do not pass a Boolean or caller-built `BoundState` as permission.

The request is only correlation. The handler requires the actual accepted root
peer in the SafeBox PID namespace and a fixed finite set of Root-held read-only
public metadata descriptors: the confirmed slot record, exact installed archive
and its MANIFEST. Validate each external object once at this boundary, with byte
bounds and the actual fixed private ancestry/UID/mode/single-link custody. Bind
all three to the actual confirmed record; reject pending, failed, other-source,
mixed archive/MANIFEST or health-not-confirmed inputs before sequence/signature.
Keep the actual Root operation locked through the exchange and recheck its retained
slot/current/child identity before acknowledging completion.

Inside the actual bound SafeBox process, compose
`ApprovalKeyProducer(KeyManager(bound.vault, clock))`. Only this opaque producer
signs; its native private key stays inside the vault. Root, brain, test controller,
export folder and AI receive public metadata/signature only. Normal export never
calls `create`, creates a missing key, imports another key or repairs a mismatch.
The real approval-key existence is currently **UNKNOWN**, not measured absent.

If the key is missing, provide the explicit first-initialization owner action at
the original native Root initialization boundary, reusing
`ApprovalKeyProducer.create` in SafeBox, with real admitted Root authority and
durable same-state recovery. That is an implementation dependency, not permission
to create on normal startup/read/signature. Existing-key, interrupted and foreign
key cases must preserve/refuse appropriately; no rotation/overwrite fallback.

Reuse `Ledger.transaction` (existing-only sbox.db, `BEGIN IMMEDIATE`, WAL/FULL),
with a dedicated closed `SBOX_EXPORT_RESERVED` ledger kind/fields. Its actual
monotonic ledger row sequence can be the export sequence: this avoids a second
database, sequence authority or counter file. Record the real confirmed sv,
archive SHA and confirmation event before returning the reserved seq. Reserve
only after external inputs and eligibility pass, commit before signing/publication,
and preserve the original failure on uncertain COMMIT. Sequence gaps are harmless;
sequence reuse for different bytes or regression is forbidden.

Invoke the unchanged `create_signed_export(archive, manifest, sv=actual_sv,
sequence=reserved_seq, producer=actual_producer)` once for that owner job. Return
only the bounded public statement/signature/public-key/fingerprint and correlation
metadata to the actual Root owner; it already retains the archive/MANIFEST. Never
return a private key or the opaque producer.

**Root remains the original publication writer.** The documented `sb-active` writer
is the sbox Root supervisor; `publish_export` does not chown or grant UID1010 a write
to a Root0755 folder. Do not widen the export-directory permissions for convenience.
The one Root owner reassembles the public `SignedExport` DATA from its retained
archive/MANIFEST and authenticated response, verifies the expected statement/signature
at that public response boundary, and calls the unchanged `publish_export` from the
actual confirmed immutable SafeBox runtime. Concrete proposed fixed publication
entrypoint: that slot's `venv/bin/python -I -B -m
trader_safebox.attestd.export_owner publish`, with a sealed read-only **public-only**
input FD, original Root-owned output paths, bounded own session and actual child
retirement. No vault/key FD, arbitrary interpreter/module/path or signing mode is
available through this publication entrypoint. Reuse the existing Root child owner;
this is a fixed child operation of the one slot owner, not a second controller.

Publish to fixed `/data/sb-active` and `/run/trader-sbrel` (SI4.1 mount matrix);
the latter is read-only in brain. Use exactly these public names:
`release.tar`, `MANIFEST.toml`, `approval_pub.pem`, `approval.sha256`,
`statement.sig`, **last `statement.json`**. The signed statement is exactly
compact sorted ASCII `{sv,bundle_sha256,seq}` plus LF; signature is raw64-byte
Ed25519; the fingerprint hashes SPKI DER, not PEM text.

## 4. Failure, restart and rollback behavior

| Boundary | Required concrete result |
|---|---|
| Busy actual Root slot/export operation | Refuse before mutation; preserve the active owner. No parallel install/export of different generations. |
| Missing key, invalid STATE/archive/MANIFEST, unfinished health | No reservation/signature/publication; keep installed/current/previous bytes and first failure. |
| Sequence transaction uncertain | No invented seq, no success; preserve exact debt and reconcile the existing durable ledger on restart. |
| Reserved seq, then signer fails | Durable gap only; no public success or automatic key creation. |
| One public file write/rename/fsync fails | Preserve actual WriteOutcome/first error and public mixed-generation refusal. Do not claim unpublished or delete another writer's files. |
| Export retried within the same owned job | Reuse that job's validated archive, reserved seq and SignedExport; serialized publication only. Do not reserve/hash/sign repeatedly. |
| Process dies after reservation/publication | New actual Root start reconciles slot/tries and performs the local check again. A new eligible export may reserve a higher seq; gaps are allowed. Never infer confirmation from old output files. |
| Return to confirmed parent | Original slot owner physically switches to the real parent, passes its local check and publishes a **higher sequence**, even though sv/archive identify the older parent. Brain anti-downgrade remains intact. |
| Brain sees partial export/new wrong key/lower seq | Existing `brain_release` refuses before activation. Do not weaken first-use pin/high-water or synthesize root.trust.json. |
| Uncertain child retirement | Keep original owner held and refuse further operation until actual cleanup; a timeout never proves cleanup. |

The plan does not introduce the canceled broad terminal UNKNOWN_HELD design or
self-tamper/donor checks. Only actual external FS, durable transaction, process
ownership and incomplete physical cleanup uncertainty retain a hold.

## 5. Consume the original reader and installer; no new activation authority

The existing `supervisor_image.verified_brain_release` calls fixed
`brain_release.load_verified_release`. That reader alone performs SF1 copies from
the fixed read-only mount, signature/MANIFEST/lock validation, first-use public
pin, high-water, offline venv/tree verification and actual `/opt/brain-sb/current`
activation. Do not replace it, directly construct `BrainRelease`, write its receipt,
or reuse the signed object as runtime READY evidence.

Then use the existing sealed-FD3 `BrainInstallationOwner`/
`coordinate_installed` path to consume actual installed profiles and no-sign-in
VERSION observations. Explicit trusted model-selection production remains a
separate existing dependency for selected startup/canary. Official sign-in and
account/canary are performed only in the already approved user-only acceptance
session when that path is ready. No paid call, credential read or LIVE act is added.

## 6. Source ownership and execution order

| Patch group | Exact owner boundary / proposed paths | Required integration |
|---|---|---|
| Expected Claude pin | P7 proposal; SafeBox data owner adopts `attestd/data/deciders.toml`, its MANIFEST row and all actual subset/digest consumers. | Single declared Claude expected pin; qualify original loader/subset/selection/refusal controls. No other provider pin changed. |
| Original confirmed-slot and build input | P6/SI9 IMAGE owner: new `deploy/router/sbox_release.py`, existing `supervisor_image.py` sbox composition, build-context/bootstrap/Dockerfile contract and direct tests/pins. | Claim before source; coordinate acceptance helper's separate supervisor/binder patch. RootP5 retains financial sources. |
| Native sign/export owner | SafeBox owner under RootP6 coordination: new `attestd/export_owner.py`; native root framing in `gate/rootsock.py`, server/admission only as needed, `sbx.py` composition, `data/peers.toml`, `ledger.py`, direct tests and MANIFEST. | These are shared SAFE_BOX paths: explicit owner release/claim and same integrated review before adoption. No independent P7 edit. Root-only fixed public publication mode does not access the signer/vault. |
| Approval-key first initialization if actually missing | Existing SI4/SI9 SafeBox init/vault owner; explicit native Root create operation composed with `approve/keys.py`. | Presence first observed through approved public-status flow; never copy/read/export private key or create on normal signing. |
| Native courier / final qualification | Original linux_gate/qualify owner; P7 executes source-qualified test2 jobs. | Add a closed router fixture only after real producer code/review/x86 GREEN; no ad-hoc SSH runner or production container tests. |

The smallest safe next source package is the expected-pin proposal plus an
actual first-confirmed-slot/export owner under these leases. A convenience script
that signs a fabricated test tar cannot close the production seam. Root may split
the two disjoint implementations across the existing owners, then ordinary-join
them once. This design does not authorize source changes or claim review completion.

## 7. Causal qualification and first executable acceptance

1. Preserve the measured current failure: no production caller, Claude pin empty,
   bound bootstrap not confirmed. Use exact contracts above as the baseline; do not
   replay existing GREEN primitive tests merely to rediscover the same absence.
2. Real Linux controls must drive the **new original default composition**: actual
   installed archive/manifest + existing isolated real FileVault + full sbox.db →
   local health/confirmed STATE → reserved durable seq → actual signature/export →
   original IMAGE reader → physical installed provider-tree check → no-sign-in
   VERSION/projection. Test data remains labeled DATA; component test receipt is not
   production approval. Provider executable fixtures do not prove the actual CLI.
3. Refusals must causally hold: pending/unconfirmed or bad health; wrong peer/fd
   custody; missing approval key; archive/table mismatch; transaction failure;
   concurrent operation; partial file publication; lower seq; same seq/different
   archive; key change; different physical tree; canceled child before cleanup.
4. Add one source mutant per actual new security boundary, using original Linux
   controls: bypass confirmation, reuse sequence, or publish statement before the
   remaining files. Use the boundary's genuine failure oracle; no donor tests.
5. Crash/restart at confirm/reserve/publish boundaries, and physically return to
   the confirmed parent with a higher export seq; show durable result/recovery.
   Match emitted scopes with whole B + required file-I/O A, all importers and one
   integrated source review. Reuse existing exact primitive/reader results.
6. Official native test2 fixture then proves real Root/1010/1120/1131/1101 custody,
   immutable source/venv, actual approved Claude tree and VERSION, own child cleanup,
   archive/receipt and dedicated-target load. Route/OS/S01–S26/T-S/no-tools/B12 and
   later user-only session remain their existing acceptance rows.

Do not repeat the whole final train per component. The whole phase still follows
its dependency acceptance, one-final-train/strict-delta rules, final exact-head
review/merge, official release/deploy and exit registration.
