"""Synthetic DATA schema checks only; no native facts, Docker or test imports."""

from pathlib import Path
import copy
import ast
import hashlib
import importlib.util
import json
import stat
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location("ir26_data_" + name, HERE / (name + ".py"))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    j = load("judge_ir26")
    resource = load("owned_context_resource")
    expected = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))["stage_hashes"]
    name = "trader-p6-ir26-" + "a" * 24
    source = "/var/lib/docker/volumes/" + name + "/_data"
    mounts = [
        {
            "destination": target,
            "type": kind,
            "rw": rw,
            "name": name if kind == "volume" else "",
            "source": source if kind == "volume" else "/DATA/host" + target,
        }
        for target, kind, rw in (
            ("/src", "bind", False),
            ("/scratch", "volume", True),
            ("/run/trader-brain-context", "volume", False),
            ("/root-clock-frozen-manifest.json", "bind", False),
        )
    ]
    metadata = {
        "mounts": mounts,
        "readonly_rootfs": False,
        "tmpfs": None,
        "configured_volumes": None,
    }
    normalized = resource.normalize_inspected_mount_metadata(metadata)
    assert resource.context_mounts(normalized, name, source)
    rejects = 0
    for key, changed in (
        ("mounts", mounts + [mounts[0]]),
        ("readonly_rootfs", True),
        ("tmpfs", {"/extra": "rw"}),
    ):
        value = copy.deepcopy(normalized)
        value[key] = changed
        try:
            resource.context_mounts(value, name, source)
        except (AssertionError, RuntimeError):
            rejects += 1
        else:
            raise AssertionError("DATA_BAD_RESOURCE_ACCEPTED")
    for index, key, value in (
        (2, "rw", True),
        (2, "name", "foreign"),
        (2, "source", "/foreign"),
        (0, "rw", True),
        (0, "type", "volume"),
    ):
        changed = copy.deepcopy(normalized)
        changed["mounts"][index][key] = value
        try:
            resource.context_mounts(changed, name, source)
        except (AssertionError, RuntimeError):
            rejects += 1
        else:
            raise AssertionError("DATA_BAD_MOUNT_ACCEPTED")
    spec = SimpleNamespace(
        user="0:0",
        platform="linux/amd64",
        network=False,
        env=(),
        mounts=tuple(
            SimpleNamespace(
                target=m["destination"],
                kind=m["type"],
                source=name if m["type"] == "volume" else m["source"],
                readonly=not m["rw"],
            )
            for m in mounts
        ),
    )
    assert resource.declared_mounts(spec, name)
    labels = {"trader.root-audit.owner": "DATA", "trader.root-audit.nonce": "a" * 24}
    volume = {
        "name": name,
        "driver": "local",
        "scope": "local",
        "created": "DATA-created",
        "labels": labels,
        "options": None,
        "mountpoint": source,
    }
    assert resource.volume_identity(volume, name, labels) == volume
    for key, value in (
        ("name", "foreign"),
        ("labels", {}),
        ("driver", "other"),
        ("scope", "global"),
        ("created", None),
        ("options", {"device": "/host"}),
        ("mountpoint", "relative"),
    ):
        wrong = volume | {key: value}
        try:
            resource.volume_identity(wrong, name, labels)
        except RuntimeError:
            rejects += 1
        else:
            raise AssertionError("DATA_BAD_VOLUME_ACCEPTED")

    def peer(uid, pid):
        return {
            "pid": pid,
            "uids": [uid] * 4,
            "gids": [uid] * 4,
            "start_ticks": 10,
            "caps": {
                key: (int("a80425fb", 16) if uid == 0 and key in {"CapEff", "CapBnd"} else 0)
                for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
            },
            "groups": [1110] if uid == 1120 else [],
            "nnp": 1,
        }

    rows = []
    for case in ("early-unlink", "retained"):
        ids = {
            "actual_peer": peer(1120, 22),
            "actual_core": peer(1001, 23),
            "actual_cli": peer(1101, 24),
            "actual_worker": peer(0, 25),
            "actual_daemon": peer(0, 26),
        }
        home = [100, 200, 1101, 1101, stat.S_IFDIR | 0o700]
        terminal = (
            {
                "type": "helper.failure",
                "code": "EXECUTION_FAILED",
                "cleanup": "COMPLETE",
                "wait_status": 0,
            }
            if case == "early-unlink"
            else {
                "type": "helper.exit",
                "reason": "EXITED",
                "cleanup": "COMPLETE",
                "wait_status": 0,
            }
        )
        events = [
            {
                "event": "CUSTODY_READY",
                "worker_pid": 25,
                "lease_identity": [100, 300, 0, 0, stat.S_IFREG | 0o600, 1],
                "home_identity": home,
            },
            {"event": "POST_FENCE", "worker_pid": 25, "root_uid": 0},
            {"event": "C_QUEUED", "peer_pid": 22, "peer_uid": 1120, "peer_gid": 1120},
        ]
        rows.append(
            {
                "event": "IR26_ROOT_CANCEL_PRODUCT",
                "case": case,
                "terminal": terminal,
                "public_eof": True,
                **ids,
                "home_identity": home,
                "root_peer": [26, 0, 0],
                "native_mount": {
                    "rw_mount_id": 1,
                    "ro_mount_id": 2,
                    "device": 100,
                    "inode": 123,
                    "root_uid": 0,
                    "root_gid": 0,
                    "root_mode": stat.S_IFDIR | 0o755,
                    "root_write_errno": 30,
                },
                "actual_exit_before_C_events": events,
                "permit_sha256": "a" * 64,
                "durable_claim_sha256": "b" * 64,
                "run_removed": True,
                "permit_retired": True,
                "DATA_Core_report_approval_CLI": True,
                "full_factory_provider_P0": False,
            }
        )
        files = []
        for index, (path, pin) in enumerate(expected.items()):
            mode = (
                0o444
                if path.endswith("runtime-policy.json")
                else 0o644
                if path.endswith("brain_startup_coordinator.py")
                else 0o555
            )
            before = [100, 400 + index, stat.S_IFREG | mode, 0, 0, 1, 2000, 10, 20]
            after = before.copy()
            after[5] = 0
            after[8] = 21
            files.append(
                {
                    "path": path,
                    "sha256": pin,
                    "mode": mode,
                    "uid": 0,
                    "gid": 0,
                    "nlink": 1,
                    "before_full_stamp": before,
                    "path_before_unlink_full_stamp": before.copy(),
                    "fd_after_unlink_full_stamp": after,
                    "post_unlink_sha256": pin,
                    "removed": True,
                    "fd_closed": True,
                }
            )
        dirs = []
        for index, (path, mode) in enumerate(
            (
                ("/usr/local/lib/trader-vps", 0o755),
                ("/run/brain", 0o711),
                ("/run/brain/calls", 0o711),
                ("/home/ai", 0o755),
                ("/data/brain", 0o700),
            )
        ):
            before = [100, 500 + index, stat.S_IFDIR | mode, 0, 0, 2, 4096, 10, 20]
            after = before.copy()
            after[5] = 0
            after[8] = 21
            dirs.append(
                {
                    "path": path,
                    "before_full_stamp": before,
                    "fd_after_rmdir_full_stamp": after,
                    "removed": True,
                    "fd_closed": True,
                }
            )
        rows.append(
            {
                "event": "IR26_ROOT_CANCEL_FIXTURE_CLEANUP",
                "files": files,
                "directories": dirs,
                "complete": True,
                "native_authority": False,
            }
        )
        rows.append(
            {
                "event": "IR26_CASE_PROCESS_REAP",
                "case": case,
                "pid": 21,
                "native_wait_status": 0,
                "eof": True,
                "pidfd_closed": True,
                "reaped": True,
            }
        )
    judged = j.judge_authored(rows, expected)
    assert judged["held"] is True and judged["native_acceptance"] is False
    mutations = []
    for path, value in (
        (("public_eof",), False),
        (("full_factory_provider_P0",), True),
        (("DATA_Core_report_approval_CLI",), False),
        (("terminal", "wait_status"), True),
        (("terminal", "cleanup"), "FAILED"),
        (("actual_peer", "uids"), [1120, 1120, 0, 1120]),
        (("actual_peer", "start_ticks"), 0),
        (("root_peer",), [25, 0, 0]),
        (("native_mount", "root_write_errno"), 13),
        (("native_mount", "ro_mount_id"), 1),
    ):
        changed = copy.deepcopy(rows)
        cursor = changed[0]
        for key in path[:-1]:
            cursor = cursor[key]
        cursor[path[-1]] = value
        mutations.append(changed)
    changed = copy.deepcopy(rows)
    changed[3]["permit_sha256"] = "c" * 64
    mutations.append(changed)
    changed = copy.deepcopy(rows)
    changed[1]["files"][0]["fd_closed"] = False
    mutations.append(changed)
    changed = copy.deepcopy(rows)
    changed[1]["files"][0]["fd_after_unlink_full_stamp"][5] = 1
    mutations.append(changed)
    changed = copy.deepcopy(rows)
    changed[1]["files"][0]["post_unlink_sha256"] = "c" * 64
    mutations.append(changed)
    changed = copy.deepcopy(rows)
    changed[2]["eof"] = False
    mutations.append(changed)
    mutations.extend([rows[:-1], rows + rows[:1], [True], None])
    for changed in mutations:
        assert j.judge_authored(changed, expected)["held"] is False
    profile = {
        "user": "0:0",
        "network": "none",
        "memory": 4 * 1024**3,
        "privileged": False,
        "auto_remove": False,
        "cap_add": None,
        "security_opt": None,
    }
    assert resource.resource_profile(profile)
    for key, value in (
        ("user", "1000:1000"),
        ("network", "bridge"),
        ("memory", 1),
        ("privileged", True),
        ("auto_remove", True),
        ("cap_add", ["SYS_ADMIN"]),
        ("security_opt", ["unconfined"]),
    ):
        try:
            resource.resource_profile(profile | {key: value})
        except AssertionError:
            rejects += 1
        else:
            raise AssertionError("DATA_BAD_PROFILE_ACCEPTED")
    # Compile ONLY the two diagnosis helpers. No native test import/execution.
    source = HERE / "test_brain_status_cancel_native.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    helpers = ast.Module(
        body=[
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name in {"_need", "_failure_sites"}
        ],
        type_ignores=[],
    )
    namespace = {"__file__": str(source), "Path": Path, "ast": ast, "hashlib": hashlib}
    exec(compile(helpers, str(source), "exec"), namespace)
    try:
        namespace["_need"](False, "DATA_PRIVATE_ORIGINAL_MUST_NEVER_BE_EMITTED")
    except AssertionError:
        try:
            namespace["_need"](False, "DATA_PRIVATE_MASK_MUST_NEVER_BE_EMITTED")
        except AssertionError as error:
            diagnosis = namespace["_failure_sites"](error)
    serialized = json.dumps(diagnosis)
    assert "DATA_PRIVATE" not in serialized
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    error_row = {
        "event": "IR26_CASE_ERROR",
        "error_class": "AssertionError",
        "diagnosis": diagnosis,
    }
    assert j.judge_diagnosis([error_row], digest, requirements["diagnostic_sites"])["held"]
    bad = []
    for key, value in (
        ("source_sha256", "0" * 64),
        ("truncated", 1),
        ("chain", []),
        ("extra", "secret"),
    ):
        wrong = copy.deepcopy(error_row)
        wrong["diagnosis"][key] = value
        bad.append(wrong)
    wrong = copy.deepcopy(error_row)
    wrong["diagnosis"]["chain"][0]["frames"][0]["source"] = "/private"
    bad.append(wrong)
    wrong = copy.deepcopy(error_row)
    wrong["diagnosis"]["chain"][0]["frames"][0]["literal_reason"] = "PRIVATE_VALUE"
    bad.append(wrong)
    for wrong in bad:
        assert not j.judge_diagnosis([wrong], digest, requirements["diagnostic_sites"])["held"]
    prep = {
        "status": "IR26_OWNED_VOLUME_PREP",
        "rw_path": "/scratch",
        "ro_path": "/run/trader-brain-context",
        "before_full_stamp": [100, 200, stat.S_IFDIR | 0o755, 1000, 1000, 2, 4096, 10, 20],
        "after_full_stamp": [100, 200, stat.S_IFDIR | 0o755, 0, 0, 2, 4096, 10, 21],
        "mount_before": {
            "/scratch": {
                "mount_id": 1,
                "parent_id": 3,
                "device": 100,
                "inode": 200,
                "readonly": False,
            },
            "/run/trader-brain-context": {
                "mount_id": 2,
                "parent_id": 3,
                "device": 100,
                "inode": 200,
                "readonly": True,
            },
        },
        "empty_before": True,
        "empty_after": True,
        "aliases_path_fd_full_identity_held": True,
        "rw_native_writable": True,
        "ro_native_readonly": True,
        "fds_closed": [True, True],
    }
    prep["mount_after"] = copy.deepcopy(prep["mount_before"])
    assert j.judge_volume_prep([prep])["held"]
    already_root = copy.deepcopy(prep)
    already_root["before_full_stamp"][3:5] = [0, 0]
    assert j.judge_volume_prep([already_root])["held"]  # No guessed image owner prerequisite.
    prep_bad = []
    for key, value in (
        ("rw_path", "/foreign"),
        ("ro_path", "/foreign"),
        ("empty_before", False),
        ("empty_after", False),
        ("aliases_path_fd_full_identity_held", False),
        ("rw_native_writable", False),
        ("ro_native_readonly", False),
        ("fds_closed", [True, False]),
        ("extra", True),
    ):
        changed = copy.deepcopy(prep)
        changed[key] = value
        prep_bad.append([changed])
    for key, index, value in (
        ("before_full_stamp", 2, stat.S_IFDIR | 0o777),
        ("before_full_stamp", 3, True),
        ("after_full_stamp", 3, 1000),
        ("after_full_stamp", 1, 201),
        ("after_full_stamp", 5, 3),
    ):
        changed = copy.deepcopy(prep)
        changed[key][index] = value
        prep_bad.append([changed])
    changed = copy.deepcopy(prep)
    changed["mount_after"]["/scratch"]["mount_id"] = 2
    prep_bad.append([changed])
    changed = copy.deepcopy(prep)
    changed["mount_before"]["/scratch"]["device"] = 101
    changed["mount_after"] = copy.deepcopy(changed["mount_before"])
    prep_bad.append([changed])
    prep_bad.extend([[], [prep, prep]])
    for changed in prep_bad:
        assert not j.judge_volume_prep(changed)["held"]
    fragment = ast.parse((HERE / "volume_prep.fragment.py").read_text(encoding="utf-8"))
    chowns = [
        n
        for n in ast.walk(fragment)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr in {"chown", "fchown"}
    ]
    assert len(chowns) == 1 and chowns[0].func.attr == "fchown"
    assert ast.unparse(chowns[0]) == "os.fchown(rw, 0, 0)"
    failed_case = {
        "event": "IR26_CASE_ERROR",
        "case": "early-unlink",
        "error_class": "AssertionError",
        "diagnosis": diagnosis,
    }
    peer_failure = {
        "event": "IR26_PEER_FAILURE",
        "case": "early-unlink",
        "error_classes": ["HelperHeldError", "ConnectionResetError"],
        "diagnosis": diagnosis,
        "observed_session_complete": False,
        "observed_cancel_sent": True,
    }
    framing = {
        "event": "IR26_PRIVATE_FRAME_FAILURE",
        "raw_length": 0,
        "flags": 0,
        "ancillary_count": 0,
        "eof": True,
    }
    error_reap = {
        "event": "IR26_CASE_ERROR_REAP",
        "case": "early-unlink",
        "pid": 21,
        "native_wait_status": 256,
        "eof": True,
        "pidfd_closed": True,
        "reaped": True,
    }
    continuation = {
        "event": "IR26_SAFE_RETAINED_CONTINUATION",
        "shared_sha256": "a" * 64,
        "shared_full_stamp": [100, 200, stat.S_IFREG | 0o444, 0, 0, 1, 2000, 10, 20],
        "descriptor_identity_held": True,
        "no_owned_children": True,
        "fixture_paths_clear": True,
        "helper_receipt_or_cleanup_claim": False,
    }
    diagnostic_rows = [peer_failure, framing, failed_case, error_reap, continuation, rows[3]]
    actual = j.judge_cases_diagnosis(diagnostic_rows, digest, requirements["diagnostic_sites"])
    assert actual["held"] and actual["phase_ready"] is False
    assert actual["cases"]["early-unlink"]["case_error"] is True
    assert actual["cases"]["retained"]["case_error"] is False
    diag_bad = []
    for index, key, value in (
        (0, "observed_session_complete", "COMPLETE"),
        (0, "error_classes", ["private error text"]),
        (1, "raw_length", True),
        (1, "eof", False),
        (3, "native_wait_status", 0),
        (3, "pidfd_closed", False),
        (4, "helper_receipt_or_cleanup_claim", True),
    ):
        changed = copy.deepcopy(diagnostic_rows)
        changed[index][key] = value
        diag_bad.append(changed)
    changed = copy.deepcopy(diagnostic_rows)
    changed[0]["diagnosis"]["source_sha256"] = "0" * 64
    diag_bad.append(changed)
    changed = copy.deepcopy(diagnostic_rows)
    changed[0]["payload"] = "private"
    diag_bad.append(changed)
    for changed in diag_bad:
        assert not j.judge_cases_diagnosis(changed, digest, requirements["diagnostic_sites"])[
            "held"
        ]
    source_ast = ast.parse(source.read_text(encoding="utf-8"))
    reporter = next(
        n
        for n in source_ast.body
        if isinstance(n, ast.FunctionDef) and n.name == "_report_peer_failure"
    )
    assert not [
        n
        for n in ast.walk(reporter)
        if isinstance(n, ast.Attribute) and n.attr in {"args", "f_locals", "f_globals"}
    ]
    assert any(
        isinstance(n, ast.Attribute) and n.attr == "MSG_DONTWAIT" for n in ast.walk(reporter)
    )
    fence = next(
        n for n in source_ast.body if isinstance(n, ast.FunctionDef) and n.name == "_retained_fence"
    )
    assert not [
        n
        for n in ast.walk(fence)
        if isinstance(n, ast.Attribute)
        and n.attr in {"kill", "pidfd_send_signal", "waitpid", "setuid", "setgid", "chmod", "chown"}
    ]
    report = {
        "schema_DATA_only": True,
        "native_executed": False,
        "resource_rejections": rejects,
        "receipt_rejections": len(mutations),
        "diagnosis_rejections": len(bad),
        "diagnosis_never_emits_exception_args": True,
        "volume_prep_rejections": len(prep_bad),
        "volume_prep_only_exact_RW_FD_chown": True,
        "case_diagnosis_refusals": len(diag_bad),
        "failed_case_never_becomes_success": True,
        "safe_fence_has_no_signals_or_consuming_waits": True,
        "synthetic_receipt_pass_never_native_acceptance": True,
    }
    (HERE / "DATA-checks.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(json.dumps(report))


if __name__ == "__main__":
    main()
