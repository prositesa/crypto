"""The Store test helpers never wait for ever (review finding F12).

``Child.read_line``, ``Child.release``, ``ProcessHandle.wait`` and ``Child.dispose`` used to block
without a limit, so a wedged helper process hung the whole run. Each test here makes a helper wedge
on purpose, shortens the bound with ``monkeypatch`` and requires a failure, not a hang. The call
under test runs on a worker thread with a guard deadline: if the bound is ever removed again, the
test FAILS (the guard expires) instead of hanging.
"""

import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.unit.store import support
from tests.unit.store.support import Child, ProcessHandle, spawn

# The bound the code under test is given, and the (much longer) guard that catches a missing bound.
SHORT_BOUND_S = 0.5
GUARD_S = 30.0

# Helper programs. Each prints READY <pid> first (the reader learns the real interpreter's pid).
ANNOUNCE = "import os, sys; print('READY', os.getpid(), flush=True); "
WAITS_FOR_STDIN = ANNOUNCE + "sys.stdin.readline()"  # ends when its stdin is closed
IGNORES_STDIN = ANNOUNCE + "import threading; threading.Event().wait()"  # ends only when killed
EXITS_WITH_ERROR = "import sys; sys.stderr.write('boom\\n'); sys.exit(3)"
PRINTS_BLANK_LINE_THEN_WAITS = "import sys; print('', flush=True); sys.stdin.readline()"


@pytest.fixture
def short_bound(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every wait of the helpers lasts at most ``SHORT_BOUND_S``."""
    monkeypatch.setattr(support, "CHILD_TIMEOUT_S", SHORT_BOUND_S)


def program(code: str, children: list[Child]) -> Child:
    """Start ``python -I -c CODE`` as a helper and register it for disposal."""
    child = spawn([sys.executable, "-I", "-c", code])
    children.append(child)
    return child


def failure_of(action: Callable[[], object]) -> BaseException:
    """Run ``action`` on a worker thread; return what it raised; fail if it is still blocked."""
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        future = pool.submit(action)
        try:
            error = future.exception(timeout=GUARD_S)
        except TimeoutError:
            pytest.fail(f"the wait was not bounded: still blocked after {GUARD_S} s")
        assert error is not None, "the wait was expected to fail"
        return error
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


@pytest.mark.usefixtures("short_bound")
def test_read_line_gives_up_on_a_helper_that_never_answers(children: list[Child]) -> None:
    child = program(WAITS_FOR_STDIN, children)
    child.read_ready()
    error = failure_of(child.read_line)
    assert isinstance(error, TimeoutError)
    assert "printed nothing" in str(error)


@pytest.mark.usefixtures("short_bound")
def test_read_line_reports_a_helper_that_exits_and_what_it_wrote_to_stderr(
    children: list[Child],
) -> None:
    child = program(EXITS_WITH_ERROR, children)
    error = failure_of(child.read_line)
    assert isinstance(error, AssertionError)
    assert "boom" in str(error)
    assert "exit code 3" in str(error)


@pytest.mark.usefixtures("short_bound")
def test_read_line_does_not_wait_for_an_exit_that_never_comes_after_a_blank_line(
    children: list[Child],
) -> None:
    child = program(PRINTS_BLANK_LINE_THEN_WAITS, children)
    error = failure_of(child.read_line)
    assert isinstance(error, AssertionError)
    assert "exit code None" in str(error)  # the helper is still running: no code to report


@pytest.mark.usefixtures("short_bound")
def test_release_gives_up_on_a_helper_that_ignores_the_end_of_its_input(
    children: list[Child],
) -> None:
    child = program(IGNORES_STDIN, children)
    child.read_ready()
    error = failure_of(child.release)
    assert isinstance(error, subprocess.TimeoutExpired)


@pytest.mark.usefixtures("short_bound")
def test_waiting_for_a_process_that_is_still_running_times_out(children: list[Child]) -> None:
    child = program(IGNORES_STDIN, children)
    handle = ProcessHandle(child.read_ready())
    try:
        assert handle.has_exited() is False
        error = failure_of(handle.wait)
        assert isinstance(error, TimeoutError)
        assert "still running" in str(error)
    finally:
        handle.close()


def test_a_closed_handle_refuses_to_be_used(children: list[Child]) -> None:
    child = program(IGNORES_STDIN, children)
    handle = ProcessHandle(child.read_ready())
    handle.close()
    handle.close()  # closing twice is harmless
    with pytest.raises(ValueError, match="closed"):
        handle.has_exited()


def test_kill_ends_the_real_interpreter_and_returns(children: list[Child]) -> None:
    child = program(IGNORES_STDIN, children)
    real_pid = child.read_ready()
    probe = ProcessHandle(real_pid)  # an own handle: it pins the pid and survives the kill
    try:
        assert probe.has_exited() is False
        child.kill()
        assert probe.has_exited() is True
    finally:
        probe.close()


def test_dispose_ends_the_real_interpreter_that_killing_the_launcher_does_not_reach(
    children: list[Child],
) -> None:
    """Before F12 ``dispose`` killed only the Windows venv launcher, and the interpreter kept its
    lock and pipes. On Linux there is no launcher; ``dispose`` must still end the interpreter it
    was told about, close the pipes and be safe to repeat."""
    child = program(IGNORES_STDIN, children)
    probe = ProcessHandle(child.read_ready())
    try:
        assert probe.has_exited() is False
        child.dispose()
        assert probe.has_exited() is True
        assert child.process.poll() is not None
        assert child.process.stdout is not None
        assert child.process.stdout.closed
        assert child.process.stderr is not None
        assert child.process.stderr.closed
        child.dispose()  # a second call is harmless
    finally:
        probe.close()


def test_dispose_of_a_helper_that_ends_when_its_input_closes(children: list[Child]) -> None:
    child = program(WAITS_FOR_STDIN, children)
    child.read_ready()
    child.dispose()
    assert child.process.poll() is not None


def test_pipe_reader_keeps_the_end_of_the_stream(children: list[Child]) -> None:
    """After the end of the stream every further read says "ended" at once, not "timed out"."""
    child = program("print('one', flush=True)", children)
    assert child.read_line() == "one"
    with pytest.raises(AssertionError, match="ended its output"):
        child.read_line()
    with pytest.raises(AssertionError, match="ended its output"):
        child.read_line()
