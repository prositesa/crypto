# Default Portal TLS continuation: bounded CACHE proposal

Base: `3a1850653ae8427754d727727fb45229eefcfbbb`. This is a proposal,
not a source lease, tracked change, qualified implementation or phase acceptance.
The existing Source43 review and diagnostic receipts remain separate.

## First actual missing boundary

The actual `supervisor_image.ensure_tls` at line583 runs `openssl req -x509`
with `-days 3650` as portal1002 and creates portal-owned0600 key/cert files.
`run_services` invokes it before constructing the original Supervisor. The actual
`bootstrap_bound` composes the vault keys and bound state, but never the existing
`PortalLeaf` CA seam. Thus the ordinary IMAGE graph cannot obtain its Portal leaf
from the already initialized SI9 CA. This is direct source/AST evidence, not a
Linux causal RED or a claim that controlled TLS fixtures were production CA tests.

The SI design PLAN4.8 (~818), SI9 (~2102/2123), and FN17 amendment (~3005)
require one name-constrained20-calendar-year CA inside1010, fixed P256 CSR/leaf,
SAN exactly172.31.0.2, original365-day profile, rate24h, ledger, renewal30days
before expiry and due21days before expiry. Q25 is unanswered, so no DNS name is
invented. CA creation remains the explicit native SI9 TLS initialization path.

## Included first patch: existing issuer composition

1. `vault/tls_ca.py`: `TlsCa.issue_portal_leaf(csr_pem, now_ns)` reads the existing
   authenticated binding and all three existing TLS records at one generation;
   verifies their original fixed CA profile, native vault key/cert match and
   stored public state binding; calls the original `gate.portal.build_leaf`
   inside the same vault owner and returns only `Leaf`. Missing/partial/foreign,
   invalid lifetime or changed generations refuse without a vault write. A
   previously expired sbweb leaf does not authorize recreation of the CA.
2. `gate/portal.py`: the existing constructor still accepts its original test
   `PortalCa`; the bound default receives only the opaque issuer callable. Original
   profile, root matrix, quotas and rate remain. A local issuance lock serializes
   the actual check/sign/record path. A repeated identical CSR can recover the
   already recorded public leaf within24h after a lost reply or ledger reopen;
   a different CSR remains RATE. The recovered leaf is not signed or recorded again.
   Legacy rows without recoverable public data remain RATE; no inferred recovery.
3. `sbx.py`: only the actual bound bootstrap composes the existing vault's issuer;
   unbound/default seams still fail closed. The existing5s consent/status tick
   calls the original `due()` watch. No bootstrap/Approval/STATE/LIVE authority is
   added. The unchanged root-only `tls.portal_leaf` peer row remains the authority.
4. One test file proposes nine Linux synthetic DATA cases through the actual
   FileVault/PortalLeaf and bound composition seam. Linux runtime is UNRUN.
5. Exact three affected MANIFEST rows move with the three product files. Build,
   image and other helper consumers still require actual joined-head analysis.

## Remaining concrete Root integration, before any new lease

The paths below are proposed ownership scope, NOT permission to edit them. The
original Root loop and all original service/native lifecycle guards stay intact.

| Actual path | Required bounded integration |
| --- | --- |
| `deploy/router/supervisor_image.py` | Replace ordinary self-signed generation with Portal TLS owner composition after original Supervisor construction. Missing CA/public trust or unset qualified budgets holds Portal before CSR/key/job effects. Preserve SSH/Core construction and plain TLS_UNAVAILABLE/PORTAL_UNAVAILABLE diagnostics. No initialization of a CA, Approval or SafeBox STATE. |
| `deploy/router/supervisor.py` | Bind one internal Portal TLS owner to the original Supervisor; poll through its existing selector/tick; only its actual Portal runtime may receive a per-launch readonly immutable leaf bundle using existing `_fork_exec(private_read=...)`. Do not broaden ServiceSpec.listener_fd, CLI inputs, UIDs or setpriv/capability/group/NNP policy. Root owns worker/group before first fork; unknown retirement keeps that owner. |
| New bounded Root helper module, proposed `deploy/router/portal_tls.py` | Own the fixed Root-only persisted Portal key/CSR, public reply validation, atomic pair-generation pointer and per-launch sealed bundle. No CA signing implementation. Use original bounded native child/session/reaper machinery, not blocking openssl/network calls inside Root tick and not a second controller/loop. |
| `src/trader_dash/server.py` | Closed inherited FD7 TLS loader for default start, with bounded real FD read and short-lived anonymous1002 staging for stdlibSSL. No cryptography package, persisted1002 key, provider/credential input, path downgrade or plaintext. Existing protected-public bootstrap reader remains. |
| Original build/lock/manifest/image consumers | Include the new Root helper in original USTAR/build/watch image composition and refresh actual final pins together, including the released relay row if the kernel changes. Preserve Mode0555 and existing Core/Brain/Gate union. No stale whole-file adoption. |
| Direct Root/Portal lifecycle tests + native gate cases | Prove the actual default pair/FD7/renewal/restart path. Controlled old Portal fixture CA does not close this graph. |

### Root private key and native FD transport

The actual existing private-read ABI is FD7, not metadata4–6 or key3. Kernel
`_private_read` checks an actual nonwriteable regular O_RDONLY descriptor before
pipes/fork, and `_child_exec` duplicates/retains only7 in this mode. It excludes
incoming3, readiness and metadata. Use that original lane with an actual bounded,
sealed Root0400 public-chain+Portal-leaf-key PEM bundle. The durable fresh P256
leaf key/CSR remain Root0600 in Root-private control ancestry; the current
portal1002-owned parent cannot safely custody a replacement Root-only key tree.
Do not chown the persisted key or copy it to a portal-writable disk path.

An inherited Root0400 descriptor can be readable at1002 while reopening
`/proc/self/fd/7` fails DAC. This must be measured as a native negative control.
Do not pass that proc pathname directly to SSL and assume capability transfer.
The proposed child path is bounded `read/pread` on the inherited7, then a private
anonymous1002-owned sealed memfd only because stdlibSSL requires a pathname.
Load TLS through that still-held staging FD, close7/staging before serving and
clear mutable buffers on every path. No immutable-byte erasure is claimed. The
CA private material never enters any Root/Portal bundle or response.

Native checks required: exact Root uid/mode/type/link/size, O_RDONLY/no O_PATH,
immutable seals, no extra rights or3/4–6, native1002 UID/GID/group/caps/NNP at load,
all close attempts preserving primary error, wrong/unsealed/write-open/truncated
or oversize input refused without disk copy or secret output. No caller fd number,
JSON label, path claim or own-Code authenticity fence grants this authority.

### Request, durable publication, renewal, reload and uncertainty

Root makes only a fresh P256 leaf key+CSR; no `-x509` or CA generation fallback.
Persist the candidate key/CSR before any request so a lost reply can reuse the
same CSR and recover the original public issuance. The existing v1 root-only
`tls.portal_leaf` request and actual native1010 peer are mandatory. Recheck the
same absolute budget/cancellation immediately before every fork/connect/send
and publication effect. Production operation/retirement budgets remain None
until measured; no copied sbweb/Core deadline or guessed duration.

Root must validate the public reply against the actual CSR key, pinned public
CA, CA constraints/signature/profile, fixed Portal SAN/EKU/keyUsage/lifetime and
DER fingerprint. A public CA distribution/pin source for trader-vps is still a
real missing integration input: Source43's public sbweb CA file is local to
trader-sbox; original PortalLeaf returns leaf+fingerprint only. Resolve that
through an explicit existing SI9 public export/trust step or a narrowly reviewed
authenticated public response extension. Do not assume that the SBox private
directory is mounted/readable in trader-vps or auto-trust a leaf's issuer string.
No CA private export is an option; human phone/laptop root trust remains user-only.

Publish a complete Root-owned pair generation then atomically publish its one
Root-private pointer using the original held-directory write/fsync rules. Readers
take both files from one held generation; never key-new/cert-old or an unverified
JSON pointer. No SafeBox release STATE is written. Keep old/candidate generations
and the original key/CSR after uncertain publication or lost replies; no deletion
or retry creates a second issuance. Unknown physical job/FD retirement retains
custody and refuses further effects.

Read the actual leaf notAfter. At notAfter-minus30days queue one bounded renewal
under the same Root lifetime; no immediate repeating issue on every poll. Keep
the old running TLS until a new pair is validated and atomically published. Reload
only the actual owned Portal process with original Supervisor stop/reap/restart;
no numeric foreign PID signaling, parallel Portal or second supervisor. Existing
runtime stop policies remain independently required and measured, not borrowed
as the issuance budget. Repeated starts read and verify an existing complete pair.

### Real mail obligation remains open

`PORTAL_LEAF_DUE` is in Ledger.URGENT_KINDS, but the actual Mailer.drain only
drains queued Outbox rows. Source3a has no Portal leaf receipt/due closed template
or automatic outbox wiring. Merely calling due() does not send an urgent email.
The future source scope must include `mail/data/templates.toml` and the original
Outbox/Consent transaction seam (Consent lives in `consent/live.py`), plus the
Portal issuance/due transaction. Queue issuance fingerprint+notAfter receipt and
21day URGENT with the original closed schemas, dedup/budget and identity; no paid
or actual mail request is authorized by this proposal. SMTP credentials and
identity remain user inputs; missing configuration keeps durable queued mail.

## Required causal qualification after source lease

- Freeze clean test-only baseline before fix; classify first real runtime failure.
- Current nine issuer tests: fixed original profile from same CA, missing-all and
  each partial row with unchanged ciphertext/generation, no CA recreation after
  old sbweb expiry, actual bound-default opaque composition, lost-reply recovery
  after DB reopen, concurrent one-issuance/24h and due21day dedup.
- Real native1002 persisted Root0600 pathname-open refusal, inherited7 read,
  Root0400 direct-procfd SSL refusal, anonymous staging/verified real handshake
  positive; all resources retired on failure and restart.
- Actual Root worker expiry/stop at each external stage; no request bytes/new
  fork/publication after expiry or stop. First IO failure keeps original error,
  attempts independent resources once and retains uncertain process ownership.
- Drop the real signing reply, restart Root and recover the identical CSR/leaf
  without a second issuance; changed CSR remains rate-limited.
- Inject public chain/CSR/profile mismatch and partial/uncertain publication;
  no activation of mixed pairs, key deletion, fallback CA or weakened guard.
- Fresh pair/restart; renewal at30days; overdue at21days; queued real Outbox
  receipt/urgent and existing SMTP identity behavior. Test key material is DATA.
- Same integrated source review on actual adopted bytes, causal after-controls,
  genuine x86 mutations, full shared B/required A/all affected importers and
  official native Phase6=test target with router load and actual default graph.

Source ownership, actual exact-head whole gates, native P0/UID1010+1002/default
address/timing, SF1, public trust/pairing, phase gates and release/deploy all remain
OPEN. No existing whole native graph using controlled TLS is relabeled production CA.
