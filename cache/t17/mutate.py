"""Scratch: apply one mutation by hand-written text replacement, run the named tests, revert.

Usage: python mutate.py <id>   (ids are in MUTATIONS). Prints the id, the edit and the failing test ids.
"""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
PY = str(ROOT / ".venv/Scripts/python.exe")
CTL = "src/trader/admin/ctl/"

# id: (file, old, new, tests)
MUTATIONS = {
    "W1": (
        CTL + "market_observe.py",
        "            code = exit_code_for(report)\n",
        "            code = EXIT_NOT_RUN if interrupted else exit_code_for(report)\n",
        ["tests/unit/ctl/test_market_watch.py"],
        "import-fix:from trader.admin.ctl.exit_codes import EXIT_UNVERIFIED, exit_code_for|from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_UNVERIFIED, exit_code_for",
    ),
    "W2": (
        CTL + "market_observe.py",
        "        task.uncancel()\n",
        "        pass\n",
        ["tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W3": (
        CTL + "market_observe.py",
        "    while next_block < deadline:\n",
        "    while next_block <= deadline:\n",
        ["tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W4": (
        CTL + "market_observe.py",
        "    step = arguments.interval_s * NS_PER_S\n",
        "    step = NS_PER_S\n",
        ["tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W5": (
        CTL + "market_observe.py",
        "    ranked.sort(key=lambda item: (-item.state.rank, item.symbol))\n",
        "    ranked.sort(key=lambda item: (item.state.rank, item.symbol))\n",
        ["tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W6": (
        CTL + "market_observe.py",
        "        gate_open=verdict_of_all.allows_entries,\n",
        "        gate_open=not verdict_of_all.allows_entries,\n",
        ["tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W7": (
        CTL + "market_observe.py",
        "        if verdict.excluded:\n            excluded += 1\n            continue\n",
        "        if verdict.excluded:\n            excluded += 1\n",
        ["tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W8": (
        CTL + "market_render_observe.py",
        "    lines = wrapped(head, indent=\"\", hanging=BLOCK_INDENT)\n",
        "    lines = wrapped(\"X\" + head, indent=\"\", hanging=BLOCK_INDENT)\n",
        ["tests/unit/ctl/test_market_render_observe.py", "tests/unit/ctl/test_market_watch.py"],
        None,
    ),
    "W8b": (
        CTL + "market_render_observe.py",
        "    lines = wrapped(head, indent=\"\", hanging=BLOCK_INDENT)\n",
        "    lines = wrapped(chr(13) + head, indent=\"\", hanging=BLOCK_INDENT)\n",
        ["tests/unit/ctl/test_market_render_observe.py"],
        None,
    ),
    "W9": (
        CTL + "market_render_observe.py",
        "    seconds = sample.elapsed_s - (0.0 if previous is None else previous.elapsed_s)\n",
        "    seconds = sample.elapsed_s\n",
        ["tests/unit/ctl/test_market_render_observe.py"],
        None,
    ),
    "W10": (
        CTL + "market_render_observe.py",
        "        if item.phase is not LinkPhase.LIVE:\n",
        "        if False:\n",
        ["tests/unit/ctl/test_market_render_observe.py"],
        None,
    ),
    "B1": (
        CTL + "market.py",
        "        async with wiring.runtime(ctx.clock, coinm_host=arguments.host) as runtime:\n",
        "        async with wiring.runtime(ctx.clock, coinm_host=None) as runtime:\n",
        ["tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "B2": (
        CTL + "market.py",
        "    if arguments.host is not None:\n        config = config.with_coinm_host(arguments.host)\n",
        "    if arguments.host is not None:\n        pass\n",
        ["tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "B3": (
        "src/trader_domain/order_book.py",
        "    if delta.first_id <= snapshot_id <= delta.last_id:\n        return JoinRule.STRADDLE\n    if delta.prev_id == snapshot_id:\n        return JoinRule.SUCCESSOR\n",
        "    if delta.first_id <= snapshot_id <= delta.last_id:\n        return JoinRule.SUCCESSOR\n    if delta.prev_id == snapshot_id:\n        return JoinRule.STRADDLE\n",
        ["tests/unit/domain/test_order_book_join.py", "tests/unit/ctl/test_market_book.py", "tests/unit/marketdata/test_book_join_health.py"],
        None,
    ),
    "B4": (
        "src/trader_domain/order_book.py",
        "        dropped = buffered - len(remaining)\n",
        "        dropped = 0\n",
        ["tests/unit/domain/test_order_book_join.py", "tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "B5": (
        "src/trader_domain/order_book.py",
        "            self._state = BookState.SYNCED\n            self._note_seeded_join(delta, rule, SyncOutcome.SYNCED)\n",
        "            self._state = BookState.SYNCED\n",
        ["tests/unit/domain/test_order_book_join.py", "tests/unit/marketdata/test_book_join_health.py"],
        None,
    ),
    "B6": (
        "src/trader/marketdata/book_sync.py",
        "                        join=None if book is None else book.last_join,\n",
        "                        join=None,\n",
        ["tests/unit/marketdata/test_book_join_health.py", "tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "B7": (
        CTL + "market_observe.py",
        "        if observation.watch.watched:\n            deadline",
        "        if True:\n            deadline",
        ["tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "B8": (
        CTL + "market_render_observe.py",
        "    mark = \"\" if band.complete else \" (at least)\"\n",
        "    mark = \"\"\n",
        ["tests/unit/ctl/test_market_render_observe.py", "tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "B9": (
        CTL + "market_render_observe.py",
        "    bids, asks = view.bids[:levels], view.asks[:levels]\n",
        "    bids, asks = view.bids, view.asks\n",
        ["tests/unit/ctl/test_market_render_observe.py", "tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "C1": (
        CTL + "market_checks.py",
        "    future = facts.future_bars\n",
        "    future = ()\n",
        ["tests/unit/ctl/test_market_checks.py", "tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "C1b": (
        CTL + "market_render_history.py",
        "        if page.forming_dropped\n        else \"the answer held no forming bar; every bar shown is closed\",\n",
        "        if not page.forming_dropped\n        else \"the answer held no forming bar; every bar shown is closed\",\n",
        ["tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "C2": (
        CTL + "market_history.py",
        "        gaps=find_gaps(candles, arguments.timeframe) if candles else (),\n",
        "        gaps=(),\n",
        ["tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "C3": (
        CTL + "market_history.py",
        "        if candles_differ(candle, other, tick_size=tick_size, volume_tolerance=tolerance):\n",
        "        if False:\n",
        ["tests/unit/ctl/test_market_candles.py", "tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "C4": (
        CTL + "market_history.py",
        "        if candle.source is not CandleSource.REST\n",
        "        if True\n",
        ["tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "C5": (
        CTL + "market_history.py",
        "            arguments.timeframe.value,\n            arguments.limit,\n            None,\n",
        "            arguments.timeframe.value,\n            arguments.limit + 1,\n            None,\n",
        ["tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "C7": (
        CTL + "market_history.py",
        "    notice = limit_notice_lines(\n        sentences,",
        "    notice = [] and limit_notice_lines(\n        sentences,",
        ["tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "C8": (
        CTL + "market_checks.py",
        "            else unknown(f\"the read gave no answer: {read.failure}\")\n",
        "            else passed(f\"the read gave no answer: {read.failure}\")\n",
        ["tests/unit/ctl/test_market_checks.py", "tests/unit/ctl/test_market_candles.py"],
        None,
    ),
    "S1": (
        CTL + "market_history.py",
        "    runnable = arguments.run and not failures and len(facts.plans) == 1\n",
        "    runnable = not failures and len(facts.plans) == 1\n",
        ["tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "S2": (
        CTL + "market_history.py",
        "    bootstrap = HistoryBootstrap(runtime.rest, store, runtime.clock, runtime.waiter, history)\n",
        "    bootstrap = HistoryBootstrap(\n        runtime.rest, store, runtime.clock, runtime.waiter,\n        history.model_copy(update={\"weight_per_min\": 2400}),\n    )\n",
        ["tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "S4": (
        CTL + "market_checks.py",
        "        findings = [unknown(\"the run was stopped early: \" + _stop_sentence(report))]\n",
        "        findings = [passed()]\n",
        ["tests/unit/ctl/test_market_checks.py", "tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "S5": (
        CTL + "market_history.py",
        "    if arguments.scope is not None:\n        scopes: tuple[HistoryScope, ...] = (arguments.scope,)\n",
        "    if False:\n        scopes: tuple[HistoryScope, ...] = ALL_SCOPES\n",
        ["tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "S6": (
        CTL + "market_history.py",
        "return tuple(frame for frame in SCOPE_TIMEFRAMES[scope] if not chosen or frame in set(chosen))",
        "return tuple(frame for frame in SCOPE_TIMEFRAMES[scope])",
        ["tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "S7": (
        CTL + "market_checks.py",
        "    elif cross.only_stored:\n",
        "    elif False:\n",
        ["tests/unit/ctl/test_market_checks.py"],
        None,
    ),
    "S8": (
        CTL + "market_history.py",
        "                for gap in coverage.gaps\n",
        "                for gap in ()\n",
        ["tests/unit/ctl/test_market_bootstrap.py"],
        None,
    ),
    "S10": (
        CTL + "market_checks.py",
        "    elif report.peak_weight_per_min > facts.weight_per_min:\n",
        "    elif report.peak_weight_per_min >= facts.weight_per_min:\n",
        ["tests/unit/ctl/test_market_checks.py"],
        None,
    ),
    "A1": (
        CTL + "market_args.py",
        "    if FLAG_SECONDS in values and not verify:\n        raise MarketUsageError\n",
        "    if False:\n        raise MarketUsageError\n",
        ["tests/unit/ctl/test_market_args_diagnostics.py"],
        None,
    ),
    "A2": (
        CTL + "market_args.py",
        "MAX_CANDLE_LIMIT: Final = PAGE_LIMIT\n",
        "MAX_CANDLE_LIMIT: Final = PAGE_LIMIT + 1\n",
        ["tests/unit/ctl/test_market_args_diagnostics.py"],
        None,
    ),
    "P1": (
        CTL + "market_plan.py",
        "    own = int(own_reads)\n",
        "    own = 1\n",
        ["tests/unit/ctl/test_market_plan_diagnostics.py"],
        None,
    ),
    "R1": (
        "src/trader/sys/marketcheck/runner.py",
        "        else:\n            restore_watch(hub, self._original)\n",
        "        else:\n            pass\n",
        ["tests/unit/marketcheck/test_runner_observation.py"],
        None,
    ),
    "R1b": (
        "src/trader/sys/marketcheck/runner.py",
        "        except BaseException:\n            await self._leave()\n            raise\n",
        "        except BaseException:\n            raise\n",
        ["tests/unit/marketcheck/test_runner_observation.py"],
        None,
    ),
    "R2": (
        "src/trader/sys/marketcheck/runner.py",
        "        server_time=RestRead(failure=sentence),\n        usdm_book=RestRead(failure=sentence),\n        coinm_book=RestRead(failure=sentence),\n",
        "        server_time=RestRead(failure=sentence, attempted=False),\n        usdm_book=RestRead(failure=sentence, attempted=False),\n        coinm_book=RestRead(failure=sentence, attempted=False),\n",
        ["tests/unit/marketcheck/test_runner_observation.py", "tests/unit/ctl/test_market_book.py"],
        None,
    ),
    "X1": (
        CTL + "market_wiring.py",
        "        values = {**self.settings.model_dump(), \"coinm_host\": host}\n",
        "        values = {**self.settings.model_dump()}\n",
        ["tests/unit/ctl/test_market_real_wiring.py", "tests/unit/ctl/test_market_plan_diagnostics.py"],
        None,
    ),
    "T1": (
        "src/trader/marketdata/candle_store.py",
        "MAX_TRACKED_SYMBOLS: Final = 1_000\n",
        "MAX_TRACKED_SYMBOLS: Final = 200\n",
        ["tests/unit/marketdata/test_candle_store_stream.py"],
        None,
    ),
}


def main() -> None:
    ident = sys.argv[1]
    file, old, new, tests, extra = MUTATIONS[ident]
    path = ROOT / file
    original = path.read_bytes()
    text = original.decode("utf-8")
    if text.count(old) != 1:
        print(f"{ident}: pattern found {text.count(old)} times in {file}")
        return
    mutated = text.replace(old, new.replace("{CR}", chr(13)), 1)
    if extra and extra.startswith("import-fix:"):
        a, b = extra[len("import-fix:") :].split("|")
        assert a in mutated, a
        mutated = mutated.replace(a, b, 1)
    path.write_bytes(mutated.encode("utf-8"))
    try:
        result = subprocess.run(
            [PY, "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "-x", "--no-header", "-rf"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={k: v for k, v in __import__("os").environ.items() if k != "PYTHONUTF8"},
            timeout=900,
            check=False,
        )
    finally:
        path.write_bytes(original)
    lines = [line for line in result.stdout.splitlines() if line.startswith("FAILED") or line.startswith("ERROR")]
    verdict = "KILLED" if result.returncode != 0 else "SURVIVED"
    print(f"{ident}: {verdict} :: {file}")
    for line in lines[:3]:
        print("    ", line[:200])
    if result.returncode != 0 and not lines:
        print(result.stdout[-600:])


if __name__ == "__main__":
    main()
