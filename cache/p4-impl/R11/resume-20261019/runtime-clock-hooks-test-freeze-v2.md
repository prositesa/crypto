# Exact sixteen-file test freeze v2 — virtual timing correction

The immutable first6fe44929 freeze and all16exact files remain recoverable. Only test_clock_sync.py changes here;15other claimed tests, frozen af664 clock-service test and all11 source files remain byte-exact. JSON.files contains all16new hashes for external verification, with updated clock-test baseline/first/timing-only diffs.

Root's pre-runtime source read identified that drive always advances its full supplied interval even when its task ends early. New zero-RTT cases now use drive(...,0); the long measured source advances exactly7s. Actual call timestamps prove deadline−1ns makes no call and deadline makes the single retry or all3full-round calls. The mixed completion is explicitly later than its preserved previous successstamp. Repeated caps prove literal call-start gaps5/10/20/40/60 and recovery after60, without accumulating0.1s drift.

This was a source-read fixture finding, not an executed runtime failure. The original6fe/raw84ad static evidence remains historical. Actual final Ruff/check, format/check and ordinary strict mypy --no-incremental all16 pass on the v2bytes. No pytest/product import/network/router execution occurred. Root/peer final read and first composed runtime remain pending; no fullR11/currentENTRY/source-authority/durability claim follows.
