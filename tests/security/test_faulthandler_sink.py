"""FN15 faulthandler sink: the values a frame holds never reach faulthandler output.

A real child started through run_bounded (own session, killed with its session at the bound)
holds every synthetic canary of tests/security/test_secret_sinks.py in function arguments, in
locals, in the message of the exception it is handling and in its environment, in two threads.
It runs the product guard (``process_guard.guard_process``: RLIMIT_CORE 0 and no dumpable
memory) and reports the core limit it then has; it writes
``faulthandler.dump_traceback(all_threads=True)`` to a file and dies of SIGSEGV with the
fatal-signal handler writing to the same descriptor. The needles of ``byte_sweep`` and the shape
scanner find nothing in that output; a positive control writes one canary to the same descriptor
and it is found.

Stated limit: faulthandler prints, for every frame, the file name, the line number and the
function name, and also thread ids, the fatal signal and, in a fatal dump, the names of loaded
extension modules. A secret in a function name, a file path or a module name IS printed; the
control proves it with a function named by the one canary that is a valid identifier. Values
(arguments, locals, exception text, the environment) are not printed.

On Python 3.14 the fatal handler also prints the C stack: native symbol names with offsets and
addresses, no Python value. The main proof turns it off (``c_stack=False``): the scanner's
ENCODED_SECRET rule matches any run of 40 or more characters of ``[A-Za-z0-9+/_-]``, and a long
native symbol with its ``+0x`` offset is such a run, so the scanner would judge the build's
symbol table instead of the values. The "native" run keeps the default C stack and is swept
with the needles alone. Where a core_pattern pipes cores to a program, that program and not
RLIMIT_CORE decides (core(5)); the guard's non-dumpable flag stops the core itself, and the
test checks that no core file appears in the child's working directory. Linux only.
"""

import json
import os
import signal
import sys
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security.test_secret_sinks import CANARIES
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.obs.byte_sweep import CanaryNeedles, sweep_bytes
from trader.obs.sink_scanner import scan_text

TEXTS = tuple(text for _, text in CANARIES)
KINDS = tuple(kind for kind, _ in CANARIES)
_SRC = str(PROJECT_ROOT / "src")
_CHILD_TIMEOUT_S = 60.0
_OUTPUT = "faulthandler.out"
_CONTROL_CANARY = 0
# The one canary that is a valid Python identifier: the control names a function with it.
_NAMED = next(index for index, text in enumerate(TEXTS) if text.isidentifier())

_CHILD = r"""
import faulthandler, json, os, resource, signal, sys, threading
sys.path.insert(0, sys.argv[1])
import trader
from trader.admin.vault.process_guard import guard_process
MODE, OUTPUT, NAMED = sys.argv[2], sys.argv[3], int(sys.argv[4])
VALUES = [os.environ[name] for name in sorted(os.environ) if name.startswith("P18_CANARY_")]
guard_process()
print(json.dumps({
    "origin": trader.__file__,
    "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
    "values": len(VALUES),
}), flush=True)
fd = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
ready = threading.Event()
def leaky_worker(*values):
    held = list(values)
    ready.set()
    threading.Event().wait()
    return held
worker = threading.Thread(target=leaky_worker, args=tuple(VALUES), daemon=True)
worker.start()
ready.wait()
def leaky_fatal(*values):
    held = list(values)
    try:
        raise RuntimeError(" | ".join(held))
    except RuntimeError:
        if MODE == "control":
            os.write(fd, VALUES[0].encode("utf-8") + b"\n")
        faulthandler.dump_traceback(file=fd, all_threads=True)
        native = MODE == "native" or sys.version_info < (3, 14)
        options = {} if native else {"c_stack": False}
        faulthandler.enable(file=fd, all_threads=True, **options)
        signal.raise_signal(signal.SIGSEGV)
    return held
def leaky_outer(*values):
    copy = list(values)
    return leaky_fatal(*copy)
if MODE == "control":
    exec("def " + VALUES[NAMED] + "(inner, values):\n    return inner(*values)\n")
    globals()[VALUES[NAMED]](leaky_outer, VALUES)
else:
    leaky_outer(*VALUES)
"""


def _run(tmp_path: Path, mode: str) -> tuple[bytes, str, str]:
    """Run the child in ``mode``; return its faulthandler output, stdout and stderr."""
    plants = {f"P18_CANARY_{index:02d}": text for index, text in enumerate(TEXTS)}
    assert all("\0" not in text for text in TEXTS)
    done = run_bounded(
        [sys.executable, "-I", "-B", "-c", _CHILD, _SRC, mode, _OUTPUT, str(_NAMED)],
        cwd=tmp_path,
        env={**os.environ, **plants},
        timeout_s=_CHILD_TIMEOUT_S,
    )
    assert done.returncode == -signal.SIGSEGV, done.stderr[-4000:]
    report = json.loads(done.stdout.splitlines()[0])
    # The child imported this tree's trader (lesson 36), runs with no core limit and holds all.
    assert Path(report["origin"]).is_relative_to(_SRC)
    assert report["core"] == [0, 0]
    assert report["values"] == len(TEXTS)
    # Lesson 75: nothing but the output appeared in the working directory (no core file).
    assert sorted(path.name for path in tmp_path.iterdir()) == [_OUTPUT]
    output = (tmp_path / _OUTPUT).read_bytes()
    _assert_dumped(output)
    return output, done.stdout, done.stderr


def _assert_dumped(output: bytes) -> None:
    """Both dumps cover the frames that hold the canaries; an empty output is no proof."""
    assert b"Fatal Python error: Segmentation fault" in output
    assert output.count(b"most recent call first") >= 4
    for name in (b"leaky_fatal", b"leaky_outer", b"leaky_worker"):
        assert output.count(b" in " + name) >= 2, name


def test_faulthandler_output_holds_no_canary_and_no_secret_shape(tmp_path: Path) -> None:
    output, stdout, stderr = _run(tmp_path, "plain")
    needles = CanaryNeedles(TEXTS)
    assert sweep_bytes(needles, output).findings == ()
    assert scan_text(output.decode("utf-8", errors="replace")) == ()
    for stream in (stdout, stderr):
        assert sweep_bytes(needles, stream.encode("utf-8")).findings == ()


def test_the_default_native_c_stack_holds_no_canary(tmp_path: Path) -> None:
    output, stdout, stderr = _run(tmp_path, "native")
    needles = CanaryNeedles(TEXTS)
    assert sweep_bytes(needles, output).findings == ()
    for stream in (stdout, stderr):
        assert sweep_bytes(needles, stream.encode("utf-8")).findings == ()


def test_control_a_canary_on_the_same_descriptor_and_a_canary_function_name_are_found(
    tmp_path: Path,
) -> None:
    """The positive control of the two tests above, and the stated limit made concrete."""
    output, _stdout, _stderr = _run(tmp_path, "control")
    found = {finding.canary for finding in sweep_bytes(CanaryNeedles(TEXTS), output).findings}
    assert _CONTROL_CANARY in found
    assert _NAMED in found
    kinds = {finding.kind for finding in scan_text(output.decode("utf-8", errors="replace"))}
    assert KINDS[_CONTROL_CANARY] in kinds
    assert KINDS[_NAMED] in kinds


@pytest.mark.parametrize("index", range(len(TEXTS)))
def test_every_canary_would_be_found_in_the_output_bytes(index: int) -> None:
    """The sweep used above sees each canary as the child holds it (UTF-8 text)."""
    found = sweep_bytes(CanaryNeedles(TEXTS), b"x " + TEXTS[index].encode("utf-8") + b" y")
    assert index in {finding.canary for finding in found.findings}
