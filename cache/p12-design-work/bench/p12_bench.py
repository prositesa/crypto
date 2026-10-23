# ruff: noqa: INP001
"""P12-P3 router benchmark kit: the LE9 precondition (.cache/p12-design/PLAN.md section 6
"Parallel NOW" item P3, section 8 and the section 10 row "Router per-core speed; nice and
SCHED_IDLE honoured in the RouterOS container; memory"; .cache/learning-design/PLAN.md LE9
"Precondition").

It measures, on the machine it runs on, with deterministic synthetic inputs and a bounded runtime:
  * bars:      bar parsing, the Decimal replay merge with a rule, the adverse-order bar step (bars
               per second per core), Decimal against fixed-point integers;
  * venuecore: a stand-in for the VenueCore fill simulation (P5 HO13-01 is not built yet): book
               walk, quantize, VWAP, fee, margin and liquidation price for linear (quantity and
               contract multiplier) and inverse contracts at 5 and 20 book levels;
  * hashing:   canonical JSON plus sha256 (journal and bundle hashing);
  * scaling:   the bar step and a fill in 1..N parallel worker processes (per-core speed and how it
               scales with the lab's worker count);
  * scheduler: whether nice 19 and SCHED_IDLE are honoured INSIDE this container (two busy processes
               pinned to one CPU; the low one in the kit's session, then in a session and autogroup
               of its own) and the sleep wake-up lag of a normal-priority probe on that CPU
               while lab-like burners run at normal priority, at nice 19 and at SCHED_IDLE (the LE9
               governor pauses lab work when core's loop-lag p99 exceeds 50 ms);
  * memory:    bytes per bar object (Decimal tuple, fixed-point tuple, a Candle-like slotted
               dataclass), the process and cgroup memory files, and whether RLIMIT_AS 1 GiB per lab
               worker is enforced.

Python standard library only. No network and no socket (no socket, ssl, http, urllib or asyncio
import), no secret, no environment dump, no hostname, no file written except --out. Progress goes to
stderr; the result is ONE JSON document (stdout, or --out).

    python -I -B p12_bench.py run --profile full > router-full.json  the router run (about 3-6 min)
    python -I -B p12_bench.py run --profile quick                    a short run (15-90 s)
    python -I -B p12_bench.py compare BASE.json OTHER.json           factors BASE rate / OTHER rate
    python -I -B p12_bench.py --selftest                             offline self-check (seconds)

Scratch tool, not product code: it reads the host clock (perf_counter, process_time, one UTC
timestamp) and sleeps in the wake-up probe by design.
"""

import argparse
import dataclasses
import datetime as dt
import errno
import functools
import gc
import hashlib
import heapq
import json
import math
import mmap
import os
import platform
import queue
import subprocess
import sys
import threading
import time
import tracemalloc
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Context, Decimal, localcontext
from pathlib import Path
from typing import TextIO

if sys.platform != "win32":
    import resource

type JsonDict = dict[str, object]
type TextBar = tuple[int, str, str, str, str, str]
type DecBar = tuple[int, Decimal, Decimal, Decimal, Decimal]
type IntBar = tuple[int, int, int, int]
type Book = tuple[tuple[Decimal, Decimal], ...]

KIT_VERSION = "1.1.0"
SCHEMA = "p12-bench/1"
COMPARE_SCHEMA = "p12-bench-compare/1"

# --- statuses and verdicts (values, never exceptions) -------------------------------------------
OK = "OK"
FAILED = "FAILED"
SKIPPED_BUDGET = "SKIPPED_BUDGET"
SKIPPED_BY_USER = "SKIPPED_BY_USER"
UNSUPPORTED_PLATFORM = "UNSUPPORTED_PLATFORM"
NO_KIT_FILE = "NO_KIT_FILE"
HONOURED = "HONOURED"
PARTIAL = "PARTIAL"
NOT_HONOURED = "NOT_HONOURED"
REFUSED = "REFUSED"
INCONCLUSIVE = "INCONCLUSIVE"
ENFORCED = "ENFORCED"
NOT_ENFORCED = "NOT_ENFORCED"
MATCHES_GOLDEN = "MATCHES_GOLDEN"
DIFFERS_FROM_GOLDEN = "DIFFERS_FROM_GOLDEN"
COMPLETE = "COMPLETE"
COMPLETE_WITH_SKIPS = "COMPLETE_WITH_SKIPS"
INCOMPLETE = "INCOMPLETE"
INTERRUPTED = "INTERRUPTED"
VALID = "VALID"
INVALID = "INVALID"
INVALID_CHECKSUM = "INVALID_CHECKSUM"
MISSING = "MISSING"
SECTION_STATUSES = frozenset({OK, FAILED, SKIPPED_BUDGET, SKIPPED_BY_USER, UNSUPPORTED_PLATFORM,
                              NO_KIT_FILE})  # fmt: skip
SECTIONS = ("bars", "venuecore", "hashing", "scaling", "scheduler", "memory")

EXIT_OK = 0
EXIT_FAILED = 3
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")

# --- the synthetic inputs (a 64-bit LCG, independent of the random module) ----------------------
SEED = 20261023
LCG_MULTIPLIER = 6364136223846793005
LCG_INCREMENT = 1442695040888963407
MASK64 = (1 << 64) - 1
LCG_SHIFT = 33
STREAMS = 10
BARS_PER_STREAM = 2000
EPOCH_MS = 1_759_276_800_000  # 2025-10-01T00:00:00Z, on an hour boundary
MINUTE_MS = 60_000
MINUTES_PER_HOUR = 60
BASE_TICKS = 100_000  # 10,000.0 at tick 0.1
STREAM_TICK_SPREAD = 37_000
MOVE_DIVISOR = 2_500  # the largest ordinary 1m move: 0.04% of the price
WICK_DIVISOR = 4_000  # the largest wick beyond open and close: 0.025% of the price
JUMP_ODDS = 1_000  # one bar in about 1,000 jumps
JUMP_PER_MILLE = 15  # by 1.5% of the price, up or down
MIN_PRICE_TICKS = 1_000
MAX_VOLUME_MILLI = 250_000
TICKS_PER_UNIT = 10
MILLI = 1000

# --- the bar workloads ----------------------------------------------------------------------------
CTX = Context(prec=34, rounding=ROUND_HALF_EVEN)
ZERO = Decimal(0)
ONE = Decimal(1)
TICK = Decimal("0.1")
RULE_OPEN_MINUTE = 0
RULE_CHECK_MINUTE = 55
RULE_THRESHOLD = Decimal("0.002")
POSITION_QTY = Decimal("0.5")
STOP_FACTOR = Decimal("0.996")
TP_FACTOR = Decimal("1.006")
LIQ_FACTOR = Decimal("0.992")
FUNDING_RATE = Decimal("0.0001")
FUNDING_EVERY_MIN = 480
POSITION_QTY_MILLI = 500
STOP_PER_MILLE = 4
TP_PER_MILLE = 6
LIQ_PER_MILLE = 8
PER_MILLE = 1000
HIT_LIQUIDATION = 0
HIT_STOP = 1
HIT_TAKE_PROFIT = 2

# --- the VenueCore stand-in (synthetic product shapes, not any venue's real numbers) -------------
FILLS_PER_BATCH = 2048
BOOKS = 256
ORDER_STRIDE = 7
MAX_LEVELS = 20
LEVEL_COUNTS = (5, 20)
BOOK_BASE_TICKS = 300_000
BOOK_DRIFT_TICKS = 20_000
LEVEL_GAP_TICKS = 3
QTY_SIZE_MAX_MILLI = 2_000
CONTRACT_SIZE_MAX = 400
ORDER_QTY_MAX_TENTH_MILLI = 50_000
ORDER_CONTRACTS_MAX = 1_500
BOOK_SEED_OFFSET = 1_000
FEE_QUANT = Decimal("0.00000001")


@dataclass(frozen=True, slots=True, kw_only=True)
class ProductShape:
    """A synthetic futures product shape for the fill stand-in (inverse: contracts of a fixed USD
    value, settled in coin; linear: quantity in base units times a multiplier, settled in quote)."""

    name: str
    inverse: bool
    tick: Decimal
    step: Decimal
    multiplier: Decimal
    taker_fee: Decimal
    leverage: Decimal
    maintenance: Decimal


SHAPES = (
    ProductShape(name="linear_qty", inverse=False, tick=Decimal("0.1"), step=Decimal("0.001"),
                 multiplier=ONE, taker_fee=Decimal("0.0005"), leverage=Decimal(10),
                 maintenance=Decimal("0.004")),
    ProductShape(name="linear_contracts", inverse=False, tick=Decimal("0.1"), step=ONE,
                 multiplier=Decimal("0.01"), taker_fee=Decimal("0.0005"), leverage=Decimal(10),
                 maintenance=Decimal("0.004")),
    ProductShape(name="inverse_contracts", inverse=True, tick=Decimal("0.1"), step=ONE,
                 multiplier=Decimal(100), taker_fee=Decimal("0.0005"), leverage=Decimal(10),
                 maintenance=Decimal("0.004")),
)  # fmt: skip

# --- scheduler tests ----------------------------------------------------------------------------
# The kernel's sched_prio_to_weight table, nice -20 .. 19, and the SCHED_IDLE weight.
CFS_WEIGHTS = (
    88761, 71755, 56483, 46273, 36291, 29154, 23254, 18705, 14949, 11916,
    9548, 7620, 6100, 4904, 3906, 3121, 2501, 1991, 1586, 1277,
    1024, 820, 655, 526, 423, 335, 272, 215, 172, 137,
    110, 87, 70, 56, 45, 36, 29, 23, 18, 15,
)  # fmt: skip
NICE_MIN = -20
NICE_MAX = 19
SCHED_IDLE_WEIGHT = 3
LAB_NICE = 19
MIN_COVERAGE = 0.6  # the pair got at least 60% of the pinned CPU
MAX_COVERAGE = 1.10  # above this the pair did not share one CPU (the pin did not hold);
# native runs that shared one CPU measured 0.94-1.00, a half-held pin under QEMU 1.25
PAIR_DID_NOT_GET_THE_CPU = "PAIR_DID_NOT_GET_THE_CPU"
PAIR_DID_NOT_SHARE_ONE_CPU = "PAIR_DID_NOT_SHARE_ONE_CPU"
NO_PRIORITY_GAP = "NO_PRIORITY_GAP"
HONOURED_FACTOR = 3.0
HONOURED_SLACK = 0.03
EQUAL_SHARE = 0.5
NOT_HONOURED_SHARE = 0.40
LAG_TICK_S = 0.01
LAG_BURNERS = 2
LAG_BURN_MARGIN_S = 0.5
LOOP_LAG_PAUSE_MS = 50.0
BURN_CHUNK = 2_000
BURN_LCG_A = 1103515245
BURN_LCG_C = 12345
BURN_MASK = 0x7FFFFFFF
PERCENTILES = (50.0, 90.0, 99.0, 99.9)
MS_PER_S = 1000.0
# Autogroups (sched(7)): with them on, and the tasks in the root cpu group, nice and SCHED_IDLE
# act only INSIDE one autogroup, and setsid starts a new one; the share tests run the low burner
# once in the kit's session and once in a session of its own.
AUTOGROUP_FILE = Path("/proc/self/autogroup")
AUTOGROUP_ENABLED_FILE = Path("/proc/sys/kernel/sched_autogroup_enabled")
LAG_CONDITIONS: tuple[tuple[str, JsonDict | None], ...] = (
    ("none", None),
    ("normal", {}),
    ("nice19", {"nice": LAB_NICE}),
    ("sched_idle", {"idle": True}),
)

# --- memory -----------------------------------------------------------------------------------
GIB = 1 << 30
MIB = 1 << 20
RLIMIT_AS_BYTES = GIB
RLIMIT_SMALL_MAP = 256 * MIB
RLIMIT_BIG_MAP = GIB + GIB // 4
READ_LIMIT = 8192
CGROUP_ROOT = Path("/sys/fs/cgroup")
CGROUP_FILES = (
    "cgroup.controllers", "cpu.max", "cpu.weight", "cpu.weight.nice", "cpuset.cpus.effective",
    "memory.max", "memory.high", "memory.current", "memory.peak", "memory.events",
    "memory.pressure", "memory.swap.max", "pids.max",
)  # fmt: skip
STATUS_KEYS = ("VmPeak", "VmSize", "VmHWM", "VmRSS", "VmData", "Threads", "Cpus_allowed_list")
MEMINFO_KEYS = ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")
CPUINFO_KEYS = ("CPU implementer", "CPU part", "CPU architecture", "model name", "BogoMIPS")

# --- children and the budget --------------------------------------------------------------------
READY_TIMEOUT_S = 120.0
RESULT_GRACE_S = 60.0
CHILD_STARTUP_ALLOWANCE_S = 5.0
PREPARE_ALLOWANCE_S = 2.0
STDERR_TAIL_LINES = 20
KILL_WAIT_S = 10.0
SCALING_WORKLOADS = ("bar_step_decimal", "fill_linear_qty_5")
ROUND_RATE = 1
ROUND_SECONDS = 4
ROUND_SHARE = 5


class NonDeterministicBatchError(RuntimeError):
    """A batch returned a different checksum than the first batch of the same workload."""


# =================================================================================================
# Synthetic inputs
# =================================================================================================


class Lcg:
    """A 64-bit linear congruential generator (Knuth MMIX constants); 31-bit outputs."""

    __slots__ = ("_state",)

    def __init__(self, seed: int) -> None:
        self._state = seed & MASK64

    def next31(self) -> int:
        """The next 31-bit value."""
        self._state = (self._state * LCG_MULTIPLIER + LCG_INCREMENT) & MASK64
        return self._state >> LCG_SHIFT

    def below(self, bound: int) -> int:
        """A value in [0, bound)."""
        return self.next31() % bound


def fmt_ticks(ticks: int) -> str:
    """A price in ticks of 0.1 as text, exactly one decimal."""
    return f"{ticks // TICKS_PER_UNIT}.{ticks % TICKS_PER_UNIT}"


def fmt_milli(value: int) -> str:
    """A quantity in thousandths as text, exactly three decimals."""
    return f"{value // MILLI}.{value % MILLI:03d}"


def make_stream(seed: int, count: int, base_ticks: int) -> tuple[TextBar, ...]:
    """One stream of 1m bars as exchange-style text rows (open time, o, h, l, c, volume)."""
    rng = Lcg(seed)
    price = base_ticks
    bars: list[TextBar] = []
    for index in range(count):
        open_ticks = price
        move_max = max(1, open_ticks // MOVE_DIVISOR)
        move = rng.below(2 * move_max + 1) - move_max
        if rng.below(JUMP_ODDS) == 0:
            jump = open_ticks * JUMP_PER_MILLE // PER_MILLE
            move += jump if rng.below(2) else -jump
        close_ticks = max(MIN_PRICE_TICKS, open_ticks + move)
        wick_max = max(1, open_ticks // WICK_DIVISOR)
        high_ticks = max(open_ticks, close_ticks) + rng.below(wick_max)
        low_ticks = max(MIN_PRICE_TICKS, min(open_ticks, close_ticks) - rng.below(wick_max))
        volume = 1 + rng.below(MAX_VOLUME_MILLI)
        bars.append((
            EPOCH_MS + index * MINUTE_MS, fmt_ticks(open_ticks), fmt_ticks(high_ticks),
            fmt_ticks(low_ticks), fmt_ticks(close_ticks), fmt_milli(volume),
        ))  # fmt: skip
        price = close_ticks
    return tuple(bars)


@dataclass(frozen=True, slots=True)
class Dataset:
    """The synthetic input: STREAMS streams of BARS_PER_STREAM bars, and its sha256."""

    streams: tuple[tuple[TextBar, ...], ...]
    sha256: str

    def rows(self) -> list[TextBar]:
        """Every bar, stream after stream."""
        return [bar for stream in self.streams for bar in stream]


def make_dataset() -> Dataset:
    """The deterministic dataset every workload reads."""
    streams = tuple(
        make_stream(SEED + k, BARS_PER_STREAM, BASE_TICKS + k * STREAM_TICK_SPREAD)
        for k in range(STREAMS)
    )
    digest = hashlib.sha256()
    for stream in streams:
        for bar in stream:
            digest.update((",".join(str(field) for field in bar) + "\n").encode("ascii"))
    return Dataset(streams=streams, sha256=digest.hexdigest())


# =================================================================================================
# Workloads
# =================================================================================================


@dataclass(frozen=True, slots=True)
class Prepared:
    """A ready workload: one batch call returns the batch checksum; units_per_batch is its size."""

    batch: Callable[[], str]
    units_per_batch: int


@dataclass(frozen=True, slots=True)
class Workload:
    """A named workload of a section, with the unit its rate is counted in."""

    name: str
    section: str
    unit: str
    prepare: Callable[[Dataset], Prepared]


def _decimal_streams(dataset: Dataset) -> list[list[DecBar]]:
    """Per stream: (open time, open, high, low, close) as Decimals."""
    return [
        [(ts, Decimal(o), Decimal(h), Decimal(lo), Decimal(c)) for ts, o, h, lo, c, _ in stream]
        for stream in dataset.streams
    ]


def _int_streams(dataset: Dataset) -> list[list[IntBar]]:
    """Per stream: (open time, high, low, close) in integer ticks."""
    return [
        [(ts, int(h.replace(".", "")), int(lo.replace(".", "")), int(c.replace(".", "")))
         for ts, _, h, lo, c, _ in stream]
        for stream in dataset.streams
    ]  # fmt: skip


def _prepare_parse_decimal(dataset: Dataset) -> Prepared:
    rows = dataset.rows()

    def batch() -> str:
        out = [
            (ts, Decimal(o), Decimal(h), Decimal(lo), Decimal(c), Decimal(v))
            for ts, o, h, lo, c, v in rows
        ]
        return f"{len(out)}:{out[-1][4]}:{out[len(out) // 2][1]}:{out[0][5]}"

    return Prepared(batch, len(rows))


def _prepare_parse_fixed(dataset: Dataset) -> Prepared:
    rows = dataset.rows()

    def batch() -> str:
        out = [
            (ts, int(o.replace(".", "")), int(h.replace(".", "")), int(lo.replace(".", "")),
             int(c.replace(".", "")), int(v.replace(".", "")))
            for ts, o, h, lo, c, v in rows
        ]  # fmt: skip
        return f"{len(out)}:{out[-1][4]}:{out[len(out) // 2][1]}:{out[0][5]}"

    return Prepared(batch, len(rows))


def _merge_batch(streams: list[list[DecBar]]) -> str:
    """Heap merge of every stream with a Decimal hour-open rule (the architect's bench.py shape)."""
    heap = [(stream[0][0], k, 0) for k, stream in enumerate(streams)]
    heapq.heapify(heap)
    open_px: list[Decimal | None] = [None] * len(streams)
    count = signals = 0
    with localcontext(CTX):
        while heap:
            ts, k, i = heapq.heappop(heap)
            stream = streams[k]
            _, o, _, _, c = stream[i]
            minute = (ts // MINUTE_MS) % MINUTES_PER_HOUR
            if minute == RULE_OPEN_MINUTE:
                open_px[k] = o
            elif minute == RULE_CHECK_MINUTE:
                base = open_px[k]
                if base is not None and abs((c - base) / base) > RULE_THRESHOLD:
                    signals += 1
            count += 1
            if i + 1 < len(stream):
                heapq.heappush(heap, (stream[i + 1][0], k, i + 1))
    return f"{count}:{signals}"


def _prepare_merge(dataset: Dataset) -> Prepared:
    streams = _decimal_streams(dataset)
    return Prepared(functools.partial(_merge_batch, streams), sum(len(s) for s in streams))


def _levels(price: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """Stop, take-profit and liquidation prices of a long opened at ``price``."""
    return (
        (price * STOP_FACTOR).quantize(TICK, rounding=ROUND_DOWN),
        (price * TP_FACTOR).quantize(TICK, rounding=ROUND_UP),
        (price * LIQ_FACTOR).quantize(TICK, rounding=ROUND_UP),
    )


def _step_decimal(stream: list[DecBar], hits: list[int]) -> tuple[Decimal, Decimal]:
    """One stream through the adverse-order bar step (liquidation, then stop, then take-profit on
    the bar's low and high), a mark to market at the close and funding every 8 h."""
    entry = stream[0][4]
    stop, take, liq = _levels(entry)
    funding = upnl = ZERO
    for ts, _, high, low, close in stream:
        hit = (HIT_LIQUIDATION if low <= liq else HIT_STOP if low <= stop
               else HIT_TAKE_PROFIT if high >= take else -1)  # fmt: skip
        if hit >= 0:
            hits[hit] += 1
            entry = close
            stop, take, liq = _levels(close)
        upnl = (close - entry) * POSITION_QTY
        if (ts // MINUTE_MS) % FUNDING_EVERY_MIN == 0:
            funding += close * POSITION_QTY * FUNDING_RATE
    return funding, upnl


def _bar_step_decimal_batch(streams: list[list[DecBar]]) -> str:
    hits = [0, 0, 0]
    funding = upnl = ZERO
    with localcontext(CTX):
        for stream in streams:
            stream_funding, stream_upnl = _step_decimal(stream, hits)
            funding += stream_funding
            upnl += stream_upnl
    return f"{hits[0]}:{hits[1]}:{hits[2]}:{funding}:{upnl}"


def _prepare_bar_step_decimal(dataset: Dataset) -> Prepared:
    streams = _decimal_streams(dataset)
    return Prepared(functools.partial(_bar_step_decimal_batch, streams),
                    sum(len(s) for s in streams))  # fmt: skip


def _levels_int(price: int) -> tuple[int, int, int]:
    """``_levels`` in integer ticks: the stop rounds down (price minus the CEILING of 0.4%), the
    take-profit and the liquidation price round up, exactly as the Decimal quantize does."""
    return (
        price - -(-price * STOP_PER_MILLE // PER_MILLE),
        price + -(-price * TP_PER_MILLE // PER_MILLE),
        price - price * LIQ_PER_MILLE // PER_MILLE,
    )


def _step_int(stream: list[IntBar], hits: list[int]) -> tuple[int, int]:
    """The same bar step in integer ticks and thousandths (funding as an unscaled numerator)."""
    entry = stream[0][3]
    stop, take, liq = _levels_int(entry)
    funding = upnl = 0
    for ts, high, low, close in stream:
        hit = (HIT_LIQUIDATION if low <= liq else HIT_STOP if low <= stop
               else HIT_TAKE_PROFIT if high >= take else -1)  # fmt: skip
        if hit >= 0:
            hits[hit] += 1
            entry = close
            stop, take, liq = _levels_int(close)
        upnl = (close - entry) * POSITION_QTY_MILLI
        if (ts // MINUTE_MS) % FUNDING_EVERY_MIN == 0:
            funding += close * POSITION_QTY_MILLI
    return funding, upnl


def _bar_step_int_batch(streams: list[list[IntBar]]) -> str:
    hits = [0, 0, 0]
    funding = upnl = 0
    for stream in streams:
        stream_funding, stream_upnl = _step_int(stream, hits)
        funding += stream_funding
        upnl += stream_upnl
    return f"{hits[0]}:{hits[1]}:{hits[2]}:{funding}:{upnl}"


def _prepare_bar_step_int(dataset: Dataset) -> Prepared:
    streams = _int_streams(dataset)
    return Prepared(functools.partial(_bar_step_int_batch, streams), sum(len(s) for s in streams))


def make_books(shape_index: int, shape: ProductShape) -> tuple[list[Book], list[Decimal]]:
    """BOOKS ask books of MAX_LEVELS levels and BOOKS order quantities for one shape."""
    rng = Lcg(SEED + BOOK_SEED_OFFSET + shape_index)
    books: list[Book] = []
    for _ in range(BOOKS):
        price = BOOK_BASE_TICKS + rng.below(BOOK_DRIFT_TICKS)
        levels: list[tuple[Decimal, Decimal]] = []
        for _ in range(MAX_LEVELS):
            size = (Decimal(rng.below(CONTRACT_SIZE_MAX) + 1) if shape.step >= ONE
                    else Decimal(fmt_milli(rng.below(QTY_SIZE_MAX_MILLI) + 1)))  # fmt: skip
            levels.append((Decimal(fmt_ticks(price)), size))
            price += 1 + rng.below(LEVEL_GAP_TICKS)
        books.append(tuple(levels))
    orders = [
        Decimal(rng.below(ORDER_CONTRACTS_MAX) + 1) if shape.step >= ONE
        else Decimal(rng.below(ORDER_QTY_MAX_TENTH_MILLI) + 1).scaleb(-4, CTX)
        for _ in range(BOOKS)
    ]  # fmt: skip
    return books, orders


def _walk(book: Book, want: Decimal, shape: ProductShape) -> tuple[Decimal, Decimal]:
    """Walk the asks until ``want`` is filled or the book ends: (filled, cost)."""
    got = cost = ZERO
    for price, size in book:
        left = want - got
        take = min(size, left)
        if shape.inverse:
            cost += take * shape.multiplier / price
        else:
            cost += price * take * shape.multiplier
        got += take
        if got >= want:
            break
    return got, cost


def _fill_batch(books: list[Book], orders: list[Decimal], shape: ProductShape) -> str:
    """FILLS_PER_BATCH simulated taker buys: quantize, walk, VWAP, fee, margin, liquidation."""
    total = ZERO
    rejects = partials = 0
    with localcontext(CTX):
        liq_factor = ONE - ONE / shape.leverage + shape.maintenance
        for i in range(FILLS_PER_BATCH):
            want = orders[(i * ORDER_STRIDE) % BOOKS].quantize(shape.step, rounding=ROUND_DOWN)
            if want <= ZERO:
                rejects += 1
                continue
            got, cost = _walk(books[i % BOOKS], want, shape)
            if got < want:
                partials += 1
            vwap = (
                got * shape.multiplier / cost if shape.inverse else cost / (got * shape.multiplier)
            )
            px = vwap.quantize(shape.tick, rounding=ROUND_HALF_EVEN)
            fee = (cost * shape.taker_fee).quantize(FEE_QUANT, rounding=ROUND_UP)
            margin = cost / shape.leverage
            liq = (px * liq_factor).quantize(shape.tick, rounding=ROUND_UP)
            total += px + fee + margin + liq
    return f"{rejects}:{partials}:{total}"


def _prepare_fill(dataset: Dataset, *, shape_index: int, levels: int) -> Prepared:
    del dataset  # the books are their own synthetic input
    shape = SHAPES[shape_index]
    books, orders = make_books(shape_index, shape)
    cut = [book[:levels] for book in books]
    return Prepared(functools.partial(_fill_batch, cut, orders, shape), FILLS_PER_BATCH)


def _hash_batch(records: list[dict[str, object]]) -> str:
    data = json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    raw = data.encode("utf-8")
    return f"{len(raw)}:{hashlib.sha256(raw).hexdigest()}"


def _prepare_hash(dataset: Dataset) -> Prepared:
    records: list[dict[str, object]] = [
        {"t": ts, "o": o, "h": h, "l": lo, "c": c, "v": v} for ts, o, h, lo, c, v in dataset.rows()
    ]
    size = int(_hash_batch(records).split(":", 1)[0])
    return Prepared(functools.partial(_hash_batch, records), size)


WORKLOADS: tuple[Workload, ...] = (
    Workload("parse_decimal", "bars", "bars", _prepare_parse_decimal),
    Workload("parse_fixed_int", "bars", "bars", _prepare_parse_fixed),
    Workload("merge_rule_decimal", "bars", "events", _prepare_merge),
    Workload("bar_step_decimal", "bars", "bar_steps", _prepare_bar_step_decimal),
    Workload("bar_step_fixed_int", "bars", "bar_steps", _prepare_bar_step_int),
    *(
        Workload(f"fill_{shape.name}_{levels}", "venuecore", "fills",
                 functools.partial(_prepare_fill, shape_index=index, levels=levels))
        for index, shape in enumerate(SHAPES)
        for levels in LEVEL_COUNTS
    ),
    Workload("canonical_json_sha256", "hashing", "bytes", _prepare_hash),
)  # fmt: skip
WORKLOADS_BY_NAME: Mapping[str, Workload] = {w.name: w for w in WORKLOADS}

# One batch of each workload on the dataset above: identical on every platform and Python 3.12+.
GOLDEN_DATASET_SHA256 = "a31f8109828972d8f40a74f550ebbe4c84e6bf6bcc6acef9aaf7b14e5754be5b"
GOLDEN_CHECKSUMS: Mapping[str, str] = {
    "parse_decimal": "20000:42392.3:28500.0:16.062",
    "parse_fixed_int": "20000:423923:285000:16062",
    "merge_rule_decimal": "20000:98",
    "bar_step_decimal": "13:28:22:66.460530:152.95",
    "bar_step_fixed_int": "13:28:22:6646053000:1529500",
    "fill_linear_qty_5": "0:280:136306480.79194400",
    "fill_linear_qty_20": "0:0:137016557.93747120",
    "fill_linear_contracts_5": "0:672:161634750.99729600",
    "fill_linear_contracts_20": "0:0:168944257.53545200",
    "fill_inverse_contracts_5": "0:696:121073424.3835030794742234398429914",
    "fill_inverse_contracts_20": "0:0:121073754.3185006042841419109850283",
    "canonical_json_sha256": (
        "1789994:16a971cda18deffc3291bf9d03ac72306d437cc57f797365f28f31d023c1f47a"
    ),
}


# =================================================================================================
# Measurement
# =================================================================================================


@dataclass(frozen=True, slots=True)
class Measurement:
    """Batches of one workload run back to back for at least the requested duration."""

    checksum: str
    batches: int
    units: int
    elapsed_s: float
    cpu_s: float

    def as_json(self, unit: str) -> JsonDict:
        """The measurement as JSON, with the rate in ``unit`` per second."""
        rate = self.units / self.elapsed_s if self.elapsed_s > 0 else 0.0
        out: JsonDict = {
            "unit": unit,
            "rate_per_s": round(rate, ROUND_RATE),
            "batches": self.batches,
            "units": self.units,
            "elapsed_s": round(self.elapsed_s, ROUND_SECONDS),
            "cpu_s": round(self.cpu_s, ROUND_SECONDS),
            "checksum": self.checksum,
        }
        if unit == "bytes":
            out["mb_per_s"] = round(rate / 1e6, 2)
        return out


def measure(prepared: Prepared, duration_s: float) -> Measurement:
    """One warm-up batch (its checksum is the reference), then batches until ``duration_s`` has
    passed; every batch must return the reference checksum."""
    checksum = prepared.batch()
    gc.collect()
    batches = 0
    cpu_start = time.process_time()
    start = time.perf_counter()
    while True:
        got = prepared.batch()
        if got != checksum:
            raise NonDeterministicBatchError(f"batch {batches} returned {got!r}, not {checksum!r}")
        batches += 1
        elapsed = time.perf_counter() - start
        if elapsed >= duration_s:
            break
    cpu = time.process_time() - cpu_start
    return Measurement(checksum, batches, batches * prepared.units_per_batch, elapsed, cpu)


def golden_status(checksums: Mapping[str, str]) -> str:
    """MATCHES_GOLDEN when every given checksum equals its pinned value."""
    ok = all(GOLDEN_CHECKSUMS.get(name) == value for name, value in checksums.items())
    return MATCHES_GOLDEN if ok and checksums else DIFFERS_FROM_GOLDEN


def percentile(values: Sequence[float], pct: float) -> float:
    """Nearest-rank percentile of a non-empty sequence."""
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100.0 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def lag_summary(lags_ms: Sequence[float]) -> JsonDict:
    """Count, percentiles, max and the count above the LE9 pause threshold, in milliseconds."""
    if not lags_ms:
        return {"count": 0}
    out: JsonDict = {"count": len(lags_ms)}
    for pct in PERCENTILES:
        out[f"p{pct:g}_ms"] = round(percentile(lags_ms, pct), 3)
    out["max_ms"] = round(max(lags_ms), 3)
    out["mean_ms"] = round(sum(lags_ms) / len(lags_ms), 3)
    out["over_pause_threshold"] = sum(1 for lag in lags_ms if lag > LOOP_LAG_PAUSE_MS)
    return out


def cfs_weight(nice: int) -> int:
    """The scheduler weight of a nice value (clamped to -20 .. 19)."""
    clamped = min(NICE_MAX, max(NICE_MIN, nice))
    return CFS_WEIGHTS[clamped - NICE_MIN]


def expected_low_share(*, normal_nice: int, low_nice: int, low_idle: bool) -> float:
    """The CPU share the low-priority burner gets if the kernel honours its priority."""
    normal = cfs_weight(normal_nice)
    low = SCHED_IDLE_WEIGHT if low_idle else cfs_weight(low_nice)
    return low / (low + normal)


def share_problem(*, expected: float, coverage: float) -> str | None:
    """Why a pinned pair's shares cannot be read, or None. ``coverage`` is the pair's CPU time over
    the normal burner's wall time: about 1.0 when the two shared one CPU; well below when other
    work took that CPU; near 2.0 when the pin did not hold and each burner had a CPU."""
    if coverage < MIN_COVERAGE:
        return PAIR_DID_NOT_GET_THE_CPU
    if coverage > MAX_COVERAGE:
        return PAIR_DID_NOT_SHARE_ONE_CPU
    if expected >= NOT_HONOURED_SHARE:
        return NO_PRIORITY_GAP
    return None


def classify_share(*, observed: float, expected: float, coverage: float) -> str:
    """HONOURED when the low burner's share is near its expected share, NOT_HONOURED when the two
    burners split the CPU about evenly, PARTIAL between; INCONCLUSIVE when ``share_problem`` names a
    reason."""
    if share_problem(expected=expected, coverage=coverage) is not None:
        return INCONCLUSIVE
    limit = min(
        max(expected * HONOURED_FACTOR, expected + HONOURED_SLACK), (expected + EQUAL_SHARE) / 2
    )
    if observed <= limit:
        return HONOURED
    if observed >= NOT_HONOURED_SHARE:
        return NOT_HONOURED
    return PARTIAL


def cpu_list(cpus: Sequence[int]) -> str:
    """CPU ids in the kernel's list format: 2-5,7,9-10."""
    parts: list[str] = []
    ordered = sorted(set(cpus))
    start = prev = None
    for cpu in [*ordered, None]:
        if cpu is not None and prev is not None and cpu == prev + 1:
            prev = cpu
            continue
        if start is not None and prev is not None:
            parts.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = cpu
    return ",".join(parts)


class Budget:
    """The wall-clock budget of one run."""

    __slots__ = ("_deadline",)

    def __init__(self, max_seconds: float) -> None:
        self._deadline = time.perf_counter() + max_seconds

    def remaining(self) -> float:
        """Seconds left (never negative)."""
        return max(0.0, self._deadline - time.perf_counter())

    def allows(self, need_s: float) -> bool:
        """Whether ``need_s`` seconds still fit."""
        return self.remaining() >= need_s


# =================================================================================================
# Child processes (workers)
# =================================================================================================


def _errno_name(exc: OSError) -> str:
    return errno.errorcode.get(exc.errno or 0, str(exc.errno))


class _Child:
    """One worker process; its stdout lines and stderr tail are pumped by daemon threads."""

    def __init__(self, kit_path: Path, spec: JsonDict) -> None:
        argv = [sys.executable, "-I", "-B", str(kit_path), "_worker"]
        self.proc = subprocess.Popen(  # noqa: S603 - fixed argv: this interpreter and this file
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8",
        )  # fmt: skip
        self.lines: queue.Queue[str | None] = queue.Queue()
        self.err_tail: list[str] = []
        self._pumps = (
            threading.Thread(target=self._pump_out, daemon=True),
            threading.Thread(target=self._pump_err, daemon=True),
        )
        for pump in self._pumps:
            pump.start()
        self.send(json.dumps(spec, sort_keys=True))

    def _pump_out(self) -> None:
        stream = self.proc.stdout
        if stream is not None:
            for line in stream:
                self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def _pump_err(self) -> None:
        stream = self.proc.stderr
        if stream is not None:
            for line in stream:
                self.err_tail.append(line.rstrip("\n"))
                del self.err_tail[:-STDERR_TAIL_LINES]

    def send(self, line: str) -> None:
        """One line to the worker's stdin (ignored when the worker is gone)."""
        stdin = self.proc.stdin
        if stdin is None:
            return
        try:
            stdin.write(line + "\n")
            stdin.flush()
        except OSError:
            return

    def expect(self, tag: str, deadline: float) -> JsonDict | None:
        """The payload of the next ``tag`` line, or None at EOF or the deadline."""
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return None
            try:
                line = self.lines.get(timeout=remaining)
            except queue.Empty:
                return None
            if line is None:
                return None
            head, _, body = line.partition(" ")
            if head == tag:
                payload = json.loads(body)
                return payload if isinstance(payload, dict) else None

    def close(self) -> None:
        """Kill the worker if it still runs, reap it, close every pipe, join the pumps."""
        if self.proc.poll() is None:
            self.proc.kill()
        try:
            self.proc.wait(timeout=KILL_WAIT_S)
        except subprocess.TimeoutExpired:
            return
        for pump in self._pumps:
            pump.join(timeout=KILL_WAIT_S)
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    continue


@dataclass(frozen=True, slots=True)
class ChildOutcome:
    """What a group of workers returned."""

    status: str
    results: tuple[JsonDict, ...] = ()
    detail: str = ""

    def failure_json(self) -> JsonDict:
        """The failure as a JSON section."""
        return {"status": self.status, "detail": self.detail}


def run_children(kit_path: Path, specs: Sequence[JsonDict], *, run_s: float,
                 budget: Budget) -> ChildOutcome:  # fmt: skip
    """Start every worker, wait until all are READY, send GO to all at once, collect every RESULT.
    Every wait is bounded by the budget; the workers are always reaped."""
    if not budget.allows(run_s):
        return ChildOutcome(SKIPPED_BUDGET, detail="budget exhausted before start")
    children: list[_Child] = []
    try:
        children.extend(_Child(kit_path, spec) for spec in specs)
        ready_deadline = time.perf_counter() + min(READY_TIMEOUT_S, budget.remaining())
        for index, child in enumerate(children):
            if child.expect("READY", ready_deadline) is None:
                return ChildOutcome(FAILED, detail=_child_failure("READY", index, child))
        for child in children:
            child.send("GO")
        result_deadline = time.perf_counter() + min(run_s + RESULT_GRACE_S, budget.remaining())
        results: list[JsonDict] = []
        for index, child in enumerate(children):
            result = child.expect("RESULT", result_deadline)
            if result is None:
                return ChildOutcome(FAILED, detail=_child_failure("RESULT", index, child))
            results.append(result)
        return ChildOutcome(OK, tuple(results))
    finally:
        for child in children:
            child.close()


def _child_failure(stage: str, index: int, child: _Child) -> str:
    code = child.proc.poll()
    tail = " | ".join(child.err_tail[-STDERR_TAIL_LINES:])
    return f"worker {index}: no {stage} (exit code {code}); stderr: {tail}"


# =================================================================================================
# The worker side
# =================================================================================================


def _emit(out: TextIO, tag: str, payload: JsonDict) -> None:
    out.write(f"{tag} {json.dumps(payload, sort_keys=True)}\n")
    out.flush()


def _wait_go(inp: TextIO) -> bool:
    return inp.readline().strip() == "GO"


def _policy_name(policy: int) -> str:
    if sys.platform != "linux":
        return "UNKNOWN"
    names = {
        os.SCHED_OTHER: "SCHED_OTHER",
        os.SCHED_BATCH: "SCHED_BATCH",
        os.SCHED_IDLE: "SCHED_IDLE",
        os.SCHED_FIFO: "SCHED_FIFO",
        os.SCHED_RR: "SCHED_RR",
    }
    return names.get(policy, str(policy))


def apply_scheduling(spec: Mapping[str, object]) -> JsonDict:
    """Start a new session (``new_session``: setsid, which also gives the process a new autogroup
    where the kernel has autogroups), pin to ``cpu``, set ``nice`` and switch to SCHED_IDLE as the
    spec asks; report what the kernel accepted (read back) and every refusal as an errno name."""
    if sys.platform != "linux":
        return {"status": UNSUPPORTED_PLATFORM}
    applied: JsonDict = {}
    if spec.get("new_session") is True:
        try:
            os.setsid()
        except OSError as exc:
            applied["session_error"] = _errno_name(exc)
    cpu = spec.get("cpu")
    if isinstance(cpu, int):
        try:
            os.sched_setaffinity(0, {cpu})
        except OSError as exc:
            applied["affinity_error"] = _errno_name(exc)
    nice = spec.get("nice")
    if isinstance(nice, int):
        try:
            os.setpriority(os.PRIO_PROCESS, 0, nice)
        except OSError as exc:
            applied["nice_error"] = _errno_name(exc)
    if spec.get("idle") is True:
        try:
            os.sched_setscheduler(0, os.SCHED_IDLE, os.sched_param(0))
        except OSError as exc:
            applied["policy_error"] = _errno_name(exc)
    applied["cpus"] = cpu_list(sorted(os.sched_getaffinity(0)))
    applied["nice"] = os.getpriority(os.PRIO_PROCESS, 0)
    applied["policy"] = _policy_name(os.sched_getscheduler(0))
    applied["session_leader"] = os.getsid(0) == os.getpid()
    applied["autogroup"] = read_text(AUTOGROUP_FILE)
    return applied


def kib_value(text: object) -> int | None:
    """The number of a /proc ``N kB`` value, or None."""
    if not isinstance(text, str):
        return None
    number, _, unit = text.partition(" ")
    return int(number) if number.isdigit() and unit == "kB" else None


def peak_rss_kib() -> int | None:
    """This process's OWN resident peak in KiB: VmHWM of /proc/self/status, which starts fresh at
    exec (None without /proc). Not ru_maxrss: Linux carries ru_maxrss over fork and exec, so a
    worker would report its parent's peak."""
    return kib_value(proc_status().get("VmHWM"))


def _role_workload(spec: Mapping[str, object], inp: TextIO, out: TextIO) -> int:
    workload = WORKLOADS_BY_NAME[str(spec["workload"])]
    prepared = workload.prepare(make_dataset())
    applied = apply_scheduling(spec)
    _emit(out, "READY", {"applied": applied})
    if not _wait_go(inp):
        return 1
    duration = float(str(spec["duration_s"]))
    result = measure(prepared, duration).as_json(workload.unit)
    result["applied"] = applied
    result["peak_rss_kib"] = peak_rss_kib()
    _emit(out, "RESULT", result)
    return 0


def _burn(duration_s: float) -> tuple[int, int]:
    x = 1
    chunks = 0
    start = time.perf_counter()
    while time.perf_counter() - start < duration_s:
        for _ in range(BURN_CHUNK):
            x = (x * BURN_LCG_A + BURN_LCG_C) & BURN_MASK
        chunks += 1
    return chunks, x


def _role_burn(spec: Mapping[str, object], inp: TextIO, out: TextIO) -> int:
    applied = apply_scheduling(spec)
    _emit(out, "READY", {"applied": applied})
    if not _wait_go(inp):
        return 1
    duration = float(str(spec["duration_s"]))
    cpu_start = time.process_time()
    start = time.perf_counter()
    chunks, _ = _burn(duration)
    _emit(out, "RESULT", {
        "applied": applied, "chunks": chunks, "cpu_s": round(time.process_time() - cpu_start, 6),
        "wall_s": round(time.perf_counter() - start, 6),
    })  # fmt: skip
    return 0


def _role_probe(spec: Mapping[str, object], inp: TextIO, out: TextIO) -> int:
    applied = apply_scheduling(spec)
    _emit(out, "READY", {"applied": applied})
    if not _wait_go(inp):
        return 1
    duration = float(str(spec["duration_s"]))
    tick = float(str(spec.get("tick_s", LAG_TICK_S)))
    lags: list[float] = []
    start = time.perf_counter()
    while time.perf_counter() - start < duration:
        before = time.perf_counter()
        time.sleep(tick)  # noqa: TID251 - the probe measures the sleep wake-up lag itself
        lags.append((time.perf_counter() - before - tick) * MS_PER_S)
    _emit(out, "RESULT", {"applied": applied, "lag_ms": lag_summary(lags)})
    return 0


def _try_map(size: int) -> str:
    """Map ``size`` bytes of private anonymous memory WITHOUT touching it (no RSS), then unmap."""
    flags = mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS | getattr(mmap, "MAP_NORESERVE", 0)
    try:
        mapping = mmap.mmap(-1, size, flags=flags)
    except OSError as exc:
        return _errno_name(exc)
    mapping.close()
    return OK


def _role_rlimit(spec: Mapping[str, object], inp: TextIO, out: TextIO) -> int:
    if sys.platform != "linux":
        _emit(out, "READY", {"status": UNSUPPORTED_PLATFORM})
        _wait_go(inp)
        _emit(out, "RESULT", {"status": UNSUPPORTED_PLATFORM})
        return 0
    limit = int(str(spec["limit_bytes"]))
    _emit(out, "READY", {})
    if not _wait_go(inp):
        return 1
    result: JsonDict = {"big_map_without_limit": _try_map(RLIMIT_BIG_MAP)}
    try:
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(resource.RLIMIT_AS, (limit, hard if 0 <= hard < limit else limit))
    except (OSError, ValueError) as exc:
        result["setrlimit_error"] = type(exc).__name__
    dataset = make_dataset()
    result["workload_checksums"] = {
        name: WORKLOADS_BY_NAME[name].prepare(dataset).batch() for name in SCALING_WORKLOADS
    }
    result["small_map_under_limit"] = _try_map(RLIMIT_SMALL_MAP)
    result["big_map_under_limit"] = _try_map(RLIMIT_BIG_MAP)
    result["status_lines"] = proc_status()
    result["peak_rss_kib"] = peak_rss_kib()
    _emit(out, "RESULT", result)
    return 0


ROLES: Mapping[str, Callable[[Mapping[str, object], TextIO, TextIO], int]] = {
    "workload": _role_workload,
    "burn": _role_burn,
    "probe": _role_probe,
    "rlimit": _role_rlimit,
}


def worker_main(inp: TextIO, out: TextIO) -> int:
    """A worker: one JSON spec line in, READY, wait for GO, RESULT."""
    spec = json.loads(inp.readline())
    if not isinstance(spec, dict) or spec.get("role") not in ROLES:
        sys.stderr.write(f"unknown worker spec: {spec!r}\n")
        return EXIT_USAGE
    return ROLES[str(spec["role"])](spec, inp, out)


# =================================================================================================
# Environment and memory facts (read-only reads; every absent file is reported as absent)
# =================================================================================================


def read_text(path: Path) -> str | None:
    """At most READ_LIMIT characters of a text file, or None when it cannot be read."""
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return handle.read(READ_LIMIT).strip()
    except OSError:
        return None


def _key_values(text: str | None, keys: Sequence[str]) -> JsonDict:
    out: JsonDict = {}
    for line in (text or "").splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in keys:
            out.setdefault(key.strip(), value.strip())
    return out


def proc_status() -> JsonDict:
    """The memory and CPU lines of /proc/self/status."""
    return _key_values(read_text(Path("/proc/self/status")), STATUS_KEYS)


def _cpuinfo() -> JsonDict:
    text = read_text(Path("/proc/cpuinfo"))
    values: dict[str, set[str]] = {}
    for line in (text or "").splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in CPUINFO_KEYS:
            values.setdefault(key.strip(), set()).add(value.strip())
    processors = sum(1 for line in (text or "").splitlines() if line.startswith("processor"))
    return {"processors_listed": processors, **{k: sorted(v) for k, v in sorted(values.items())}}


def _limits() -> JsonDict:
    if sys.platform != "linux":
        return {"status": UNSUPPORTED_PLATFORM}
    out: JsonDict = {}
    for name in ("RLIMIT_AS", "RLIMIT_DATA", "RLIMIT_NICE", "RLIMIT_RTPRIO", "RLIMIT_NPROC"):
        soft, hard = resource.getrlimit(getattr(resource, name))
        out[name] = [soft, hard]
    return out


def _scheduler_facts() -> JsonDict:
    if sys.platform != "linux":
        return {"status": UNSUPPORTED_PLATFORM}
    return {
        "nice": os.getpriority(os.PRIO_PROCESS, 0),
        "policy": _policy_name(os.sched_getscheduler(0)),
        "loadavg": [round(x, 2) for x in os.getloadavg()],
        "euid_is_root": os.geteuid() == 0,
        "allowed_cpus": cpu_list(sorted(os.sched_getaffinity(0))),
        "autogroup_enabled": read_text(AUTOGROUP_ENABLED_FILE),
        "autogroup": read_text(AUTOGROUP_FILE),
        "session_leader": os.getsid(0) == os.getpid(),
    }


def cgroup_files() -> JsonDict:
    """The cgroup v2 files of this process's cgroup (absent ones as null)."""
    return {name: read_text(CGROUP_ROOT / name) for name in CGROUP_FILES} | {
        "proc_self_cgroup": read_text(Path("/proc/self/cgroup")),
        "memory.stat_present": (CGROUP_ROOT / "memory.stat").exists(),
    }


def kit_sha256(kit_path: Path | None) -> str | None:
    """sha256 of the kit file (the evidence that the reviewed file is the one that ran)."""
    if kit_path is None:
        return None
    try:
        return hashlib.sha256(kit_path.read_bytes()).hexdigest()
    except OSError:
        return None


def environment() -> JsonDict:
    """Interpreter, platform, CPU, scheduler, limits and cgroup facts. No hostname, no path, no
    environment variable."""
    gil_check = getattr(sys, "_is_gil_enabled", None)
    page_size = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else None
    return {
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "gil_enabled": bool(gil_check()) if callable(gil_check) else True,
        },
        "platform": {
            "system": platform.system(),
            "machine": platform.machine(),
            "kernel": platform.release(),
            "libc": "-".join(platform.libc_ver()),
        },
        "cpu": {
            "cpu_count": os.cpu_count(),
            "process_cpu_count": os.process_cpu_count(),
            "cpuinfo": _cpuinfo(),
        },
        "scheduler": _scheduler_facts(),
        "limits": _limits(),
        "page_size": page_size,
        "overcommit_memory": read_text(Path("/proc/sys/vm/overcommit_memory")),
        "cgroup": cgroup_files(),
        "meminfo": _key_values(read_text(Path("/proc/meminfo")), MEMINFO_KEYS),
    }


# =================================================================================================
# Sections
# =================================================================================================


@dataclass(frozen=True, slots=True, kw_only=True)
class Profile:
    """Durations of one run; ``procs`` is the scaling worker counts."""

    name: str
    workload_s: float
    scaling_s: float
    procs: tuple[int, ...]
    share_s: float
    lag_s: float
    max_seconds: float


PROFILES: Mapping[str, Profile] = {
    "smoke": Profile(name="smoke", workload_s=0.02, scaling_s=0.05, procs=(1, 2), share_s=0.3,
                     lag_s=0.3, max_seconds=120.0),
    "quick": Profile(name="quick", workload_s=0.25, scaling_s=0.5, procs=(1, 2), share_s=1.0,
                     lag_s=1.0, max_seconds=180.0),
    "full": Profile(name="full", workload_s=3.0, scaling_s=4.0, procs=(1, 2, 3, 4, 6), share_s=6.0,
                    lag_s=6.0, max_seconds=900.0),
}  # fmt: skip


@dataclass(frozen=True, slots=True, kw_only=True)
class RunContext:
    """Everything a section needs."""

    profile: Profile
    budget: Budget
    dataset: Dataset
    kit_path: Path | None
    procs: tuple[int, ...]
    cpu: int | None


def section_workloads(section: str, ctx: RunContext) -> JsonDict:
    """Every workload of ``section`` in this process, at the inherited priority."""
    results: JsonDict = {}
    for workload in WORKLOADS:
        if workload.section != section:
            continue
        if not ctx.budget.allows(ctx.profile.workload_s + PREPARE_ALLOWANCE_S):
            results[workload.name] = {"status": SKIPPED_BUDGET}
            continue
        _log(f"{section}: {workload.name}")
        row = measure(workload.prepare(ctx.dataset), ctx.profile.workload_s).as_json(workload.unit)
        row["status"] = OK
        row["golden"] = golden_status({workload.name: str(row["checksum"])})
        results[workload.name] = row
    return {"status": OK, "workloads": results}


def _scaling_run(ctx: RunContext, kit_path: Path, name: str, procs: int) -> JsonDict:
    spec: JsonDict = {"role": "workload", "workload": name, "duration_s": ctx.profile.scaling_s}
    outcome = run_children(kit_path, [spec] * procs, budget=ctx.budget,
                           run_s=ctx.profile.scaling_s + CHILD_STARTUP_ALLOWANCE_S)  # fmt: skip
    if outcome.status != OK:
        return outcome.failure_json()
    rates = [float(str(r["rate_per_s"])) for r in outcome.results]
    checksums = sorted({str(r["checksum"]) for r in outcome.results})
    return {
        "status": OK,
        "procs": procs,
        "per_proc_rate_per_s": rates,
        "aggregate_rate_per_s": round(sum(rates), ROUND_RATE),
        "min_rate_per_s": min(rates),
        "checksums": checksums,
        "golden": golden_status({name: checksums[0]}) if len(checksums) == 1
        else DIFFERS_FROM_GOLDEN,
        "peak_rss_kib": [r.get("peak_rss_kib") for r in outcome.results],
    }  # fmt: skip


def section_scaling(ctx: RunContext) -> JsonDict:
    """The scaling workloads in 1..N parallel workers (unpinned, inherited priority)."""
    if ctx.kit_path is None:
        return {"status": NO_KIT_FILE}
    out: JsonDict = {"status": OK, "procs": list(ctx.procs)}
    for name in SCALING_WORKLOADS:
        runs: dict[str, JsonDict] = {}
        for procs in ctx.procs:
            _log(f"scaling: {name} x{procs}")
            runs[str(procs)] = _scaling_run(ctx, ctx.kit_path, name, procs)
        single = runs.get("1", {})
        base = float(str(single.get("aggregate_rate_per_s", 0.0)))
        for procs_text, run in runs.items():
            if run.get("status") == OK and base > 0:
                aggregate = float(str(run["aggregate_rate_per_s"]))
                run["efficiency"] = round(aggregate / (int(procs_text) * base), 3)
        out[name] = runs
    return out


def pair_shares(normal: Mapping[str, object], low: Mapping[str, object]) -> tuple[float, float]:
    """(the low burner's CPU share, the pair's coverage) from two burn results. Coverage is over
    the NORMAL burner's wall time: a starved low burner finishes its last chunk late, and its
    longer wall must not hide a pair that did not share one CPU."""
    normal_cpu = float(str(normal["cpu_s"]))
    low_cpu = float(str(low["cpu_s"]))
    total = normal_cpu + low_cpu
    wall = max(float(str(normal["wall_s"])), 1e-9)
    return (low_cpu / total if total > 0 else 0.0), total / wall


def _share_test(ctx: RunContext, kit_path: Path, cpu: int, *, idle: bool,
                new_session: bool = False) -> JsonDict:  # fmt: skip
    """Two burners pinned to ``cpu``: one at the inherited priority, one at nice 19 or
    SCHED_IDLE; with ``new_session`` the low one first starts a session (and autogroup) of its
    own, as a lab process started apart from core would run."""
    low_extra: JsonDict = {"idle": True} if idle else {"nice": LAB_NICE}
    if new_session:
        low_extra["new_session"] = True
    base: JsonDict = {"role": "burn", "duration_s": ctx.profile.share_s, "cpu": cpu}
    outcome = run_children(kit_path, [base, base | low_extra], budget=ctx.budget,
                           run_s=ctx.profile.share_s + CHILD_STARTUP_ALLOWANCE_S)  # fmt: skip
    if outcome.status != OK:
        return outcome.failure_json()
    normal, low = outcome.results
    normal_applied = normal["applied"]
    low_applied = low["applied"]
    if not isinstance(normal_applied, dict) or not isinstance(low_applied, dict):
        return {"status": FAILED, "detail": "worker reported no applied settings"}
    row: JsonDict = {"status": OK, "cpu": cpu, "normal": normal, "low": low}
    refusal = low_applied.get("policy_error" if idle else "nice_error")
    if refusal is not None or "affinity_error" in low_applied or "session_error" in low_applied:
        row["verdict"] = REFUSED
        return row
    observed, coverage = pair_shares(normal, low)
    expected = expected_low_share(
        normal_nice=int(str(normal_applied["nice"])),
        low_nice=int(str(low_applied["nice"])),
        low_idle=idle,
    )
    row |= {
        "observed_low_share": round(observed, ROUND_SHARE),
        "expected_low_share": round(expected, ROUND_SHARE),
        "coverage": round(coverage, 3),
        "verdict": classify_share(observed=observed, expected=expected, coverage=coverage),
        "inconclusive_reason": share_problem(expected=expected, coverage=coverage),
    }
    return row


def _lag_test(ctx: RunContext, kit_path: Path, cpu: int, extra: JsonDict | None) -> JsonDict:
    probe: JsonDict = {"role": "probe", "duration_s": ctx.profile.lag_s, "cpu": cpu,
                       "tick_s": LAG_TICK_S}  # fmt: skip
    specs = [probe]
    if extra is not None:
        burner: JsonDict = {"role": "burn", "duration_s": ctx.profile.lag_s + LAG_BURN_MARGIN_S,
                            "cpu": cpu} | extra  # fmt: skip
        specs += [burner] * LAG_BURNERS
    outcome = run_children(
        kit_path,
        specs,
        budget=ctx.budget,
        run_s=ctx.profile.lag_s + LAG_BURN_MARGIN_S + CHILD_STARTUP_ALLOWANCE_S,
    )
    if outcome.status != OK:
        return outcome.failure_json()
    lag = outcome.results[0]["lag_ms"]
    row: JsonDict = {"status": OK, "lag_ms": lag, "probe_applied": outcome.results[0]["applied"]}
    burners = outcome.results[1:]
    row["burners_applied"] = [r["applied"] for r in burners]
    if burners:
        cpu_s = sum(float(str(r["cpu_s"])) for r in burners)
        wall_s = max(*(float(str(r["wall_s"])) for r in burners), 1e-9)
        row["burner_coverage"] = round(cpu_s / wall_s, 3)
        row["burners_shared_one_cpu"] = cpu_s / wall_s <= MAX_COVERAGE
    return row


def _pick_cpu(requested: int | None) -> tuple[int | None, str]:
    if sys.platform != "linux":
        return None, UNSUPPORTED_PLATFORM
    allowed = sorted(os.sched_getaffinity(0))
    if requested is None:
        return allowed[-1], OK
    if requested in allowed:
        return requested, OK
    return None, f"cpu {requested} is not in the allowed set {cpu_list(allowed)}"


def section_scheduler(ctx: RunContext) -> JsonDict:
    """nice 19 and SCHED_IDLE shares on one pinned CPU (the low burner in the kit's session, then
    in its own session), and the probe's wake-up lag there."""
    if sys.platform != "linux":
        return {"status": UNSUPPORTED_PLATFORM}
    if ctx.kit_path is None:
        return {"status": NO_KIT_FILE}
    cpu, why = _pick_cpu(ctx.cpu)
    if cpu is None:
        return {"status": FAILED, "detail": why}
    _log(f"scheduler: nice {LAB_NICE} share on cpu {cpu}")
    nice_row = _share_test(ctx, ctx.kit_path, cpu, idle=False)
    _log(f"scheduler: SCHED_IDLE share on cpu {cpu}")
    idle_row = _share_test(ctx, ctx.kit_path, cpu, idle=True)
    _log(f"scheduler: nice {LAB_NICE} share on cpu {cpu}, low burner in its own session")
    nice_apart = _share_test(ctx, ctx.kit_path, cpu, idle=False, new_session=True)
    _log(f"scheduler: SCHED_IDLE share on cpu {cpu}, low burner in its own session")
    idle_apart = _share_test(ctx, ctx.kit_path, cpu, idle=True, new_session=True)
    lag: JsonDict = {}
    for name, extra in LAG_CONDITIONS:
        _log(f"scheduler: wake-up lag with burners '{name}' on cpu {cpu}")
        lag[name] = _lag_test(ctx, ctx.kit_path, cpu, extra)
    return {"status": OK, "cpu": cpu, "nice19_share": nice_row, "sched_idle_share": idle_row,
            "nice19_share_new_session": nice_apart, "sched_idle_share_new_session": idle_apart,
            "loop_lag": lag}  # fmt: skip


@dataclass(frozen=True, slots=True, kw_only=True)
class CandleLike:
    """A stand-in with the fields of trader_domain.candles.Candle (symbol shared, enums omitted)."""

    symbol: str
    open_time_ms: int
    close_time_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    quote_volume: Decimal
    trades: int
    taker_buy_volume: Decimal
    taker_buy_quote_volume: Decimal
    closed: bool


def _traced(build: Callable[[], list[object]]) -> JsonDict:
    """Bytes allocated by ``build`` per object it returns (tracemalloc; the list included)."""
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        objects = build()
        after = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    per_object = (after - before) / max(1, len(objects))
    return {"objects": len(objects), "bytes_per_object": round(per_object, 1),
            "objects_per_gib": int(GIB / per_object) if per_object > 0 else None}  # fmt: skip


def object_sizes(dataset: Dataset) -> JsonDict:
    """Bytes per bar in three representations."""
    rows = dataset.rows()

    def decimal_tuples() -> list[object]:
        return [(ts, Decimal(o), Decimal(h), Decimal(lo), Decimal(c), Decimal(v))
                for ts, o, h, lo, c, v in rows]  # fmt: skip

    def int_tuples() -> list[object]:
        return [
            (ts, *(int(text.replace(".", "")) for text in (o, h, lo, c, v)))
            for ts, o, h, lo, c, v in rows
        ]

    def candles() -> list[object]:
        return [
            CandleLike(symbol="BTCUSDT", open_time_ms=ts, close_time_ms=ts + MINUTE_MS - 1,
                       open=Decimal(o), high=Decimal(h), low=Decimal(lo), close=Decimal(c),
                       volume=Decimal(v), quote_volume=Decimal(c) * Decimal(v), trades=index,
                       taker_buy_volume=Decimal(v), taker_buy_quote_volume=Decimal(c),
                       closed=True)
            for index, (ts, o, h, lo, c, v) in enumerate(rows)
        ]  # fmt: skip

    return {
        "decimal_tuple": _traced(decimal_tuples),
        "fixed_int_tuple": _traced(int_tuples),
        "candle_like_dataclass": _traced(candles),
        "sizeof_decimal": sys.getsizeof(Decimal("50000.1")),
    }


def _rlimit_check(ctx: RunContext) -> JsonDict:
    if sys.platform != "linux":
        return {"status": UNSUPPORTED_PLATFORM}
    if ctx.kit_path is None:
        return {"status": NO_KIT_FILE}
    _log("memory: RLIMIT_AS 1 GiB worker")
    spec: JsonDict = {"role": "rlimit", "limit_bytes": RLIMIT_AS_BYTES}
    outcome = run_children(ctx.kit_path, [spec], run_s=CHILD_STARTUP_ALLOWANCE_S, budget=ctx.budget)
    if outcome.status != OK:
        return outcome.failure_json()
    result = outcome.results[0]
    row: JsonDict = {"status": OK, "limit_bytes": RLIMIT_AS_BYTES} | result
    checksums = result.get("workload_checksums")
    row["workloads_fit"] = isinstance(checksums, dict) and golden_status(
        {str(k): str(v) for k, v in checksums.items()}) == MATCHES_GOLDEN  # fmt: skip
    row["verdict"] = rlimit_verdict(result)
    return row


def rlimit_verdict(result: Mapping[str, object]) -> str:
    """ENFORCED when the big mapping works without the limit and is refused under it while the
    small one still fits; REFUSED when setrlimit failed; INCONCLUSIVE otherwise."""
    if "setrlimit_error" in result:
        return REFUSED
    if result.get("big_map_without_limit") != OK or result.get("small_map_under_limit") != OK:
        return INCONCLUSIVE
    return NOT_ENFORCED if result.get("big_map_under_limit") == OK else ENFORCED


def section_memory(ctx: RunContext) -> JsonDict:
    """Object sizes, process and cgroup memory files, and the RLIMIT_AS check."""
    _log("memory: object sizes")
    out: JsonDict = {"status": OK, "objects": object_sizes(ctx.dataset)}
    out["process_status"] = proc_status()
    out["peak_rss_kib"] = peak_rss_kib()
    if ctx.budget.allows(CHILD_STARTUP_ALLOWANCE_S):
        out["rlimit_as"] = _rlimit_check(ctx)
    else:
        out["rlimit_as"] = {"status": SKIPPED_BUDGET}
    return out


# =================================================================================================
# The run, the summary, the comparison
# =================================================================================================


def _log(message: str) -> None:
    sys.stderr.write(f"[p12-bench] {message}\n")
    sys.stderr.flush()


def _utc_now() -> str:
    # Scratch tool: one wall-clock stamp for the record, never used in a computation.
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")  # noqa: TID251


SECTION_RUNNERS: Mapping[str, Callable[[RunContext], JsonDict]] = {
    "bars": functools.partial(section_workloads, "bars"),
    "venuecore": functools.partial(section_workloads, "venuecore"),
    "hashing": functools.partial(section_workloads, "hashing"),
    "scaling": section_scaling,
    "scheduler": section_scheduler,
    "memory": section_memory,
}


def _run_sections(ctx: RunContext, skip: frozenset[str], sections: JsonDict,
                  errors: list[str]) -> None:  # fmt: skip
    for name in SECTIONS:
        if name in skip:
            sections[name] = {"status": SKIPPED_BY_USER}
            continue
        if ctx.budget.remaining() <= 0:
            sections[name] = {"status": SKIPPED_BUDGET}
            continue
        try:
            sections[name] = SECTION_RUNNERS[name](ctx)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, ArithmeticError) as exc:
            sections[name] = {"status": FAILED, "detail": f"{type(exc).__name__}: {exc}"}
            errors.append(f"{name}: {type(exc).__name__}: {exc}")


def _walk_statuses(node: object) -> Iterator[str]:
    if isinstance(node, dict):
        status = node.get("status")
        if isinstance(status, str):
            yield status
        for value in node.values():
            yield from _walk_statuses(value)


def _run_status(sections: JsonDict, *, interrupted: bool) -> str:
    if interrupted:
        return INTERRUPTED
    statuses = set(_walk_statuses(sections))
    if FAILED in statuses:
        return INCOMPLETE
    return COMPLETE_WITH_SKIPS if SKIPPED_BUDGET in statuses else COMPLETE


def _all_checksums(sections: JsonDict) -> dict[str, str]:
    out: dict[str, str] = {}
    for section in ("bars", "venuecore", "hashing"):
        node = sections.get(section)
        workloads = node.get("workloads") if isinstance(node, dict) else None
        if isinstance(workloads, dict):
            out.update({name: str(row["checksum"]) for name, row in workloads.items()
                        if isinstance(row, dict) and "checksum" in row})  # fmt: skip
    return out


def _get(node: object, *path: str) -> object:
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def verdict_of(sections: JsonDict, section: str, *path: str) -> object:
    """The verdict at ``path``; when there is none, the status that explains why (the row's own
    status, else the section's)."""
    verdict = _get(sections, section, *path, "verdict")
    if verdict is not None:
        return verdict
    status = _get(sections, section, *path, "status")
    return status if status is not None else _get(sections, section, "status")


def summarize(sections: JsonDict) -> JsonDict:
    """The handful of numbers and verdicts LE9, R-02 and the section 8 tables need."""
    rate = functools.partial(_get, sections)
    scaling = sections.get("scaling")
    efficiency: JsonDict = {}
    if isinstance(scaling, dict):
        for name in SCALING_WORKLOADS:
            runs = scaling.get(name)
            if isinstance(runs, dict):
                efficiency[name] = {p: r.get("efficiency") for p, r in runs.items()
                                    if isinstance(r, dict)}  # fmt: skip
    lag = {name: _get(sections, "scheduler", "loop_lag", name, "lag_ms", "p99_ms")
           for name, _ in LAG_CONDITIONS}  # fmt: skip
    return {
        "bar_steps_per_s_per_core": rate("bars", "workloads", "bar_step_decimal", "rate_per_s"),
        "replay_events_per_s_per_core": rate("bars", "workloads", "merge_rule_decimal",
                                             "rate_per_s"),
        "decimal_bars_parsed_per_s_per_core": rate("bars", "workloads", "parse_decimal",
                                                   "rate_per_s"),
        "venuecore_fills_per_s_per_core": rate("venuecore", "workloads", "fill_linear_qty_5",
                                               "rate_per_s"),
        "canonical_json_mb_per_s": rate("hashing", "workloads", "canonical_json_sha256",
                                        "mb_per_s"),
        "scaling_efficiency": efficiency,
        "nice19_honoured": verdict_of(sections, "scheduler", "nice19_share"),
        "sched_idle_honoured": verdict_of(sections, "scheduler", "sched_idle_share"),
        "nice19_honoured_across_sessions": verdict_of(sections, "scheduler",
                                                      "nice19_share_new_session"),
        "sched_idle_honoured_across_sessions": verdict_of(sections, "scheduler",
                                                          "sched_idle_share_new_session"),
        "wakeup_lag_p99_ms": lag,
        "loop_lag_pause_ms": LOOP_LAG_PAUSE_MS,
        "rlimit_as_1gib": verdict_of(sections, "memory", "rlimit_as"),
        "bytes_per_decimal_bar": rate("memory", "objects", "decimal_tuple", "bytes_per_object"),
        "bytes_per_candle_like": rate("memory", "objects", "candle_like_dataclass",
                                      "bytes_per_object"),
    }  # fmt: skip


def resolve_kit_path() -> Path | None:
    """This file, when the kit runs from a file (not from stdin)."""
    candidate = globals().get("__file__")
    if not isinstance(candidate, str):
        return None
    path = Path(candidate).resolve()
    return path if path.is_file() else None


def run_benchmark(profile: Profile, *, kit_path: Path | None, procs: tuple[int, ...] | None = None,
                  cpu: int | None = None, skip: frozenset[str] = frozenset(),
                  max_seconds: float | None = None) -> JsonDict:  # fmt: skip
    """One run: every section in order within the budget; always returns one JSON document."""
    started = _utc_now()
    clock_start = time.perf_counter()
    budget_s = profile.max_seconds if max_seconds is None else max_seconds
    budget = Budget(budget_s)
    environment_before = environment()
    dataset = make_dataset()
    allowed = os.process_cpu_count() or 1
    chosen = tuple(p for p in (procs or profile.procs) if 1 <= p <= allowed) or (1,)
    ctx = RunContext(profile=profile, budget=budget, dataset=dataset, kit_path=kit_path,
                     procs=chosen, cpu=cpu)  # fmt: skip
    sections: JsonDict = {}
    errors: list[str] = []
    interrupted = False
    try:
        _run_sections(ctx, skip, sections, errors)
    except KeyboardInterrupt:
        interrupted = True
        errors.append("interrupted")
    checksums = _all_checksums(sections)
    return {
        "schema": SCHEMA,
        "kit": {"version": KIT_VERSION, "sha256": kit_sha256(kit_path),
                "file": kit_path.name if kit_path else None},
        "profile": profile.name,
        "params": dataclasses.asdict(profile) | {"procs": list(chosen), "cpu": cpu,
                                                 "skip": sorted(skip), "max_seconds": budget_s},
        "started_utc": started,
        "finished_utc": _utc_now(),
        "wall_s": round(time.perf_counter() - clock_start, 2),
        "status": _run_status(sections, interrupted=interrupted),
        "dataset": {"streams": STREAMS, "bars_per_stream": BARS_PER_STREAM,
                    "sha256": dataset.sha256,
                    "golden": MATCHES_GOLDEN if dataset.sha256 == GOLDEN_DATASET_SHA256
                    else DIFFERS_FROM_GOLDEN},
        "determinism": golden_status(checksums),
        "result_digest": hashlib.sha256(json.dumps(checksums, sort_keys=True).encode()).hexdigest(),
        "environment": environment_before,
        "environment_after": {"scheduler": _scheduler_facts(), "process_status": proc_status()},
        "sections": sections,
        "summary": summarize(sections),
        "errors": errors,
    }  # fmt: skip


def _metric_rows(doc: Mapping[str, object]) -> dict[str, tuple[float, str]]:
    """Every rate of a document with the checksum that proves which work it measured."""
    rows: dict[str, tuple[float, str]] = {}
    for section in ("bars", "venuecore", "hashing"):
        workloads = _get(doc, "sections", section, "workloads")
        if isinstance(workloads, dict):
            for name, row in workloads.items():
                if isinstance(row, dict) and row.get("status") == OK:
                    rows[f"{section}.{name}"] = (
                        float(str(row["rate_per_s"])),
                        str(row["checksum"]),
                    )
    scaling = _get(doc, "sections", "scaling")
    if isinstance(scaling, dict):
        for name in SCALING_WORKLOADS:
            runs = scaling.get(name)
            if isinstance(runs, dict):
                for procs, run in runs.items():
                    checksums = run.get("checksums") if isinstance(run, dict) else None
                    if (
                        isinstance(run, dict)
                        and run.get("status") == OK
                        and isinstance(checksums, list)
                    ):
                        rows[f"scaling.{name}.x{procs}"] = (
                            float(str(run["aggregate_rate_per_s"])),
                            ",".join(map(str, checksums)),
                        )
    return rows


def compare(base: Mapping[str, object], other: Mapping[str, object]) -> JsonDict:
    """Per metric: BASE rate / OTHER rate (how many times slower OTHER is), valid only where both
    documents measured the same work (equal checksums)."""
    base_rows = _metric_rows(base)
    other_rows = _metric_rows(other)
    rows: JsonDict = {}
    factors: list[float] = []
    for key in sorted(base_rows.keys() | other_rows.keys()):
        if key not in base_rows or key not in other_rows:
            rows[key] = {"status": MISSING}
            continue
        (base_rate, base_sum), (other_rate, other_sum) = base_rows[key], other_rows[key]
        if base_sum != other_sum:
            rows[key] = {"status": INVALID_CHECKSUM, "base": base_rate, "other": other_rate}
            continue
        factor = base_rate / other_rate if other_rate > 0 else math.inf
        factors.append(factor)
        rows[key] = {"status": OK, "base": base_rate, "other": other_rate,
                     "factor_base_over_other": round(factor, 3)}  # fmt: skip
    statuses = {str(_get(row, "status")) for row in rows.values()}
    same_kit = _get(base, "kit", "version") == _get(other, "kit", "version")
    return {
        "schema": COMPARE_SCHEMA,
        "status": VALID if same_kit and INVALID_CHECKSUM not in statuses and factors else INVALID,
        "base": _identity(base),
        "other": _identity(other),
        "factor_summary": {
            "count": len(factors),
            "min": round(min(factors), 3) if factors else None,
            "median": round(percentile(factors, 50.0), 3) if factors else None,
            "max": round(max(factors), 3) if factors else None,
        },
        "rows": rows,
    }


def _identity(doc: Mapping[str, object]) -> JsonDict:
    return {
        "kit_version": _get(doc, "kit", "version"),
        "kit_sha256": _get(doc, "kit", "sha256"),
        "profile": _get(doc, "profile"),
        "machine": _get(doc, "environment", "platform", "machine"),
        "python": _get(doc, "environment", "python", "version"),
        "started_utc": _get(doc, "started_utc"),
        "determinism": _get(doc, "determinism"),
    }


# =================================================================================================
# Self-test and the command line
# =================================================================================================


def _selftest_checks(kit_path: Path | None) -> list[tuple[str, Callable[[], bool]]]:
    dataset = make_dataset()

    def golden() -> bool:
        checksums = {w.name: w.prepare(dataset).batch() for w in WORKLOADS}
        return (
            dataset.sha256 == GOLDEN_DATASET_SHA256 and golden_status(checksums) == MATCHES_GOLDEN
        )

    def rates() -> bool:
        return all(measure(WORKLOADS_BY_NAME[n].prepare(dataset), 0.01).units > 0
                   for n in SCALING_WORKLOADS)  # fmt: skip

    def statistics() -> bool:
        return (percentile([3.0, 1.0, 2.0], 50.0) == percentile([2.0], 100.0)
                and classify_share(observed=0.015, expected=expected_low_share(
                    normal_nice=0, low_nice=LAB_NICE, low_idle=False), coverage=1.0) == HONOURED
                and classify_share(observed=0.5, expected=0.0144, coverage=1.0) == NOT_HONOURED
                and cpu_list([2, 3, 4, 7]) == "2-4,7")  # fmt: skip

    def comparison() -> bool:
        doc = {
            "kit": {"version": KIT_VERSION},
            "sections": {
                "bars": {"workloads": {"x": {"status": OK, "rate_per_s": 2.0, "checksum": "c"}}}
            },
        }
        return _get(compare(doc, doc), "rows", "bars.x", "factor_base_over_other") == 1.0

    def worker() -> bool:
        if kit_path is None:
            return True
        spec: JsonDict = {"role": "workload", "workload": "bar_step_fixed_int", "duration_s": 0.01}
        outcome = run_children(
            kit_path, [spec], run_s=CHILD_STARTUP_ALLOWANCE_S, budget=Budget(60.0)
        )
        if outcome.status != OK:
            return False
        checksum = str(outcome.results[0]["checksum"])
        return golden_status({"bar_step_fixed_int": checksum}) == MATCHES_GOLDEN

    return [("golden dataset and checksums", golden), ("positive rates", rates),
            ("statistics and verdicts", statistics), ("comparison", comparison),
            ("worker round trip", worker)]  # fmt: skip


def selftest(out: TextIO) -> int:
    """Offline checks; the last line is SELFTEST: PASS or FAIL."""
    checks = _selftest_checks(resolve_kit_path())
    failed = 0
    for name, check in checks:
        try:
            ok = check()
        except (OSError, ValueError, KeyError, RuntimeError, ArithmeticError) as exc:
            ok = False
            name = f"{name} ({type(exc).__name__}: {exc})"  # noqa: PLW2901
        failed += 0 if ok else 1
        out.write(f"  {'ok  ' if ok else 'FAIL'} {name}\n")
    verdict = "PASS" if failed == 0 else "FAIL"
    out.write(f"SELFTEST: {verdict} ({len(checks) - failed} of {len(checks)} checks passed;"
              " no network was used)\n")  # fmt: skip
    return EXIT_OK if failed == 0 else 1


def _procs_arg(text: str) -> tuple[int, ...]:
    try:
        values = tuple(int(part) for part in text.split(",") if part.strip())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--procs wants numbers like 1,2,4: {text!r}") from exc
    if not values or min(values) < 1:
        raise argparse.ArgumentTypeError("--procs wants positive numbers")
    return values


def build_parser() -> argparse.ArgumentParser:
    """The command line."""
    parser = argparse.ArgumentParser(prog="p12_bench.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--selftest", action="store_true", help="offline self-check and exit")
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("run", help="run the benchmark; one JSON document out")
    run.add_argument("--profile", choices=sorted(PROFILES), default="full")
    run.add_argument("--out", type=Path, help="write the JSON here instead of stdout")
    run.add_argument("--max-seconds", type=float, help="hard wall budget (default per profile)")
    run.add_argument("--procs", type=_procs_arg, help="scaling worker counts, e.g. 1,2,3,4,6")
    run.add_argument("--cpu", type=int, help="the CPU id the scheduler tests pin to")
    run.add_argument("--skip", action="append", choices=SECTIONS, default=[],
                     help="skip a section (repeatable)")  # fmt: skip
    cmp_parser = commands.add_parser("compare", help="factors BASE rate / OTHER rate")
    cmp_parser.add_argument("base", type=Path)
    cmp_parser.add_argument("other", type=Path)
    commands.add_parser("_worker", help=argparse.SUPPRESS)
    return parser


def _write_json_atomic(path: Path, doc: Mapping[str, object]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(doc, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    temporary.replace(path)


def decode_result_text(raw: bytes) -> str:
    """The text of a result file. Windows PowerShell 5.1 '>' writes UTF-16 with a byte-order mark,
    or UTF-8 with one when the profile sets utf8: UTF-16 when the bytes start with a UTF-16 mark,
    else UTF-8 with or without the mark."""
    if raw[:2] in UTF16_BOMS:
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def _load(path: Path) -> JsonDict:
    doc = json.loads(decode_result_text(path.read_bytes()))
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise ValueError(f"{path.name}: not a {SCHEMA} document")
    return doc


def _command_run(args: argparse.Namespace, stdout: TextIO) -> int:
    profile = PROFILES[str(args.profile)]
    doc = run_benchmark(profile, kit_path=resolve_kit_path(), procs=args.procs, cpu=args.cpu,
                        skip=frozenset(args.skip), max_seconds=args.max_seconds)  # fmt: skip
    if args.out is not None:
        _write_json_atomic(args.out, doc)
        _log(f"wrote {args.out.name}: status {doc['status']}, determinism {doc['determinism']}")
    else:
        stdout.write(json.dumps(doc, sort_keys=True, indent=1) + "\n")
    _log(f"status {doc['status']} in {doc['wall_s']} s")
    if doc["status"] == INTERRUPTED:
        return EXIT_INTERRUPTED
    healthy = (
        doc["status"] in {COMPLETE, COMPLETE_WITH_SKIPS} and doc["determinism"] == MATCHES_GOLDEN
    )
    return EXIT_OK if healthy else EXIT_FAILED


def main(argv: Sequence[str] | None = None, *, stdin: TextIO | None = None,
         stdout: TextIO | None = None) -> int:  # fmt: skip
    """The entry point."""
    out = stdout or sys.stdout
    args = build_parser().parse_args(argv)
    if args.selftest:
        return selftest(out)
    if args.command == "_worker":
        return worker_main(stdin or sys.stdin, out)
    if args.command == "run":
        return _command_run(args, out)
    if args.command == "compare":
        try:
            result = compare(_load(args.base), _load(args.other))
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"compare: {exc}\n")
            return EXIT_USAGE
        out.write(json.dumps(result, sort_keys=True, indent=1) + "\n")
        return EXIT_OK if result["status"] == VALID else EXIT_FAILED
    build_parser().print_usage(sys.stderr)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
