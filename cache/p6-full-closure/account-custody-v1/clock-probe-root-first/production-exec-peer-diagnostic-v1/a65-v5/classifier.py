import json
import re
import stat

IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = {'deploy/router/brain_clock_probe.py': '25e0bbd1070fd2979fe12eeac5190eb730c35ce59f3c8e78e3f37a5c2fc2dd8d', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_account_homes.py': '55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08', 'deploy/router/brain_root_policy.py': '01b2f1d8477308d577ef76c02c1bff2b5d248c8569b5bafc7d93464bf8c2b0ef', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '056fd946d7cca08e16747c5e7178e8964c3dd6a5de52539a9dd5997f276262ae', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'scripts/linux-runner.Dockerfile': '23fd6428b283d635ec0d2557a2231a0419b03d392de72be14613f2bec2161edf'}
CLOSED_SOURCES = {'/work/deploy/router/brain_clock_probe.py': {'functions': ['<module>', '__init__', '__post_init__', '_alive', '_boot_id', '_clock_data', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_mounts', '_clock_native', '_clock_proc_fd', '_clock_status', '_credentials', '_directory_identity', '_file_identity', '_guard_bytes', '_load_guard', '_mono', '_require', '_root', '_start_ticks', 'close', 'measure', 'observe_peer', 'snapshot'], 'lines': 394}, '/work/deploy/router/brain_startup_coordinator.py': {'functions': ['<module>', '__call__', '_boot_id', '_bounds', '_canonical', '_check_parents', '_clock_context', '_clock_data', '_clock_data_fd', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_link', '_clock_link_fd', '_clock_mount_row', '_clock_mounts', '_clock_native', '_clock_ns_value', '_clock_offsets', '_clock_open_feature', '_clock_path', '_clock_proc_fd', '_clock_read_fd', '_clock_status', '_clock_under', '_dir_identity', '_directory', '_file', '_file_identity', '_identity', '_image', '_installed_due', '_installed_inputs', '_mono', '_object', '_observation', '_operation_context', '_operation_main', '_operational_row_failure', '_pairs', '_parent', '_projection_absent', '_projection_bytes', '_projection_rows', '_projection_structure', '_publication_directory', '_publication_parent', '_publish', '_read', '_read_entry', '_release_record', '_remove_temp', '_rename_new', '_replace_entry', '_root', '_row_structure', '_same_inputs', '_time_namespace', '_withdraw_expected', '_withdraw_installed_projection', '_withdraw_removed', '_write_all', 'coordinate', 'coordinate_installed', 'from_paths', 'fs_type', 'installed_providers', 'open_at', 'read_installed_projection', 'shared_mount', 'verify_installed_projection_absence'], 'lines': 1536}, '/usr/local/lib/trader-vps/brain_startup_coordinator.py': {'functions': ['<module>', '__call__', '_boot_id', '_bounds', '_canonical', '_check_parents', '_clock_context', '_clock_data', '_clock_data_fd', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_link', '_clock_link_fd', '_clock_mount_row', '_clock_mounts', '_clock_native', '_clock_ns_value', '_clock_offsets', '_clock_open_feature', '_clock_path', '_clock_proc_fd', '_clock_read_fd', '_clock_status', '_clock_under', '_dir_identity', '_directory', '_file', '_file_identity', '_identity', '_image', '_installed_due', '_installed_inputs', '_mono', '_object', '_observation', '_operation_context', '_operation_main', '_operational_row_failure', '_pairs', '_parent', '_projection_absent', '_projection_bytes', '_projection_rows', '_projection_structure', '_publication_directory', '_publication_parent', '_publish', '_read', '_read_entry', '_release_record', '_remove_temp', '_rename_new', '_replace_entry', '_root', '_row_structure', '_same_inputs', '_time_namespace', '_withdraw_expected', '_withdraw_installed_projection', '_withdraw_removed', '_write_all', 'coordinate', 'coordinate_installed', 'from_paths', 'fs_type', 'installed_providers', 'open_at', 'read_installed_projection', 'shared_mount', 'verify_installed_projection_absence'], 'lines': 1536}, '/work/deploy/router/supervisor.py': {'functions': ['<module>', '__init__', '__post_init__', '__repr__', '_abort', '_brain_attestd_shape', '_brain_helper_shape', '_brain_listener_shape', '_brain_role_shape', '_brain_runner_shape', '_brain_ssh_shape', '_child_exec', '_close_child_channels', '_close_log', '_control_request', '_descendants', '_drain', '_exited', '_feed_log', '_fork_exec', '_generation', '_helper_allows', '_helper_consumers', '_helper_deadline', '_helper_endpoint', '_helper_file_identity', '_helper_live', '_helper_match', '_helper_tick', '_installation_begin', '_installation_cancel', '_installation_capture', '_installation_check', '_installation_drain', '_installation_due', '_installation_finish', '_installation_invalidate', '_installation_poll', '_installation_retry', '_installation_tick', '_invalidate_helper', '_json_object', '_object', '_on_signal', '_owned_pidfd', '_reap', '_require_directory_custody', '_require_helper_generation', '_require_installation', '_rotate', '_signal_descendants', '_signal_group', '_start_tick', '_state_owner', '_stop_tick', '_terminate', '_watchdog', 'accept', 'byte_patterns', 'check', 'clean', 'close', 'command', 'core_service', 'emit', 'environment', 'exited', 'harden_root', 'heartbeat_fresh', 'listen', 'mask_chunk', 'mono_ns', 'patterns', 'peer_allowed', 'pipe', 'poll', 'read', 'ready', 'request_restart', 'serve', 'start', 'status', 'stop', 'take_fifo', 'take_root_key', 'target', 'tick', 'wall_ns', 'write'], 'lines': 2055}}

def parse_native_objects(text):
    """Pure DATA parser; no native authority, no duplicate/replayed result acceptance."""
    assert type(text) is str and len(text.encode("utf-8")) <= 16 * 1024**2
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("DUPLICATE_NATIVE_METADATA")
            value[key] = item
        return value
    result = []
    gate_records = []
    for line in text.splitlines():
        if line.startswith("{"):
            value = json.loads(line, object_pairs_hook=pairs)
            assert type(value) is dict
            result.append(value)
        elif line.startswith("LINUX-GATE-RESULT "):
            gate_records.append(json.loads(line.removeprefix("LINUX-GATE-RESULT "), object_pairs_hook=pairs))
    assert len(gate_records) == 1 and type(gate_records[0]) is dict
    return result, gate_records[0]

def classify_diagnostic(objects, native, ownership, *, exit_code, timed_out, source_held, image_before, image_after, label):
    """Pure DATA only: diagnostic completeness never grants product/P0 acceptance."""
    allowed = {"ROOT_EXEC_PRECONDITIONS", "ROOT_EXEC_COMMAND", "ROOT_EXEC_PEER_FACTS", "ROOT_EXEC_FINAL", "ROOT_EXEC_PEER_DIAGNOSTIC", "ROOT_EXEC_OBSERVATION_RETURNED"}
    statuses = {name: [v for v in objects if type(v) is dict and v.get("status") == name] for name in allowed}
    result = dict(diagnostic_complete=False, resources_held=False, outcome="INCOMPLETE", preconditions=statuses["ROOT_EXEC_PRECONDITIONS"], commands=statuses["ROOT_EXEC_COMMAND"], peer_facts=statuses["ROOT_EXEC_PEER_FACTS"], finals=statuses["ROOT_EXEC_FINAL"], diagnostics=statuses["ROOT_EXEC_PEER_DIAGNOSTIC"], observations_returned=statuses["ROOT_EXEC_OBSERVATION_RETURNED"], qualified=False, phase_ready=False)
    def integer(value, minimum=0, maximum=2**63-1):
        assert type(value) is int and minimum <= value <= maximum
    def sequence(value, count):
        assert type(value) is list and len(value) == count
        for item in value:
            integer(item)
    def root(value):
        assert type(value) is dict and set(value) == {"pid", "uid4", "gid4", "caps", "nnp", "seccomp", "dumpable", "kernel_release"}
        integer(value["pid"], 1)
        sequence(value["uid4"], 4); sequence(value["gid4"], 4)
        assert value["uid4"] == value["gid4"] == [0]*4
        assert value["caps"] == {"CapEff": "00000000a80425fb", "CapPrm": "00000000a80425fb", "CapInh": "0000000000000000", "CapAmb": "0000000000000000", "CapBnd": "00000000a80425fb"}
        integer(value["nnp"], 0, 1); integer(value["seccomp"], 0, 2); integer(value["dumpable"], 0, 2)
        assert type(value["kernel_release"]) is str and re.fullmatch(r"[A-Za-z0-9._+-]{1,128}", value["kernel_release"])
    def fd_map(value):
        assert type(value) is dict and 3 <= len(value) <= 64
        for key, item in value.items():
            assert type(key) is str and re.fullmatch(r"(?:0|[1-9][0-9]{0,8})", key)
            sequence(item, 7)
    try:
        assert type(objects) is list and len(objects) <= 16
        assert all(type(v) is dict and v.get("status") in allowed for v in objects)
        for name in ("ROOT_EXEC_PRECONDITIONS", "ROOT_EXEC_COMMAND", "ROOT_EXEC_PEER_FACTS", "ROOT_EXEC_FINAL"):
            assert len(statuses[name]) == 1
        assert len(objects) == 5
        pre = statuses["ROOT_EXEC_PRECONDITIONS"][0]; command = statuses["ROOT_EXEC_COMMAND"][0]
        peer = statuses["ROOT_EXEC_PEER_FACTS"][0]; final = statuses["ROOT_EXEC_FINAL"][0]
        assert type(exit_code) is int and exit_code == 1 and timed_out is False and source_held is True
        assert image_before == image_after == IMAGE
        assert type(ownership) is dict
        for field in ("created", "started_immediately", "removed", "cleanup_completed"):
            assert ownership[field] is True
        assert ownership["foreign_touches"] == 0 and type(ownership["foreign_touches"]) is int
        assert ownership["same_official_slots"] == 6 and ownership["slot_wait_bound_s"] == 7200 and ownership["native_timeout_s"] == 300
        assert ownership["auto_remove"] is False and ownership["timed_out"] is False
        integer(ownership["remove_exit"], 0, 0); integer(ownership["attach_exit"], 1, 1)
        assert ownership["owner"] == label
        assert not {"timeout_observation", "after_owned_kill_inspect", "cleanup_error_type", "inspect_failure"} & set(ownership)
        assert type(ownership["owned_id"]) is str and re.fullmatch(r"[0-9a-f]{64}", ownership["owned_id"])
        assert re.fullmatch(r"trader-linux-slot-[0-5]", ownership["slot"])
        inspected = ownership["immediate_inspect"]
        assert type(inspected) is dict and set(inspected) == {"id", "name", "image", "state", "running", "exit_code", "oom", "user", "owner", "label", "step", "network", "memory", "privileged", "cap_add", "security_opt", "auto_remove", "mounts", "tmpfs", "configured_volumes", "readonly_rootfs", "optional_nulls_normalized"}
        assert inspected["id"] == ownership["owned_id"] and inspected["name"] == "/" + ownership["slot"]
        integer(inspected["exit_code"], 1, 1)
        assert inspected["image"] == IMAGE and inspected["state"] == "exited" and inspected["running"] is False and inspected["oom"] is False
        assert inspected["user"] == "0:0" and inspected["owner"] == inspected["label"] == label and inspected["step"] == "native-clock-exec-peer-diagnostic"
        assert inspected["network"] == "none" and type(inspected["memory"]) is int and inspected["memory"] == 4*1024**3
        assert inspected["privileged"] is inspected["auto_remove"] is inspected["readonly_rootfs"] is False
        assert inspected["cap_add"] in (None, []) and inspected["security_opt"] in (None, [])
        assert inspected["tmpfs"] == inspected["configured_volumes"] == {}
        assert type(inspected["optional_nulls_normalized"]) is list and len(set(inspected["optional_nulls_normalized"])) == len(inspected["optional_nulls_normalized"]) and set(inspected["optional_nulls_normalized"]) <= {"tmpfs", "configured_volumes"}
        assert type(inspected["mounts"]) is list and len(inspected["mounts"]) == 3
        assert sorted(inspected["mounts"], key=lambda v: v["destination"]) == [dict(destination="/clock-exec-frozen-manifest.json", type="bind", rw=False), dict(destination="/scratch", type="volume", rw=True), dict(destination="/src", type="bind", rw=False)]
        for mount in inspected["mounts"]:
            assert set(mount) == {"destination", "type", "rw"} and type(mount["rw"]) is bool
        result["resources_held"] = True
        assert type(native) is dict and native["python"] == "3.14.8" and native["machine"] == "x86_64"
        assert set(native["steps"]) == {"snapshot", "install", "run"}
        snapshot = native["steps"]["snapshot"]
        assert snapshot["exit"] == 0 and snapshot["files"] == 2022 and snapshot["skipped"] == 0
        integer(snapshot["exit"], 0, 0); integer(snapshot["files"], 2022, 2022); integer(snapshot["skipped"], 0, 0)
        integer(native["steps"]["install"]["exit"], 0, 0); integer(native["steps"]["run"]["exit"], 1, 1)
        assert set(pre) == {"status", "root", "head", "archive", "pins", "source_readonly", "protected_identity", "synthetic_peer", "provider_calls", "phase_ready"}
        root(pre["root"])
        assert pre["head"] == "a65a8706fd93253d5a132323507e38b3d9155056" and pre["archive"] == "9cc73ccfbf08a266051f5f56fa8f2dc70af4bb49ef1d81b8f5f08c5404b872b7" and pre["pins"] == PINS
        assert pre["source_readonly"] is pre["synthetic_peer"] is True and pre["provider_calls"] == 0 and pre["phase_ready"] is False
        protected = pre["protected_identity"]; sequence(protected, 9)
        assert stat.S_ISREG(protected[2]) and stat.S_IMODE(protected[2]) == 0o644 and protected[3:6] == [0, 0, 1] and protected[6] > 0
        assert set(command) == {"status", "service", "command_prefix", "interpreter", "program_sha256", "synthetic_metadata_program", "no_environment_output"}
        assert command["service"] == "attestd" and command["command_prefix"] == ["/usr/bin/setpriv", "--reuid=1120", "--regid=1120", "--groups=1110", "--no-new-privs", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--", "/usr/bin/prlimit", "--core=0", "--nproc=128", "--"]
        assert command["interpreter"] == "/opt/venv/bin/python" and command["program_sha256"] == "411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174" and command["synthetic_metadata_program"] is command["no_environment_output"] is True
        assert set(peer) == {"status", "peer", "peer_pidfd", "metadata", "classification"}
        sequence(peer["peer"], 3); integer(peer["peer_pidfd"], 3)
        assert peer["peer"][0] > 0 and peer["peer"][1:] == [1120, 1120]
        assert peer["classification"] == "ACTUAL_SYNTHETIC_EXEC_PEER_DATA_NOT_PRODUCTION_AUTHORITY"
        data = peer["metadata"]
        assert type(data) is dict and set(data) == {"pid", "start_ticks", "uid4", "gid4", "caps", "nnp", "seccomp", "groups", "dumpable", "anchors", "features", "core_limits"}
        integer(data["pid"], 1); integer(data["start_ticks"], 1)
        assert data["pid"] == peer["peer"][0] and data["pid"] != pre["root"]["pid"]
        sequence(data["uid4"], 4); sequence(data["gid4"], 4)
        assert data["uid4"] == data["gid4"] == [1120]*4 and data["caps"] == {n:"0000000000000000" for n in ("CapEff", "CapPrm", "CapInh", "CapAmb", "CapBnd")}
        integer(data["nnp"], 1, 1); integer(data["seccomp"], 0, 2); integer(data["dumpable"], 0, 2)
        sequence(data["groups"], 1); sequence(data["core_limits"], 2)
        assert data["groups"] == [1110] and data["core_limits"] == [0, 0]
        assert type(data["anchors"]) is list and len(data["anchors"]) == 2
        for anchor in data["anchors"]:
            sequence(anchor, 6); assert anchor[1] > 0 and stat.S_ISDIR(anchor[2]) and anchor[5] > 0
        assert type(data["features"]) is list and len(data["features"]) == 3
        for index, feature in enumerate(data["features"]):
            assert feature is None or (type(feature) is str and re.fullmatch(r"time:\[[1-9][0-9]{0,19}\]" if index < 2 else r"[0-9a-f]{64}", feature))
        assert set(final) == {"status", "case", "observations_requested", "outcome", "original_observation_error_reraised", "peer_pid", "peer_wait_status", "child_normal_exit0", "children_after", "abstract_fixtures_after", "root_before", "root_after", "fd_before", "fd_after", "protected_before", "protected_after", "source_identity_held", "cleanup_complete", "cleanup_error_class", "qualified", "phase_ready", "provider_calls", "target_or_P0_acceptance"}
        assert final["case"] == "exec-peer" and type(final["observations_requested"]) is int and final["observations_requested"] == 1
        assert final["peer_pid"] == data["pid"] and type(final["peer_wait_status"]) is int and final["peer_wait_status"] == 0
        assert final["child_normal_exit0"] is final["source_identity_held"] is final["cleanup_complete"] is True and final["cleanup_error_class"] is None
        assert final["children_after"] == final["abstract_fixtures_after"] == []
        root(final["root_after"])
        assert final["root_before"] == final["root_after"] == pre["root"]
        fd_map(final["fd_before"]); fd_map(final["fd_after"])
        assert final["fd_before"] == final["fd_after"] and final["protected_before"] == final["protected_after"] == protected
        assert final["qualified"] is final["phase_ready"] is final["target_or_P0_acceptance"] is False and final["provider_calls"] == 0
        errors = statuses["ROOT_EXEC_PEER_DIAGNOSTIC"]; returned = statuses["ROOT_EXEC_OBSERVATION_RETURNED"]
        if final["outcome"] == "HELD":
            assert final["original_observation_error_reraised"] is True and len(errors) == 1 and not returned
            error = errors[0]
            assert set(error) == {"status", "case", "contexts", "truncated", "classification", "target_or_P0_acceptance"}
            assert error["case"] == "exec-peer" and error["classification"] == "DIAGNOSTIC_DATA_ONLY" and error["target_or_P0_acceptance"] is False and error["truncated"] is False
            assert type(error["contexts"]) is list and 1 <= len(error["contexts"]) <= 8 and len(json.dumps(error, ensure_ascii=True).encode("ascii")) <= 8192
            assert error["contexts"][0]["exception_class"] == "ClockProbeHeldError"
            frames = 0
            names = {"ClockProbeHeldError", "_ClockDomainError", "OSError", "PermissionError", "FileNotFoundError", "ProcessLookupError", "NotADirectoryError", "IsADirectoryError", "InterruptedError", "BlockingIOError", "ValueError", "RuntimeError", "TypeError", "AttributeError", "ImportError", "OverflowError", "AssertionError", "KeyboardInterrupt", "SystemExit", "TimeoutError"}
            for depth, context in enumerate(error["contexts"]):
                assert type(context) is dict and set(context) == {"exception_class", "errno", "frames", "depth"} and context["exception_class"] in names
                integer(context["depth"], depth, depth)
                assert context["errno"] is None or type(context["errno"]) is int
                assert type(context["frames"]) is list and len(context["frames"]) <= 8
                for frame in context["frames"]:
                    assert type(frame) is dict and set(frame) == {"source", "function", "line"}
                    source = CLOSED_SOURCES[frame["source"]]
                    assert frame["function"] in source["functions"]; integer(frame["line"], 1, source["lines"])
                frames += len(context["frames"])
            assert 0 < frames <= 24
        else:
            assert final["outcome"] == "RETURNED_DATA_ONLY" and final["original_observation_error_reraised"] is False and len(returned) == 1 and not errors
            row = returned[0]
            assert set(row) == {"status", "peer_pid", "peer_start_ticks", "domain", "target_or_P0_acceptance"}
            assert row["peer_pid"] == data["pid"] and row["peer_start_ticks"] == data["start_ticks"] and row["target_or_P0_acceptance"] is False
            assert type(row["domain"]) is str and re.fullmatch(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)", row["domain"])
        result.update(diagnostic_complete=True, outcome=final["outcome"])
    except (AssertionError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
        pass
    return result
