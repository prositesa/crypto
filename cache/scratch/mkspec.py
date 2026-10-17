import json, pathlib
D = "tests/unit/marketdata/"
ALL = [D + n for n in ("test_reconcile.py", "test_publisher.py", "test_clock_sync.py", "test_refresh.py",
       "test_restmeter.py", "test_events.py", "test_session.py", "test_hub_startup.py",
       "test_hub_verdicts.py", "test_hub_api.py")]
M = "src/trader/marketdata/"
spec = []
def add(label, f, old, new, tests=None, timeout=240):
    spec.append(dict(label=label, rel=M + f, old=old, new=new, tests=tests or ALL, timeout=timeout))

add("M01 QUIET without proof (publisher invents a matching proof)", "publisher.py",
    "proofs=self._proofs(symbol),",
    "proofs=(RestProof(verified_at_mono_ns=context.now, rest_update_id=local_update_id(snapshot) or 0, top_matches=True),),")
add("M02 proof never expires (ledger keeps rows)", "reconcile.py",
    "while rows and rows[0].verified_at_mono_ns < horizon:", "while rows and rows[0].verified_at_mono_ns < horizon - 10**18:")
add("M03 compare without throttle grace", "reconcile.py",
    "(now + grace + FOLLOW_UP_SLACK_NS, self._sequence, _Followup(symbol, now)),",
    "(now, self._sequence, _Followup(symbol, now)),")
add("M04 REST failure treated as proof", "reconcile.py",
    "            self._note_failure(venue, error)\n            return False",
    "            self._note_failure(venue, error)\n            self._last_success[venue] = self._clock.monotonic_ns()\n            return False")
add("M05 mark fallback never started", "session.py",
    '            SessionJob("marks", _plain(self._fallback.run)),\n', "")
add("M06 offset refresh removed", "clock_sync.py",
    "            await self._measure_if_due(now_mono_ns)", "            pass")
add("M07 publisher stores excluded symbols", "publisher.py",
    "            if final.excluded:\n                excluded += 1\n            else:\n                stored[record.symbol] = final",
    "            if False:\n                excluded += 1\n            else:\n                stored[record.symbol] = final")
add("M08 shutdown leaves the connections open", "session.py",
    "            await self._supervisor.stop()\n        finally:", "            pass\n        finally:")
add("M09 hysteresis bypass removed", "publisher.py",
    "if raw.state.rank > DataState.QUIET.rank and not raw.enter_hold_ms:", "if False:")
add("M10 nothing-proven mapping removed", "publisher.py",
    "return _nothing_proven(provisional) or evaluate_breadth(provisional, self._policy)",
    "return evaluate_breadth(provisional, self._policy)")
add("M11 streaming starts before both listings", "session.py",
    "if all(held) or (any(held) and patient):", "if any(held):")
add("M12 stop order: tasks before connections", "session.py",
    "                await stop.wait()\n                await self._close_streams()\n                for task in self._children:\n                    task.cancel()",
    "                await stop.wait()\n                for task in self._children:\n                    task.cancel()")
add("M13 follow-up judges superseded rows", "reconcile.py",
    "                or row.verified_at_mono_ns != item.verified_at_mono_ns", "                or False")
add("M14 resume tracker never clears", "publisher.py",
    "if since is not None and repaired_since(since):", "if since is not None and False:")
add("M15 job restart without a pause", "session.py",
    "RESTART_DELAY_NS: Final = 5 * NS_PER_S", "RESTART_DELAY_NS: Final = NS_PER_S // 1000")
add("M16 recovery cap removed", "reconcile.py",
    "if len(times) >= self._settings.max_recoveries_per_hour:", "if False:")
add("M17 depth limit check removed", "session.py",
    "if limit not in DEPTH_SNAPSHOT_LIMITS:", "if False:")
add("M18 metered rest times the large listing too", "restmeter.py",
    '        """``exchangeInfo`` of one host (large: not timed)."""\n        return await self._inner.fetch_listing(venue)',
    '        """``exchangeInfo`` of one host (large: not timed)."""\n        began = self._clock.monotonic_ns()\n        listing = await self._inner.fetch_listing(venue)\n        self._note(host_name(venue), began)\n        return listing')
add("M19 invalidate_all does not reset the reconciler", "session.py",
    "        self._reconciler.reset()\n        self._clock_sync.invalidate()", "        self._clock_sync.invalidate()")
add("M20 auto-watch continues after the owner chose (watch)", "session.py",
    "        self._auto_watch = False\n        result = self._tracker.watch(symbols)", "        result = self._tracker.watch(symbols)")
add("M21 publisher runs ten times a second", "session.py",
    "await self._waiter.wait_until(started + PUBLISH_PERIOD_NS)", "await self._waiter.wait_until(started + PUBLISH_PERIOD_NS // 10)")
add("M22 verdicts are not stored", "publisher.py",
    "        self._store.publish_verdicts(stored, verdict)\n", "")
add("M23 REST ahead is not a gap", "reconcile.py",
    "        elif standing.top_ahead:\n            self._counters.gaps += 1", "        elif False:\n            self._counters.gaps += 1")
add("M24 same id different top is not a desync", "reconcile.py",
    "top_matches=not standing_of(snapshot, book, row.top).mismatch,", "top_matches=True,")
add("M25 429/418 do not hold the pool back", "reconcile.py",
    "        if fault in _POOL_FAULTS:\n            banned", "        if False:\n            banned")
add("M26 mark fallback polls every second", "refresh.py",
    "FALLBACK_PERIOD_NS: Final = 10 * NS_PER_S", "FALLBACK_PERIOD_NS: Final = NS_PER_S")
add("M27 mark fallback polls while the heartbeat is alive", "refresh.py",
    "        if self._alive():\n            self._dead_since = None\n            return", "        if False:\n            self._dead_since = None\n            return")
add("M28 removed symbols are not forgotten by the reconciler", "session.py",
    "            self._reconciler.forget(applied.removed)\n", "")
add("M29 subscription limit removed", "events.py",
    "MAX_SUBSCRIPTIONS: Final = 64", "MAX_SUBSCRIPTIONS: Final = 10**9")
add("M30 clock round not aborted on throttle", "clock_sync.py",
    "abort_round=error.fault in _ABORTING_FAULTS,", "abort_round=False,")
pathlib.Path(".cache/scratch/spec.json").write_text(json.dumps(spec), encoding="utf-8")
print(len(spec))
