# Retained SafeBox release and original sbweb IMAGE composition

Status: CACHE SOURCE PROPOSAL. Exact base
`4177daafeb8bc5ec4c1b5c1b890641a857508b29`. No tracked checkout, normal index,
commit, provider, router setting, SSH session or product runtime/test was changed.
The previous binder/native packets stay immutable. `FINAL_PACKAGE.json` and its
two patches are authoritative for this combined proposal; the earlier twelve-path
`SOURCE.patch`/`RECORD.json` remain the unchanged builder subpacket.

## Original producer retained at build time

`scripts/deploy/build_sbox_bootstrap.release_distribution(source, source_head)`
returns `(archive, manifest, identity)`. The frozen build context invokes it and
retains `/opt/sbox-bootstrap/release.tar`, `MANIFEST.toml`, `release.json` as
Root-owned0444 files. The original bootstrap wheel/source census API is unchanged.

The archive is deterministic uncompressed USTAR, with sorted regular0444 files,
uid/gid0, mtime0, empty owner names and no links/PAX. It includes precisely the
original MANIFEST's rows plus the byte-identical MANIFEST itself, including the
original SafeBox lock, frozen tests/invariants and decider table. Every manifest
digest, PIN binding and lock row must already match the frozen source. It never
regenerates a MANIFEST or reconstructs an archive from an installed mutable tree.
Tests pass these bytes through the original `export.validate_archive` contract.

`release.json` is canonical ASCII plus LF with exactly:

```json
{"format":"trader.sbox-bootstrap-release.v1","sv":"<40hex frozen source head>","source_head":"<same head>","source_sha256":"<full canonical frozen source inventory hash>","archive_sha256":"<original USTAR hash>","manifest_sha256":"<original MANIFEST hash>"}
```

The source inventory algorithm equals the existing image-context inventory. This
is IMAGE eligibility DATA. The sibling `activation-pipeline-source` owner must
bind it to the actual protected IMAGE manifest, stage/install/check the retained
bytes, start the selected slot and complete actual local service health before
publishing confirmed STATE or signing SF1. INIT metadata or this census is never
confirmation. The image build retains these original bytes; later SF1 exports the
same bytes from that actually confirmed slot.

The Dockerfile/.dockerignore, exact COPY map, context output inventory, retained
image verification, registry expectations and three actual reader SHA consumers
move together. The new helper is an ordinary Root-owned0644 IMAGE library, and
sbweb UID/GID1012 is provisioned with the existing locked nologin account pattern.
No certificate, private key or trust material enters any build input/environment.

## Root loop connection, not a second supervisor

Only new `deploy/router/safebox_web.py` owns this lifecycle helper. The sibling owns
the original Root loop, selected slot, confirmation, root frames, default SafeBox
composition and 1010 child. It already calls this concrete ABI from its
`sbox_release.Activation.tick`:

```python
safebox_web.validate_setup(safebox_web.TlsFiles())  # Before any STATE/tries/build effect.
# The original Root slot owner then prepares/selects its slot.
web = safebox_web.WebOwner.start(
    kernel,
    Path("/data/sb/releases") / sv / "venv/bin/python",
    deadline_ns=the_original_absolute_start_deadline,
    tls=safebox_web.TlsFiles(),
)
observation = web.tick(root_loop_snapshot_ns)  # None while the one exchange is pending
poll_descriptors = web.fds
web.close(the_original_absolute_retirement_deadline)
```

`probe(now_ns)` is the same single tick/exchange, not a retry or another process.
`None` TLS input raises the fixed `SBOX_WEB_TLS_UNAVAILABLE` word before any child
or listener. No default health budget is chosen here. Root supplies the absolute
deadline selected from actual startup measurements; functional tests use
`FUNCTIONAL_JOURNAL_WAIT_MS`. `tick` reads fresh native time at its actual IO read
and final measurement; a trusted older Root loop snapshot is normal elapsed work,
not a counterfeit/future-caller/Root-movement refusal. The deadline never renews.

`validate_setup(tls)` observes actual assigned IPv4 addresses through native
getifaddrs (secondary addresses included; no DNS/bind/fallback). Held no-follow
certificate/key/CA reads and an actual OpenSSL MemoryBIO handshake prove setup
compatibility, hostname/CA/leaf/ALPN only. It creates no file, listener, child,
trust, signature or runtime lease. Known missing setup therefore refuses before
first-boot STATE or tries can become stuck. The actual Root bind at start governs
the later race and occupied port.

One setup-only kernel policy read preserves SI8 `.cache/si-design/PLAN.md:2077`
(only Root can bind844 while sbweb is down) and SI9 C-SB10 at2134 (no non-Root UID
can bind844). Start/tick do not repeat it. It modifies no sysctl and is not itself
native acceptance: the owned physical fixture must attempt an actual non-Root
bind while web is down.

The Root wrapper uses the original `_fork_exec`, `_HelperGroup` and
`_sbox_group_reap`: same native birth/pidfd/group custody and bounded descendant
retirement. The existing incomingFD3 mechanics transport only the Root-bound TCP
listener. The fixed wrapper adopts it atFD4; it receives no vault key, arbitrary
argv or user-provided path. It loads the original `server_context` from held
no-follow private-store descriptors, closes them, drops to real1012 with no groups,
all capability sets empty, no-new-privileges and dumpable0, and runs the original
`SbwebServer`/Page/web.sock composition in the selected isolated slot interpreter.
The existing sbweb64MiB RLIMIT_DATA floor and MALLOC_ARENA_MAX2 apply; the actual
SI10 memory/thread/load measurement is still required before runtime acceptance.
Child output is boundedly drained/discarded, never rendered as diagnostics.

The sibling owns the real web.sock access repair: active parent1010:1012/0750,
then Root changes only the independently authenticated1010 web.sock inode to
group1012/mode0660 after early actual1010 health. Maintenance0700 remains
conditional; root.sock0700 and vault/trust privacy stay intact. Final post-TLS
health reads changed OS inputs afresh. Native acceptance must prove actual1012
web.sock connectivity and root.sock denial; neither follows from unit permission
DATA or a caller boolean.

The helper reads actual `/proc` UID/GID/capability/no-new-privileges and native
birth while holding the original pidfd. It waits for the one legitimate Root
wrapper's credential drop; it does not invent a readiness receipt. The same group
must still be alive when the TLS result is measured. Retirement attempts every
owned resource and preserves the first failure plus independently observed debt.

## Actual TLS witness and human-policy boundary

The original sbweb rejects every source except phone10.77.0.2/laptop192.168.0.100
before TLS. Therefore an unmodified self-address probe cannot honestly succeed.
The helper's `RootHealthPage` preserves original Config/SOURCES and delegates human
routes only through the original Page. It additionally admits self-source solely
for `GET /_root-health` with the fixed Host, empty body/query and no cookie/Origin.
Every other self-source route is403; the health path from a human source is404.
It performs no sbox action and sets no cookie. The response means only that this
actual TLS HTTP server is serving. It contains no READY/confirmed/vault assertion.

Root makes one nonblocking real TLS/HTTP exchange to172.31.2.2:844, with CA and
hostname verification, minimumTLS1.2, original http/1.1 ALPN, exact held leaf DER
hash, bounded unambiguous Content-Length/body and actual EOF. Missing trust,
wrong leaf, cookies, chunking, extra/missing response bytes or a dead/foreign child
cannot yield `WebObservation`. Its immutable fields are actual pid/start_ticks,
UID1012x4, leaf DER SHA256, TLS version, address and native measured timestamp.
Separate actual1010 vault/ledger/selftest/listener facts remain the sibling Root
slot owner's responsibility; this endpoint alone never confirms or signs.

## Inputs that remain honestly unknown

The fixed engineering `TlsFiles()` paths are
`/data/sb/trust/sbweb-tls/{cert.pem,key.pem,ca.pem}`. They are UNQUALIFIED: the
existing source has no actual sbweb private-CA/leaf producer or deployed files at
these paths. No CA is silently generated, no portal CA is borrowed, no key is
copied to source/environment, and no private key/credential is printed. A missing
file stays held. Actual CA/leaf provisioning and device root trust must follow the
original SI9 setup; provider sign-in, credentials and RouterOS acts remain user-only
at their ready original step. No extra product approval is introduced here.

The dedicated native test2 address is172.31.0.4. This proposal never assumes
production172.31.2.2 is assigned there and provides no bind/address fallback.
A future positive fixed844 native witness requires a real isolated Linux address
fixture through an adopted official Root courier with actual required capabilities,
or the actual operator setup. No namespace/role refusal may be bypassed and no
RouterOS setting is changed by this packet. Until that proof, production address,
native Root/1012, TLS deployment and full pipeline acceptance remain UNKNOWN.

## Exact static and actual Linux/native continuation

`FINAL_STATIC_PROOF.json` records AST/logical Ruff and strict Mypy using a CACHE
projection of exact4177 plus these proposed bytes. It does not borrow a moving
checkout's imports or execute candidate/product modules. Read-only apply checks
use an isolated CACHE Git index/object directory; normal index/worktrees stay
unchanged. Temporary static files are deliberately retained after the earlier
automatic cleanup-review refusal; no second cleanup is attempted.

The separate `LINUX_GATE_IMPORT_ADAPTER.full-index.patch` supplies the existing
closed captured-helper import adapters (`re`, `tarfile`, `tomllib` and the exact
new builder fromlist), plus any actual existing hash consumer rows. It changes no
case, target, bootstrap, cleanup, lock or runner. P6 must merge these small adapter
hunks with its independently owned additive native/disposition cases at the actual
new source head. The old native packet must not be rewritten or relabelled.

After owner adoption and the one integrated source review, run the existing shared
qualifier on the exact clean combined source, full tool-selectedB and required
file-I/OA subset with all affected importers. Useful causal Linux nodes are:

- deterministic archive/export.validate_archive compatibility, exact unchanged
  MANIFEST, wrong/missing member/lock/PIN refusal and source-head identity;
- context/COPY/retained-image refusal when any original release artifact or new
  helper is absent or altered;
- original TLS client trust/hostname configuration, actual loopback TLS probe
  success versus wrong leaf/untrusted CA, ambiguous/cookie/chunked response refusal;
- self-source health-only isolation, unchanged human source policy and no sbox act;
- independent FD cleanup preserving the first exception.

These tests are UNRUN here. Loopback is explicitly functional test DATA; none
asserts Root/1012 or a production address. Relevant x86 mutants remove the retained
archive bytes/manifest check, a named COPY/identity row, CA/hostname or DER check,
response ambiguity refusal, or self-source route restriction; each must be killed
by its corresponding causal test. Native-only ownership/port facts are proved
only through the final original physical acceptance.

The separate CLI IMAGE-mode baseline has already run on Linux source807cc90d73:
two expected failures0.16s showed valid0555 rejection and wrong0644 admission;
byte archive `a2687dc2bd3d302f2c1cf11c4b998ae11ebc20a00608f82c5b4543ce5eaf8947`.
That is declared metadata DATA running the actual consumer, not native Root proof.
It satisfies the causal-before-repair step; do not deliberately spend another
native run on that known defect. P6's separate minimal repair and the final
physical brain channel still need their actual source-bound acceptance.

Once these new inputs qualify, continue the original start→selected SafeBox slot→
real local1010+1012/TLS health→confirmed STATE→actual approval-key setup when needed→
signed original SF1→brain admission/attestation→PAPER durable result→restart/recovery
path. Component proofs do not close the whole Phase7 exits.
