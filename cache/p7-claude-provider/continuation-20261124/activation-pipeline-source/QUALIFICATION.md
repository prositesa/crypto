# Original SafeBox activation pipeline — exact-source CACHE proposal

This successor connects the previously isolated export owner to the original Root
service. Base: `4177daafeb8bc5ec4c1b5c1b890641a857508b29`. It includes the immutable
build/web dependency identified by `dependency-proof.json`, plus an explicit IMAGE
shipping join for `sbox_release.py`. It is a source proposal, not phase acceptance.
No product module or test was imported or run on Windows. No SSH, sign-in, paid
provider, RouterOS, actual source checkout or normal Git index was changed here.

## Authority and lifecycle

1. The original `supervisor_image._serve_sbox` retains its native Root role lease,
   opaque key FD and three held public initialization FDs. The original supervisor
   installs stop handlers before activation preparation and owns the actual child
   session, pidfd, birth, signals, logs and retirement.
2. Preparation validates the original sbweb TLS/address/privileged-port setup before
   STATE or slot effects, then takes the actual nonblocking release lock. Prior
   live child/job ownership records refuse uncertain retirement. Only releases
   directory traversal changes from 0700 to 0711; metadata stays Root0400. The
   existing local socket directory changes only to UID1010/GID1012/0750, and the
   actual matching `web.sock` inode receives GID1012/0660. Vault files stay private.
3. Initial eligibility is the exact IMAGE-retained original USTAR, embedded MANIFEST
   and release receipt, checked against the actual IMAGE context inventory and file
   digests. Original archive and offline venv builders run in separately bounded,
   owned native helper sessions. IMAGE/bootstrap/INIT is never slot confirmation.
4. Before launch, pending `tries=1` is durable. The installed physical venv is
   rechecked. The real bound UID1010 process reports fresh vault/ledger integrity,
   the actual genesis, same-run selftest, real live listener facts, PID/birth/boot
   and monotonic time. Original WebOwner provides an actual UID1012 TLS observation.
   Root rechecks child pidfd/birth/current and then durably confirms STATE.
5. Normal start, health and export never create missing approval keys. The separate
   explicit admitted Root `approval-key-init` action uses the original in-vault
   producer. A missing key leaves a healthy daemon unexported and reachable for
   that explicit action. Partial or damaged vault/key data is preserved/refused.
6. The actual Root-confirmed STATE/archive/MANIFEST FDs go through the original
   ancillary-aware socket framing, authenticated actual UID1010/PID peer and the
   concrete fixed-path slot reader. The existing Ledger transaction reserves a
   unique durable row sequence. The unchanged signer signs once inside the vault.
   It returns public metadata only; it never returns the private key or key FD.
7. Root transfers that reply through a sealed public memfd into its owned installed
   public publisher. The publisher rechecks Root confirmation, original archive and
   MANIFEST, signature and public-key fingerprint, then uses unchanged step-8
   publication (`statement.json` last) to the two original public mounts. It adds
   no financial authority, Claude approval, provider pin or duplicate controller.
8. Failed first startup without a confirmed parent stays explicitly refused; it
   does not reset tries or invent a good parent. With an existing confirmed parent,
   restart clears failed pending state and selects that parent. An IMAGE change
   does not upgrade an existing confirmed release. Later install/manual rollback
   remains with the original SI4.13 token/judge owner. Uncertain process retirement
   retains owner/resource evidence; no success ACK is produced after cleanup fails.

## Prepared Linux controls and reuse

`test_export_owner.py` retains the earlier 18 prepared cases, including real
isolated vault/SQLite sequence rollback/gaps/reopen and signer/public-only behavior.
`test_sbox_release.py` adds actual non-Root refusal, real wrong AF_UNIX peer with
zero payload/SCM_RIGHTS delivery, expired/cancelled exchange with no connection,
actual no-follow refusal, and closed persisted-state decoding. `test_root_publish.py`
uses real Linux memfd seals and actual non-Root publication refusal. The existing
peer-matrix control preserves all other peers and asserts the added verbs stay
only on admitted Root. The immutable build/web packet supplies its prepared
archive and TLS controls. **Every runtime case remains UNRUN here.**

The source owner must adopt/review the whole exact projection and the separate
frozen `LINUX_GATE_IMPORT_ADAPTER.full-index.patch` before the shared qualifier.
Use `_wf/claude-85437152/qualify.py`, full B plus required file-I/O A and every
affected importer selected by the official tool. x86 first; reuse unchanged GREEN
proofs. Do not treat a source proposal, AST/type result or synthetic fixture as
actual deployment acceptance.

## Required causal native acceptance

Use only the official closed courier on Phase7 `--target test2` after its current
owner releases it. Preserve real native UID0/1010/1012, rw private/public mounts,
original Root lease and key-FD custody. Use owned fixture addresses/netns only if
the official runner supports them; test2's 172.31.0.4 is not production 172.31.2.2.

* With explicit functional `Timing` using FUNCTIONAL_JOURNAL_WAIT_MS only for rig
  waits, measure actual build, local-health/TLS start, export and complete owned
  retirement under recorded router load. Record absolute monotonic boundaries,
  memory/load near each run and the measured resource floor. Production constants
  remain `None` until these actual measurements justify separately reviewed values.
* Real Root first install must retain the exact original archive/MANIFEST receipt;
  actual UID1010/1012 must traverse only intended paths and must fail to read Root
  metadata/vault/private TLS key as applicable. Prove real non-Root bind(844) denial
  while sbweb is down. A sysctl word or source census alone does not prove this.
* Run an actual bound vault/ledger/SafeBox and real UID1012 sbweb, then obtain the
  real TLS handshake/leaf pin and local-health facts. Stop/fail each child before
  confirmation; STATE must not become confirmed. Change actual vault/ledger/genesis,
  original archive, manifest, held descriptor/path or current between read/recheck;
  export/publication must refuse with no new successful statement.
* Missing approval key must not be created by ordinary start/health/export. Execute
  the explicit native Root initialization once, then prove repeat is idempotent and
  preserves the key. Broken/partial state must refuse, never rotate. The private
  key must remain in the actual vault; receipts contain public digests only.
* Obtain and cryptographically verify a real SF1 export; original Brain release
  admission must consume it without bypassing its trust/sequence checks. PAPER order
  → durable result → stop/restart/recovery remains required before phase closure.
* Kill Root during build, after tries write, before/after confirmation and during
  public publication. Prove no replayed sequence, no fabricated confirmation, correct
  confirmed-parent rollback, unchanged first-failure and owned-process retirement.

## Actual unresolved inputs

Production timing and resource policy are UNQUALIFIED. Production 172.31.2.2,
actual Root-only 844 kernel policy, actual TLS files/CA and client trust are UNKNOWN
until the original owner supplies/qualifies them. Fixed engineering paths are
`/data/sb/trust/sbweb-tls/{cert.pem,key.pem,ca.pem}`; no certificate or key is bundled
in source/build, environment or receipts. A disjoint explicit SafeBox PKI
initialization proposal is being prepared by the original owner; it must not use
this normal-start path as a key generator or slot confirmation. Client private
keys/device trust and provider sign-ins remain user-only.

Expected Claude pin/table and actual vendor-tree measurement/release admission stay
with the original P6 Brain/release owner. This packet does not mark the currently
empty SafeBox decider pin accepted, does not approve a vendor tree from IMAGE text,
and does not close P7 or any whole-phase dependency.

## Archive and cleanup

`FINAL_PACKAGE.json` binds source bytes, patch, inverse, static evidence and owned
archive. The original frozen predecessor packets remain unchanged. CACHE typing
projections/object databases and static caches are retained; cleanup has not been
retried after the earlier automatic review refused the owned temporary cleanup.
That refusal is preserved in `activation-producer-source/cleanup-refusal.json`
SHA256 `e7ec14b812f2c8efd137d2e842210b4744d065f6172782b6fb2402a9d1504dac`.
