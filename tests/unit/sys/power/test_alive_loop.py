"""FN24 heartbeat loop and alive-to-restart glue, with fake writers, clocks and sleepers.

Each control runs the real subject on a concrete input, and each named mutant of the subject
(built from its own source text) turns its control RED. No production clock is read: the loop's
clocks and sleeper are fakes, waits are Events, and the only real-clock value is the outer test
bound FUNCTIONAL_JOURNAL_WAIT_MS, which is never the subject.
"""

import asyncio
import importlib.util
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.power import alive_loop
from trader.sys.power.alive import PowerAlive
from trader.sys.power.outage import ClockJumpError
from trader.sys.power.restart import RESTART_UNKNOWN
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.outage_model import BootClass, OutageWindow

BOOT_A = "11111111-2222-3333-4444-555555555555"
BOOT_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
INTERVAL_S = 5
ALIVE_UTC_NS = 100_000 * NS_PER_S
ALIVE_MONO_NS = 40 * NS_PER_S
BOUND_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

MUTANT_SLEEPS_BEFORE_FIRST_WRITE = (
    (
        "                self._write_once()\n                await self._pause()\n",
        "                await self._pause()\n                self._write_once()\n",
    ),
)
MUTANT_SWALLOWS_WRITE_ERRORS = (
    (
        "                self._write_once()\n",
        (
            "                try:\n"
            "                    self._write_once()\n"
            "                except OSError:\n"
            "                    pass\n"
        ),
    ),
)
MUTANT_GLUE_SWAPS_CLOCKS = (
    (
        (
            "        previous_ts_utc_ns=previous.ts_utc_ns,\n"
            "        previous_ts_mono_ns=previous.ts_mono_ns,\n"
        ),
        (
            "        previous_ts_utc_ns=previous.ts_mono_ns,\n"
            "        previous_ts_mono_ns=previous.ts_utc_ns,\n"
        ),
    ),
)
MUTANT_GLUE_WINDOW_FOR_NONE = (
    (
        "    if previous is None:\n        return classify_restart(\n",
        (
            "    if previous is None:\n"
            "        return RestartEvidence(\n"
            "            boot_class=BootClass.HOST_REBOOT,\n"
            "            window=OutageWindow(start_ms=0, end_ms=now_utc_ns // 1_000_000,"
            " precision_s=precision_s),\n"
            "        )\n"
            "        return classify_restart(\n"
        ),
    ),
    (
        "from trader.sys.power.restart import RestartEvidence, classify_restart\n",
        (
            "from trader.sys.power.restart import RestartEvidence, classify_restart\n"
            "from trader_domain.outage_model import BootClass, OutageWindow\n"
        ),
    ),
)
MUTANTS = {
    "sleeps_before_first_write": MUTANT_SLEEPS_BEFORE_FIRST_WRITE,
    "swallows_write_errors": MUTANT_SWALLOWS_WRITE_ERRORS,
    "glue_swaps_clocks": MUTANT_GLUE_SWAPS_CLOCKS,
    "glue_window_for_none": MUTANT_GLUE_WINDOW_FOR_NONE,
}


def discard(record: PowerAlive) -> None:
    """A writer for constructor refusals; it is never reached."""
    del record


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(alive_loop.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


@pytest.fixture
def mutant(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    loaded: list[str] = []
    home = tmp_path / "mutants"
    home.mkdir()

    def load(name: str) -> ModuleType:
        module_name = f"alive_loop_mutant_{name}"
        path = home / f"{module_name}.py"
        path.write_bytes(mutated_source(MUTANTS[name]).encode("utf-8"))
        spec = importlib.util.spec_from_file_location(module_name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        loaded.append(module_name)
        spec.loader.exec_module(module)
        return module

    yield load
    for module_name in loaded:
        del sys.modules[module_name]


class Rig:
    """Fake writer, clocks and sleeper sharing one ordered event log."""

    def __init__(self, *, stop_after_sleeps: int, fail_on_write: int | None = None) -> None:
        self.log: list[tuple[str, object]] = []
        self.records: list[PowerAlive] = []
        self.stop_after_sleeps = stop_after_sleeps
        self.fail_on_write = fail_on_write
        self.utc_ns = ALIVE_UTC_NS
        self.mono_ns = ALIVE_MONO_NS
        self.never = asyncio.Event()
        self.loop: object = None

    def write(self, record: PowerAlive) -> None:
        self.log.append(("write", record))
        if self.fail_on_write is not None and len(self.records) + 1 == self.fail_on_write:
            raise OSError(28, "fsync refused")
        self.records.append(record)

    def utc(self) -> int:
        self.utc_ns += NS_PER_S
        return self.utc_ns

    def mono(self) -> int:
        self.mono_ns += NS_PER_S
        return self.mono_ns

    async def sleep(self, seconds: int) -> None:
        self.log.append(("sleep", seconds))
        sleeps = sum(1 for kind, _ in self.log if kind == "sleep")
        if sleeps >= self.stop_after_sleeps:
            self.loop.stop()  # type: ignore[attr-defined]
            await self.never.wait()
        else:
            await asyncio.sleep(0.001)

    def build(self, module: ModuleType) -> object:
        self.loop = module.AliveLoop(
            write=self.write,
            boot_id=BOOT_A,
            utc_ns=self.utc,
            mono_ns=self.mono,
            sleep=self.sleep,
            interval_s=INTERVAL_S,
        )
        return self.loop


def run_loop(rig: Rig, module: ModuleType) -> None:
    loop = rig.build(module)

    async def main() -> None:
        await asyncio.wait_for(loop.run(), BOUND_S)  # type: ignore[attr-defined]

    asyncio.run(main())


# ---- controls, each callable on the real module or a mutant ----


def check_first_write_before_first_sleep(module: ModuleType) -> None:
    rig = Rig(stop_after_sleeps=3)
    run_loop(rig, module)
    assert [kind for kind, _ in rig.log] == ["write", "sleep", "write", "sleep", "write", "sleep"]
    assert [value for kind, value in rig.log if kind == "sleep"] == [INTERVAL_S] * 3
    assert [r.ts_utc_ns for r in rig.records] == [ALIVE_UTC_NS + k * NS_PER_S for k in (1, 2, 3)]
    assert [r.ts_mono_ns for r in rig.records] == [ALIVE_MONO_NS + k * NS_PER_S for k in (1, 2, 3)]
    assert all(r.boot_id == BOOT_A and r.v == 1 for r in rig.records)
    assert rig.loop.writes == 3  # type: ignore[attr-defined]


def check_write_error_stops_and_reraises(module: ModuleType) -> None:
    rig = Rig(stop_after_sleeps=5, fail_on_write=2)
    with pytest.raises(OSError, match="fsync refused") as caught:
        run_loop(rig, module)
    assert caught.value.errno == 28
    assert [kind for kind, _ in rig.log] == ["write", "sleep", "write"]
    assert rig.loop.writes == 1  # type: ignore[attr-defined]


def check_glue_same_boot_window(module: ModuleType) -> None:
    previous = PowerAlive(v=1, boot_id=BOOT_A, ts_utc_ns=ALIVE_UTC_NS, ts_mono_ns=ALIVE_MONO_NS)
    evidence = module.restart_from_alive(
        previous,
        current_boot_id=BOOT_A,
        now_utc_ns=ALIVE_UTC_NS + 30 * NS_PER_S,
        now_mono_ns=ALIVE_MONO_NS + 30 * NS_PER_S,
        precision_s=INTERVAL_S,
    )
    assert evidence.boot_class is BootClass.PROCESS_RESTART
    assert evidence.window == OutageWindow(
        start_ms=ALIVE_UTC_NS // NS_PER_MS,
        end_ms=(ALIVE_UTC_NS + 30 * NS_PER_S) // NS_PER_MS,
        precision_s=INTERVAL_S,
    )


def check_glue_none_is_unknown(module: ModuleType) -> None:
    evidence = module.restart_from_alive(
        None,
        current_boot_id=BOOT_A,
        now_utc_ns=ALIVE_UTC_NS,
        now_mono_ns=ALIVE_MONO_NS,
        precision_s=INTERVAL_S,
    )
    assert evidence is RESTART_UNKNOWN
    assert evidence.window is None
    assert not evidence.known


def test_first_write_before_first_sleep() -> None:
    check_first_write_before_first_sleep(alive_loop)


def test_write_error_stops_and_reraises() -> None:
    check_write_error_stops_and_reraises(alive_loop)


def test_glue_same_boot_window() -> None:
    check_glue_same_boot_window(alive_loop)


def test_glue_none_is_unknown() -> None:
    check_glue_none_is_unknown(alive_loop)


def test_mutant_sleeps_before_first_write_is_red(mutant: Callable[[str], ModuleType]) -> None:
    with pytest.raises(AssertionError):
        check_first_write_before_first_sleep(mutant("sleeps_before_first_write"))


def test_mutant_swallows_write_errors_is_red(mutant: Callable[[str], ModuleType]) -> None:
    with pytest.raises(pytest.fail.Exception):
        check_write_error_stops_and_reraises(mutant("swallows_write_errors"))


def test_mutant_glue_swaps_clocks_is_red(mutant: Callable[[str], ModuleType]) -> None:
    with pytest.raises(ClockJumpError):
        check_glue_same_boot_window(mutant("glue_swaps_clocks"))


def test_mutant_glue_window_for_none_is_red(mutant: Callable[[str], ModuleType]) -> None:
    with pytest.raises(AssertionError):
        check_glue_none_is_unknown(mutant("glue_window_for_none"))


# ---- further behaviour of the real subject ----


def test_stop_ends_the_wait_without_the_interval() -> None:
    # The sleeper never returns on its own: only stop() can end the pause.
    rig = Rig(stop_after_sleeps=1)
    run_loop(rig, alive_loop)
    assert [kind for kind, _ in rig.log] == ["write", "sleep"]
    assert not rig.never.is_set()


def test_stop_before_run_writes_nothing() -> None:
    rig = Rig(stop_after_sleeps=1)
    loop = rig.build(alive_loop)
    loop.stop()  # type: ignore[attr-defined]
    asyncio.run(loop.run())  # type: ignore[attr-defined]
    assert rig.log == []


def test_sleeper_error_is_raised() -> None:
    async def broken(seconds: int) -> None:
        raise RuntimeError(f"sleeper broke after {seconds}")

    records: list[PowerAlive] = []
    loop = alive_loop.AliveLoop(
        write=records.append,
        boot_id=BOOT_A,
        utc_ns=lambda: ALIVE_UTC_NS,
        mono_ns=lambda: ALIVE_MONO_NS,
        sleep=broken,
        interval_s=INTERVAL_S,
    )
    with pytest.raises(RuntimeError, match="sleeper broke after 5"):
        asyncio.run(loop.run())
    assert len(records) == 1


def test_invalid_clock_value_is_refused_before_write() -> None:
    records: list[PowerAlive] = []
    loop = alive_loop.AliveLoop(
        write=records.append,
        boot_id=BOOT_A,
        utc_ns=lambda: -1,
        mono_ns=lambda: ALIVE_MONO_NS,
        sleep=asyncio.sleep,
        interval_s=INTERVAL_S,
    )
    with pytest.raises(ValueError, match="ts_utc_ns"):
        asyncio.run(loop.run())
    assert records == []


@pytest.mark.parametrize("interval", [0, -5, 5.0, True, "5"])
def test_interval_must_be_positive_native_int(interval: object) -> None:
    with pytest.raises(ValueError, match="interval_s"):
        alive_loop.AliveLoop(
            write=discard,
            boot_id=BOOT_A,
            utc_ns=lambda: ALIVE_UTC_NS,
            mono_ns=lambda: ALIVE_MONO_NS,
            sleep=asyncio.sleep,
            interval_s=interval,  # type: ignore[arg-type]
        )


def test_loop_boot_id_is_validated() -> None:
    with pytest.raises(ValueError, match="boot id"):
        alive_loop.AliveLoop(
            write=discard,
            boot_id=BOOT_B.upper(),
            utc_ns=lambda: ALIVE_UTC_NS,
            mono_ns=lambda: ALIVE_MONO_NS,
            sleep=asyncio.sleep,
            interval_s=INTERVAL_S,
        )


def test_glue_host_reboot_skips_monotonic() -> None:
    previous = PowerAlive(v=1, boot_id=BOOT_A, ts_utc_ns=ALIVE_UTC_NS, ts_mono_ns=ALIVE_MONO_NS)
    evidence = alive_loop.restart_from_alive(
        previous,
        current_boot_id=BOOT_B,
        now_utc_ns=ALIVE_UTC_NS + 3600 * NS_PER_S,
        now_mono_ns=1 * NS_PER_S,
        precision_s=INTERVAL_S,
    )
    assert evidence.boot_class is BootClass.HOST_REBOOT
    assert evidence.window is not None
    assert evidence.window.duration_ms == 3600 * 1000


def test_glue_clock_jump_passes_through() -> None:
    previous = PowerAlive(v=1, boot_id=BOOT_A, ts_utc_ns=ALIVE_UTC_NS, ts_mono_ns=ALIVE_MONO_NS)
    with pytest.raises(ClockJumpError, match="UTC clock moved backwards"):
        alive_loop.restart_from_alive(
            previous,
            current_boot_id=BOOT_A,
            now_utc_ns=ALIVE_UTC_NS - NS_PER_S,
            now_mono_ns=ALIVE_MONO_NS + NS_PER_S,
            precision_s=INTERVAL_S,
        )


def test_glue_invalid_current_boot_id_passes_through() -> None:
    with pytest.raises(ValueError, match="boot id"):
        alive_loop.restart_from_alive(
            None,
            current_boot_id="not-a-boot",
            now_utc_ns=ALIVE_UTC_NS,
            now_mono_ns=ALIVE_MONO_NS,
            precision_s=INTERVAL_S,
        )


def test_glue_refuses_foreign_record_type() -> None:
    with pytest.raises(TypeError, match="native PowerAlive"):
        alive_loop.restart_from_alive(
            {"boot_id": BOOT_A},  # type: ignore[arg-type]
            current_boot_id=BOOT_A,
            now_utc_ns=ALIVE_UTC_NS,
            now_mono_ns=ALIVE_MONO_NS,
            precision_s=INTERVAL_S,
        )
