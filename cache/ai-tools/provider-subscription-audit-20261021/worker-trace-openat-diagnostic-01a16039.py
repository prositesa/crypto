"""DIAGNOSTIC ONLY: exact worker exception lines/classes and fixed PID identity."""
import json
import os
import runpy
import sys


def openat_identity(pid):
    directory_fd = os.open("/proc/" + str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        descriptor = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory_fd)
        try:
            raw = os.read(descriptor, 8193)
        finally:
            os.close(descriptor)
    finally:
        os.close(directory_fd)
    assert len(raw) <= 8192
    fields = raw.rsplit(b")", 1)[1].split()
    return {"start_ticks": int(fields[19]), "pgid": int(fields[2]), "sid": int(fields[3])}

source = sys.argv[1]
sys.argv = [source, "--run-staged-install-job"]
remaining = 64
captured_identity = False

def trace(frame, event, argument):
    global remaining, captured_identity
    if event == "exception" and frame.f_code.co_filename == source and remaining:
        remaining -= 1
        value = {"diagnostic_exception_line": frame.f_lineno,
                 "exception_type": argument[0].__name__}
        if frame.f_lineno == 940 and not captured_identity:
            captured_identity = True
            expected = frame.f_locals["worker"]["identity"]
            actual = frame.f_globals["process_identity"](os.getpid())
            keys = ("pid", "uid", "start_ticks", "pgid", "sid", "boot_id")
            value["expected_identity"] = {key: expected.get(key) for key in keys}
            value["actual_identity"] = {key: actual.get(key) for key in keys}
            value["different_fields"] = [key for key in keys if expected.get(key) != actual.get(key)]
            value["getsid_self"] = os.getsid(os.getpid())
            value["getpgid_self"] = os.getpgid(os.getpid())
            task_stat_path = "/proc/{0}/task/{0}/stat".format(os.getpid())
            with open(task_stat_path, encoding="ascii") as stream:
                fields = stream.read(8192).rsplit(")", 1)[1].split()
            value["task_stat_identity"] = {"start_ticks": int(fields[19]), "pgid": int(fields[2]), "sid": int(fields[3])}
            value["openat_stat_identity"] = openat_identity(os.getpid())
        print(json.dumps(value, sort_keys=True), flush=True)
    return trace

sys.settrace(trace)
runpy.run_path(source, run_name="__main__")
