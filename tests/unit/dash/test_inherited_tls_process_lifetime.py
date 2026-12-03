"""Ordinary Linux process/FD controls; never UID1002 or native TLS acceptance."""

from __future__ import annotations

import json
import os
import selectors
import subprocess
import sys
import threading
import traceback
from pathlib import Path

import pytest
from deploy.router.supervisor import SupervisorError

from tests.unit.dash import test_server_inherited_tls as subject

TIMEOUT_SUBJECT_S = 0.2


def _fds() -> set[int]:
    found = set()
    for path in Path("/proc/self/fd").iterdir():
        number = int(path.name)
        try:
            os.fstat(number)
        except OSError:
            continue
        found.add(number)
    return found


def test_capture_preserves_binary_output_and_actual_readonly_inherited_descriptor() -> None:
    before = _fds()
    reader, writer = os.pipe2(os.O_CLOEXEC)
    try:
        os.write(writer, b"declared-readonly-data")
        os.close(writer)
        writer = -1
        code = (
            "import os,sys\n"
            "assert os.getcwd() == '/'\n"
            "assert os.getsid(0) == os.getpid() == os.getpgrp()\n"
            "assert os.read(int(sys.argv[1]), 64) == b'declared-readonly-data'\n"
            "os.write(1,b'raw\\xff\\x00')\n"
            "os.write(2,b'error\\xfe')\n"
        )
        result = subject._capture(
            [sys.executable, "-I", "-B", "-c", code, str(reader)], pass_fds=(reader,)
        )
        assert result.returncode == 0
        assert result.stdout == b"raw\xff\x00"
        assert result.stderr == b"error\xfe"
    finally:
        os.close(reader)
        if writer >= 0:
            os.close(writer)
    assert _fds() == before


def test_timeout_retires_stdout_holding_descendant_before_external_release() -> None:
    before = _fds()
    ready_r, ready_w = os.pipe2(os.O_CLOEXEC)
    release_r, release_w = os.pipe2(os.O_CLOEXEC)
    finished = threading.Event()
    failures: list[BaseException] = []
    code = (
        "import json,os,select,signal,sys\n"
        "ready,release=int(sys.argv[1]),int(sys.argv[2])\n"
        "leader=os.getpid()\n"
        "child=os.fork()\n"
        "if child == 0:\n"
        " facts={'leader':leader,'child':os.getpid(),'sid':os.getsid(0)}\n"
        " os.write(ready,(json.dumps(facts)+'\\n').encode())\n"
        " os.close(ready)\n"
        f" select.select([release],[],[],{subject.WAIT_S!r})\n"
        " os._exit(0)\n"
        "os.close(ready)\n"
        "signal.pause()\n"
    )

    def call() -> None:
        try:
            subject._capture(
                [sys.executable, "-I", "-B", "-c", code, str(ready_w), str(release_r)],
                pass_fds=(ready_w, release_r),
                timeout_s=TIMEOUT_SUBJECT_S,
            )
        except BaseException as failure:  # noqa: BLE001 -- Transfer the worker's exact primary.
            failures.append(failure)
        finally:
            finished.set()

    worker = threading.Thread(target=call, name="owned-tls-capture")
    worker.start()
    try:
        with selectors.DefaultSelector() as selection:
            selection.register(ready_r, selectors.EVENT_READ)
            assert selection.select(subject.WAIT_S)
            facts = json.loads(os.read(ready_r, 4096))
        assert facts["leader"] == facts["sid"]
        assert facts["child"] != facts["leader"]
        # The descendant's private release pipe remains held by this control.
        assert finished.wait(subject.WAIT_S / 10), "capture waited for descendant-held output"
        assert len(failures) == 1, tuple(
            fact for failure in failures for fact in subject._tls_failure_facts(failure)
        )
        assert isinstance(failures[0], subprocess.TimeoutExpired), subject._tls_failure_facts(
            failures[0]
        )
        assert not Path(f"/proc/{facts['leader']}").exists(), subject._tls_failure_facts(
            failures[0]
        )
        child = Path(f"/proc/{facts['child']}/stat")
        if child.exists():
            assert child.read_text(encoding="utf-8").rsplit(") ", 1)[1].split()[0] == "Z", (
                subject._tls_failure_facts(failures[0])
            )
    finally:
        # Even the old boundary is safe: release the real descendant, and its
        # own functional bound also prevents a gate-hanging orphan.
        os.write(release_w, b"release")
        worker.join(subject.WAIT_S)
        for descriptor in (ready_r, ready_w, release_r, release_w):
            os.close(descriptor)
    assert not worker.is_alive()
    assert _fds() == before


def test_interactive_readiness_body_failure_keeps_primary_and_reaps_real_child() -> None:
    before = _fds()
    primary = RuntimeError("declared TLS interaction failure")
    code = "import os,signal;os.write(1,b'{\"ready\":true}\\n');signal.pause()"
    with (  # noqa: PT012 -- The real interactive body is the failure/cleanup subject.
        pytest.raises(RuntimeError) as caught,
        subject._owned_process([sys.executable, "-I", "-B", "-c", code], pass_fds=()) as process,
    ):
        assert json.loads(subject._ready_line(process)) == {"ready": True}
        raise primary
    assert caught.value is primary, subject._tls_failure_facts(caught.value)
    assert process.returncode is not None, subject._tls_failure_facts(caught.value)
    assert process.stdout is not None, subject._tls_failure_facts(caught.value)
    assert process.stdout.closed, subject._tls_failure_facts(caught.value)
    assert process.stderr is not None, subject._tls_failure_facts(caught.value)
    assert process.stderr.closed, subject._tls_failure_facts(caught.value)
    assert not Path(f"/proc/{process.pid}").exists(), subject._tls_failure_facts(caught.value)
    assert _fds() == before, subject._tls_failure_facts(caught.value)


def test_successful_leader_cannot_leave_closed_output_descendant_alive() -> None:
    before = _fds()
    ready_r, ready_w = os.pipe2(os.O_CLOEXEC)
    release_r, release_w = os.pipe2(os.O_CLOEXEC)
    code = (
        "import json,os,select,sys\n"
        "ready,release=int(sys.argv[1]),int(sys.argv[2])\n"
        "started_r,started_w=os.pipe()\n"
        "leader=os.getpid()\n"
        "child=os.fork()\n"
        "if child == 0:\n"
        " os.close(1);os.close(2)\n"
        " facts={'leader':leader,'child':os.getpid(),'sid':os.getsid(0)}\n"
        " os.write(ready,(json.dumps(facts)+'\\n').encode())\n"
        " os.close(ready)\n"
        " os.close(started_r);os.write(started_w,b'1');os.close(started_w)\n"
        f" select.select([release],[],[],{subject.WAIT_S!r})\n"
        " os._exit(0)\n"
        "os.close(started_w);assert os.read(started_r,1)==b'1';os.close(started_r)\n"
        "os.write(1,b'normal-success')\n"
        "os._exit(0)\n"
    )
    try:
        result = subject._capture(
            [sys.executable, "-I", "-B", "-c", code, str(ready_w), str(release_r)],
            pass_fds=(ready_w, release_r),
        )
        assert result.returncode == 0
        assert result.stdout == b"normal-success"
        with selectors.DefaultSelector() as selection:
            selection.register(ready_r, selectors.EVENT_READ)
            assert selection.select(subject.WAIT_S)
            facts = json.loads(os.read(ready_r, 4096))
        assert facts["sid"] == facts["leader"]
        assert not Path(f"/proc/{facts['leader']}").exists()
        child = Path(f"/proc/{facts['child']}/stat")
        if child.exists():
            assert child.read_text(encoding="utf-8").rsplit(") ", 1)[1].split()[0] == "Z"
    finally:
        os.write(release_w, b"release")
        for descriptor in (ready_r, ready_w, release_r, release_w):
            os.close(descriptor)
    assert _fds() == before


@pytest.mark.parametrize(
    "secondary",
    [
        PermissionError(13, "public-private-looking-secondary-path"),
        SupervisorError("helper group proc directory changed"),
    ],
)
def test_generated_cleanup_facts_are_visible_on_caught_primary_assertions_only(
    monkeypatch: pytest.MonkeyPatch,
    secondary: BaseException,
) -> None:
    primary = RuntimeError("public original interaction failure")
    original_args = secondary.args
    BaseException.add_note(secondary, "public-private-looking-free-note")
    original_retire = subject._retire_process

    def retire(process: subprocess.Popen[bytes]) -> list[BaseException]:
        failures = original_retire(process)
        assert not failures
        subject._tls_failure_metadata(secondary, "retire")
        return [secondary]

    monkeypatch.setattr(subject, "_retire_process", retire)
    code = "import signal;signal.pause()"
    compile(code, "<tls-metadata-primary-control>", "exec")
    with (
        pytest.raises(RuntimeError) as caught,
        subject._owned_process([sys.executable, "-I", "-B", "-c", code], pass_fds=()),
    ):
        raise primary
    assert caught.value is primary
    assert primary.args == ("public original interaction failure",)
    assert secondary.args == original_args
    records = subject._tls_failure_facts(primary)
    cleanup = tuple(record for record in records if record["site"] == "retire")
    assert len(cleanup) == 1
    assert set(cleanup[0]) == {"site", "type", "errno", "fixed_reason"}
    if isinstance(secondary, PermissionError):
        assert cleanup[0]["type"] == "PermissionError"
        assert cleanup[0]["errno"] == 13
        assert cleanup[0]["fixed_reason"] is None
    else:
        assert cleanup[0]["type"] == "SupervisorError"
        assert cleanup[0]["errno"] is None
        assert cleanup[0]["fixed_reason"] == "helper group proc directory changed"
    assert subject._tls_failure_facts(secondary)[-1]["site"] == "retire"
    # Simulate the original /proc assertion failing after it already caught the primary.
    with pytest.raises(AssertionError) as printed_assertion:
        assert not cleanup, subject._tls_failure_facts(caught.value)
    displayed = "".join(traceback.format_exception_only(printed_assertion.value))
    assert "retire" in displayed
    assert cleanup[0]["type"] in displayed
    assert "public-private-looking" not in displayed
    primary_display = "".join(traceback.format_exception_only(caught.value))
    assert "retire" in primary_display
    assert "public-private-looking" not in primary_display


def test_unrecognized_error_text_is_not_a_generated_metadata_field() -> None:
    original = RuntimeError("public-private-looking-unlisted-error")
    BaseException.add_note(original, "public-private-looking-existing-note")
    subject._tls_failure_metadata(original, "retire")
    records = subject._tls_failure_facts(original)
    assert records == (
        {"site": "retire", "type": "RuntimeError", "errno": None, "fixed_reason": None},
    )
    assert "public-private-looking" not in repr(records)
    assert subject._tls_failure_facts(RuntimeError("unobserved")) == ()


def test_fixed_reason_matching_does_not_compare_an_unknown_exception_argument() -> None:
    class UnexpectedArgument:
        __hash__ = object.__hash__

        def __eq__(self, _other: object) -> bool:
            raise RuntimeError("argument comparison must not replace the primary")

    argument = UnexpectedArgument()
    primary = RuntimeError(argument)
    subject._tls_failure_metadata(primary, "retire")
    assert primary.args[0] is argument
    assert subject._tls_failure_facts(primary) == (
        {"site": "retire", "type": "RuntimeError", "errno": None, "fixed_reason": None},
    )


def test_cleanup_fact_transfer_keeps_original_stream_close_site() -> None:
    source = PermissionError(13, "public-private-looking-close-path")
    target = RuntimeError("public original primary")
    subject._tls_failure_metadata(source, "stream_close")
    subject._tls_transfer_facts(source, target)
    assert subject._tls_failure_facts(target) == subject._tls_failure_facts(source)
    assert subject._tls_failure_facts(target)[0]["site"] == "stream_close"
    assert "public-private-looking" not in repr(subject._tls_failure_facts(target))
