"""UNQUALIFIED passive diagnostic; never print messages, arguments or locals."""
import json
_observed = []

def pytest_runtest_makereport(item, call):
    if call.excinfo is None:
        return None
    error = call.excinfo.value
    chain = []
    seen = set()
    for _ in range(6):
        if not isinstance(error, BaseException) or id(error) in seen:
            break
        seen.add(id(error))
        cls = type(error)
        module = type.__getattribute__(cls, "__module__")
        name = type.__getattribute__(cls, "__name__")
        safe = module == "builtins" or module == "sqlite3" or module.startswith("trader.") or module.startswith("trader_domain.")
        chain.append({"type": (module + "." + name)[:120] if safe else "OTHER_EXCEPTION", "suppressed": bool(BaseException.__getattribute__(error, "__suppress_context__"))})
        cause = BaseException.__getattribute__(error, "__cause__")
        error = cause if isinstance(cause, BaseException) else BaseException.__getattribute__(error, "__context__")
    _observed.append({"phase": call.when, "exception_types": chain})
    return None

def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line("UNQUALIFIED-SUPPRESSED-CONTEXT " + json.dumps(_observed, sort_keys=True))
