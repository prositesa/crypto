"""Additional observation only. Official scripts.linux_gate retains raw outcomes."""
import hashlib
import json
from pathlib import Path
import pytest

STATE = {"collected": [], "calls": [], "node_origins": {}, "phases": [], "phase_problems": [], "telemetry_schema": "si2-r3-exact-causal-v1"}
PATH = None

def pytest_addoption(parser):
    parser.addoption("--si2-observation", default=None)

def pytest_configure(config):
    global PATH
    value = config.getoption("si2_observation")
    PATH = Path(value) if value else None

def pytest_collection_finish(session):
    work = Path("/work").resolve()
    root = Path(session.config.rootpath).resolve()
    ini = Path(session.config.inipath).resolve()
    STATE["pytest_root"] = root.relative_to(work).as_posix()
    STATE["pytest_config"] = {"path": ini.relative_to(work).as_posix(), "sha256": hashlib.sha256(ini.read_bytes()).hexdigest()}
    STATE["collected"] = [item.nodeid for item in session.items]
    for item in session.items:
        actual = Path(item.path).resolve()
        if item.nodeid in STATE["node_origins"]:
            raise ValueError("duplicate raw pytest node identity")
        STATE["node_origins"][item.nodeid] = {"path": actual.relative_to(work).as_posix(), "sha256": hashlib.sha256(actual.read_bytes()).hexdigest()}

def frame_record(tb):
    actual = Path(tb.tb_frame.f_code.co_filename).resolve()
    work = Path("/work").resolve()
    record = {"function": tb.tb_frame.f_code.co_name, "line": tb.tb_lineno}
    if actual.is_relative_to(work) and actual.is_file():
        record.update(path=actual.relative_to(work).as_posix(), sha256=hashlib.sha256(actual.read_bytes()).hexdigest())
    else:
        record["outside_work"] = True
    return record

def exception_record(exception):
    if exception is None:
        return None
    kind = type(exception).__module__ + "." + type(exception).__qualname__
    semantics = None
    # Serialize only pre-reviewed public fixture tokens, never locals/arbitrary repr.
    if kind == "builtins.KeyError" and exception.args in (("recvWindow",), ("attachAlgoOrds",)):
        semantics = {"args": list(exception.args)}
    if kind == "trader_safebox.venues.common.AllowlistRefusedError":
        reason = getattr(getattr(exception, "reason", None), "value", None)
        detail = getattr(exception, "detail", None)
        if reason == "NOT_A_READ" and detail == "/sapi/v1/account/apiRestrictions":
            semantics = {"reason": reason, "detail": detail}
    frames = []
    tb = exception.__traceback__
    while tb is not None:
        frames.append(frame_record(tb))
        tb = tb.tb_next
    return {"fqcn": kind, "semantics": semantics, "frames": frames,
            "terminal_frame": frames[-1] if frames else None}

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    phase = {"id": item.nodeid, "when": report.when, "outcome": report.outcome}
    STATE["phases"].append(phase)
    if report.when != "call":
        if report.outcome != "passed":
            STATE["phase_problems"].append(phase)
        return
    exception = call.excinfo.value if call.excinfo is not None else None
    assertion = isinstance(exception, AssertionError)
    assertion = assertion or (isinstance(exception, pytest.fail.Exception) and str(exception).startswith("DID NOT RAISE"))
    STATE["calls"].append({"id": item.nodeid, "outcome": report.outcome,
        "assertion_failure": bool(assertion), "exception_type": type(exception).__name__ if exception is not None else None,
        "exception": exception_record(exception)})

def pytest_sessionfinish(session, exitstatus):
    del session
    if PATH is not None:
        PATH.write_text(json.dumps({**STATE, "exit_status": int(exitstatus)}, indent=2) + "\n", encoding="utf-8")
