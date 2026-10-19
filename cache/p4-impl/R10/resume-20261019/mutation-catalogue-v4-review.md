# Final-source mutation catalogue v4, design only

Catalogue `r10-mutation-catalogue-design-v4.json` SHA256:
`56f1b80198f88bdcec5540bda06ef2ca95f188ec3cc2abc37a735a3dc5495331`.
It preserves v1/v2/v3 unchanged, resolves 58 distinct exact scoped edits, verifies
their concrete resulting source hashes and compiles only in memory. There are
56 STATIC_READY_NOT_RUN rows and two reasoned valid-schema equivalents. No
mutation, focused-baseline, image lookup or execution bundle was run here.

Current pinned production:

- evaluator `bac6b2f12aa68eab151f12c1deeb7f76791f08f9166e5394f602521dee090529`
- intent `e68b736ea0afe48e5f0c3f187690608582021dbbd807579daea2e721e155b2f7`
- verdict `9d94d1dd9f11fd8c61d4f0ad5da151cf50dadc5c0ab8018ec3bd2982215bccf7`
- ceilings `ccbf797a1f0fe0dfd28faf793eb31542624344f0039234fa53989fc83c413253`

Current key tests:

- full contracts `918a358e4834947718aa7dc6b832462c0e63ad8aa0fe30fb5d67b75696283979`
- numeric context `084c3018de8dfb29c8eb9f963dd16e151947b92c6f58d8cc39ef4e00d5541071`
- direct controls `659142e7f5c9d48a73e7a8ea3e6ee946267e11c81df63b69942b3313e6a8dc82`

Four additions isolate the genuine newly found D2/D4 defects:

1. TP share Fraction-sum revert uses ONLY the direct ROUND_DOWN literal
   1+1e-28 overclose constructor test. The old Decimal sum conceals it, producing
   the accepted assertion-like DID NOT RAISE counterexample.
2. Approved-entry TP quantity sum revert uses ONLY its separate 1e-28-grid
   overclose constructor test, with the same independent Fraction oracle. Its
   concrete mutant SHA exactly restores the prior verdict
   `1eaefc301fd6e0a7c25e18ff08a61e4330851d3fccf9a6371bfbae5873046fc8`.
3. Inverse candidate copy_abs revert uses the full hostile-context parameterized
   reconstruction/approval test. The concrete mutant restores prior evaluator
   `8c373e7a754c016f168740a928e0fec017adfa61ea5aa3f61507332bd4b81739`.
   An unexpected escaped Decimal exception remains runtime failure, never a
   fabricated assertion kill.
4. Cluster inner-member set-comparison revert uses the true approved two-account
   semantic permutation test, including a non-singleton BTC/ETH cluster. Its
   concrete mutant is `c8b17e89eb586ee2ce374f25fd79b2453f747ff7227d47c17b0bcccb65cbba69`.
   This is distinct from existing serialization-order mutations. Four existing
   serializer rows now also cite the full approved economic permutation proof.

Do not combine the full hostile TP-positive constructor test into the two TP
mutant selectors merely to obtain a failure: its unhandled Inexact/Rounded would
be ineligible runtime failures. Root's whole current component/gate run separately
contains both valid positives and exact-overclose negatives. The runner's R9
assertion-only classifier is unchanged.

The 25-control receipt retained by v4 is explicitly HISTORICAL on its earlier
source checkpoint. Its changed source hashes are recorded, and it makes no
final-source green-baseline claim. Root's final combined/source gate and each
unique selector baseline are still mandatory before any actual mutation. A
new source/test change invalidates this catalogue until a reviewed next edition
is captured; do not silently refresh its bytes or mutate the canonical tree.
