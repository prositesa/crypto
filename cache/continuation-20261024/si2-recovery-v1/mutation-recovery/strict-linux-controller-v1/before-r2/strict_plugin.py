"""Additional observation only; official scripts.linux_gate records all outcomes."""
import json
from pathlib import Path
import pytest

STATE = {"collected": [], "calls": []}
PATH = None

def pytest_addoption(parser):
    parser.addoption("--si2-observation", default=None)

def pytest_configure(config):
    global PATH
    value = config.getoption("si2_observation")
    PATH = Path(value) if value else None

def pytest_collection_finish(session):
    STATE["collected"] = [item.nodeid for item in session.items]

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
    STATE["calls"].append({"id": item.nodeid, "outcome": report.outcome,
                           "assertion_failure": bool(assertion),
                           "exception_type": type(exception).__name__ if exception is not None else None})

def pytest_sessionfinish(session, exitstatus):
    del session
    if PATH is not None:
        PATH.write_text(json.dumps({**STATE, "exit_status": int(exitstatus)}, indent=2) + "\n", encoding="utf-8")
