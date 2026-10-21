"""DIAGNOSTIC ONLY: trace exception classes/lines of one exact unchanged worker."""
import json
import runpy
import sys

source = sys.argv[1]
sys.argv = [source, "--run-staged-install-job"]
remaining = 64

def trace(frame, event, argument):
    global remaining
    if event == "exception" and frame.f_code.co_filename == source and remaining:
        remaining -= 1
        print(json.dumps({"diagnostic_exception_line": frame.f_lineno,
                          "exception_type": argument[0].__name__}), flush=True)
    return trace

sys.settrace(trace)
runpy.run_path(source, run_name="__main__")
