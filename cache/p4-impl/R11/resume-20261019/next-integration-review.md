# Next integration independent review

Read review closed for the preparatory drafts: governing sources revision2 `f42ba4ae`/`9a3f33f2`, cash hold `59faa653`/`212eb299`. Their19 and13 source/predecessor pins matched when read. This is no implementation authorization or R11 acceptance; all remaining proofs are unrun. Only this cache JSON/MD was written.

The single immutable owner/root/shared-lock source design is coherent. Full owner-bound values and actual producer publication close local source-change/ABA races; caller sequences/hashes and polling cannot replace coupling. Global positive P5 withdrawal evidence stays global. Missing producer support closes increases; reductions bypass entry collection.

The narrowly trusted monotonic read under that lock can establish logical linearization if every read/lookup/load_context/root capture and writer shares the authority. All expensive work stays outside; only owned CAS, one actual cheap synchronous primitive, bounded prepared mapping/window checks and infallible install occur inside. Exceptions/backwards/unsupported clocks publish nothing. A late response is historical and may already be expired; fresh dispatch enforcement remains mandatory.

Actual Clock API traps remain explicit: OffsetEstimate has no selected anchor and usable_for_signing may be true under NO_TRADE. OffsetSample has the anchors, but samples/estimate are not an atomic selected mapping export; estimator is single-owner. The anchored monotonic formula differs from current hostUTC+offset by wall/mono skew, so producer export/health/invalidation must be deliberately implemented. The complete temporal certificate must preserve every consumed age/session/authority/delivery/day/history/clock edge, including exact inclusive/exclusive rules, not just TTL. Current pure v2 does not itself prove that later publication observation.

Cash accounting correctly substitutes a full pending cash debit for existing pending initial-margin subtraction exactly once, preserving initial margin/G9g. Actual E and V use different order-kind/rounding placements; proposed native ceil(max(E,V)/I) is an unadopted root selection, not a new documented venue row. Bybit/OKX LIVE cost support is not invented, and raw AccountState is not silently overlaid. Full original cash remains through partial/UNKNOWN/conflict/terminal-positive facts until genuine correlated coverage.

Root choices before code:

- Set exact E/V cost/rounding basis and source-epoch reprice/working-order handoff. A selected-leverage margin or generic fee is not the existing leverage1 admission cost.
- Reconcile a None-excluded hold with NOinputdefaults and unchanged strict historical v1/v2 semantics. A caller-controlled cash-aware flag or missing-hold fallback must not bypass current admission completeness.
- Bind prior holds to the owner's actual validated producer/ledger history, including initial injected ledgers. Positive amount plus three copied hashes is not authority. Partial projected q does not reconstruct the full original cash amount by itself.
- Assign actual corrected-map export and complete temporal certificate with the trusted-clock exception and all observer locking. Unsupported producers/clocks keep entries closed.

Future meaningful acceptance requires actual producer/CAS races, ABA and forged favorable values; exact clock edges and post-observation pause ordering; genuine two-entry same-pool shortfall/equality/one-step controls under unchanged limits; conservative lifecycle/coverage and literal legacy-wire/replay negatives; and valid reductions independent of entry/audit failures. None was executed for these drafts. No source/test/docs/Git/Docker/sync/router/memory action occurred.
