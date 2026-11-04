Read bounded LIVE fills through the existing Core Store writer. The fixed repository query returns a coherent timestamped projection, validates its public fields, and preserves UNAVAILABLE for unsupported books or missing producers. No execution or authorization port is created.

Validation on frozen source 9a4121db:

- Full Linux x86 gate: A 46,243 passed; B 46,243 passed. Each retained the existing router-only latency skip; tools, 32 import contracts, source/archive/image checks passed.
- Affected native checks: 713 passed on x86 and 713 on the router test container, with exact source pack, job and cleanup verified.
- Final current-main integration changes procedural coordination only; independent final review and exact head verification are recorded before merge.

The earlier journal-reservation setup failure and its nonreproduction remain preserved; these current-source passes do not relabel that result. This PR completes the fills read component. Full E17 and Phase 5 acceptance remain open.
