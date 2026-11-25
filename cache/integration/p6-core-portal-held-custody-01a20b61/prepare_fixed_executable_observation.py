"""CACHE source preparation only; no target read, PLAN or effects."""
from pathlib import Path

B = Path(__file__).resolve().parent
OLD = B / "v4-precheck-observation"
NEW = B / "v4-fixed-executable-observation"
NEW.mkdir(exist_ok=False)
for name in ("native_prefix_retirement.py", "namespace_mechanics.py", "native_disposition.py"):
    (NEW / name).write_bytes((OLD / name).read_bytes())
probe = (OLD / "native_readonly_probe.py").read_text()
probe = probe.replace('if TYPE_CHECKING:\n', 'if TYPE_CHECKING:\n    from collections.abc import Callable\n')
addition = '''def numeric_process(row: dict[str, Any]) -> dict[str, Any]:
    """Only fixed numeric lifecycle fields; no names, argv, env or private descriptor data."""
    result = {key: row[key] for key in ("state", "pid", "ppid", "pgid", "session", "start_ticks", "pidfd_terminal") if key in row}
    credentials = row.get("credentials", {})
    if "Uid" in credentials:
        result["uid"] = credentials["Uid"][:4]
        result["gid"] = credentials["Gid"][:4]
    return result


def executable_metadata(
    pid: int, expected_birth: int | None, *, alive: Callable[[], None]
) -> dict[str, Any]:
    """Real held pidfd/proc association and O_PATH executable metadata; never payload bytes."""
    descriptors: list[int] = []
    pidfd = -1
    try:
        alive()
        pidfd = os.pidfd_open(pid)
        descriptors.append(pidfd)
        directory = os.open(f"/proc/{pid}", DIRECTORY)
        descriptors.append(directory)
        before = process_from_held(pid, pidfd, directory)
        if before["state"] != "OBSERVED":
            return {"state": "UNOBSERVED_CHANGED", "pid": pid, "process": numeric_process(before)}
        if expected_birth is not None and before["start_ticks"] != expected_birth:
            return {"state": "RECORDED_BIRTH_NOT_PRESENT", "pid": pid, "expected_birth": expected_birth, "process": numeric_process(before), "executable_read": False}
        alive()
        link = os.readlink("exe", dir_fd=directory)
        require(len(os.fsencode(link)) <= 4096, "EXE_LINK_LIMIT")
        executable = os.open("exe", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        descriptors.append(executable)
        held = os.fstat(executable)
        require(stat.S_ISREG(held.st_mode), "EXE_NOT_REGULAR")
        alive()
        link_after = os.readlink("exe", dir_fd=directory)
        check = os.open("exe", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        descriptors.append(check)
        checked = os.fstat(check)
        after = process_from_held(pid, pidfd, directory)
        numbers = ("pid", "ppid", "pgid", "session", "start_ticks")
        if (
            after["state"] != "OBSERVED"
            or any(before[key] != after[key] for key in numbers)
            or link != link_after
            or (held.st_dev, held.st_ino, stat.S_IFMT(held.st_mode))
            != (checked.st_dev, checked.st_ino, stat.S_IFMT(checked.st_mode))
            or (held.st_dev, held.st_ino, stat.S_IFMT(held.st_mode))
            != (os.fstat(executable).st_dev, os.fstat(executable).st_ino, stat.S_IFMT(os.fstat(executable).st_mode))
        ):
            return {"state": "UNOBSERVED_CHANGED", "pid": pid, "process_before": numeric_process(before), "process_after": numeric_process(after), "executable_read": False}
        alive()
        return {"state": "OBSERVED_EXECUTABLE_METADATA", "pid": pid, "process": numeric_process(after), "exe_link": link, "held_executable": {"dev": held.st_dev, "ino": held.st_ino, "type": stat.S_IFMT(held.st_mode)}, "executable_payload_read": False}
    except (ProcessLookupError, FileNotFoundError) as error:
        return {"state": "ABSENT_AT_READ" if pidfd < 0 else "UNOBSERVED_CHANGED", "pid": pid, "error_type": type(error).__name__, "errno": error.errno, "executable_read": False}
    except (OSError, ValueError) as error:
        return {"state": "UNOBSERVED_CHANGED", "pid": pid, "error_type": type(error).__name__, "errno": getattr(error, "errno", None), "executable_read": False}
    finally:
        close_all(tuple(reversed(descriptors)), sys.exception())


def fixed_executables(alive: Callable[[], None]) -> dict[str, Any]:
    """Closed two-PID observation only. Neither name nor inode authorizes retirement."""
    alive()
    context_before = _native_namespace_view()
    records = {
        "rejected_5645_birth32703047": executable_metadata(5645, 32703047, alive=alive),
        "parent_69_actual_birth": executable_metadata(69, None, alive=alive),
    }
    alive()
    require(_native_namespace_view() == context_before, "EXE_OBSERVER_NAMESPACE_CHANGED")
    return {"records": records, "observer_namespaces": context_before, "prior_parent69_birth_only": 1952192, "ownership_or_infrastructure_verified": False, "no_executable_payload_argv_env_cwd_privatefd_socket_reads": True}


'''
anchor = 'def active(timer: int) -> None:'
assert probe.count(anchor) == 1
probe = probe.replace(anchor, addition + anchor)
(NEW / "native_readonly_probe.py").write_text(probe, newline="\n")
native = (NEW / "native_disposition.py").read_text()
anchor = '''        require(
            fresh["original_pid_at_read"] == {"pid": OWNER_PID, "state": "ABSENT_AT_READ"},'''
assert native.count(anchor) == 1
native = native.replace(anchor, '''        executable = self.probe.fixed_executables(self.fast)
        require(executable["observer_namespaces"] == self.expected["native_namespaces"], "EXECUTABLE_OBSERVER_CONTEXT_CHANGED")
        emit("FIXED_EXECUTABLE_METADATA_AT_READ", observation_only=True, metadata=executable)
''' + anchor)
(NEW / "native_disposition.py").write_text(native, newline="\n")
host = (OLD / "observe_precheck_once.py").read_text()
host = host.replace('LABEL = "READ-P6-E694-PRECHECK-ROOT-20261125"', 'LABEL = "READ-P6-PID5645-B32703047-EXE-E694-20261125"')
host = host.replace('PROBE = A.parent / "v3-root-scope-read/native_readonly_probe.py"', 'PROBE = A / "native_readonly_probe.py"')
anchor = '''        (
            "DISPOSE-P6-CORE-PORTAL-E694-20261125.zip",
            "b16adf7603a0d05f9ee2322a51d86ca6a9282faa53353208112fd4965ee29286",
        ),'''
assert host.count(anchor) == 1
host = host.replace(anchor, anchor + '''
        (
            "READ-P6-E694-PRECHECK-ROOT-20261125.zip",
            "e2fc5e36f7c6ffd02f03dc0362f5218d3a630cc4a57ac685fd6f3887be278837",
        ),''')
(NEW / "observe_precheck_once.py").write_text(host, newline="\n")
print(NEW)
