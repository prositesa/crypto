# Local evidence ctime repair: measured e367 refusal

Actual official RetireE367 refused EVIDENCE locally before check_target/native.
Archive070904928c30a00287ddd70875655e10826ab2c33e2bd93c48db07e8985d67eb.
The bounded public metadata read300b32 showed all eight common fields equal,
named lstat9 stable before/after, held fstat9 stable before/after, and only ctime
different across those APIs. Census415815B hash8a07d97a... was exact; ACK399B
hash4fe4501e... had all nine fields equal. No remote retirement was dispatched.

Production change is restricted to the existing local evidence reader. It keeps
_record_identity's complete nine fields. Initial named/held binding compares the
common eight fields only on Windows; Linux retains all nine. The initial held
fstat result is retained independently, then the final held fstat9 compares to it;
final named lstat9 still compares to initial named lstat9. ctime remains a strict
same-API change detector, including on Windows. It is not normalized to mtime or
birthtime, removed from all validation, or used as authority.

The exact nativeb31, Gate, Root-lock guard, clocks/deadlines, endpoint/ACK binding,
byte bounds, FD/no-follow/no-link checks, hashes and all other source bytes remain
unchanged. Existing47 incident assertions and existing25 DATA are byte-held.
New controls call the actual reader with real Linux file descriptors and isolated
Windows metadata DATA; no global os.name change and no mirrored reader predicate.
Only AST/Ruff/Mypy and private-index apply/inverse have run on Windows. All new
product tests/runtime are UNRUN and must run through the original official gates.

Parent/P6 owns actual source adoption, same privileged source review, exact finite
consumer tool update/controls/review and affected official B/requiredA. New source
requires fresh census and fresh Root ACK; e367 ACK must not authorize another head.
No tracked source, shared tool, SSH, native operation or cleanup was changed here.
