"""Throwaway mutation check for the ctl and preflight packages (runs on a COPY of the tree).

Usage: python .cache/mutate_ctl.py  -> prints one line per mutation: KILLED or SURVIVED.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".cache" / "mut-ctl"
PY = ROOT / ".venv" / "Scripts" / "python.exe"

COPY_DIRS = ["src", "tests/unit/ctl", "tests/unit/exchange_core", "tests/unit/vault"]
COPY_FILES = [
    "pyproject.toml",
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/unit/__init__.py",
]

CHECKS = "src/trader/sys/preflight/checks.py"
GATHER = "src/trader/sys/preflight/gather.py"
MODEL = "src/trader/sys/preflight/model.py"
REPORT = "src/trader/sys/preflight/report.py"
RUNNER = "src/trader/sys/preflight/runner.py"
RENDER = "src/trader/admin/ctl/render.py"
EXITC = "src/trader/admin/ctl/exit_codes.py"
EXCH = "src/trader/admin/ctl/exchange.py"
REAL = "src/trader/admin/ctl/real_wiring.py"
APP = "src/trader/admin/ctl/app.py"

MUTATIONS: list[tuple[str, str, str, str]] = [
    ("hedge passes", CHECKS, "    if config.is_one_way:\n", "    if True:\n"),
    ("multi-asset passes", CHECKS, "    if config.is_single_asset:\n", "    if True:\n"),
    ("can_trade false passes", CHECKS, "    if config.can_trade:\n", "    if True:\n"),
    (
        "crossed not detected",
        CHECKS,
        "s in by_symbol and by_symbol[s].margin_type is MarginType.CROSSED",
        "False",
    ),
    (
        "unlisted margin symbol ignored",
        CHECKS,
        "s not in by_symbol or by_symbol[s].margin_type is MarginType.UNKNOWN",
        "s in by_symbol and by_symbol[s].margin_type is MarginType.UNKNOWN",
    ),
    ("leverage at cap fails", CHECKS, "by_symbol[s].leverage > cap", "by_symbol[s].leverage >= cap"),
    ("leverage over cap passes by one", CHECKS, "by_symbol[s].leverage > cap", "by_symbol[s].leverage > cap + 1"),
    (
        "algo store ignored",
        CHECKS,
        "scoped_orders = sorted(s for s in (set(normal) | set(algo)) if in_scope(s))",
        "scoped_orders = sorted(s for s in set(normal) if in_scope(s))",
    ),
    (
        "normal store ignored",
        CHECKS,
        "scoped_orders = sorted(s for s in (set(normal) | set(algo)) if in_scope(s))",
        "scoped_orders = sorted(s for s in set(algo) if in_scope(s))",
    ),
    (
        "flat rows count as positions",
        CHECKS,
        "positions = [p for p in facts.positions or () if p.is_open]",
        "positions = [p for p in facts.positions or ()]",
    ),
    ("unread store passes", CHECKS, "    if missing:\n        reasons", "    if False:\n        reasons"),
    (
        "unsaid transfer flag passes",
        CHECKS,
        "    if unsaid or not restrictions.withdrawal_disabled:",
        "    if not restrictions.withdrawal_disabled and False:",
    ),
    (
        "unsaid trading flag passes",
        CHECKS,
        "    if unsaid or not restrictions.trading_scope_clean:",
        "    if not restrictions.trading_scope_clean and False:",
    ),
    (
        "transfer flag on only warns",
        CHECKS,
        "    if on:\n        return _result(\n            CHECK_KEY_TRANSFER_FLAGS,\n            title,\n            CheckStatus.FAIL,",
        "    if on:\n        return _result(\n            CHECK_KEY_TRANSFER_FLAGS,\n            title,\n            CheckStatus.WARN,",
    ),
    (
        "futures permission on fails the report",
        CHECKS,
        "    if restrictions.enable_futures:\n        return _result(\n            CHECK_KEY_FUTURES,\n            title,\n            CheckStatus.WARN,",
        "    if restrictions.enable_futures:\n        return _result(\n            CHECK_KEY_FUTURES,\n            title,\n            CheckStatus.FAIL,",
    ),
    (
        "degraded clock passes plainly",
        CHECKS,
        "        return _result(\n            CHECK_CLOCK,\n            title,\n            CheckStatus.WARN,",
        "        return _result(\n            CHECK_CLOCK,\n            title,\n            CheckStatus.PASS,",
    ),
    (
        "no-sample clock is FAIL",
        CHECKS,
        "CheckStatus.UNKNOWN if only_no_sample else CheckStatus.FAIL",
        "CheckStatus.FAIL",
    ),
    (
        "sqlite blocker only warns",
        CHECKS,
        "    return _result(\n        CHECK_SQLITE,\n        title,\n        CheckStatus.FAIL,",
        "    return _result(\n        CHECK_SQLITE,\n        title,\n        CheckStatus.WARN,",
    ),
    (
        "key code does not halt",
        GATHER,
        "            or outcome.exchange_code in REFUSAL_HINTS\n",
        "",
    ),
    (
        "refusal by code ignored",
        REPORT,
        "        or outcome.exchange_code in REFUSAL_HINTS\n",
        "",
    ),
    (
        "refusal hint dropped",
        REPORT,
        '    return "" if hint is None else f" Usually: {hint}."',
        '    return ""',
    ),
    ("auth does not halt", GATHER, "HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK, OutcomeClass.RATE_LIMITED})", "HALTING_CLASSES: Final = frozenset()"),
    ("unreachable never detected", GATHER, "MAX_CONSECUTIVE_FAILURES: Final = 2", "MAX_CONSECUTIVE_FAILURES: Final = 99"),
    (
        "exception text kept",
        GATHER,
        'summary=f"unexpected {type(error).__name__}; no detail is shown",',
        'summary=f"unexpected {type(error).__name__}: {error}",',
    ),
    ("connect failure does not halt", GATHER, '        collector.halt(f"the adapter could not connect ({failure.summary})")', "        pass"),
    (
        "unusable offset does not halt",
        GATHER,
        '        collector.halt("no usable clock offset: signing is refused (fail closed)")',
        "        pass",
    ),
    (
        "named symbols lose to symbols in use",
        GATHER,
        "    if options.symbols:\n        return tuple(sorted(options.symbols))\n    return symbols_in_use(positions, working)",
        "    return symbols_in_use(positions, working)",
    ),
    (
        "reason not required",
        MODEL,
        "        if self.status is not CheckStatus.PASS and not self.detail.strip():",
        "        if False:",
    ),
    (
        "unknown passes",
        MODEL,
        "PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN})",
        "PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN, CheckStatus.UNKNOWN})",
    ),
    (
        "duplicate ids allowed",
        MODEL,
        "            if len(set(ids)) != len(ids):",
        "            if False:",
    ),
    (
        "connect failure keeps going (runner closes nothing)",
        RUNNER,
        "    finally:\n        await close_quietly(adapter)\n    record, failure",
        "    finally:\n        pass\n    record, failure",
    ),
    (
        "probe 14 accepted without a signed answer",
        REPORT,
        "    if signed_ok:\n        ed25519",
        "    if True:\n        ed25519",
    ),
    ("control characters pass", RENDER, 'printable = "".join(char if char.isprintable() else _REPLACEMENT for char in text)', "printable = text"),
    ("non-ascii passes", RENDER, 'return printable.encode("ascii", "backslashreplace").decode("ascii")', "return printable"),
    (
        "unread positions shown as none",
        RENDER,
        '    if positions is None:\n        return lines + _not_read(failure)',
        '    if positions is None:\n        return [*lines, f"{INDENT}none"]',
    ),
    (
        "zero balances listed",
        RENDER,
        "(b for b in balances if b.wallet_balance != 0 or b.available_balance != 0)",
        "(b for b in balances)",
    ),
    (
        "algo orders not listed",
        RENDER,
        "    rows += [_algo_row(o) for o in sorted(working.algo, key=lambda o: (o.symbol, o.algo_id))]\n",
        "",
    ),
    ("full fingerprint shown", RENDER, "{key.short_fingerprint}", "{key.fingerprint_sha256}"),
    ("rows never cut", RENDER, "MAX_ROWS: Final = 25", "MAX_ROWS: Final = 25000"),
    (
        "unknown maps to zero",
        EXITC,
        "    if report.unknown or not report.passed:\n        return EXIT_UNVERIFIED\n    return EXIT_OK",
        "    return EXIT_OK",
    ),
    ("failure maps to unverified", EXITC, "    if report.failed:\n        return EXIT_CHECK_FAILED", "    if report.failed:\n        return EXIT_UNVERIFIED"),
    ("api key id not masked", EXCH, "    ctx.masker.add(key.api_key_id)\n", ""),
    (
        "adapter not wrapped read-only",
        EXCH,
        "        adapter = ReadOnlyAdapterView(wiring.read_adapter(arguments.label))",
        "        adapter = wiring.read_adapter(arguments.label)",
    ),
    (
        "unexpected exception text printed",
        EXCH,
        'f"unexpected {type(error).__name__}; no detail is shown"',
        'f"unexpected {type(error).__name__}: {error}"',
    ),
    ("unknown flags accepted", EXCH, "if name not in allowed or name in found:", "if name in found:"),
    ("clock samples dropped", EXCH, "wiring.public_adapter(clock_samples=arguments.clock_samples)", "wiring.public_adapter()"),
    ("label not validated", EXCH, "        label = validate_label(values.get(FLAG_KEY, DEFAULT_KEY_LABEL))", "        label = values.get(FLAG_KEY, DEFAULT_KEY_LABEL)"),
    ("keyboard interrupt uncaught", EXCH, "    except KeyboardInterrupt:\n        return _not_run(ctx, \"interrupted; nothing was changed\")\n", ""),
    (
        "public adapter keeps spot origin",
        REAL,
        'settings = self._settings.model_copy(update={"spot_origin": None, "clock_policy": policy})',
        'settings = self._settings.model_copy(update={"clock_policy": policy})',
    ),
    (
        "missing api key id accepted",
        REAL,
        "        if record.api_key_id is None:",
        "        if False:",
    ),
    (
        "missing private key accepted",
        REAL,
        "        if not self._vault.exists(private_entry(label)):",
        "        if False:",
    ),
    ("clock synced twice", REAL, "        sync_clock_on_connect=False,\n    )\n\n\nclass", "        sync_clock_on_connect=True,\n    )\n\n\nclass"),
    ("masker not in scrubber", REAL, "return PatternScrubber(secrets=registered, extra=(self._masker.mask,))", "return PatternScrubber(secrets=registered)"),
    ("usage exits zero", APP, "        ctx.err.line(line)\n    return EXIT_USAGE", "        ctx.err.line(line)\n    return 0"),
    ("exchange group unrouted", APP, "    if argv and argv[0] == exchange.GROUP:\n        return exchange.run_exchange(ctx, wiring, argv[1:])\n", ""),
]


ORDER = [
    "tests/unit/ctl/" + name
    for name in (
        "test_preflight_checks.py",
        "test_preflight_report.py",
        "test_exit_codes.py",
        "test_render.py",
        "test_preflight_gather.py",
        "test_exchange_commands.py",
        "test_no_leak.py",
        "test_app.py",
        "test_real_wiring.py",
        "test_integration_binance.py",
        "test_entry.py",
    )
]


def prepare() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    for d in COPY_DIRS:
        shutil.copytree(ROOT / d, WORK / d, ignore=shutil.ignore_patterns("__pycache__"))
    for f in COPY_FILES:
        (WORK / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, WORK / f)


def run_tests() -> int:
    env = {**os.environ, "PYTHONPATH": str(WORK / "src")}
    env.pop("PYTHONUTF8", None)
    result = subprocess.run(  # noqa: S603
        [str(PY), "-m", "pytest", *ORDER, "-x", "-q", "-p", "no:cacheprovider",
         "--rootdir", str(WORK), "-W", "ignore::pytest.PytestUnraisableExceptionWarning"],
        cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600, check=False,
    )
    return result.returncode


def main() -> None:
    prepare()
    probe = subprocess.run(  # noqa: S603
        [str(PY), "-c", "import trader.admin.ctl.exchange as m; print(m.__file__)"],
        cwd=WORK, env={**os.environ, "PYTHONPATH": str(WORK / "src")}, capture_output=True, text=True, check=False,
    )
    print("module used:", probe.stdout.strip(), flush=True)
    baseline = run_tests()
    print("baseline exit:", baseline, flush=True)
    if baseline != 0:
        sys.exit(1)
    survivors = []
    selected = sys.argv[1:]
    for name, rel, old, new in MUTATIONS:
        if selected and name not in selected:
            continue
        path = WORK / rel
        original = path.read_text(encoding="utf-8")
        if old not in original:
            print(f"BAD PATTERN  {name}", flush=True)
            continue
        if old == new:
            print(f"NO-OP        {name}", flush=True)
            continue
        started = time.monotonic()
        path.write_text(original.replace(old, new, 1), encoding="utf-8", newline="\n")
        try:
            code = run_tests()
        finally:
            path.write_text(original, encoding="utf-8", newline="\n")
        verdict = "KILLED  " if code != 0 else "SURVIVED"
        if code == 0:
            survivors.append(name)
        print(f"{verdict}     {name}   ({time.monotonic() - started:.0f}s)", flush=True)
    print("survivors:", survivors, flush=True)


main()
