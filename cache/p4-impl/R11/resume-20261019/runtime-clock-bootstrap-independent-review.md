# Independent finite runtime-clock API v2 review

Closed without a design blocker at 2026-10-20T00:16:45.583820+00:00, against JSONb3ffb7a1 and MDaa6cae26. All21 referenced pins were independently verified. This is design clearance only for NEW `trader_domain/clock_service.py`, NEW `trader/admin/ctl/clock_service.py` and NEW `tests/unit/ctl/test_clock_service.py`; no old runtime hook changes or code authorization by this reviewer.

The layer split is coherent. L0 contains core-free enums, strict copied report and protocols; admin constructs the actual repository/controller/provider graph and maps app results to INSTALLED/STALE. Raw unsigned time fetch does not need exchange_now, permitting fixed once-binding before exposure. Required native settings/state/borrowed ports are the only inputs; caller controller/history/metered-wrapper donation is excluded.

Strict original settings/policy/native checks must precede normalization/default repair, with exact HostKind keys before the old budget helper and preserved actual shared budget objects. Source BINANCE/controller identity is checked from the actual constructed graph. New explicit signed-client factory creates a separate signer-equipped client using the same owner callback/transport/budgets; no raw-client mutation, Vault lookup, time read or signing on construction.

Borrowed transport remains caller-owned on sync constructor failure; no phantom asynchronous cleanup or bundle close is introduced. Service owns only later per-calibration sessions. The actual old _TimeProbe and RestTimeSource/MeteredRest behavior is reused. Successful parsed sync time is metered before later clock rejection/stale, while calibration stays outside quality RTT. Later outer shutdown and existing adapter.close sharing remain separate claims.

Every measurement entry must reject inherited-child or same-task nested work before waiting its lease. Set the private active-operation marker immediately after lease acquisition and before callback-capable setup, including refresh_once; this is an implementation watch for the specified reentry contract. Invalidate/read remain independent. Cancellation/close errors cannot roll back completed root installs or fabricate a returned success report.

Root explicitly resolved the new enum tie: actual stale=>OWNER_CHANGED even on the last attempt; abort_round=>SOURCE_ABORT before coincident failure limit/count exhaustion; otherwise existing streak MAX=>FAILURE_LIMIT; COMPLETE only ordinary exhaustion. No catchall/extra attempt. Rejected probes retain, rather than reset, the physical-failure streak.

Read order, extra UTC read, market combined floor, Hub split-floor and signing native-uncertainty arithmetic remain distinct and unchanged. The actual -1ns measurement example is valid. No signing health or host-UTC diagnostic fallback is upgraded into ENTRY evidence.

The current175/171 owned-controller component remains separately closed. Actual runtime writer migration, complete temporal/source ownership, scheduler, shutdown, governing ENTRY and full R11 remain unfinished. No product imports, tests, network/Docker/Git/sync/router/source/docs/memory edits occurred for this review; only this cache pair was written.
