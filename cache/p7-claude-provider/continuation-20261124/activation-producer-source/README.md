# Prepared original SafeBox export-owner component

Base `81dd5fdb01092ad4d593bc51253680e5f6a1044a`; CACHE-only proposal.
No production source, docs/HANDOFF, branch or commit was modified.

`export-owner-81dd.full-index.patch` contains four paths: a new export owner,
one new closed ledger kind,13 test functions/18 prepared Linux cases, and their
matching MANIFEST changes. Three AST/Ruff/format checks and strict Mypy3 passed;
all runtime cases and causal mutants are **UNRUN**. The patch passes exact-base
`git apply --check --cached` with a private disposable index.

`source-package.json` is the interface/ownership/qualification manifest. Adopt
only after the real source owner claims/releases these shared SAFE_BOX paths and
the same integrated review covers the implementation. Adapt current MANIFEST
rows/locks without overwriting another owner's source.

The component creates no production confirmation authority. Its required
`ConfirmedSlotReader.confirmed` is a typed separate-owner port. Actual approved
Root slot/local-health/current/archive/MANIFEST/FD checks and the original
operation recheck must exist before it can yield. No default positive reader is
supplied; default handle refuses, and standalone execution returns78. Tests use
DATA contexts for context mechanics only, with real isolated vault/ledger/key
operations and real kernel Root-socket negatives. They cannot qualify Root1010
positive startup or phase acceptance.

Production still needs native root.sock `release.export` framing/peer row and
normal SafeBox composition; the canonical existing-only bound sbox.db; its actual
in-vault approval signer; Root public reply decoding/publication; and the actual
Root confirmed slot producer. Signing returns public metadata only. No private
key, new database/counter, new financial authority, secret read, normal-path key
creation, copied key, own-code registry or donor guard is introduced.

The original combined archive-validator/signer requires seq before the call.
One durable reservation therefore precedes its single validation/sign call.
Validation or missing-key/signature failure leaves a durable sequence gap with
no result. This clarification is recorded without changing the frozen design.
Root eligibility/custody and cheap bounds precede reservation. Existing Root
publication owns retries of its public SignedExport; there is no automatic
same-job signing retry here. Parent rollback receives a higher sequence.

The actual transport owns/ closes received FDs before the reply. The export owner
borrows them only under the configured held reader. Cleanup failure retains the
original body error; a failed exit recheck withholds the prepared public reply.
The production reader must not suppress body failures or close another owner's
resources.

Static checks ran on a frozen ordinary source projection only; no product module
or test was imported/executed on Windows. No SSH/native/provider request,
installation, deployment or actual key/credential read occurred. The temporary
typing projection/cache is archived by inventory/receipts then removed only after
absolute owned-path verification. The actual proposal and evidence stay here.
