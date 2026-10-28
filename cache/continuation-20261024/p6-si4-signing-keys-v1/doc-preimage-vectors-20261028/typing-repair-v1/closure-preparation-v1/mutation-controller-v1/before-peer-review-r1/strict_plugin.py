"""Additional observation only; official scripts.linux_gate records all outcomes."""
import hashlib
import json
from pathlib import Path
import pytest

STATE = {"collected": [], "calls": [], "node_origins": {}}
PATH = None

def pytest_addoption(parser):
    parser.addoption("--si4-observation", default=None)

def pytest_configure(config):
    global PATH
    value = config.getoption("si4_observation")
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

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call":
        return
    exception = call.excinfo.value if call.excinfo is not None else None
    assertion = isinstance(exception, AssertionError)
    # pytest.raises' missing expected exception is a test assertion, not infrastructure.
    assertion = assertion or (isinstance(exception, pytest.fail.Exception) and str(exception).startswith("DID NOT RAISE"))
    predicate = "AssertionError" if isinstance(exception, AssertionError) else ("Failed: DID NOT RAISE" if assertion else None)
    STATE["calls"].append({"id": item.nodeid, "outcome": report.outcome,
                           "assertion_failure": bool(assertion), "predicate": predicate,
                           "exception_type": type(exception).__name__ if exception is not None else None})

def pytest_sessionfinish(session, exitstatus):
    del session
    if PATH is not None:
        PATH.write_text(json.dumps({**STATE, "exit_status": int(exitstatus)}, indent=2) + "\n", encoding="utf-8")
