"""Reviewer's mutation run for the clock work. Every mutant is a full COPY of the tree under
.cache/clock/m/<id>; the real tree is never touched. Usage: mutate_clock.py <stage> [ids...]"""

import concurrent.futures
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.cache\clock")
BASE = ROOT / "base"
WORK = ROOT / "m"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"

WIDE = [
    "tests/unit/clock",
    "tests/unit/binance_read",
    "tests/contract/transport",
    "tests/unit/ctl/test_preflight_checks.py",
    "tests/unit/ctl/test_real_wiring.py",
    "tests/unit/ctl/test_integration_binance.py",
    "tests/unit/config",
    "tests/unit/transport",
]
FULL = ["tests", "--ignore=tests/unit/vault", "-m", "not probes and not soak and not windows_credman"]

CLOCK = "src/trader_domain/clock.py"
ADAPTER = "src/trader/adapters/binance/adapter.py"
CLIENT = "src/trader/adapters/binance/client.py"
STDLIB = "src/trader/adapters/base/transport/stdlib_transport.py"
HTTPX2 = "src/trader/adapters/base/transport/httpx2_transport.py"

# (id, what, file, old, new)
M: list[tuple[str, str, str, str, str]] = [
    ("A01", "default alarm back to 300", CLOCK,
     "DEFAULT_OFFSET_ALARM_MS: Final = 500", "DEFAULT_OFFSET_ALARM_MS: Final = 300"),
    ("A02", "default alarm 501", CLOCK,
     "DEFAULT_OFFSET_ALARM_MS: Final = 500", "DEFAULT_OFFSET_ALARM_MS: Final = 501"),
    ("A03", "OFFSET_UNRESOLVED boundary strict (> instead of >=)", CLOCK,
     "elif abs(best.offset_ns) + uncertainty_ns >= alarm_ns:",
     "elif abs(best.offset_ns) + uncertainty_ns > alarm_ns:"),
    ("A04", "degraded fraction 0.5 -> 0.6", CLOCK,
     "DEFAULT_DEGRADED_FRACTION: Final = 0.5", "DEFAULT_DEGRADED_FRACTION: Final = 0.6"),
    ("A05", "OFFSET_UNRESOLVED no longer blocks entries", CLOCK,
     "        OffsetReason.OFFSET_UNRESOLVED,\n        OffsetReason.UNCERTAINTY_TOO_LARGE,\n    }",
     "        OffsetReason.UNCERTAINTY_TOO_LARGE,\n    }"),
    ("A06", "config key default decoupled (keys.py says 300)", "src/trader/config/keys.py",
     "    default=DEFAULT_OFFSET_ALARM_MS,", "    default=300,"),
    ("A07", "wiring ignores the configured alarm", "src/trader/admin/ctl/real_wiring.py",
     "            offset_alarm_ms=config.get(TIME_OFFSET_ALARM_MS),\n", ""),
    ("A08", "defaults.export.toml says 300", "config/settings/defaults.export.toml",
     '"time.offset_alarm_ms" = 500', '"time.offset_alarm_ms" = 300'),
    ("A09", "binance.md BX-CFG-03 row says 300", "docs/research/binance.md",
     "| BX-CFG-03 `time.offset_alarm_ms`, `time.resync_interval_s` | 500, 300 |",
     "| BX-CFG-03 `time.offset_alarm_ms`, `time.resync_interval_s` | 300, 300 |"),
    ("S01", "uncertainty drops the 1 ms resolution term", CLOCK,
     "uncertainty_ns=(rtt_ns + SERVER_TIME_RESOLUTION_NS + 1) // _HALF,",
     "uncertainty_ns=rtt_ns // _HALF,"),
    ("S02", "midpoint replaced by the receive instant", CLOCK,
     "midpoint_utc_ns = utc_ns - rtt_ns // _HALF", "midpoint_utc_ns = utc_ns"),
    ("S03", "no wall/monotonic check inside a probe", CLOCK,
     "if abs(wall_ns - rtt_ns) > self._allowance_ns(rtt_ns):", "if False:"),
    ("S04", "no wall/monotonic check since the sample", CLOCK,
     "if abs(skew_ns) > self._allowance_ns(age_ns):", "if False:"),
    ("S05", "wall-clock allowance 20 ms -> 400 ms", CLOCK,
     "WALL_CLOCK_ALLOWANCE_NS: Final = 20 * NS_PER_MS",
     "WALL_CLOCK_ALLOWANCE_NS: Final = 400 * NS_PER_MS"),
    ("S06", "no age growth of the uncertainty", CLOCK,
     "uncertainty_ns = best.uncertainty_ns + age_ns * policy.drift_bound_ppm // PPM_DIVISOR",
     "uncertainty_ns = best.uncertainty_ns"),
    ("S07", "signing timestamp not reduced by the uncertainty", CLOCK,
     "moment_ns = self._clock.now_utc_ns() + estimate.offset_ns - estimate.uncertainty_ns",
     "moment_ns = self._clock.now_utc_ns() + estimate.offset_ns"),
    ("S08", "best sample = newest, not smallest round trip", CLOCK,
     "best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))",
     "best = min(usable, key=lambda sample: -sample.anchor_mono_ns)"),
    ("S09", "negative monotonic age no longer a step", CLOCK,
     "        if age_ns < 0:\n            return OffsetReason.CLOCK_STEPPED\n", ""),
    ("S10", "uncertainty cap 1000 -> 1500 ms", CLOCK,
     "DEFAULT_MAX_UNCERTAINTY_MS: Final = 1000", "DEFAULT_MAX_UNCERTAINTY_MS: Final = 1500"),
    ("S11", "drift bound 100 -> 1 ppm", CLOCK,
     "DEFAULT_DRIFT_BOUND_PPM: Final = 100", "DEFAULT_DRIFT_BOUND_PPM: Final = 1"),
    ("S12", "negative round trip accepted", CLOCK,
     "        if rtt_ns < 0:\n            raise SampleRejectedError(\n"
     "                OffsetReason.RTT_NEGATIVE, \"the monotonic clock went backwards during a probe\"\n"
     "            )\n", ""),
    ("S13", "anchor taken before the response is read (stale anchor)", CLOCK,
     "            anchor_utc_ns=utc_ns,", "            anchor_utc_ns=start.utc_ns,"),
    ("W01", "no warm-up request", ADAPTER,
     "            if session is not None:\n                await probe.warm_up()\n",
     "            pass\n"),
    ("W02", "probes ignore the session (one connection each)", CLIENT,
     "        sender = self._transport if via is None else via",
     "        sender = self._transport"),
    ("W03", "session never closed", ADAPTER,
     "            if session is not None:\n                await session.aclose()\n",
     "            pass\n"),
    ("W04", "a rate limit on the warm-up is swallowed", ADAPTER,
     "            if error.outcome.outcome_class is OutcomeClass.RATE_LIMITED:\n                raise\n",
     "            pass\n"),
    ("W05", "a rate limit on a probe no longer aborts the round", ADAPTER,
     "abort_round=error.outcome.outcome_class is OutcomeClass.RATE_LIMITED",
     "abort_round=False"),
    ("W06", "stdlib: kept connection reused without the idle-socket test", STDLIB,
     "            if _is_clean(holder.connection):", "            if True:"),
    ("W07", "stdlib: TLS pending bytes ignored by the idle test", STDLIB,
     "    return not readable and not (callable(pending) and pending() > 0)",
     "    return not readable"),
    ("W08", "stdlib: connection kept after a fault or deadline", STDLIB,
     "            finished, holder.connection = holder.connection, None\n"
     "            if finished is not None:\n                finished.close()\n            raise",
     "            raise"),
    ("W09", "stdlib: connection kept after an aborted job", STDLIB,
     "keep=succeeded and not job.aborted.is_set()", "keep=succeeded"),
    ("W10", "httpx2: client kept after a fault or deadline", HTTPX2,
     "                await self._drop_client(holder)\n                raise",
     "                raise"),
    ("W11", "stdlib: a second request in a session is accepted", STDLIB,
     "        if holder.job is not None:\n            raise RequestRefusedError(\"a session carries one request at a time\")\n",
     ""),
    ("W12", "httpx2: a second request in a session is accepted", HTTPX2,
     "        if holder.busy:\n            raise RequestRefusedError(\"a session carries one request at a time\")\n",
     ""),
]


def prepare(mutation: tuple[str, str, str, str, str]) -> pathlib.Path:
    ident, _what, rel, old, new = mutation
    dest = WORK / ident
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(BASE, dest, ignore=shutil.ignore_patterns("__pycache__", ".hypothesis"))
    path = dest / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{ident}: pattern found {count} times in {rel}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
    return dest


def run(mutation: tuple[str, str, str, str, str], paths: list[str]) -> dict[str, object]:
    ident, what, _rel, _old, _new = mutation
    started = time.time()
    try:
        dest = prepare(mutation)
    except RuntimeError as error:
        return {"id": ident, "what": what, "verdict": "NOT APPLIED", "detail": str(error)}
    env = dict(os.environ)
    env["PYTHONPATH"] = str(dest / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", *paths, "-p", "no:cacheprovider", "-q", "-x", "--no-header"]
    try:
        done = subprocess.run(  # noqa: S603
            cmd, cwd=dest, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=1500,
        )
    except subprocess.TimeoutExpired:
        return {"id": ident, "what": what, "verdict": "TIMEOUT (treated as detected: hang)",
                "detail": "", "secs": round(time.time() - started)}
    out = done.stdout + done.stderr
    failed = [line for line in out.splitlines() if line.startswith("FAILED") or line.startswith("ERROR")]
    verdict = "SURVIVED" if done.returncode == 0 else "KILLED"
    return {
        "id": ident, "what": what, "verdict": verdict,
        "detail": failed[0][:300] if failed else out.strip().splitlines()[-1][:300],
        "secs": round(time.time() - started),
    }


def main() -> None:
    stage = sys.argv[1]
    wanted = set(sys.argv[2:])
    paths = WIDE if stage == "wide" else FULL
    chosen = [m for m in M if not wanted or m[0] in wanted]
    results = []
    workers = int(os.environ.get("MUT_WORKERS", "4"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run, m, paths): m for m in chosen}
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            print(json.dumps(result), flush=True)
    results.sort(key=lambda r: str(r["id"]))
    (ROOT / f"results_{stage}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
