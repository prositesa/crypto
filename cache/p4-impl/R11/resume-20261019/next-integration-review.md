# Next integration independent review

Concrete source-read draft `d9a1763c`/`2c528745` and opening-cash draft `59faa653`/`212eb299` were read in full; their19 and13 current source/predecessor pins match. This is cache-only contract review. No implementation or test execution occurred, and R11 remains incomplete.

One shared immutable root/owner for governing producer publication and repository installation is the smallest coherent source-ordering boundary. Full owned values prevent copied seq/hash authority; all actual governed publishers must participate. Volatile observations keep original timestamps; discrete stops/invalidation still publish. Unsupported producers keep real entries closed.

Root's proposed single trusted monotonic read under the same lock can provide logical linearization if all public root observers also take that lock. It cannot promise physical freshness at response/dispatch. Actual OffsetEstimate has no UTC/mono anchor or selected-sample identity; usable_for_signing can still be true under NO_TRADE. A coherent producer mapping and complete existing-policy temporal validity window are required, not an offset label or TTL-only check. Invalid/broken clock, drift/sample expiry and suspend/source changes must fail closed. The amended source contract is pending final read.

The cash draft correctly keeps initial margin/G9g separate and substitutes pending cash debit once. Evaluator and verifier current E/V expressions differ; max-envelope/native ceiling is explicitly proposed, not adopted. Bybit/OKX remain model assumptions without documented LIVE cost rows. No raw account-balance overlay is justified. Full original cash remains through partial/UNKNOWN/conflicted/terminal-positive commitments until genuine coverage.

Before code, root must settle: optional None-excluded hold versus NOinputdefaults and unchanged strict legacy replay; authoritative current activation without a caller bypass flag; owner-verified prior hold origin even for initial ledgers; exact E/V basis; and reprice/real working-order coverage. Copied context/release/record refs do not alone provide producer authority.

Meaningful future proofs include real source-publisher/CAS races and ABA, exact clock boundaries, genuine same-pool two-entry cash/equality/one-step controls, conservative lifetime/coverage negatives, literal old-wire preservation and valid reductions independent of entry collection/audit success. None was run for these drafts.
