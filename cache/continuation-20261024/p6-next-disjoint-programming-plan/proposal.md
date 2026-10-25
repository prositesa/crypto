# Next independent P6 programming claim: SF1 verified read kernel

Propose exactly two new source paths: src/trader_safebox/fsio.py and tests/safebox/frozen/test_fsio.py. Both are absent from canonical main and frozen PR13. ROOT should create a separately claimed temporary branch/worktree, preserve canonical cache/memory ownership, and provide the exact absolute author paths before implementation. Frozen PR13head6f90/gate97452 must stay unchanged.

This is the actual descriptor-relative bounded READ snapshot primitive named in SI PLAN345-348/1882/1920. It unlocks later signed-release loading and needs no accounts. It is not a complete SF1 writer, loader, RootPolicy or attestation service.

API proposal: read_verified(folder,name,*,name_pattern,max_bytes,verify,security_event)->bytes|None. All policy inputs come from the privileged owner with no defaults or IPC authority. Walk absolute directory components with no-follow directory FDs, open the flat entry once with O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC, require regular/nlink1/cap, copy at most cap+1, recheck metadata and close all FDs. Verify only that immutable copy, exactly once, accepting only singletonTrue; return that same copy without any path to reopen.

Reject symlink ancestors as well as final-folder/file symlinks; no resolve/chdir and no Windows production fallback. The fixed trusted mount path and actual signature/key/sequence policy still belong to the future loader. Invalid names emit only a fixed SECURITY_EVENT code and returnNone for ignore; a failed event sink refuses. Other read/type/link/cap/verifier faults refuse with data-free codes. Persisted event storage and enumeration are caller work, not fabricated here.

ROOT owns only coherent manifest adoption: source FILE plus new test INVARIANT (# FROZEN: invariant), actual hashes, and the shared HANDOFF/memory. These two rows must accompany the same adoption commit before native checks. FILE is a manifest kind; generic native file I/O has no SCOPE grant. No network/process grant or import-contract relaxation is expected. Measure actual scanner findings on the new source; keep SAFE_BOX closure and old frozen files unchanged.

Meaningful checks after claim: real Linux scratch files/FDs and actual FIFO/symlink/hardlink/directory/oversize/ancestor negatives; bounded growth and path-replacement/verifier-copy controls; exact verifier/event behavior and cleanup under faults; new2 types/Ruff/format plus affected manifest/closure/contracts/scope/UTF8 checks. ROOT freezes/dispatches checks. No accepted CORE or old P6 cohort replay. ONE later integrated review and authoritative gate still precede merge.

Bounded recovery inventory found no ready fsio/authority/charter file in materialized SI1/SI2/SI3/SI11. Related SI3 private-vault I/O/tests and SI11 pure release vocabulary are preserved; no restore/import or replacement is needed for this scope. Reuse the existing P6 server/helper gap proposals rather than rebuilding their delivered components. The source-proof records exact hashes and inventory limitations.

READ mechanics completion leaves SF1 WRITE, actual signature/approval-pin/seq loader, RootPolicy rendering, charter/byte custody/ExecutionPort, receiver/authority ledger/context and Grok observer/S09 open.111 remains the correct corpus requirement. No source, native, Git, account, capture or router action occurred in this proposal.
