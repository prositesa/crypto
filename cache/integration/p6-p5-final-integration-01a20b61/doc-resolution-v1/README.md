# CACHE-only docs4 ordinary conflict resolution

Immutable inputs: Root `dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2` and P5 `a8363197b0413a85308f29fd3a2d3c550752affa`. The source ordinary Git merge used both recorded merge bases and its recursive/ort virtual base; no single base was substituted.

`source/` contains the four concrete candidates. HANDOFF, lessons and mistakes-ledger resolve only the 12 raw conflict hunks by preserving both side sequences. Exact common line runs are emitted once. Every raw nonconflicting byte range remains unchanged, and each candidate line comes from an immutable head. Distinct same-key historical status rows remain distinct; the parent owns the new current claim/result. Historical repeated ledger lines, old statuses, encoding artifacts and acceptance statements retain their original scope and are not normalized into new approval.

The Phase5 report is the exact current P5 file, SHA256 `9d104d690afa27120e093904688776d266a8db07d2b563acef031fd23c5e5f97`. This explicit authority choice replaces the old Root report in the candidate. All four original versions are retained under `inputs/` and the Root/P5 history remains reachable by Git. The report is not a union assertion.

`SOURCE-GUARD.json` records byte ranges and line alignment. `INDEPENDENT-BYTE-CHECK.json` independently reads the ordinary Git stage objects and raw tree, checks both side-hunk sequences and all unchanged ranges, and confirms that no candidate line occurrence exceeds the raw merge. `FROM-*.diff` and individual per-document diffs expose the exact changes.

This packet implements document conflict resolution only. It is unadopted CACHE, with no actual worktree, shared ref, index, source/module/guard, owner11 proposal or canonical coordination document edit. No runtime, tests, Mypy, review, source0, qualification, phase, merge, release or deployment result is granted. The parent applies the authorized actual ordinary merge and authors its current claim/result.
