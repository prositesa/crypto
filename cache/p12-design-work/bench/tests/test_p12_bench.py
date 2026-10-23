# ruff: noqa: PLR2004, S101, S603, SLF001, PT009, PT027
# The repository's tests/** per-file ignores (literal expectations, own-tool subprocesses, private
# members) do not reach .cache; unittest style is required because the router manifest leg runs
# "python -I -B -m unittest discover -s tests -t ." in a Docker container with no network.
"""p12_bench.py (P12-P3, the LE9 router benchmark kit, .cache/p12-design/PLAN.md section 6 item
P3): the pinned synthetic inputs and workload checksums, the measurement loop, the statistics and
verdicts, the budget, the worker protocol, the end-to-end document, the command line, compare,
and the safety rules (standard library only, no network module, no file written but --out, no
hostname, home path or user name in the document). Linux-only behaviour (nice, SCHED_IDLE,
affinity, RLIMIT_AS) is checked where it can run."""

import ast
import functools
import hashlib
import io
import itertools
import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import p12_bench as kit  # noqa: E402 - the kit is a script beside this package, not installed

KIT_FILE = BENCH_DIR / "p12_bench.py"
PINNED_DATASET_SHA256 = "a31f8109828972d8f40a74f550ebbe4c84e6bf6bcc6acef9aaf7b14e5754be5b"
TEST_PROFILE = kit.Profile(
    name="test", workload_s=0.005, scaling_s=0.01, procs=(1, 2), share_s=0.2, lag_s=0.1,
    max_seconds=240.0,
)  # fmt: skip
CHILD_TIMEOUT_S = 240
BALLAST_BYTES = 256 << 20
IS_LINUX = sys.platform == "linux"
ALLOWED_VERDICTS = {kit.HONOURED, kit.PARTIAL, kit.NOT_HONOURED, kit.REFUSED, kit.INCONCLUSIVE}
STDLIB_IMPORTS = {
    "argparse", "dataclasses", "datetime", "errno", "functools", "gc", "hashlib", "heapq", "json",
    "math", "mmap", "os", "platform", "queue", "subprocess", "sys", "threading", "time",
    "tracemalloc", "collections", "decimal", "pathlib", "typing", "resource",
}  # fmt: skip
NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "asyncio", "selectors", "select", "ftplib",
                   "smtplib", "requests", "httpx", "websockets", "xmlrpc"}  # fmt: skip


@functools.cache
def e2e_document() -> dict[str, object]:
    """One in-process run of every section with tiny durations, shared by several tests."""
    return kit.run_benchmark(TEST_PROFILE, kit_path=KIT_FILE)


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    """The kit as the user runs it, in a fresh isolated interpreter."""
    return subprocess.run(
        [sys.executable, "-I", "-B", str(KIT_FILE), *args], capture_output=True, text=True,
        encoding="utf-8", timeout=CHILD_TIMEOUT_S, check=False,
    )  # fmt: skip


def section(doc: dict[str, object], *path: str) -> object:
    """A value deep in a document (None when absent)."""
    return kit._get(doc, *path)


class SyntheticInputTests(unittest.TestCase):
    """The inputs are deterministic and identical on every machine (pinned)."""

    def test_lcg_first_values_are_pinned(self) -> None:
        rng = kit.Lcg(1)
        self.assertEqual([rng.next31() for _ in range(4)],
                         [908834774, 1093944153, 1392341196, 822192870])  # fmt: skip

    def test_lcg_below_stays_in_range(self) -> None:
        rng = kit.Lcg(7)
        values = [rng.below(3) for _ in range(300)]
        self.assertEqual(set(values), {0, 1, 2})

    def test_text_formats_are_exact(self) -> None:
        self.assertEqual(kit.fmt_ticks(100_001), "10000.1")
        self.assertEqual(kit.fmt_ticks(5), "0.5")
        self.assertEqual(kit.fmt_milli(1_234), "1.234")
        self.assertEqual(kit.fmt_milli(7), "0.007")

    def test_dataset_shape_and_digest_are_pinned(self) -> None:
        dataset = kit.make_dataset()
        self.assertEqual(len(dataset.streams), kit.STREAMS)
        self.assertEqual({len(s) for s in dataset.streams}, {kit.BARS_PER_STREAM})
        self.assertEqual(dataset.sha256, PINNED_DATASET_SHA256)
        self.assertEqual(kit.GOLDEN_DATASET_SHA256, PINNED_DATASET_SHA256)

    def test_bars_are_well_formed(self) -> None:
        for ts, o, h, lo, c, v in kit.make_dataset().rows():
            self.assertEqual(ts % kit.MINUTE_MS, 0)
            self.assertLessEqual(Decimal(lo), min(Decimal(o), Decimal(c)))
            self.assertGreaterEqual(Decimal(h), max(Decimal(o), Decimal(c)))
            self.assertGreater(Decimal(v), 0)

    def test_streams_start_on_an_hour_and_are_one_minute_apart(self) -> None:
        stream = kit.make_dataset().streams[0]
        self.assertEqual(stream[0][0] % (kit.MINUTE_MS * kit.MINUTES_PER_HOUR), 0)
        steps = {b[0] - a[0] for a, b in itertools.pairwise(stream)}
        self.assertEqual(steps, {kit.MINUTE_MS})


class WorkloadTests(unittest.TestCase):
    """Every workload computes the pinned result, so a router run can be checked to have done the
    same work as the laptop run."""

    def test_every_workload_has_a_golden_checksum(self) -> None:
        self.assertEqual(set(kit.GOLDEN_CHECKSUMS), set(kit.WORKLOADS_BY_NAME))

    def test_every_workload_matches_its_golden_checksum(self) -> None:
        dataset = kit.make_dataset()
        for workload in kit.WORKLOADS:
            with self.subTest(workload=workload.name):
                prepared = workload.prepare(dataset)
                self.assertEqual(prepared.batch(), kit.GOLDEN_CHECKSUMS[workload.name])
                self.assertGreater(prepared.units_per_batch, 0)

    def test_bar_step_exercises_every_exit(self) -> None:
        liq, stop, take = (int(x) for x in kit.GOLDEN_CHECKSUMS["bar_step_decimal"].split(":")[:3])
        self.assertGreater(liq, 0)
        self.assertGreater(stop, 0)
        self.assertGreater(take, 0)

    def test_decimal_and_fixed_bar_steps_hit_the_same_exits(self) -> None:
        decimal_hits = kit.GOLDEN_CHECKSUMS["bar_step_decimal"].split(":")[:3]
        fixed_hits = kit.GOLDEN_CHECKSUMS["bar_step_fixed_int"].split(":")[:3]
        self.assertEqual(decimal_hits, fixed_hits)

    def test_fixed_point_levels_are_the_decimal_levels_at_every_price(self) -> None:
        # The stop rounds DOWN in both: price minus the ceiling of 0.4%, not minus its floor.
        self.assertEqual(kit._levels_int(100_003), (99_602, 100_604, 99_203))
        self.assertEqual(kit._levels(Decimal("10000.3")),
                         (Decimal("9960.2"), Decimal("10060.4"), Decimal("9920.3")))  # fmt: skip
        for price in range(kit.MIN_PRICE_TICKS, 400_000, 7):
            levels = kit._levels(Decimal(kit.fmt_ticks(price)))
            in_ticks = tuple(int(level * kit.TICKS_PER_UNIT) for level in levels)
            if in_ticks != kit._levels_int(price):
                self.fail(f"price {price}: Decimal {in_ticks} != fixed {kit._levels_int(price)}")

    def test_merge_rule_sees_every_event_and_some_signals(self) -> None:
        count, signals = (int(x) for x in kit.GOLDEN_CHECKSUMS["merge_rule_decimal"].split(":"))
        self.assertEqual(count, kit.STREAMS * kit.BARS_PER_STREAM)
        self.assertGreater(signals, 0)

    def test_short_books_give_partial_fills_and_deep_books_none(self) -> None:
        for shape in kit.SHAPES:
            with self.subTest(shape=shape.name):
                partial_5 = int(kit.GOLDEN_CHECKSUMS[f"fill_{shape.name}_5"].split(":")[1])
                partial_20 = int(kit.GOLDEN_CHECKSUMS[f"fill_{shape.name}_20"].split(":")[1])
                self.assertGreater(partial_5, 0)
                self.assertEqual(partial_20, 0)

    def test_inverse_walk_costs_coin_and_linear_walk_costs_quote(self) -> None:
        book: kit.Book = ((Decimal(100), Decimal(2)), (Decimal(200), Decimal(5)))
        linear = kit.SHAPES[0]
        inverse = kit.SHAPES[2]
        self.assertEqual(kit._walk(book, Decimal(3), linear), (Decimal(3), Decimal(400)))
        got, cost = kit._walk(book, Decimal(3), inverse)
        self.assertEqual(got, Decimal(3))
        self.assertEqual(
            cost, Decimal(2) * Decimal(100) / Decimal(100) + Decimal(100) / Decimal(200)
        )

    def test_canonical_json_is_sorted_and_compact(self) -> None:
        checksum = kit._hash_batch([{"b": 1, "a": "x"}])
        raw = b'[{"a":"x","b":1}]'
        self.assertEqual(checksum, f"{len(raw)}:{hashlib.sha256(raw).hexdigest()}")


class MeasureTests(unittest.TestCase):
    """The measurement loop."""

    def test_measure_counts_units_of_every_batch(self) -> None:
        measured = kit.measure(kit.Prepared(lambda: "same", 10), 0.0)
        self.assertEqual(measured.batches, 1)
        self.assertEqual(measured.units, 10)
        self.assertEqual(measured.checksum, "same")
        self.assertGreater(float(str(measured.as_json("bars")["rate_per_s"])), 0)

    def test_measure_runs_for_the_requested_duration(self) -> None:
        measured = kit.measure(kit.Prepared(lambda: "same", 1), 0.05)
        self.assertGreaterEqual(measured.elapsed_s, 0.05)
        self.assertGreater(measured.batches, 1)

    def test_measure_refuses_a_batch_with_another_checksum(self) -> None:
        counter = itertools.count()
        prepared = kit.Prepared(lambda: str(next(counter)), 1)
        with self.assertRaises(kit.NonDeterministicBatchError):
            kit.measure(prepared, 0.05)

    def test_bytes_rate_also_reports_megabytes(self) -> None:
        row = kit.Measurement("c", 1, 2_000_000, 1.0, 1.0).as_json("bytes")
        self.assertEqual(row["mb_per_s"], 2.0)
        self.assertNotIn("mb_per_s", kit.Measurement("c", 1, 5, 1.0, 1.0).as_json("bars"))

    def test_golden_status_needs_every_checksum_to_match(self) -> None:
        name, value = next(iter(kit.GOLDEN_CHECKSUMS.items()))
        self.assertEqual(kit.golden_status({name: value}), kit.MATCHES_GOLDEN)
        self.assertEqual(kit.golden_status({name: value + "x"}), kit.DIFFERS_FROM_GOLDEN)
        self.assertEqual(kit.golden_status({}), kit.DIFFERS_FROM_GOLDEN)


class StatisticsTests(unittest.TestCase):
    """Percentiles, the scheduler weights and every verdict rule."""

    def test_percentile_is_nearest_rank(self) -> None:
        values = [float(x) for x in range(10, 0, -1)]
        self.assertEqual(kit.percentile(values, 50.0), 5.0)
        self.assertEqual(kit.percentile(values, 90.0), 9.0)
        self.assertEqual(kit.percentile(values, 99.0), 10.0)
        self.assertEqual(kit.percentile(values, 0.0), 1.0)

    def test_lag_summary_counts_lags_above_the_le9_pause(self) -> None:
        summary = kit.lag_summary([1.0, 50.0, 60.0, 70.0])
        self.assertEqual(summary["count"], 4)
        self.assertEqual(summary["over_pause_threshold"], 2)
        self.assertEqual(summary["max_ms"], 70.0)
        self.assertEqual(summary["p50_ms"], 50.0)
        self.assertEqual(kit.lag_summary([]), {"count": 0})

    def test_cfs_weights_follow_the_kernel_table_and_clamp(self) -> None:
        self.assertEqual(kit.cfs_weight(0), 1024)
        self.assertEqual(kit.cfs_weight(19), 15)
        self.assertEqual(kit.cfs_weight(10), 110)
        self.assertEqual(kit.cfs_weight(-20), 88761)
        self.assertEqual(kit.cfs_weight(40), 15)
        self.assertEqual(kit.cfs_weight(-40), 88761)

    def test_expected_low_share(self) -> None:
        share = functools.partial(kit.expected_low_share, low_nice=19)
        self.assertAlmostEqual(share(normal_nice=0, low_idle=False), 15 / 1039)
        self.assertAlmostEqual(share(normal_nice=0, low_idle=True), 3 / 1027)
        self.assertAlmostEqual(share(normal_nice=10, low_idle=False), 15 / 125)
        self.assertAlmostEqual(share(normal_nice=19, low_idle=False), 0.5)

    def test_classify_share(self) -> None:
        classify = kit.classify_share
        nice_expected = 15 / 1039
        idle_expected = 3 / 1027
        self.assertEqual(
            classify(observed=0.016, expected=nice_expected, coverage=1.0), kit.HONOURED
        )
        self.assertEqual(
            classify(observed=0.01, expected=idle_expected, coverage=1.0), kit.HONOURED
        )
        self.assertEqual(classify(observed=0.49, expected=nice_expected, coverage=1.0),
                         kit.NOT_HONOURED)  # fmt: skip
        self.assertEqual(classify(observed=0.2, expected=nice_expected, coverage=1.0), kit.PARTIAL)
        self.assertEqual(classify(observed=0.016, expected=nice_expected, coverage=0.3),
                         kit.INCONCLUSIVE)  # fmt: skip
        self.assertEqual(classify(observed=0.5, expected=0.5, coverage=1.0), kit.INCONCLUSIVE)

    def test_a_pair_that_did_not_share_one_cpu_is_inconclusive(self) -> None:
        nice_expected = 15 / 1039
        self.assertEqual(kit.classify_share(observed=0.5, expected=nice_expected, coverage=1.99),
                         kit.INCONCLUSIVE)  # fmt: skip
        self.assertEqual(kit.share_problem(expected=nice_expected, coverage=1.99),
                         kit.PAIR_DID_NOT_SHARE_ONE_CPU)  # fmt: skip
        self.assertEqual(kit.share_problem(expected=nice_expected, coverage=0.3),
                         kit.PAIR_DID_NOT_GET_THE_CPU)  # fmt: skip
        self.assertEqual(kit.share_problem(expected=0.5, coverage=1.0), kit.NO_PRIORITY_GAP)
        self.assertIsNone(kit.share_problem(expected=nice_expected, coverage=1.0))
        self.assertIsNone(kit.share_problem(expected=nice_expected, coverage=1.05))
        self.assertEqual(kit.share_problem(expected=nice_expected, coverage=1.246),
                         kit.PAIR_DID_NOT_SHARE_ONE_CPU)  # fmt: skip

    def test_classify_share_limit_never_reaches_an_even_split(self) -> None:
        idle_after_nice19 = 3 / (3 + 15)
        classify = functools.partial(kit.classify_share, expected=idle_after_nice19, coverage=1.0)
        self.assertEqual(classify(observed=0.3), kit.HONOURED)
        self.assertEqual(classify(observed=0.35), kit.PARTIAL)
        self.assertEqual(classify(observed=0.45), kit.NOT_HONOURED)

    def test_cpu_list_uses_the_kernel_format(self) -> None:
        self.assertEqual(kit.cpu_list([10, 9, 2, 3, 4, 5, 7, 3]), "2-5,7,9-10")
        self.assertEqual(kit.cpu_list([5]), "5")
        self.assertEqual(kit.cpu_list([]), "")

    def test_kib_value_reads_proc_kilobyte_lines_only(self) -> None:
        self.assertEqual(kit.kib_value("51128 kB"), 51128)
        self.assertIsNone(kit.kib_value("51128 MB"))
        self.assertIsNone(kit.kib_value("x kB"))
        self.assertIsNone(kit.kib_value(None))

    def test_rlimit_verdict(self) -> None:
        base = {"big_map_without_limit": kit.OK, "small_map_under_limit": kit.OK}
        self.assertEqual(kit.rlimit_verdict(base | {"big_map_under_limit": "ENOMEM"}), kit.ENFORCED)
        self.assertEqual(
            kit.rlimit_verdict(base | {"big_map_under_limit": kit.OK}), kit.NOT_ENFORCED
        )
        self.assertEqual(kit.rlimit_verdict(base | {"setrlimit_error": "ValueError"}), kit.REFUSED)
        overcommit_refused = {
            "big_map_without_limit": "ENOMEM",
            "small_map_under_limit": kit.OK,
            "big_map_under_limit": "ENOMEM",
        }
        self.assertEqual(kit.rlimit_verdict(overcommit_refused), kit.INCONCLUSIVE)

    def test_verdict_of_explains_a_missing_verdict(self) -> None:
        sections: dict[str, object] = {
            "scheduler": {"status": kit.UNSUPPORTED_PLATFORM},
            "memory": {"status": kit.OK, "rlimit_as": {"status": kit.SKIPPED_BUDGET}},
            "other": {"status": kit.OK, "row": {"status": kit.OK, "verdict": kit.HONOURED}},
        }
        self.assertEqual(kit.verdict_of(sections, "scheduler", "nice19_share"),
                         kit.UNSUPPORTED_PLATFORM)  # fmt: skip
        self.assertEqual(kit.verdict_of(sections, "memory", "rlimit_as"), kit.SKIPPED_BUDGET)
        self.assertEqual(kit.verdict_of(sections, "other", "row"), kit.HONOURED)


class RunStatusTests(unittest.TestCase):
    """The run status, a section that raises, an interrupt, and the share arithmetic."""

    def test_run_status_reports_failed_skipped_and_interrupted(self) -> None:
        status = kit._run_status
        ok: dict[str, object] = {"a": {"status": kit.OK, "row": {"status": kit.OK}}}
        failed: dict[str, object] = {"a": {"status": kit.OK, "row": {"status": kit.FAILED}}}
        skipped: dict[str, object] = {
            "a": {"status": kit.OK, "row": {"status": kit.SKIPPED_BUDGET}}
        }
        self.assertEqual(status(ok, interrupted=False), kit.COMPLETE)
        self.assertEqual(status(failed, interrupted=False), kit.INCOMPLETE)
        self.assertEqual(status(skipped, interrupted=False), kit.COMPLETE_WITH_SKIPS)
        self.assertEqual(status(ok, interrupted=True), kit.INTERRUPTED)

    def test_a_section_that_raises_is_failed_and_the_others_still_run(self) -> None:
        def broken(ctx: kit.RunContext) -> dict[str, object]:
            del ctx
            raise OSError("disk gone")

        skip = frozenset({"venuecore", "hashing", "scaling", "scheduler"})
        with mock.patch.dict(kit.SECTION_RUNNERS, {"bars": broken}):
            doc = kit.run_benchmark(TEST_PROFILE, kit_path=KIT_FILE, skip=skip)
        self.assertEqual(section(doc, "sections", "bars", "status"), kit.FAILED)
        self.assertEqual(section(doc, "sections", "memory", "status"), kit.OK)
        self.assertEqual(doc["status"], kit.INCOMPLETE)
        self.assertEqual(doc["errors"], ["bars: OSError: disk gone"])

    def test_an_interrupt_returns_a_partial_interrupted_document(self) -> None:
        def interrupt(ctx: kit.RunContext) -> dict[str, object]:
            del ctx
            raise KeyboardInterrupt

        skip = frozenset({"hashing", "scaling", "scheduler", "memory"})
        with mock.patch.dict(kit.SECTION_RUNNERS, {"venuecore": interrupt}):
            doc = kit.run_benchmark(TEST_PROFILE, kit_path=KIT_FILE, skip=skip)
        self.assertEqual(doc["status"], kit.INTERRUPTED)
        self.assertEqual(doc["errors"], ["interrupted"])
        self.assertEqual(section(doc, "sections", "bars", "status"), kit.OK)
        self.assertIsNone(section(doc, "sections", "venuecore"))

    def test_a_refused_new_session_is_a_refusal_not_a_verdict(self) -> None:
        normal = {"applied": {"nice": 0, "policy": "SCHED_OTHER"}, "cpu_s": 0.99, "wall_s": 1.0}
        low = {"applied": {"nice": 19, "policy": "SCHED_OTHER", "session_error": "EPERM"},
               "cpu_s": 0.01, "wall_s": 1.0}  # fmt: skip
        ctx = kit.RunContext(profile=TEST_PROFILE, budget=kit.Budget(60.0),
                             dataset=kit.make_dataset(), kit_path=KIT_FILE, procs=(1,),
                             cpu=None)  # fmt: skip
        outcome = kit.ChildOutcome(kit.OK, (normal, low))
        with mock.patch.object(kit, "run_children", return_value=outcome) as started:
            row = kit._share_test(ctx, KIT_FILE, 3, idle=False, new_session=True)
        self.assertEqual(row["verdict"], kit.REFUSED)
        specs = started.call_args.args[1]
        self.assertEqual([spec.get("new_session") for spec in specs], [None, True])

    def test_summary_reads_each_share_row_into_its_own_key(self) -> None:
        verdicts = {"nice19_share": kit.HONOURED, "sched_idle_share": kit.PARTIAL,
                    "nice19_share_new_session": kit.NOT_HONOURED,
                    "sched_idle_share_new_session": kit.REFUSED}  # fmt: skip
        sections: dict[str, object] = {
            "scheduler": {"status": kit.OK} | {k: {"verdict": v} for k, v in verdicts.items()}
        }
        summary = kit.summarize(sections)
        self.assertEqual(
            [summary[key] for key in ("nice19_honoured", "sched_idle_honoured",
                                      "nice19_honoured_across_sessions",
                                      "sched_idle_honoured_across_sessions")],
            list(verdicts.values()),
        )  # fmt: skip

    def test_pair_coverage_uses_the_normal_burners_window(self) -> None:
        normal = {"cpu_s": 0.29, "wall_s": 0.30}
        starved_low = {"cpu_s": 0.01, "wall_s": 0.48}
        share, coverage = kit.pair_shares(normal, starved_low)
        self.assertAlmostEqual(share, 0.01 / 0.30)
        self.assertAlmostEqual(coverage, 1.0)
        unpinned_low = {"cpu_s": 0.30, "wall_s": 0.30}
        self.assertAlmostEqual(
            kit.pair_shares({"cpu_s": 0.30, "wall_s": 0.30}, unpinned_low)[1], 2.0
        )


class BudgetTests(unittest.TestCase):
    """The run never exceeds its budget."""

    def test_an_exhausted_budget_allows_nothing(self) -> None:
        budget = kit.Budget(0.0)
        self.assertEqual(budget.remaining(), 0.0)
        self.assertFalse(budget.allows(0.001))
        self.assertTrue(kit.Budget(60.0).allows(1.0))

    def test_run_children_spawns_nothing_without_budget(self) -> None:
        outcome = kit.run_children(KIT_FILE, [{"role": "nope"}], run_s=1.0, budget=kit.Budget(0.0))
        self.assertEqual(outcome.status, kit.SKIPPED_BUDGET)

    def test_a_zero_budget_run_skips_every_section(self) -> None:
        doc = kit.run_benchmark(TEST_PROFILE, kit_path=KIT_FILE, max_seconds=0.0)
        statuses = {name: section(doc, "sections", name, "status") for name in kit.SECTIONS}
        self.assertEqual(set(statuses.values()), {kit.SKIPPED_BUDGET})
        self.assertEqual(doc["status"], kit.COMPLETE_WITH_SKIPS)
        self.assertEqual(doc["determinism"], kit.DIFFERS_FROM_GOLDEN)

    def test_workloads_beyond_the_budget_are_skipped_not_run(self) -> None:
        ctx = kit.RunContext(
            profile=TEST_PROFILE,
            budget=kit.Budget(0.5),
            dataset=kit.make_dataset(),
            kit_path=KIT_FILE,
            procs=(1,),
            cpu=None,
        )
        result = kit.section_workloads("venuecore", ctx)
        rows = result["workloads"]
        assert isinstance(rows, dict)
        self.assertEqual({row["status"] for row in rows.values()}, {kit.SKIPPED_BUDGET})

    def test_user_skips_are_recorded(self) -> None:
        doc = kit.run_benchmark(TEST_PROFILE, kit_path=KIT_FILE, skip=frozenset(kit.SECTIONS))
        self.assertEqual({section(doc, "sections", n, "status") for n in kit.SECTIONS},
                         {kit.SKIPPED_BY_USER})  # fmt: skip
        self.assertEqual(doc["status"], kit.COMPLETE)


class WorkerTests(unittest.TestCase):
    """The worker protocol: spec, READY, GO, RESULT; failures never hang."""

    def test_worker_waits_for_go(self) -> None:
        out = io.StringIO()
        spec = json.dumps({"role": "burn", "duration_s": 0.0})
        self.assertEqual(kit.worker_main(io.StringIO(spec + "\nSTOP\n"), out), 1)
        self.assertTrue(out.getvalue().startswith("READY "))
        self.assertNotIn("RESULT", out.getvalue())

    def test_burn_worker_reports_cpu_and_wall_time(self) -> None:
        out = io.StringIO()
        spec = json.dumps({"role": "burn", "duration_s": 0.02})
        self.assertEqual(kit.worker_main(io.StringIO(spec + "\nGO\n"), out), 0)
        result = json.loads(out.getvalue().splitlines()[-1].partition(" ")[2])
        self.assertGreaterEqual(result["wall_s"], 0.02)
        self.assertGreater(result["chunks"], 0)

    def test_probe_worker_reports_wakeup_lags(self) -> None:
        out = io.StringIO()
        spec = json.dumps({"role": "probe", "duration_s": 0.05, "tick_s": 0.005})
        self.assertEqual(kit.worker_main(io.StringIO(spec + "\nGO\n"), out), 0)
        result = json.loads(out.getvalue().splitlines()[-1].partition(" ")[2])
        self.assertGreater(result["lag_ms"]["count"], 0)

    def test_unknown_role_is_refused(self) -> None:
        self.assertEqual(kit.worker_main(io.StringIO('{"role": "nope"}\n'), io.StringIO()),
                         kit.EXIT_USAGE)  # fmt: skip

    def test_a_failing_worker_fails_fast_with_its_stderr(self) -> None:
        outcome = kit.run_children(KIT_FILE, [{"role": "nope"}], run_s=1.0, budget=kit.Budget(60.0))
        self.assertEqual(outcome.status, kit.FAILED)
        self.assertIn("unknown worker spec", outcome.detail)

    def test_workers_compute_the_golden_result(self) -> None:
        spec: dict[str, object] = {"role": "workload", "workload": "bar_step_fixed_int",
                                   "duration_s": 0.01}  # fmt: skip
        outcome = kit.run_children(KIT_FILE, [spec, spec], run_s=5.0, budget=kit.Budget(60.0))
        self.assertEqual(outcome.status, kit.OK)
        self.assertEqual({r["checksum"] for r in outcome.results},
                         {kit.GOLDEN_CHECKSUMS["bar_step_fixed_int"]})  # fmt: skip


class EndToEndTests(unittest.TestCase):
    """One whole run: the document every router run produces."""

    def test_document_is_one_json_object_of_this_schema(self) -> None:
        doc = e2e_document()
        self.assertEqual(json.loads(json.dumps(doc)), doc)
        self.assertEqual(doc["schema"], kit.SCHEMA)
        self.assertEqual(doc["status"], kit.COMPLETE)
        self.assertEqual(doc["errors"], [])
        self.assertEqual(section(doc, "dataset", "golden"), kit.MATCHES_GOLDEN)
        self.assertEqual(doc["determinism"], kit.MATCHES_GOLDEN)

    def test_every_section_ran_with_a_known_status(self) -> None:
        doc = e2e_document()
        for name in kit.SECTIONS:
            with self.subTest(section=name):
                self.assertIn(
                    section(doc, "sections", name, "status"), {kit.OK, kit.UNSUPPORTED_PLATFORM}
                )
        self.assertLessEqual(set(kit._walk_statuses(doc["sections"])), kit.SECTION_STATUSES)

    def test_every_workload_ran_and_matched_its_golden(self) -> None:
        doc = e2e_document()
        for name in ("bars", "venuecore", "hashing"):
            rows = section(doc, "sections", name, "workloads")
            assert isinstance(rows, dict)
            for workload, row in rows.items():
                with self.subTest(workload=workload):
                    self.assertEqual(row["golden"], kit.MATCHES_GOLDEN)
                    self.assertGreater(row["rate_per_s"], 0)
        self.assertEqual(len(kit._all_checksums(doc["sections"])), len(kit.WORKLOADS))  # type: ignore[arg-type]

    def test_scaling_runs_every_worker_count_and_matches_golden(self) -> None:
        doc = e2e_document()
        for name in kit.SCALING_WORKLOADS:
            for procs in ("1", "2"):
                run = section(doc, "sections", "scaling", name, procs)
                assert isinstance(run, dict)
                with self.subTest(workload=name, procs=procs):
                    self.assertEqual(run["status"], kit.OK)
                    self.assertEqual(len(run["per_proc_rate_per_s"]), int(procs))
                    self.assertEqual(run["golden"], kit.MATCHES_GOLDEN)
            self.assertEqual(section(doc, "sections", "scaling", name, "1", "efficiency"), 1.0)

    def test_summary_carries_the_le9_numbers(self) -> None:
        summary = e2e_document()["summary"]
        assert isinstance(summary, dict)
        for key in ("bar_steps_per_s_per_core", "replay_events_per_s_per_core",
                    "venuecore_fills_per_s_per_core", "canonical_json_mb_per_s",
                    "bytes_per_decimal_bar", "bytes_per_candle_like"):  # fmt: skip
            with self.subTest(key=key):
                self.assertGreater(summary[key], 0)
        self.assertEqual(summary["loop_lag_pause_ms"], 50.0)
        if not IS_LINUX:
            for key in ("nice19_honoured", "sched_idle_honoured", "nice19_honoured_across_sessions",
                        "sched_idle_honoured_across_sessions", "rlimit_as_1gib"):  # fmt: skip
                with self.subTest(key=key):
                    self.assertEqual(summary[key], kit.UNSUPPORTED_PLATFORM)

    def test_candle_like_objects_cost_more_than_tuples(self) -> None:
        objects = section(e2e_document(), "sections", "memory", "objects")
        assert isinstance(objects, dict)
        fixed = objects["fixed_int_tuple"]["bytes_per_object"]
        decimal = objects["decimal_tuple"]["bytes_per_object"]
        candle = objects["candle_like_dataclass"]["bytes_per_object"]
        self.assertLess(fixed, decimal)
        self.assertLess(decimal, candle)

    def test_document_carries_no_hostname_home_or_user_name(self) -> None:
        text = json.dumps(e2e_document())
        for secretish in (platform.node(), str(Path.home()), os.environ.get("USERNAME", ""),
                          os.environ.get("USER", ""), str(BENCH_DIR)):  # fmt: skip
            if len(secretish) >= 4:
                with self.subTest(value_length=len(secretish)):
                    self.assertNotIn(secretish, text)

    def test_document_records_the_kit_hash(self) -> None:
        doc = e2e_document()
        self.assertEqual(
            section(doc, "kit", "sha256"), hashlib.sha256(KIT_FILE.read_bytes()).hexdigest()
        )
        self.assertEqual(section(doc, "kit", "version"), kit.KIT_VERSION)


@unittest.skipUnless(IS_LINUX, "nice, SCHED_IDLE, affinity and RLIMIT_AS are Linux facts")
class LinuxSchedulerAndMemoryTests(unittest.TestCase):
    """The workers really apply nice 19, SCHED_IDLE and the pin; RLIMIT_AS 1 GiB is enforced
    (in the laptop's Docker leg; the router run is the measurement itself)."""

    def test_low_burners_run_at_nice_19_and_sched_idle_on_one_cpu(self) -> None:
        doc = e2e_document()
        cpu = section(doc, "sections", "scheduler", "cpu")
        nice_low = section(doc, "sections", "scheduler", "nice19_share", "low", "applied")
        idle_low = section(doc, "sections", "scheduler", "sched_idle_share", "low", "applied")
        assert isinstance(nice_low, dict)
        assert isinstance(idle_low, dict)
        self.assertEqual(nice_low["nice"], 19)
        self.assertEqual(nice_low["cpus"], str(cpu))
        self.assertEqual(idle_low["policy"], "SCHED_IDLE")
        self.assertEqual(idle_low["cpus"], str(cpu))

    def test_the_new_session_rows_run_the_low_burner_in_a_session_of_its_own(self) -> None:
        doc = e2e_document()
        for name, policy, nice in (("nice19_share_new_session", "SCHED_OTHER", 19),
                                   ("sched_idle_share_new_session", "SCHED_IDLE", 0)):  # fmt: skip
            row = section(doc, "sections", "scheduler", name)
            assert isinstance(row, dict)
            with self.subTest(row=name):
                low, normal = row["low"]["applied"], row["normal"]["applied"]
                self.assertNotIn("session_error", low)
                self.assertTrue(low["session_leader"])
                self.assertFalse(normal["session_leader"])
                self.assertEqual((low["policy"], low["nice"]), (policy, nice))
                if low["autogroup"] is not None and normal["autogroup"] is not None:
                    self.assertNotEqual(low["autogroup"], normal["autogroup"])
        self.assertFalse(section(doc, "sections", "scheduler", "nice19_share", "low", "applied",
                                 "session_leader"))  # fmt: skip

    def test_autogroup_facts_are_recorded(self) -> None:
        scheduler = section(e2e_document(), "environment", "scheduler")
        assert isinstance(scheduler, dict)
        for key in ("autogroup_enabled", "autogroup", "session_leader"):
            with self.subTest(key=key):
                self.assertIn(key, scheduler)

    def test_share_verdicts_are_values(self) -> None:
        summary = e2e_document()["summary"]
        assert isinstance(summary, dict)
        for key in ("nice19_honoured", "sched_idle_honoured", "nice19_honoured_across_sessions",
                    "sched_idle_honoured_across_sessions"):  # fmt: skip
            with self.subTest(key=key):
                self.assertIn(summary[key], ALLOWED_VERDICTS)

    def test_every_lag_condition_ran_its_burners(self) -> None:
        lag = section(e2e_document(), "sections", "scheduler", "loop_lag")
        assert isinstance(lag, dict)
        self.assertEqual(set(lag), {name for name, _ in kit.LAG_CONDITIONS})
        self.assertEqual(lag["none"]["burners_applied"], [])
        self.assertEqual([b["nice"] for b in lag["nice19"]["burners_applied"]], [19, 19])
        self.assertEqual(
            {b["policy"] for b in lag["sched_idle"]["burners_applied"]}, {"SCHED_IDLE"}
        )
        for name in lag:
            with self.subTest(condition=name):
                self.assertGreater(lag[name]["lag_ms"]["count"], 0)
                if name != "none":
                    self.assertTrue(lag[name]["burners_shared_one_cpu"])

    def test_share_rows_say_why_when_inconclusive(self) -> None:
        for name in ("nice19_share", "sched_idle_share", "nice19_share_new_session",
                     "sched_idle_share_new_session"):  # fmt: skip
            row = section(e2e_document(), "sections", "scheduler", name)
            assert isinstance(row, dict)
            with self.subTest(row=name):
                self.assertIn("inconclusive_reason", row)
                self.assertEqual(row["verdict"] == kit.INCONCLUSIVE,
                                 row["inconclusive_reason"] is not None)  # fmt: skip

    def test_rlimit_as_one_gib_is_enforced_and_the_workloads_fit(self) -> None:
        row = section(e2e_document(), "sections", "memory", "rlimit_as")
        assert isinstance(row, dict)
        self.assertEqual(row["verdict"], kit.ENFORCED)
        self.assertTrue(row["workloads_fit"])

    def test_untouched_map_costs_no_resident_memory(self) -> None:
        self.assertEqual(kit._try_map(kit.RLIMIT_BIG_MAP), kit.OK)

    def test_a_worker_reports_its_own_resident_peak_not_its_parents(self) -> None:
        # Linux carries ru_maxrss over fork and exec: a worker started while THIS process holds a
        # 256 MiB ballast would report at least 256 MiB. VmHWM starts fresh at exec.
        ballast = b"\x01" * BALLAST_BYTES
        spec: dict[str, object] = {"role": "workload", "workload": "bar_step_fixed_int",
                                   "duration_s": 0.01}  # fmt: skip
        try:
            outcome = kit.run_children(KIT_FILE, [spec], run_s=5.0, budget=kit.Budget(60.0))
        finally:
            del ballast
        self.assertEqual(outcome.status, kit.OK, outcome.detail)
        peak = outcome.results[0]["peak_rss_kib"]
        assert isinstance(peak, int)
        self.assertGreater(peak, 0)
        self.assertLess(peak, BALLAST_BYTES // 1024 // 2)

    def test_scaling_and_rlimit_workers_report_their_own_peaks(self) -> None:
        doc = e2e_document()
        for name in kit.SCALING_WORKLOADS:
            peaks = section(doc, "sections", "scaling", name, "2", "peak_rss_kib")
            assert isinstance(peaks, list)
            with self.subTest(workload=name):
                self.assertEqual(len(peaks), 2)
                self.assertTrue(all(isinstance(p, int) and p > 0 for p in peaks))
        row = section(doc, "sections", "memory", "rlimit_as")
        assert isinstance(row, dict)
        status_peak = kit.kib_value(row["status_lines"]["VmHWM"])
        assert status_peak is not None
        self.assertGreaterEqual(row["peak_rss_kib"], status_peak)
        self.assertNotIn("maxrss_kib", json.dumps(doc))

    def test_cgroup_and_proc_facts_are_read(self) -> None:
        env = e2e_document()["environment"]
        assert isinstance(env, dict)
        self.assertIn("VmHWM", section(e2e_document(), "sections", "memory", "process_status"))  # type: ignore[arg-type]
        self.assertIsNotNone(env["page_size"])
        self.assertIn("allowed_cpus", env["scheduler"])

    def test_a_cpu_outside_the_allowed_set_is_refused(self) -> None:
        cpu, why = kit._pick_cpu(10_000)
        self.assertIsNone(cpu)
        self.assertIn("not in the allowed set", why)


class CommandLineTests(unittest.TestCase):
    """The kit as the user runs it."""

    def test_selftest_passes_and_says_so_last(self) -> None:
        result = run_cli("--selftest")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.strip().splitlines()[-1].startswith("SELFTEST: PASS (5 of 5"))

    def test_run_prints_exactly_one_json_document_on_stdout(self) -> None:
        result = run_cli("run", "--profile", "smoke", "--skip", "scheduler", "--skip", "scaling",
                         "--skip", "memory")  # fmt: skip
        self.assertEqual(result.returncode, 0, result.stderr)
        doc = json.loads(result.stdout)
        self.assertEqual(doc["schema"], kit.SCHEMA)
        self.assertEqual(doc["profile"], "smoke")
        self.assertIn("[p12-bench]", result.stderr)

    def test_run_writes_out_file_and_nothing_on_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "result.json"
            skips = ("--skip", "scheduler", "--skip", "scaling", "--skip", "memory")
            result = run_cli("run", "--profile", "smoke", *skips, "--out", str(target))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["schema"], kit.SCHEMA)
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ["result.json"])

    def test_bad_procs_are_a_usage_error(self) -> None:
        self.assertEqual(run_cli("run", "--procs", "0,2").returncode, kit.EXIT_USAGE)
        self.assertEqual(run_cli("run", "--procs", "x").returncode, kit.EXIT_USAGE)

    def test_no_command_is_a_usage_error(self) -> None:
        self.assertEqual(kit.main([], stdout=io.StringIO()), kit.EXIT_USAGE)


class CompareTests(unittest.TestCase):
    """compare BASE OTHER: factors only where both measured the same work."""

    @staticmethod
    def doc(rate: float, checksum: str = "c", version: str = kit.KIT_VERSION) -> dict[str, object]:
        row = {"status": kit.OK, "rate_per_s": rate, "checksum": checksum}
        return {"schema": kit.SCHEMA, "kit": {"version": version},
                "sections": {"bars": {"workloads": {"w": row}},
                             "scaling": {kit.SCALING_WORKLOADS[0]: {"2": {
                                 "status": kit.OK, "aggregate_rate_per_s": rate * 2,
                                 "checksums": [checksum]}}}}}  # fmt: skip

    def test_factor_is_base_rate_over_other_rate(self) -> None:
        result = kit.compare(self.doc(600.0), self.doc(100.0))
        self.assertEqual(result["status"], kit.VALID)
        self.assertEqual(section(result, "rows", "bars.w", "factor_base_over_other"), 6.0)
        key = f"scaling.{kit.SCALING_WORKLOADS[0]}.x2"
        self.assertEqual(section(result, "rows", key, "factor_base_over_other"), 6.0)
        self.assertEqual(section(result, "factor_summary", "median"), 6.0)

    def test_different_work_is_invalid(self) -> None:
        result = kit.compare(self.doc(600.0), self.doc(100.0, checksum="other"))
        self.assertEqual(result["status"], kit.INVALID)
        self.assertEqual(section(result, "rows", "bars.w", "status"), kit.INVALID_CHECKSUM)

    def test_another_kit_version_is_invalid(self) -> None:
        result = kit.compare(self.doc(600.0), self.doc(100.0, version="0.0.0"))
        self.assertEqual(result["status"], kit.INVALID)

    def test_a_metric_on_one_side_only_is_missing(self) -> None:
        other = self.doc(100.0)
        other["sections"] = {"bars": {"workloads": {}}}
        result = kit.compare(self.doc(600.0), other)
        self.assertEqual(section(result, "rows", "bars.w", "status"), kit.MISSING)
        self.assertEqual(result["status"], kit.INVALID)

    def test_compare_on_the_command_line(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            base, other, junk = (Path(folder) / n for n in ("base.json", "other.json", "junk.json"))
            base.write_text(json.dumps(self.doc(600.0)), encoding="utf-8")
            other.write_text(json.dumps(self.doc(100.0)), encoding="utf-8")
            junk.write_text("[]", encoding="utf-8")
            result = run_cli("compare", str(base), str(other))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], kit.VALID)
            self.assertEqual(run_cli("compare", str(base), str(junk)).returncode, kit.EXIT_USAGE)

    def test_compare_reads_what_a_powershell_redirect_writes(self) -> None:
        # Windows PowerShell 5.1 '>' writes UTF-16 with a byte-order mark, or UTF-8 with one when
        # the profile sets utf8, and CRLF line ends.
        text = json.dumps(self.doc(100.0), indent=1).replace("\n", "\r\n") + "\r\n"
        encodings = {
            "utf8-bom.json": b"\xef\xbb\xbf" + text.encode("utf-8"),
            "utf16-le.json": b"\xff\xfe" + text.encode("utf-16-le"),
            "utf16-be.json": b"\xfe\xff" + text.encode("utf-16-be"),
            "utf8.json": text.encode("utf-8"),
        }
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / "base.json"
            base.write_text(json.dumps(self.doc(600.0)), encoding="utf-8")
            for name, raw in encodings.items():
                other = Path(folder) / name
                other.write_bytes(raw)
                with self.subTest(file=name):
                    self.assertEqual(kit._load(other), self.doc(100.0))
                    result = run_cli("compare", str(base), str(other))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(
                        section(json.loads(result.stdout), "rows", "bars.w",
                                "factor_base_over_other"), 6.0)  # fmt: skip

    def test_decode_result_text_strips_every_byte_order_mark(self) -> None:
        self.assertEqual(kit.decode_result_text(b"\xef\xbb\xbf{}"), "{}")
        self.assertEqual(kit.decode_result_text(b"\xff\xfe{\x00}\x00"), "{}")
        self.assertEqual(kit.decode_result_text(b"\xfe\xff\x00{\x00}"), "{}")
        self.assertEqual(kit.decode_result_text(b"{}"), "{}")
        with self.assertRaises(ValueError):
            kit.decode_result_text(b"\xff{}")

    def test_a_real_document_compares_valid_with_itself(self) -> None:
        doc = e2e_document()
        result = kit.compare(doc, doc)
        self.assertEqual(result["status"], kit.VALID)
        self.assertEqual(section(result, "factor_summary", "min"), 1.0)
        self.assertEqual(section(result, "factor_summary", "max"), 1.0)


class SafetyTests(unittest.TestCase):
    """Standard library only, no network module, nothing written but --out."""

    tree = ast.parse(KIT_FILE.read_text(encoding="utf-8"))

    def test_imports_are_the_pinned_stdlib_set_and_no_network_module(self) -> None:
        names: set[str] = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        self.assertEqual(names, STDLIB_IMPORTS)
        self.assertLessEqual(names, set(sys.stdlib_module_names))
        self.assertEqual(names & NETWORK_MODULES, set())

    def test_the_only_file_write_is_the_out_file(self) -> None:
        file_calls = {"write_text", "write_bytes", "mkdir", "unlink", "touch", "rename", "rmdir",
                      "open", "replace"}  # fmt: skip
        calls: list[tuple[str, str, str]] = []
        for function in ast.walk(self.tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for node in ast.walk(function):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in file_calls):  # fmt: skip
                    receiver = ast.unparse(node.func.value)
                    if node.func.attr == "replace" and len(node.args) != 1:
                        continue  # str.replace(old, new): text, not a file
                    calls.append((function.name, node.func.attr, receiver))
        self.assertEqual(sorted(calls), [
            ("_write_json_atomic", "replace", "temporary"),
            ("_write_json_atomic", "write_text", "temporary"),
            ("read_text", "open", "path"),
        ])  # fmt: skip
        builtin_open = [n for n in ast.walk(self.tree) if isinstance(n, ast.Call)
                        and isinstance(n.func, ast.Name) and n.func.id == "open"]  # fmt: skip
        self.assertEqual(builtin_open, [])

    def test_workers_run_this_interpreter_and_this_file_only(self) -> None:
        source = KIT_FILE.read_text(encoding="utf-8")
        self.assertEqual(source.count("subprocess.Popen("), 1)
        self.assertIn('[sys.executable, "-I", "-B", str(kit_path), "_worker"]', source)
        self.assertNotIn("shell=True", source)


if __name__ == "__main__":
    unittest.main()
