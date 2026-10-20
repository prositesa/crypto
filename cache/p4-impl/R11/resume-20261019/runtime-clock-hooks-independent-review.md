# Runtime clock hooks: independent finite API review

The amended `7452026f` / `b22b6173` design has no unresolved blocker from this read. The full initial proposal, exact amendment, actual source seams and all thirty pinned originals were reviewed without execution. Root adoption and source ownership remain separate.

The initial design missed `MarketHub.invalidate_all`: a successful store invalidation could be followed by `restart_books` failure before the helper containing clock invalidation. The preserved first pair records that source-only finding. The amended contract now publishes clock control immediately after a valid store invalidation and before epoch, restart, fresh monotonic reads or mirrors. Changed-epoch maintenance similarly controls the owner first; the shared helper becomes mirrors-only. Direct failure/empty-reason controls are required. This creates no combined atomic all-source transaction.

Keep one compatibility choice explicit at adoption/implementation: current market runtime uses `config.clock_policy`, whereas the native bundle consumes its settings policy. Production normally makes them equal; the public custom wiring constructor need not. Preserve the configured original policy or reject that mismatch explicitly before creating resources. Do not silently change the configured behavior.

The eleven-source cutset, core-free L0 interfaces, cached actual refusal-handler identity and native stored client/signer guards are coherent. Separate stale counters and completion-anchored stale backoff retain the required5/10/20/40/60 schedule and avoid mixed stale rounds receiving successful-round credit. Hub must reuse the actual metered wrapper/window, and the market/signing/Hub rounding distinctions remain.

The two current standalone lifetimes are coherent within their stated use: returned adapter owns its HTTP close; market runtime creates no adapter and owns hub/stream/HTTP teardown. Arbitrary combined or multiple-adapter lifetime over one bundle remains a later composition concern. Existing negatives must reach their original oracle with valid new dependencies; tests need actual production probes/CAS, not synthetic success reports.

No code, product call, test, Docker, network, Git, HANDOFF or memory change was performed. No source authority, ENTRY, complete temporal coverage or full R11 acceptance is claimed.
