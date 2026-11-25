"""INACTIVE original-contract clone: two selective entries, one official invocation.

No retry loop, alternative source custody or production tests. Execution is not
authorized by possession of this staged file. All actual qualifications, merge,
canonical source custody and fresh owners are required before active promotion.
"""

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

CANON = Path("C:/Users/NSDAA/CRYPTO")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    value = json.loads(Path(path).read_bytes())
    if not isinstance(value, dict):
        raise RuntimeError("JSON object required: " + str(path))
    return value


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_workflow(path, expected, name):
    require(sha(path) == expected, "reviewed workflow bytes changed: " + str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "workflow loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def check_binding(record):
    path = Path(record["path"])
    require(
        path.stat().st_size == record["bytes"] and sha(path) == record["sha256"],
        "evidence binding changed: " + str(path),
    )
    return path


def check_qualifications(proof, prepare):
    rows = proof["actual_four_qualification_bindings"]
    require(
        len(rows) == 4
        and {(row["target"], row["leg"]) for row in rows}
        == {("x86", "A"), ("x86", "B"), ("test3", "A"), ("test3", "B")},
        "all four actual original result/receipt/archive bindings required",
    )
    for row in rows:
        result = read(check_binding(row["result"]))
        check_binding(row["receipt"])
        check_binding(row["archive"])
        require(
            result.get("head") == prepare.HEAD
            and result.get("status") == "GREEN"
            and result.get("pregate_exit") == result.get("gate_exit") == result.get("exit") == 0
            and result.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
            and result.get("worktree_removed") is True,
            "actual qualification no longer terminal GREEN",
        )
    # Exact archive bytes retain preparation's CRC proof. The unchanged original
    # guard also repeats its own full qualification/CRC validation before promotion.


def check_candidate_guard(proof, prepare, area):
    original = check_binding(proof["original_guard"]).read_bytes()
    actual = check_binding(proof["candidate_guard"]).read_bytes()
    relative_config = (area / "qualified-release.json").relative_to(CANON).as_posix()
    require(
        actual == prepare.make_guard_candidate(original, relative_config),
        "candidate guard is not exactly CONFIG plus the approved root AGENTS.md document predicate",
    )


def write_new(path, value):
    raw = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + "\n").encode()
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def publish(path, value):
    raw = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + "\n").encode()
    temporary = path.with_name(path.name + ".continuity-owned-tmp")
    write_new(temporary, raw)
    os.replace(temporary, path)


def capture_owner(area, label, observer):
    stdout_path = area / (label + "-owner.stdout.txt")
    stderr_path = area / (label + "-owner.stderr.txt")
    packet_path = area / (label + "-owner.json")
    status_path = area / (label + "-owner-ssh-status.json")
    for path in (stdout_path, stderr_path, packet_path, status_path):
        require(not path.exists(), "preserve previous attempt: " + str(path))
    source = observer.read_bytes()
    command = [
        "C:/Windows/System32/OpenSSH/ssh.exe",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=20",
        "trader@172.31.0.2",
        "timeout -k 2 35 /data/recorder/venv/bin/python -I -",
    ]
    status = {
        "code": None,
        "valid_packet": False,
        "capture_attempted": True,
        "observer_sha256": hashlib.sha256(source).hexdigest(),
        "command": command,
        "host_timeout_seconds": 60,
        "remote_mutation_or_product_test": False,
        "provider_requests": False,
        "under_original_shared_lock": True,
        "actual_start_utc": dt.datetime.now(dt.UTC).isoformat(),
    }
    began = time.monotonic_ns()
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        try:
            result = subprocess.run(command, input=source, stdout=stdout, stderr=stderr, timeout=60)
            status.update({"code": result.returncode, "branch": "SSH_PROCESS_RETURNED"})
        except subprocess.TimeoutExpired:
            status.update({"code": 124, "branch": "HOST_TIMEOUT"})
        except OSError as exc:
            status.update(
                {
                    "code": 2,
                    "branch": "HOST_LAUNCH_OSERROR",
                    "error": type(exc).__name__ + ": " + str(exc),
                }
            )
    status.update(
        {
            "actual_end_utc": dt.datetime.now(dt.UTC).isoformat(),
            "elapsed_seconds": (time.monotonic_ns() - began) / 1_000_000_000,
            "stdout_sha256": sha(stdout_path),
            "stderr_sha256": sha(stderr_path),
        }
    )
    packet = None
    if status["code"] == 0:
        try:
            raw = stdout_path.read_bytes()
            value = json.loads(raw)
            require(
                isinstance(value, dict) and value.get("kind") == "CONTINUITY_OWNER_READONLY",
                "actual SSH0 did not return the reviewed owner packet",
            )
            packet = value
            write_new(packet_path, raw)
            status.update(
                {
                    "valid_packet": True,
                    "output_sha256": sha(packet_path),
                    "observed_ms": packet.get("observed_ms"),
                }
            )
        except (ValueError, RuntimeError) as exc:
            status["error"] = type(exc).__name__ + ": " + str(exc)
    write_new(status_path, status)  # Every refused/124/malformed read is preserved before refusal.
    require(
        status["code"] == 0 and status["valid_packet"] is True,
        "fresh under-lock owner observation failed; no active metadata promoted",
    )
    return packet, packet_path, status_path


def verify_owner(packet, before_hashes):
    require(
        packet.get("uid") == 1000
        and packet.get("known_role_slots") == 14
        and packet.get("known_worker_slots") == 12,
        "actual owner packet scope/UID differs",
    )
    rows = packet.get("known_worker_preservation", [])
    require(
        len(rows) == 12 and all(row.get("status") == "PRESERVED" for row in rows),
        "public7/XV5 known owner preservation is unverified",
    )
    require(set(packet.get("source", {})) == set(before_hashes), "closed source catalogue differs")
    require(
        all(
            packet["source"][name].get("sha256") == expected
            and packet["source"][name].get("stable_at_read") is True
            for name, expected in before_hashes.items()
        ),
        "actual predeployment payload/script hashes differ",
    )
    enabled = packet.get("venues_enabled", {})
    require(
        set(enabled.get("known_enabled", [])) == {"bybit", "okx", "kraken"}
        and not enabled.get("unknown_tokens"),
        "enabled venues differ",
    )
    worker = packet["tape_worker"]
    require(
        worker.get("uid") == 1000
        and worker.get("ppid") == 1
        and worker.get("same_birth_at_recheck") is True
        and type(worker.get("birth_ticks")) is int
        and worker["birth_ticks"] > 0
        and worker.get("pid") == worker.get("pgrp") == worker.get("sid")
        and worker.get("argv")
        == ["/data/recorder/venv/bin/python", "-I", "/data/recorder/tape_recorder.py"]
        and any(
            row.get("path") == "/data/tape/.lock" and row.get("flock_write") is True
            for row in worker.get("locks", [])
        ),
        "current tape owner identity/FLOCK unavailable",
    )
    pid = worker["pid"]
    require(type(pid) is int and 1 < pid < 2**31, "current tape PID unavailable")
    owners = packet.get("venues_owners", [])
    require(len(owners) == 2, "two venues resource observations required")
    loop = next(row for row in owners if row["path"] == "/data/archive/.venues-loop.lock")
    current = loop.get("process", {})
    require(
        loop.get("status") == "POSITIVE_CURRENT_OWNER"
        and loop.get("known_full_argv") is True
        and loop.get("standalone_session") is True
        and current.get("uid") == 1000
        and current.get("ppid") == 1
        and current.get("same_birth_at_recheck") is True
        and current.get("argv")
        == ["/data/recorder/venv/bin/python", "-I", "/data/archive/venues.py", "loop"]
        and any(
            row.get("path") == loop["path"] and row.get("flock_write") is True
            for row in current.get("locks", [])
        ),
        "current venues lifetime owner unavailable",
    )
    # Idle work PID text is never a free-resource claim. Original restart-venues
    # rechecks both current resources; this does not signal or acquire their locks.
    work = next(row for row in owners if row["path"] == "/data/archive/.venues.lock")
    if work.get("status") == "POSITIVE_CURRENT_OWNER":
        require(
            work.get("known_full_argv") is True
            and work.get("process", {}).get("uid") == 1000
            and work["process"].get("same_birth_at_recheck") is True,
            "positive venues work owner differs",
        )
    return worker, loop


def fresh(packet):
    age = time.time_ns() // 1_000_000 - packet["observed_ms"]
    require(0 <= age <= 120_000, "actual under-lock owner packet is no longer fresh")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--merged-commit", required=True)
    args = parser.parse_args()
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,79}", args.label),
        "exclusive safe attempt label required",
    )
    area = args.area.resolve(strict=True)
    require(
        area.is_relative_to((CANON / ".cache/integration").resolve()),
        "owned canonical release metadata area required",
    )
    proof = read(area / "metadata-candidate-proof.json")
    prepare_path = Path(__file__).with_name("prepare_continuity_metadata.py")
    prepare = load_workflow(
        prepare_path, proof["preparer"]["sha256"], "continuity_preparation_validation"
    )
    require(
        proof["head"] == prepare.HEAD
        and proof["merged_commit"] == args.merged_commit
        and proof["selected_deploy_order"] == prepare.SELECTED,
        "prepared source/merge/selection differs",
    )
    result_path = area / (args.label + "-deployment-result.json")
    activation_path = area / (args.label + "-metadata-activation.json")
    require(
        not result_path.exists() and not activation_path.exists(),
        "preserve previous admitted attempt",
    )
    for key in ("candidate_guard", "candidate_manifest", "pending_release", "owner_observer"):
        require(check_binding(proof[key]).parent == area, "candidate left owned release area")
    for key in (
        "original_guard",
        "original_manifest",
        "previous_release",
        "original_engine",
        "source_review",
    ):
        check_binding(proof[key])
    check_candidate_guard(proof, prepare, area)
    prepare.source_custody(args.merged_commit)
    check_qualifications(proof, prepare)
    review = read(proof["source_review"]["path"])
    require(
        review.get("head") == prepare.HEAD
        and review.get("status") == "CLOSED0_SOURCE_REVIEW_ONLY"
        and review.get("findings") == [],
        "source review no longer closed",
    )
    sync = load_workflow(
        CANON / "scripts/sync_state.py", prepare.ENGINE_SHA, "continuity_original_dispatcher"
    )
    host = sync.Host()
    context = sync.make_context(
        CANON,
        runner=host.runner,
        environ=host.environ,
        home=host.home,
        system=host.system,
        create=False,
    )
    with sync.held_lock(context, sync.LOCK_WAIT_S, break_lock=False):
        for key in (
            "original_guard",
            "original_manifest",
            "previous_release",
            "original_engine",
            "source_review",
            "candidate_guard",
            "candidate_manifest",
            "pending_release",
            "owner_observer",
        ):
            check_binding(proof[key])
        check_candidate_guard(proof, prepare, area)
        prepare.source_custody(args.merged_commit)
        check_qualifications(proof, prepare)
        packet, packet_path, status_path = capture_owner(
            area, args.label, area / "continuity-owner-observer.py"
        )
        tape, venues = verify_owner(packet, proof["owner_before_expected_sha256"])
        fresh(packet)
        config = read(area / "qualified-release.pending.json")
        config["status"] = "ALL4_GREEN_SOURCE_REVIEW_CLOSED_AND_MERGED"
        document = read(area / "manifest.candidate.json")
        selected = {
            row["name"]: row for row in document["entries"] if row["name"] in prepare.SELECTED
        }
        require(
            list(selected) == prepare.SELECTED
            and document["auto_deploy"] is False
            and len(document["entries"]) == 21,
            "selected original manifest contract differs",
        )
        require(
            selected["tape_recorder"]["restart"][-1] == "FRESH_TAPE_PID_REQUIRED",
            "fresh tape placeholder missing",
        )
        selected["tape_recorder"]["restart"][-1] = str(tape["pid"])
        backup = area / "metadata-before-activation"
        backup.mkdir(exist_ok=True)
        for key in ("original_guard", "original_manifest"):
            original = check_binding(proof[key])
            destination = backup / original.name
            if not destination.exists():
                write_new(destination, original.read_bytes())
            require(sha(destination) == proof[key]["sha256"], "existing metadata backup differs")
        publish(area / "qualified-release.json", config)
        subprocess.run(
            [sys.executable, "-I", str(area / "public_release_receipts.candidate.py")],
            check=True,
            cwd=CANON,
            timeout=60,
        )
        for key in (
            "original_guard",
            "original_manifest",
            "previous_release",
            "original_engine",
            "candidate_guard",
            "candidate_manifest",
            "pending_release",
            "owner_observer",
        ):
            check_binding(proof[key])
        prepare.source_custody(args.merged_commit)
        check_candidate_guard(proof, prepare, area)
        fresh(packet)
        publish(
            Path(proof["original_guard"]["path"]),
            (area / "public_release_receipts.candidate.py").read_bytes(),
        )
        publish(Path(proof["original_manifest"]["path"]), document)
        write_new(
            activation_path,
            {
                "head": prepare.HEAD,
                "merged_commit": args.merged_commit,
                "guard_sha256": sha(proof["original_guard"]["path"]),
                "manifest_sha256": sha(proof["original_manifest"]["path"]),
                "runtime_sha256": sha(packet_path),
                "ssh_status_sha256": sha(status_path),
                "old_tape_pid": tape["pid"],
                "old_tape_birth_ticks": tape["birth_ticks"],
                "old_venues_pid": venues["process"]["pid"],
                "preserved_other_workers": 12,
                "production_changed_at_metadata_stage": False,
            },
        )
        official = ["deploy", "--yes", "--only", *prepare.SELECTED]
        original_args = sync.build_parser().parse_args(official)
        print(
            "START original official continuity deploy; selected",
            prepare.SELECTED,
            "fresh tape PID",
            tape["pid"],
            flush=True,
        )
        result = {
            "head": prepare.HEAD,
            "merged_commit": args.merged_commit,
            "runtime_sha256": sha(packet_path),
            "ssh_status_sha256": sha(status_path),
            "old_tape_pid": tape["pid"],
            "old_venues_pid": venues["process"]["pid"],
            "selected_deploy_order": prepare.SELECTED,
            "official_command": official,
        }
        try:
            code, lines = sync.locked_command(context, original_args, host)
        except BaseException as exc:
            result.update(
                {
                    "code": None,
                    "official_call_returned": False,
                    "exception": type(exc).__name__ + ": " + str(exc),
                    "effects_may_have_entered": True,
                }
            )
            write_new(result_path, result)
            raise
        result.update({"code": code, "lines": lines, "official_call_returned": True})
        write_new(
            result_path, result
        )  # Actual global code preserved, including later sync failures.
    for line in lines:
        sync.emit(line)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
