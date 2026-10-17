"""Apply one hand-written mutation, run the named tests, restore the file, print the failing ids."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PY = ROOT / ".venv" / "Scripts" / "python.exe"

MUTATIONS = [
    (
        "M1 Vault built for market (WindowsVault() called before the market route)",
        "src/trader/admin/ctl/entry.py",
        "    arguments = list(sys.argv[1:] if argv is None else argv)\n    if arguments[:1] == [market.GROUP]:\n        return _main_market(arguments)\n    vault = WindowsVault()\n",
        "    arguments = list(sys.argv[1:] if argv is None else argv)\n    vault = WindowsVault()\n    if arguments[:1] == [market.GROUP]:\n        return _main_market(arguments)\n",
        ["tests/unit/ctl/test_market_entry.py"],
    ),
    (
        "M2a plan line printed after the first request (check)",
        "src/trader/admin/ctl/market.py",
        "    # Before the first request: what this run will ask of the exchange.\n    for line in finish(plan.lines()):\n        ctx.out.line(line)\n    watch = CheckPlan(symbols=arguments.symbols, families=arguments.families)\n",
        "    watch = CheckPlan(symbols=arguments.symbols, families=arguments.families)\n",
        ["tests/unit/ctl/test_market_commands.py"],
        "REINSERT_CHECK",
    ),
    (
        "M2b plan line printed after the first request (universe)",
        "src/trader/admin/ctl/market.py",
        "def _universe(ctx: MarketContext, wiring: MarketWiring, arguments: UniverseArguments) -> int:\n    for line in finish(market_plan.universe_plan().lines()):\n        ctx.out.line(line)\n\n    async def go() -> int:\n        async with wiring.runtime(ctx.clock) as runtime:\n            run = await collect_universe_facts(runtime, ctx.clock)\n",
        "def _universe(ctx: MarketContext, wiring: MarketWiring, arguments: UniverseArguments) -> int:\n    async def go() -> int:\n        async with wiring.runtime(ctx.clock) as runtime:\n            run = await collect_universe_facts(runtime, ctx.clock)\n            for line in finish(market_plan.universe_plan().lines()):\n                ctx.out.line(line)\n",
        ["tests/unit/ctl/test_market_commands.py", "tests/unit/ctl/test_market_entry.py"],
    ),
    (
        "M3 UNKNOWN mapped to exit 0 (check)",
        "src/trader/admin/ctl/market.py",
        "        for line in check_report_lines(facts, report, show_all=arguments.show_all):\n            ctx.out.line(line)\n        return exit_code_for(report)\n",
        "        for line in check_report_lines(facts, report, show_all=arguments.show_all):\n            ctx.out.line(line)\n        return EXIT_CHECK_FAILED if report.failed else 0\n",
        ["tests/unit/ctl/test_market_commands.py"],
        "IMPORT:EXIT_CHECK_FAILED",
    ),
    (
        "M3b UNKNOWN mapped to exit 0 (universe)",
        "src/trader/admin/ctl/market.py",
        "            run.facts,\n            report,\n            families=arguments.families,\n            failures=run.failures,\n            limited=run.limited,\n        ):\n            ctx.out.line(line)\n        return exit_code_for(report)\n",
        "            run.facts,\n            report,\n            families=arguments.families,\n            failures=run.failures,\n            limited=run.limited,\n        ):\n            ctx.out.line(line)\n        return EXIT_CHECK_FAILED if report.failed else 0\n",
        ["tests/unit/ctl/test_market_commands.py"],
        "IMPORT:EXIT_CHECK_FAILED",
    ),
    (
        "M4a non-ASCII leaking (check report not made safe)",
        "src/trader/admin/ctl/market_render.py",
        "    lines += hold_off_lines(facts)\n    lines += verdict_block(report)\n    return finish(lines)\n",
        "    lines += hold_off_lines(facts)\n    lines += verdict_block(report)\n    return lines\n",
        ["tests/unit/ctl"],
    ),
    (
        "M4b non-ASCII leaking (names not escaped before wrapping)",
        "src/trader/admin/ctl/market_render.py",
        "    text = \", \".join(safe_text(name) for name in names[:limit])",
        "    text = \", \".join(names[:limit])",
        ["tests/unit/ctl"],
    ),
    (
        "M5 wss literal repeated outside market_real_wiring.py",
        "src/trader/admin/ctl/market_plan.py",
        'SCHEDULE_REFRESH_S: Final = 30 * 60\n',
        'SCHEDULE_REFRESH_S: Final = 30 * 60\nSTREAM_HOST: Final = "wss://fstream.binance.com"\n',
        ["tests/unit/ctl/test_market_scope.py", "tests/architecture/test_tripwires.py"],
    ),
    (
        "M6 a 429 on the listing does not stop the rest (reader replaced)",
        "src/trader/admin/ctl/market.py",
        "    reader = RestReader()\n    rest = runtime.rest\n    listings",
        "    reader = _NeverLimited()\n    rest = runtime.rest\n    listings",
        ["tests/unit/ctl/test_market_commands.py"],
        "PATCH:NEVER_LIMITED",
    ),
    (
        "M7 --symbols together with --families accepted",
        "src/trader/admin/ctl/market.py",
        "    if FLAG_SYMBOLS in values and FLAG_FAMILIES in values:\n        raise MarketUsageError\n",
        "",
        ["tests/unit/ctl/test_market_args.py", "tests/unit/ctl/test_market_commands.py"],
    ),
    (
        "M8 the hub is not stopped when the runtime block ends",
        "src/trader/admin/ctl/market_real_wiring.py",
        "            try:\n                await hub.stop()\n            finally:\n                try:\n                    await streams.aclose()\n",
        "            try:\n                pass\n            finally:\n                try:\n                    await streams.aclose()\n",
        ["tests/unit/ctl/test_market_loopback_hub.py", "tests/unit/ctl/test_market_real_wiring.py"],
    ),
    (
        "M9 the waiter returns at once (no sleep)",
        "src/trader/admin/ctl/market_real_wiring.py",
        "            await asyncio.sleep(max(0, remaining_ns) / NS_PER_S)\n            if self._clock.monotonic_ns() >= deadline_mono_ns:\n                return\n",
        "            await asyncio.sleep(0)\n            return\n",
        ["tests/unit/ctl/test_market_real_wiring.py"],
    ),
    (
        "M10 the rate sink reports to a budget of its own, not the shared pool",
        "src/trader/admin/ctl/market_real_wiring.py",
        "                rate_sink=BudgetRateSink(pool),\n",
        "                rate_sink=BudgetRateSink(default_budgets(self._read, clock)[HostKind.FUTURES]),\n",
        ["tests/unit/ctl/test_market_real_wiring.py"],
    ),
    (
        "M11 the production hub enables plaintext loopback",
        "src/trader/admin/ctl/market_real_wiring.py",
        "        allow_plaintext_loopback: bool = False,\n    ) -> None:\n        \"\"\"Keep the numbers and the hosts.",
        "        allow_plaintext_loopback: bool = True,\n    ) -> None:\n        \"\"\"Keep the numbers and the hosts.",
        ["tests/unit/ctl/test_market_real_wiring.py"],
    ),
    (
        "M12 the spot host is allowed to the market group",
        "src/trader/admin/ctl/market_real_wiring.py",
        "        spot_origin=None,\n        coin_m_origin=PRODUCTION_COIN_M_ORIGIN,\n",
        "        spot_origin=PRODUCTION_FUTURES_ORIGIN,\n        coin_m_origin=PRODUCTION_COIN_M_ORIGIN,\n",
        ["tests/unit/ctl/test_market_real_wiring.py"],
    ),
    (
        "M13 the wait notice is never printed",
        "src/trader/admin/ctl/market_render.py",
        "    if not (banned or throttled or skipped):\n        return []\n",
        "    return []\n",
        ["tests/unit/ctl"],
    ),
    (
        "M14 the table has no row limit",
        "src/trader/admin/ctl/market_render.py",
        "    shown = chosen if show_all else chosen[:MAX_ROWS]\n    lines = [head]\n",
        "    shown = chosen\n    lines = [head]\n",
        ["tests/unit/ctl/test_market_render.py"],
    ),
    (
        "M15 Ctrl+C is treated like a crash with a traceback (KeyboardInterrupt not caught)",
        "src/trader/admin/ctl/market.py",
        "    except KeyboardInterrupt:\n        return _not_run(ctx, \"interrupted; nothing was changed\")\n",
        "",
        ["tests/unit/ctl/test_market_commands.py"],
    ),
]


def run(selection: list[str]) -> None:
    for entry in MUTATIONS:
        label, path, old, new, tests = entry[:5]
        extra = entry[5] if len(entry) > 5 else ""
        if selection and label.split()[0] not in selection:
            continue
        target = ROOT / path
        original = target.read_text(encoding="utf-8")
        if original.count(old) != 1:
            print(f"{label}: PATTERN NOT FOUND ({original.count(old)})")
            continue
        mutated = original.replace(old, new)
        if extra == "REINSERT_CHECK":
            mutated = mutated.replace(
                "    async def go() -> int:\n        async with wiring.runtime(ctx.clock) as runtime:\n            facts = await collect_market_facts(runtime, watch, arguments.seconds)\n",
                "    async def go() -> int:\n        async with wiring.runtime(ctx.clock) as runtime:\n            facts = await collect_market_facts(runtime, watch, arguments.seconds)\n            for line in finish(plan.lines()):\n                ctx.out.line(line)\n",
            )
        if extra == "IMPORT:EXIT_CHECK_FAILED":
            mutated = mutated.replace(
                "from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_USAGE, exit_code_for",
                "from trader.admin.ctl.exit_codes import (\n    EXIT_CHECK_FAILED,\n    EXIT_NOT_RUN,\n    EXIT_USAGE,\n    exit_code_for,\n)",
            )
        if extra == "PATCH:NEVER_LIMITED":
            mutated = mutated.replace(
                "GROUP: Final = \"market\"",
                "class _NeverLimited(RestReader):\n    @property\n    def limited(self) -> bool:\n        return False\n\n    async def read(self, call):  # type: ignore[no-untyped-def]\n        self._limited = False\n        return await super().read(call)\n\n\nGROUP: Final = \"market\"",
            )
        target.write_text(mutated, encoding="utf-8", newline="\n")
        try:
            result = subprocess.run(
                [str(PY), "-m", "pytest", *tests, "-q", "-x", "--no-header", "-p", "no:cacheprovider"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=900,
                check=False,
            )
        finally:
            target.write_text(original, encoding="utf-8", newline="\n")
        failed = re.findall(r"^FAILED (\S+)", result.stdout, re.MULTILINE)
        errors = re.findall(r"^ERROR (\S+)", result.stdout, re.MULTILINE)
        status = "KILLED" if (failed or errors or result.returncode != 0) else "SURVIVED"
        print(f"{label}: {status} {(failed or errors)[:1]}")
        if status == "SURVIVED":
            print(result.stdout[-600:])


run(sys.argv[1:])
