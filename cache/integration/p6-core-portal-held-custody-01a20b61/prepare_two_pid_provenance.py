"""CACHE preparation only. Original readonly reader, no effect entry or remote execution."""
from pathlib import Path

B = Path(__file__).resolve().parent
OLD = B / "v3-root-scope-read"
NEW = B / "v5-two-pid-provenance-read"
NEW.mkdir(exist_ok=True)
body = (OLD / "native_readonly_probe.py").read_text()
body = body.replace('if TYPE_CHECKING:\n', 'if TYPE_CHECKING:\n    from collections.abc import Callable\n')
addition = '''def numeric_process(row: dict[str, Any]) -> dict[str, Any]:
    result = {key: row[key] for key in ("state", "pid", "ppid", "pgid", "session", "start_ticks", "pidfd_terminal") if key in row}
    if "credentials" in row:
        result["uid"] = row["credentials"]["Uid"][:4]
        result["gid"] = row["credentials"]["Gid"][:4]
    return result


def _fd_snapshot(directory: int, held: list[int], alive: Callable[[], None]) -> dict[str, tuple[int, int, int]]:
    """Never readlink a descriptor. Only O_PATH/fstat; retain socket paths through table read."""
    parent = os.open("fd", DIRECTORY, dir_fd=directory)
    try:
        names = sorted(os.listdir(parent))
        require(len(names) <= PROCESS_LIMIT and all(n.isdecimal() for n in names), "FD_LIMIT")
        result = {}
        for name in names:
            alive()
            descriptor = os.open(name, os.O_PATH | os.O_CLOEXEC, dir_fd=parent)
            try:
                meta = os.fstat(descriptor)
                result[name] = (meta.st_dev, meta.st_ino, stat.S_IFMT(meta.st_mode))
                if stat.S_ISSOCK(meta.st_mode):
                    held.append(descriptor)
                    descriptor = -1
            finally:
                close_all((descriptor,), sys.exception())
        require(sorted(os.listdir(parent)) == names, "FD_SET_CHANGED")
        return result
    finally:
        close_all((parent,), sys.exception())


def _tcp_associations(inodes: set[int], alive: Callable[[], None]) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Discard all addresses. Output only socket-owned inode/state/local ports22 or22022."""
    states: dict[str, str] = {}
    result: list[dict[str, Any]] = []
    for protocol in ("tcp", "tcp6"):
        alive()
        descriptor = -1
        try:
            descriptor = os.open("/proc/net/" + protocol, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
            raw = os.read(descriptor, 262145)
            require(len(raw) <= 262144 and not os.read(descriptor, 1), "TCP_TABLE_LIMIT")
            for line in raw.splitlines()[1:]:
                alive()
                parts = line.split()
                require(len(parts) >= 10, "TCP_TABLE_ROW")
                port = int(parts[1].rpartition(b":")[2], 16)
                inode = int(parts[9])
                if port in {22, 22022} and inode in inodes:
                    state = parts[3].decode("ascii")
                    require(re.fullmatch(r"[0-9A-F]{2}", state), "TCP_STATE")
                    result.append({"protocol": protocol, "local_port": port, "state": state, "inode": inode})
            states[protocol] = "READ_BOUNDED_ADDRESSES_DISCARDED"
        except OSError as error:
            states[protocol] = "UNOBSERVED_ERRNO_" + str(error.errno)
        finally:
            close_all((descriptor,), sys.exception())
    return states, result


def provenance_metadata(pid: int, expected_birth: int | None, *, alive: Callable[[], None]) -> dict[str, Any]:
    """Held pidfd/proc lifetime + exe O_PATH + same-netns socket metadata; never payload."""
    opened: list[int] = []
    pidfd = -1
    try:
        alive()
        pidfd = os.pidfd_open(pid)
        opened.append(pidfd)
        directory = os.open(f"/proc/{pid}", DIRECTORY)
        opened.append(directory)
        before = process_from_held(pid, pidfd, directory)
        if before["state"] != "OBSERVED":
            return {"state": "UNOBSERVED_CHANGED", "pid": pid, "process": numeric_process(before)}
        if expected_birth is not None and before["start_ticks"] != expected_birth:
            return {"state": "RECORDED_BIRTH_NOT_PRESENT", "pid": pid, "expected_birth": expected_birth, "process": numeric_process(before), "executable_or_socket_read": False}
        alive()
        link = os.readlink("exe", dir_fd=directory)
        require(len(os.fsencode(link)) <= 4096, "EXE_LINK_LIMIT")
        executable = os.open("exe", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(executable)
        exestat = os.fstat(executable)
        require(stat.S_ISREG(exestat.st_mode), "EXE_NOT_REGULAR")
        observer_net = os.open("/proc/self/ns/net", os.O_PATH | os.O_CLOEXEC)
        opened.append(observer_net)
        target_net = os.open("ns/net", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(target_net)
        observer_meta, target_meta = os.fstat(observer_net), os.fstat(target_net)
        observer_identity = (observer_meta.st_dev, observer_meta.st_ino)
        target_identity = (target_meta.st_dev, target_meta.st_ino)
        network: dict[str, Any] = {"state": "UNOBSERVED_DIFFERENT_NETNS", "observer_netns": observer_identity, "target_netns": target_identity, "socket_associations": []}
        if observer_identity == target_identity:
            first = _fd_snapshot(directory, opened, alive)
            socket_inodes = {inode for _, inode, kind in first.values() if kind == stat.S_IFSOCK}
            tables, associations = _tcp_associations(socket_inodes, alive)
            second = _fd_snapshot(directory, opened, alive)
            require(first == second, "FD_SNAPSHOT_CHANGED")
            network = {"state": "OBSERVED" if all(v == "READ_BOUNDED_ADDRESSES_DISCARDED" for v in tables.values()) else "PARTIALLY_OBSERVED", "observer_netns": observer_identity, "target_netns": target_identity, "fd_snapshot_stable": True, "tables": tables, "socket_associations": associations}
        alive()
        check = os.open("exe", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(check)
        check_stat = os.fstat(check)
        net_check = os.open("ns/net", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(net_check)
        observer_check = os.open("/proc/self/ns/net", os.O_PATH | os.O_CLOEXEC)
        opened.append(observer_check)
        after = process_from_held(pid, pidfd, directory)
        require(after["state"] == "OBSERVED" and all(before[k] == after[k] for k in ("pid", "ppid", "pgid", "session", "start_ticks")), "PROCESS_CONTEXT_CHANGED")
        require(link == os.readlink("exe", dir_fd=directory) and (exestat.st_dev, exestat.st_ino, stat.S_IFMT(exestat.st_mode)) == (check_stat.st_dev, check_stat.st_ino, stat.S_IFMT(check_stat.st_mode)), "EXE_CHANGED")
        require((os.fstat(net_check).st_dev, os.fstat(net_check).st_ino) == target_identity and (os.fstat(observer_check).st_dev, os.fstat(observer_check).st_ino) == observer_identity, "NETNS_CHANGED")
        alive()
        return {"state": "OBSERVED_PROVENANCE_METADATA", "pid": pid, "process": numeric_process(after), "executable": {"link": link, "dev": exestat.st_dev, "ino": exestat.st_ino, "type": stat.S_IFMT(exestat.st_mode)}, "network": network, "ownership_or_infrastructure_verified": False, "executable_payload_or_privateFDtarget_read": False}
    except (ProcessLookupError, FileNotFoundError) as error:
        return {"state": "ABSENT_AT_READ" if pidfd < 0 else "UNOBSERVED_CHANGED", "pid": pid, "error_type": type(error).__name__, "errno": error.errno}
    except (OSError, ValueError) as error:
        return {"state": "UNOBSERVED_CHANGED", "pid": pid, "error_type": type(error).__name__, "errno": getattr(error, "errno", None), "reason": str(error) if isinstance(error, ObservationRefusedError) else None}
    finally:
        close_all(tuple(reversed(opened)), sys.exception())


def fixed_provenance(alive: Callable[[], None]) -> dict[str, Any]:
    before = _native_namespace_view()
    records = {"rejected5645_birth32703047": provenance_metadata(5645, 32703047, alive=alive), "parent69_actual_fresh_birth": provenance_metadata(69, None, alive=alive)}
    alive()
    require(_native_namespace_view() == before, "PROVENANCE_NAMESPACE_CHANGED")
    return {"records": records, "native_namespaces": before, "prior_parent69_birth_only": 1952192, "FLOCK_STATE": "UNOBSERVED_NOT_TAKEN", "classification_or_cleanup_authorized": False}


'''
anchor = 'def active(timer: int) -> None:'
assert body.count(anchor) == 1
body = body.replace(anchor, addition + anchor)
anchor = '        root = "/scratch/linux-gate-installed-role/" + RUN\n'
assert body.count(anchor) == 1
body = body.replace(anchor, '''        old_namespace = body.get("namespaces", {})
        same_context = boot == body.get("boot_id") and namespace["mandatory"] == old_namespace.get("mandatory") and namespace["time_interface"]["state"] == old_namespace.get("time_interface_state_only")
        provenance = fixed_provenance(lambda: active(timer)) if same_context else {"state": "UNOBSERVED_RECORDED_BOOT_NAMESPACE_CHANGED", "classification_or_cleanup_authorized": False}
''' + anchor)
anchor = '            "root_scope_is_at_read_only_not_future_authority": True,\n'
assert body.count(anchor) == 1
body = body.replace(anchor, anchor + '            "fixed_two_pid_provenance": provenance,\n')
(NEW / "native_readonly_probe.py").write_text(body, newline="\n")
host = (OLD / "capture_once.py").read_text().replace('LABEL = "READ-P6-ROOT-SCOPE-E694-20261125"', 'LABEL = "READ-P6-TWO-PID-PROVENANCE-E694-20261125"')
(NEW / "capture_once.py").write_text(host, newline="\n")
(NEW / "original_namespace_source.txt").write_bytes((OLD / "original_namespace_source.txt").read_bytes())
print(NEW)
