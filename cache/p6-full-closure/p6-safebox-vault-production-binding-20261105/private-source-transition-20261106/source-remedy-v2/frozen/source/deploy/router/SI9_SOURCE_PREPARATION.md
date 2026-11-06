# Interim SI9 private source preparation

This procedure belongs to the L9 interim image, before the final keyless SI9 image.
It is not import, initialization, slot activation or permission to resume Core.
Ship and qualify this producer before invoking the SI9 migration kit.

## V0: observe only

Keep V0 strictly read-only. Preserve the original vault, all backups and generation.
Do not detach the primary, stop a process, move environment variables or copy keys here.

## V1: stop Brain, prepare, then stop VPS

1. Stop Brain through the existing authorized lifecycle procedure.
2. While the original VPS PID1, key custody and SSH are still live, run the fixed Root wrapper:

   `trader-vault prepare-sbox-import`

   Observe the same attempt with `trader-vault prepare-sbox-import status`.
3. The Root supervisor commits its private restart latch before retirement. It refuses new key
   borrowers and product restarts. It retires its exact owned Core and portal trees, observes
   registered wrappers physically exit and checks that no unknown Core-UID process remains.
   It never kills or adopts a process merely because its UID matches.
4. Only then does PID1 launch the fixed uid1001 preparation child with the existing protected
   FD3 transport. The original five-second vault lock protects full ciphertext and record
   authentication. Publication detaches only `vault.tv1` into an atomic single-link primary.
   It preserves generation, ciphertext, backups and previous images. It does not reseal data.
5. Continue only when the same attempt reports `PREPARED`. The reply is metadata, not a
   replacement for the importer’s fresh native source guards. Failure, interruption, an unknown
   process, missing custody or uncertain cleanup remains `UNKNOWN_HELD`. Do not retry by
   deleting the Root latch, restarting Core, reissuing a direct backup flag or editing receipts.
6. Stop VPS through the existing authorized lifecycle procedure. Only after VPS is stopped may
   V2 move the original environment and mount the prepared source for the separate importer.

The fixed Root metadata directory is `/data/root-control/si9-source-preparation`.
No caller supplies a PID, path, argv, file descriptor, ready flag or expected hash to this IPC.
A restored intent keeps the interim legacy image held and never automatically runs preparation.
The final keyless architecture policy is a separate unimplemented acceptance requirement; an
ordinary environment flag or a missing record cannot select it.

## Required evidence

Qualify actual Root peer identity, borrower exit, complete owned-tree retirement, crash holds,
FD closure, all-record authentication and byte-identical publication on the source being shipped.
Public fixture ciphertext and ordinary UID1000 codec tests do not prove private Core migration,
UID1001 admission, private mount custody, router deployment or whole-phase acceptance.
Never read real vault contents, keys or environment files during development checks.

## Deployment prerequisite: private Root storage

The actual read-only production metadata observation found `/data` owned by UID1000:GID1000
with mode750, and `/data/state` absent. That current layout does not satisfy this interim
producer’s fixed Root-owned, nonwritable ancestry contract. Migration use must stay HELD
until the authorized L9 deployment provides its planned Root-owned storage layout.
Do not auto-chown, adopt, move or redesign existing production data, invent a new mount,
or change permissions on the router to make a test pass. No such change was performed.
Docker and trader-test fixtures do not prove that this production prerequisite is satisfied.

The planned storage ancestry must also let the actual native uid1001 process traverse to its
own private `/data/vault`. A Root ownership check alone is not proof of that ability. Do not
add groups or repair ancestor permissions from the runtime to manufacture eligibility.
