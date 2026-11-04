Admin reads currently cannot return Store-backed LIVE fills. Add a bounded, stably ordered fills projection with the existing native writer and verified journal chain, and expose it through StoreAdminReads without permitting writes. Invalid requests, stale or untrusted materialization, and absent owners remain unavailable.

The current dependency package passed 713 affected tests on each of native x86 and the router; static checks passed. The exact factory and SI5 prerequisites are merged. The authoritative full gate and final independent review are in progress, so this PR remains draft. The final current-main change is 330 source/test lines before coordination.

Full E17 engine composition and phase acceptance remain tracked separately.
