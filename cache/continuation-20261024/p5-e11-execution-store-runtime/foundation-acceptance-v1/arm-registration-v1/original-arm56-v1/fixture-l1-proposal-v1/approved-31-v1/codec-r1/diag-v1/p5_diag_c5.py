"""Diagnostic-only current-node/code-frame sampler; no locals or values are read."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import pytest

OUT = Path("/diag-out")
_LOCK = threading.Lock()
_STOP = threading.Event()
_NODE = None
_PHASE = "configure"
_THREAD = None
_START = None
_COUNT = 0
MAX_SAMPLES = 150
MAX_THREADS = 16
MAX_FRAMES = 64

def _phase(node, phase):
    global _NODE, _PHASE
    with _LOCK:
        _NODE = None if node is None else str(node)[:500]
        _PHASE = phase

def _loop():
    global _COUNT
    with (OUT / "frames.jsonl").open("x", encoding="utf-8") as output:
        while not _STOP.is_set() and _COUNT < MAX_SAMPLES:
            with _LOCK:
                node, phase = _NODE, _PHASE
            frames = sys._current_frames()
            stacks = []
            try:
                for ident in sorted(frames):
                    if ident == threading.get_ident():
                        continue
                    if len(stacks) >= MAX_THREADS:
                        break
                    frame = frames[ident]
                    stack = []
                    try:
                        while frame is not None and len(stack) < MAX_FRAMES:
                            stack.append({"file": frame.f_code.co_filename[:500],
                                          "line": frame.f_lineno,
                                          "function": frame.f_code.co_name[:200]})
                            frame = frame.f_back
                    finally:
                        del frame
                    stacks.append(stack)
            finally:
                frames.clear()
            output.write(json.dumps({"t_rel_s": time.monotonic() - _START,
                                     "node": node, "phase": phase, "stacks": stacks},
                                    ensure_ascii=True, separators=(",", ":")) + "\n")
            output.flush()
            _COUNT += 1
            _STOP.wait(1.0)

def pytest_configure(config):
    del config
    global _THREAD, _START
    _START = time.monotonic()
    OUT.mkdir(exist_ok=True)
    with (OUT / "header.json").open("x", encoding="utf-8") as output:
        json.dump({"diagnostic_not_acceptance": True, "python": sys.version.split()[0],
                   "machine": os.uname().machine, "uid": os.getresuid(),
                   "gid": os.getresgid(), "groups": os.getgroups(),
                   "frame_fields": ["file", "line", "function"],
                   "no_locals_globals_args_values_env_or_source_text": True}, output)
    _THREAD = threading.Thread(target=_loop, name="diagnostic-code-frames", daemon=True)
    _THREAD.start()

def pytest_collection_start(session):
    del session
    _phase(None, "collection")

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    _phase(item.nodeid, "setup")

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_call(item):
    _phase(item.nodeid, "call")

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_teardown(item):
    _phase(item.nodeid, "teardown")

def pytest_runtest_logfinish(nodeid, location):
    del nodeid, location
    _phase(None, "between-tests")

def pytest_sessionfinish(session, exitstatus):
    del session
    _STOP.set()
    if _THREAD is not None:
        _THREAD.join(timeout=2)
    with (OUT / "finish.json").open("x", encoding="utf-8") as output:
        json.dump({"diagnostic_not_acceptance": True, "pytest_exit_status": int(exitstatus),
                   "samples": _COUNT, "elapsed_s": time.monotonic() - _START}, output)
