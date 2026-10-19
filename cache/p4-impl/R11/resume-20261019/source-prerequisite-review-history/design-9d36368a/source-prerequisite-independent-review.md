# Source prerequisite independent review

Recommend adopting a97e0dd4 / 0fe8d197 for the exact two-source prerequisite. All13 pins match and currentclock has67 qualified functions. No design blocker; source and runtime are not yet reviewed.

The two probes can safely reuse the existing start/source/finish sequence and return its sample. They must never call mutating measure_once then rollback. Preserve source exceptions/cancellation and exact clockread/RTT/step/quantization rules. The operation itself does not install; unrelated external/source callback writes are not undone or isolated.

The four repository observations can use the exact existing publicationLock solely to capture_root. Request/hash/book validation stays before it; lookups/full-content comparison/model/graph copies stay afterrelease. Current finalCAS contains no recursive reader/capture call and must remain unchanged. A later publication may occur while a detached result is built; that result describes the captured historical root.

Meaningful new tests should use the actualLock plus Event handshakes, bounded/cleaned threads and genuine reentrant copies outside thelock. Avoid fake-lock or timing-only evidence. Preserve real commit/duplicate/minimalreduction/stale-race behavior without weakening economicfixtures orlimits.

This closes neither actualsourceowner/currentness nor completeENTRY integration. ClockSync/adapter/admin writers, authoritative clock leaf, corrected qualityUTC, common virtualledger, completecollector/preludes/69clauses remain absent. No product/test/Docker/Git/router/source mutation was performed.
