"""FAILURE-ONLY diagnostic, not the accepted original operator command.

Trace only native ValueError/ValidationError exception metadata. Do not inspect locals, headers,
configurations, credentials or response bodies. The actual CLI module keeps its normal resources,
clock, defaults, arguments, exception handler and exit code. No source object is monkeypatched.
"""
import ast
from collections import deque
import hashlib
import json
from pathlib import Path
import runpy
import sys

PREFIXES = ('/work/src/trader/', '/work/src/trader_domain/')
BOUNDARY = '/work/src/trader/admin/ctl/risk.py'
EVENTS = deque(maxlen=64)
LITERALS = {}
BOUNDARY_ERRORS = []
COUNTS = {'observed_exception_events': 0, 'observer_failures': 0}


def allowed(path):
    return path.startswith(PREFIXES)


def literal_messages(path):
    if path not in LITERALS:
        tree = ast.parse(Path(path).read_bytes())
        values = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                and isinstance(node.exc.func, ast.Name) and node.exc.func.id == 'ValueError'
                and node.exc.args and isinstance(node.exc.args[0], ast.Constant)
                and type(node.exc.args[0].value) is str
            ):
                values.add(node.exc.args[0].value)
        LITERALS[path] = values
    return LITERALS[path]


def safe_message(error):
    if type(error).__name__ == 'ValidationError':
        return {'kind': 'redacted_validation_details', 'text': 'validation failure; all values redacted'}
    native_files = []
    tb = error.__traceback__
    while tb is not None:
        path = tb.tb_frame.f_code.co_filename
        if allowed(path):
            native_files.append(path)
        tb = tb.tb_next
    message = str(error)
    if len(message) <= 240 and any(message in literal_messages(path) for path in native_files):
        return {'kind': 'exact_static_source_ValueError_literal', 'text': message}
    return {'kind': 'redacted_dynamic_message', 'text': 'non-literal/value-bearing exception message redacted'}


def metadata(frame, error):
    frames = []
    tb = error.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        if allowed(code.co_filename):
            frames.append({'file': code.co_filename, 'line': tb.tb_lineno, 'function': code.co_name})
        tb = tb.tb_next
    return {
        'class': type(error).__module__ + '.' + type(error).__name__,
        'event_file': frame.f_code.co_filename, 'event_line': frame.f_lineno,
        'event_function': frame.f_code.co_name, 'native_traceback': frames[-24:],
        'safe_message': safe_message(error),
    }


def tracer(frame, event, argument):
    if not allowed(frame.f_code.co_filename):
        return None
    frame.f_trace_lines = False
    frame.f_trace_opcodes = False
    if event == 'exception':
        error = argument[1]
        if type(error).__name__ in {'ValueError', 'ValidationError'}:
            try:
                record = metadata(frame, error)
                COUNTS['observed_exception_events'] += 1
                EVENTS.append(record)
                if frame.f_code.co_filename == BOUNDARY and frame.f_code.co_name == 'run_risk':
                    BOUNDARY_ERRORS.append(record)
            except Exception:
                # Failure of metadata collection never changes the native exception/result.
                COUNTS['observer_failures'] += 1
    return tracer


arguments = ['risk', 'check', '--intent', 'tests/integration/risk/data/intent_btc_long.json']
sys.argv = ['trader.admin.ctl', *arguments]
prior = sys.gettrace()
code = 0
sys.settrace(tracer)
try:
    runpy.run_module('trader.admin.ctl', run_name='__main__', alter_sys=True)
except SystemExit as stopped:
    code = stopped.code if type(stopped.code) is int else (0 if stopped.code is None else 1)
finally:
    sys.settrace(prior)
    selected_modules = {}
    for name, module in tuple(sys.modules.items()):
        path = getattr(module, '__file__', None)
        if type(path) is str and allowed(path):
            selected_modules[name] = {'path': path, 'sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest()}
    result = {
        'status': 'FAILURE_ONLY_DIAGNOSTIC_NOT_ORIGINAL_OPERATOR_ACCEPTANCE',
        'native_module_argv': ['python', '-m', 'trader.admin.ctl', *arguments],
        'observed_cli_exit': code, 'exception_counts': COUNTS,
        'last_exception_events': list(EVENTS), 'risk_boundary_exceptions': BOUNDARY_ERRORS[-4:],
        'actual_loaded_native_modules': selected_modules,
        'no_locals_headers_config_values_or_credentials_recorded': True,
        'no_resources_defaults_limits_clock_or_native_exception_policy_monkeypatched': True,
        'timing_observer_present_not_original_timing_evidence': True,
    }
    print('R12-FAILURE-DIAGNOSTIC ' + json.dumps(result, sort_keys=True, ensure_ascii=True), flush=True)
raise SystemExit(code)
