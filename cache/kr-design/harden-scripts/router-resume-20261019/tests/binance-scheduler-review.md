# Binance ready-queue scheduler review

2026-10-19, read-only observations while production source99 remains frozen for native Kraken proof. Source helper owns any isolated Binance16 candidate. Existing new-PID Binance >20ms observations remain failures; no threshold or flag rule changes are proposed here.

The source99 yield after64 delivered frames prevents unlimited ready-queue starvation. It does not promise a20ms wall-time wakeup bound for a sleeping observer. Local Python3.14 `Lib/asyncio/base_events.py` lines2024-2040 promotes due timers after callbacks already in the ready queue and then freezes that iteration's callback count. `tasks.py` lines342-343 reschedules a bare yield (`sleep(0)`) via `call_soon`. The timer callback itself schedules the sleeping task's continuation for a subsequent loop iteration. Thus a producer already ready can run multiple batches before the sleeping lag task resumes, even though ready callbacks receive regular progress. This is a demonstrated scheduler mechanism, not proof of the router's actual receive-queue occupancy or the sole cause of the live failures.

At the retained observed Binance rates of roughly46k-67k frames per10s and measured CPU fractions near0.48-0.628, a64-frame count budget can still span meaningful milliseconds; the actual per-frame distribution and concurrent task work matter. A Binance-only16-frame budget is a reasonable isolated candidate. Keep other venues' reviewed64 behavior and every count/semantic/stop/error path intact. Any claim of improvement needs measured paced native replay and a fresh full live interval, not only a changed constant.

Focused controls recommended to the source helper:

- Genuine ready frames, controls, decode-failure and handler-error continue paths all increment before branching; enforce <=16 delivered frames between progress callbacks for Binance, <=64 for others, plus exact receive/semantic/output counts and prompt stop.
- Bypass-yield and wrong64-for-Binance mutations must fail the16 bound. Preserve other-venue64 tests to prevent accidentally changing all venues.
- A ready `call_soon` heartbeat alone does not model a newly due timer. A deterministic isolated loop with virtual monotonic time advanced by fixed units on each immediate receive can run a real `asyncio.sleep` observer and bound frame count until its continuation runs. This can demonstrate the extra timer/task scheduling turns without relying on a fragile real-time assertion; the wrong64 candidate should fail the16-specific bound.
- An actual Sink/DayFile eager-ready diagnostic should retain cold setup, all frames, all production/terminal lag samples, maxima and CPU. Its measured result is a diagnostic, not native120s or24h acceptance.

No production/source edits or router load were introduced for this review.
