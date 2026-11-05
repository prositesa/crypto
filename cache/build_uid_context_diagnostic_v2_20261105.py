from pathlib import Path
import ast
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
text=(root/'.cache/build_uid_context_diagnostic_20261105.py').read_text(encoding='utf-8')
start=text.index("plugin='''");end=text.index("'''\nast.parse(plugin)",start)+3
plugin='''"""UNQUALIFIED passive diagnostic; never print messages, arguments or locals."""
import json
import pytest
_observed = []

@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    yield
    try:
        if call.excinfo is None or len(_observed) >= 8:
            return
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
    except Exception:
        _observed.append({"capture": "DIAGNOSTIC_CAPTURE_FAILED"})

def pytest_terminal_summary(terminalreporter):
    try:
        terminalreporter.write_line("UNQUALIFIED-SUPPRESSED-CONTEXT " + json.dumps(_observed, sort_keys=True))
    except Exception:
        try:
            terminalreporter.write_line("UNQUALIFIED-SUPPRESSED-CONTEXT DIAGNOSTIC_REPORT_FAILED")
        except Exception:
            pass
'''
ast.parse(plugin)
text=text[:start]+"plugin="+repr(plugin)+text[end:]
text=text.replace('UID-PEER-LEG-A-CONTEXT-DIAGNOSTIC','UID-PEER-LEG-A-CONTEXT-DIAGNOSTIC-V2').replace('run_uid_context_diag_leg_a.py','run_uid_context_diag_leg_a_v2.py')
needle='ast.parse(runner)\n'
assert text.count(needle)==1
guard="assert manifest.get('diagnostic_overlay', {}).get('authority') == 'UNQUALIFIED_DIAGNOSTIC_ONLY'\nassert tests == ['tests/unit/execution/test_native_oms_outcome.py::test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps[fill]'], 'EXACT_FAILED_NODE_ONLY'\n"
text=text.replace(needle,"runner=runner.replace(\"assert tests, 'EMPTY_SELECTION'\", \"assert tests, 'EMPTY_SELECTION'\\n\"+"+repr(guard)+")\n"+needle)
ast.parse(text)
p=root/'.cache/build_uid_context_diag_v2_actual_20261105.py';p.write_bytes(text.encode('utf-8'))
subprocess.run([sys.executable,'-I',str(p)],cwd=root,check=True)
