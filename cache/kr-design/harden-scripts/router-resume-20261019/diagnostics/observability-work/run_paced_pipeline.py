"""Prepare, or explicitly execute, TWO sequential LOCAL Docker pipeline arms.

Default is prepare-only. --execute runs baseline11f then observed187 once each.
This supervisor never invokes SSH, deploy, a live recorder, or a source editor.
AB is descriptive, not a statistical guarantee or native/transport/storage proof.
"""
from __future__ import annotations

import argparse
import ast
import base64
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
PACKAGE = ROOT / ".venv/Lib/site-packages/websockets"
DIAGNOSTICS = HERE.parent
RECORDER = ROOT / ".cache/recorder"
MODEL = DIAGNOSTICS / "websockets_callback_model.py"
MAX_FILE_BYTES = 25 * 1024 * 1024
OUTPUT_BYTES_PER_STREAM = 1024 * 1024
MEASUREMENT_TIMEOUT_S = 180
COMMAND_TIMEOUT_S = 15
DRAIN_TIMEOUT_S = 5
EXPECTED = {
    HERE / "xv_observed_replay.py": "260b73e9ec296bfbd1d541aa587bcfebb9147fc7062c5b5bfe3166de1273d654",
    HERE / "test_xv_observed_replay.py": "67862f9cf95f82e40a536de4395c83a323206a398464d185cf5ee43f6df6dd7f",
    HERE / "run_whole_pipeline_checks.py": "a44b321e5bdfe3b79a037901a61769a5fef53902185662f89caaa6ce25db9a38",
    HERE / "baseline-xv_tops.py": "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a",
    HERE / "xv_tops.py": "1879524f441f9e323f61a8b791be750a81bd73d82b9caab42419f736639d878d",
    RECORDER / "xv_tops.py": "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a",
    RECORDER / "xv_replay.py": "500c869ff85cc09b2b12a67e298313e22831fbeef09c7c7f338409c6a089c634",
    RECORDER / "xv_replay_frames.json": "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f",
    MODEL: "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855",
}
CANONICAL = (
    ".cache/okx-check/kraken_key_check.py", ".cache/venues/restart-venues.sh",
    ".cache/venues/start-venues.sh", ".cache/venues/venues.enabled", ".cache/venues/venues.py",
    ".cache/recorder/restart-recorder.sh", ".cache/recorder/start-recorder.sh",
    ".cache/recorder/tape_recorder.py", ".cache/recorder/xv_tops.py",
    ".cache/recorder/xv_replay_frames.json", ".cache/recorder/xv_replay.py",
    ".cache/recorder/xv_split_replay.py", ".cache/sync-router/manifest.json",
)
OWNER_LABEL = "crypto.xv.obspaced.owner"


def utc():
    return datetime.now(timezone.utc).isoformat()


def read_bounded(path, maximum=MAX_FILE_BYTES):
    with open(path, "rb") as handle:
        raw = handle.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError("bounded input exceeds limit: " + str(path))
    return raw


def file_fact(path):
    try:
        raw = read_bounded(path)
        return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    except (OSError, ValueError) as exc:
        return {"error": type(exc).__name__ + ": " + str(exc)}


def snapshot():
    inputs = {str(path.relative_to(ROOT)): file_fact(path) for path in EXPECTED}
    inputs[str(Path(__file__).resolve().relative_to(ROOT))] = file_fact(Path(__file__))
    canonical = {name: file_fact(ROOT / name) for name in CANONICAL}
    # Preserve incomplete inventories as explicit errors, never an empty accepted52.
    vendor, total, errors, auto = {}, 0, [], None
    try:
        model = read_bounded(MODEL)
        if hashlib.sha256(model).hexdigest() != EXPECTED[MODEL]:
            raise ValueError("reviewed package-pin loader differs")
        tree = ast.parse(model.decode("utf-8"))
        tables = [node.value for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "PACKAGE_PINS" for target in node.targets)]
        if len(tables) != 1:
            raise ValueError("literal52-module pin table not uniquely found")
        pins = ast.literal_eval(tables[0])
        if not isinstance(pins, dict) or len(pins) != 52:
            raise ValueError("wrong reviewed vendor-module count")
        for relative, variants in sorted(pins.items()):
            if Path(relative).is_absolute() or ".." in Path(relative).parts:
                raise ValueError("invalid reviewed vendor relative path")
            try:
                raw = read_bounded(PACKAGE / relative, 1024 * 1024)
                total += len(raw)
                if total > MAX_FILE_BYTES:
                    raise ValueError("reviewed vendor input total exceeds25MiB")
                digest = hashlib.sha256(raw).hexdigest()
                labels = [label for label, value in variants.items() if value == digest]
                vendor[relative] = {"sha256": digest, "bytes": len(raw), "literal_variant_matches": labels}
            except (OSError, ValueError) as exc:
                vendor[relative] = {"error": type(exc).__name__ + ": " + str(exc), "literal_variant_matches": []}
                if total > MAX_FILE_BYTES:
                    raise
    except (OSError, ValueError, SyntaxError, UnicodeError) as exc:
        errors.append(type(exc).__name__ + ": " + str(exc))
    try:
        auto = json.loads(read_bounded(ROOT / ".cache/sync-router/manifest.json")).get("auto_deploy")
    except (OSError, ValueError, AttributeError) as exc:
        errors.append(type(exc).__name__ + ": " + str(exc))
    return {"inputs": inputs, "canonical": canonical, "vendor52": vendor,
            "vendor_total_bytes": total, "manifest_auto_deploy": auto, "snapshot_errors": errors}


def validate_snapshot(value):
    problems = []
    for path, expected in EXPECTED.items():
        name = str(path.relative_to(ROOT))
        if value["inputs"].get(name, {}).get("sha256") != expected:
            problems.append("frozen input differs or unreadable: " + name)
    for name, fact in value["canonical"].items():
        if "error" in fact:
            problems.append("canonical input unreadable: " + name)
    if value["snapshot_errors"] or len(value["vendor52"]) != 52:
        problems.append("incomplete input/vendor/manifest inventory: " + str(value["snapshot_errors"]))
    for name, fact in value["vendor52"].items():
        if not fact["literal_variant_matches"]:
            problems.append("vendor module differs from both literal reviewed variants: " + name)
    if value["manifest_auto_deploy"] is not True:
        problems.append("manifest auto_deploy is not the frozen TRUE state")
    if problems:
        raise ValueError("; ".join(problems))


class Capture:
    def __init__(self, stream, overflow):
        self.stream, self.overflow = stream, overflow
        self.parts, self.total, self.kept = [], 0, 0
        self.digest = hashlib.sha256()
        self.error = None
        self.lock = threading.Lock()
        self.started = False
        self.thread = threading.Thread(target=self.read, daemon=True)

    def read(self):
        try:
            while chunk := self.stream.read(65536):
                with self.lock:
                    self.total += len(chunk)
                    self.digest.update(chunk)
                    keep = min(len(chunk), max(0, OUTPUT_BYTES_PER_STREAM - self.kept))
                    if keep:
                        self.parts.append(chunk[:keep])
                        self.kept += keep
                if keep != len(chunk):
                    self.overflow.set()
        except BaseException as exc:
            with self.lock:
                self.error = type(exc).__name__ + ": " + str(exc)
        finally:
            try:
                self.stream.close()
            except BaseException as exc:
                with self.lock:
                    self.error = type(exc).__name__ + ": " + str(exc)

    def result(self):
        alive = self.thread.is_alive()
        with self.lock:
            raw = b"".join(self.parts)
            row = {"bytes_seen": self.total, "bytes_kept": self.kept,
                   "kept_prefix_sha256": hashlib.sha256(raw).hexdigest(),
                   "complete_stream_sha256": self.digest.hexdigest() if self.started and not alive and self.error is None else None,
                   "truncated": self.total > self.kept,
                   "drain_complete": self.started and not alive, "read_error": self.error}
        # Preserve invalid bytes exactly instead of quietly replacing a failed JSON stream.
        try:
            row.update(text=raw.decode("utf-8"), utf8_valid=True)
        except UnicodeDecodeError as exc:
            row.update(text=None, utf8_valid=False, kept_bytes_base64=base64.b64encode(raw).decode("ascii"),
                       decode_error=str(exc))
        return row


class Supervisor:
    def __init__(self, execute):
        self.nonce = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(6)
        self.names = {arm: "crypto-xv-obspaced-" + self.nonce.lower() + "-" + arm for arm in ("baseline", "observed")}
        self.docker_prefix = ["docker"]
        self.output = HERE / ("paced-pipeline-" + self.nonce + ".json")
        # Exclusive reservation prevents replacing another receipt; future updates use only this path.
        with open(self.output, "x", encoding="utf-8") as handle:
            handle.write("{}\n")
        self.receipt = {"schema": "local-two-arm-paced-supervisor-v1", "nonce": self.nonce,
                        "execute_requested": execute, "status": "INITIALIZING", "started_utc": utc(),
                        "image": IMAGE, "supervisor_host": {"system": platform.system(), "machine": platform.machine()},
                        "container_names": self.names, "actions": [], "measurements": [],
                        "supervision_limits": {"measurement_timeout_s": MEASUREMENT_TIMEOUT_S,
                            "command_timeout_s": COMMAND_TIMEOUT_S, "pipe_drain_timeout_s": DRAIN_TIMEOUT_S,
                            "output_bytes_per_stream": OUTPUT_BYTES_PER_STREAM},
                        "performance_limits": {"rate_raw_s": 3000, "duration_s": 120, "frames": 360000,
                            "elapsed_max_s": 120.05, "cpu_cores_max": .7, "loop_p99_ms_max": 20},
                        "scope": "LOCAL sequential AB only; two measurements are not a statistical guarantee. No native/router, real transport/TLS, NVMe/history/live proof or deployment authorization.",
                        "cpu_scope": "Harness outer runtime CPU includes force-sync/join/readback/temp cleanup. Input/package/context preparation and result receipt serialization are excluded.",
                        "output_policy": "Normal stdout/stderr retained in full. Overflow is an explicit failure, bounded capture/truncation is labelled, and the owned container is stopped; no success from truncated output."}
        self.persist()

    def persist(self):
        temporary = self.output.with_suffix(".json.tmp")
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(self.receipt, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self.output)

    def command(self, argv, timeout, purpose, on_abort=None, local_endpoint=True):
        if argv[0] == "docker" and local_endpoint:
            if len(self.docker_prefix) != 3:
                raise RuntimeError("daemon command refused before local-socket validation")
            if argv[:3] != self.docker_prefix:
                argv = self.docker_prefix + argv[1:]
        row = {"purpose": purpose, "argv": argv, "timeout_s": timeout,
               "started_utc": utc(), "status": "STARTING", "timeout": False,
               "output_overflow": False, "exception": None, "exit_code": None}
        self.receipt["actions"].append(row)
        self.persist()
        process, captures = None, []
        overflow = threading.Event()
        try:
            environment = None
            if local_endpoint:
                environment = os.environ.copy()
                for key in ("DOCKER_CONTEXT", "DOCKER_HOST", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
                    environment.pop(key, None)
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, shell=False,
                env=environment,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
            captures = [Capture(process.stdout, overflow), Capture(process.stderr, overflow)]
            for capture in captures:
                capture.thread.start()
                capture.started = True
            deadline = time.monotonic() + timeout
            while process.poll() is None:
                if overflow.wait(min(.1, max(0, deadline - time.monotonic()))):
                    row["output_overflow"] = True
                    break
                if time.monotonic() >= deadline:
                    row["timeout"] = True
                    break
            if row["timeout"] or row["output_overflow"]:
                if on_abort is not None:
                    row["abort_cleanup"] = on_abort()
                if process.poll() is None:
                    process.kill()
            try:
                row["exit_code"] = process.wait(timeout=DRAIN_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                row["process_wait_incomplete"] = True
        except BaseException as exc:
            row["exception"] = type(exc).__name__ + ": " + str(exc)
            if on_abort is not None:
                try:
                    row["abort_cleanup"] = on_abort()
                except BaseException as cleanup_exc:
                    row["abort_cleanup_exception"] = type(cleanup_exc).__name__ + ": " + str(cleanup_exc)
            if process is not None and process.poll() is None:
                try:
                    process.kill()
                    row["exit_code"] = process.wait(timeout=DRAIN_TIMEOUT_S)
                except (OSError, subprocess.TimeoutExpired) as kill_exc:
                    row["process_stop_error"] = type(kill_exc).__name__ + ": " + str(kill_exc)
        finally:
            for capture in captures:
                if capture.started:
                    capture.thread.join(timeout=DRAIN_TIMEOUT_S)
                else:
                    try:
                        capture.stream.close()
                    except (OSError, ValueError) as exc:
                        capture.error = type(exc).__name__ + ": " + str(exc)
            for label, capture in zip(("stdout", "stderr"), captures):
                row[label] = capture.result()
            row["output_overflow"] = row["output_overflow"] or overflow.is_set()
            row["finished_utc"] = utc()
            row["status"] = "FINISHED" if self.command_complete(row) else "FAILED_OR_INCOMPLETE"
            self.persist()
        return row

    def local_socket(self):
        # context show/inspect read local client metadata; they do not contact a daemon.
        override = os.environ.get("DOCKER_HOST") if not os.environ.get("DOCKER_CONTEXT") else None
        if override:
            endpoint = override
        else:
            shown = self.command(["docker", "context", "show"], COMMAND_TIMEOUT_S,
                                 "local-context-show", local_endpoint=False)
            if not self.command_complete(shown) or shown["exit_code"] != 0:
                raise RuntimeError("cannot identify local Docker context")
            selected = shown["stdout"]["text"].strip()
            inspected = self.command(["docker", "context", "inspect", selected, "--format",
                "{{json .Endpoints.docker.Host}}"], COMMAND_TIMEOUT_S,
                "local-context-endpoint", local_endpoint=False)
            if not self.command_complete(inspected) or inspected["exit_code"] != 0:
                raise RuntimeError("cannot read selected Docker endpoint")
            endpoint = json.loads(inspected["stdout"]["text"])
        if not isinstance(endpoint, str) or not endpoint.startswith(("npipe://", "unix://")):
            raise RuntimeError("only a local Docker named pipe/unix socket is permitted; remote endpoint refused")
        self.docker_prefix = ["docker", "--host", endpoint]
        self.receipt["docker_local_socket"] = endpoint

    @staticmethod
    def command_complete(row):
        return (row.get("exception") is None and not row.get("timeout")
                and not row.get("output_overflow") and row.get("exit_code") is not None
                and all(row.get(key, {}).get("drain_complete")
                        and not row[key].get("truncated") and row[key].get("read_error") is None
                        and row[key].get("utf8_valid") is True
                        for key in ("stdout", "stderr")))

    def cleanup(self, arm):
        name = self.names[arm]
        result = {"name": name, "owner_label_required": self.nonce, "confirmed_absent": False}
        probe = self.command(["docker", "container", "ls", "-a", "--filter", "name=" + name,
                              "--format", "{{.ID}}"], COMMAND_TIMEOUT_S, "cleanup-presence-" + arm)
        if not self.command_complete(probe) or probe["exit_code"] != 0:
            result["unknown"] = "cannot establish named-container presence"
            return result
        if not probe["stdout"]["text"].strip():
            result["confirmed_absent"] = True
            return result
        label = self.command(["docker", "container", "inspect", "--format",
            '{{ index .Config.Labels "' + OWNER_LABEL + '" }}', name],
            COMMAND_TIMEOUT_S, "cleanup-owner-" + arm)
        if (not self.command_complete(label) or label["exit_code"] != 0
                or label["stdout"]["text"].strip() != self.nonce):
            result["unknown"] = "container ownership not proven; refused removal"
            return result
        removed = self.command(["docker", "container", "rm", "--force", name],
                               COMMAND_TIMEOUT_S, "cleanup-remove-owned-" + arm)
        result["remove_exit_code"] = removed["exit_code"]
        final = self.command(["docker", "container", "ls", "-a", "--filter", "name=" + name,
                              "--format", "{{.ID}}"], COMMAND_TIMEOUT_S, "cleanup-confirm-" + arm)
        result["confirmed_absent"] = (self.command_complete(final) and final["exit_code"] == 0
                                      and not final["stdout"]["text"].strip())
        return result

    def argv(self, arm):
        relative = HERE.relative_to(ROOT).as_posix()
        source = "baseline-xv_tops.py" if arm == "baseline" else "xv_tops.py"
        return self.docker_prefix + ["run", "--rm", "--name", self.names[arm],
            "--label", OWNER_LABEL + "=" + self.nonce, "--label", "crypto.xv.obspaced.arm=" + arm,
            "--pull=never", "--network=none", "--read-only",
            "--mount", f"type=bind,src={RECORDER},dst=/repo/.cache/recorder,readonly",
            "--mount", f"type=bind,src={DIAGNOSTICS},dst=/repo/{DIAGNOSTICS.relative_to(ROOT).as_posix()},readonly",
            "--mount", f"type=bind,src={PACKAGE},dst=/vendor/websockets,readonly",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--workdir", "/repo",
            "--env", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "python", "-I", "-B",
            "/repo/" + relative + "/xv_observed_replay.py", "--arm", arm,
            "--source", "/repo/" + relative + "/" + source,
            "--frames", "/repo/.cache/recorder/xv_replay_frames.json", "--seconds", "120",
            "--guard-root", "/repo/.cache/recorder"]

    def measurement(self, arm):
        # Empty presence query before creation; never delete a pre-existing collision.
        collision = self.command(["docker", "container", "ls", "-a", "--filter", "name=" + self.names[arm],
                                  "--format", "{{.ID}}"], COMMAND_TIMEOUT_S, "preflight-name-" + arm)
        if (not self.command_complete(collision) or collision["exit_code"] != 0
                or collision["stdout"]["text"].strip()):
            raise RuntimeError("cannot reserve a unique absent container name for " + arm)
        row = {"arm": arm, "argv": self.argv(arm), "cleanup": None, "protocol_errors": []}
        self.receipt["measurements"].append(row)
        try:
            action = self.command(row["argv"], MEASUREMENT_TIMEOUT_S, "measurement-" + arm,
                                  on_abort=lambda: self.cleanup(arm))
            row["action_index"] = self.receipt["actions"].index(action)
            if not self.command_complete(action):
                raise RuntimeError("measurement command failed, timed out, overflowed or did not drain")
            result = json.loads(action["stdout"]["text"])
            row["result"] = result
            expected_source = EXPECTED[HERE / ("baseline-xv_tops.py" if arm == "baseline" else "xv_tops.py")]
            checks = {
                "arm": result.get("arm") == arm,
                "source": result.get("production_sha256") == expected_source,
                "accepted_replay": result.get("accepted_replay_sha256") == EXPECTED[RECORDER / "xv_replay.py"],
                "bundle": result.get("bundle_sha256") == EXPECTED[RECORDER / "xv_replay_frames.json"],
                "full_local_plan": result.get("duration_s") == 120 and result.get("target_frames_s") == 3000
                    and result.get("frames_required") == 360000 and result.get("short_control_only") is False,
                "transport_exclusion": result.get("transport_observer_exercised") is False,
                "exit_matches_result": (action["exit_code"] == 0 and result.get("pipeline_pass") is True
                    and result.get("problems") == []) or (action["exit_code"] == 1
                    and result.get("pipeline_pass") is False and bool(result.get("problems"))),
            }
            row["protocol_errors"] = [name for name, passed in checks.items() if not passed]
            if row["protocol_errors"]:
                raise ValueError("measurement protocol/identity mismatch")
            row["classification"] = "PASS_LOCAL_SCOPED" if result["pipeline_pass"] else "RED_RETAINED"
        except BaseException as exc:
            row["exception"] = type(exc).__name__ + ": " + str(exc)
            row["classification"] = "FAILED_OR_INCOMPLETE"
        finally:
            try:
                row["cleanup"] = self.cleanup(arm)
            except BaseException as exc:
                row["cleanup"] = {"confirmed_absent": False,
                    "unknown": type(exc).__name__ + ": " + str(exc)}
            self.persist()
        return row

    def run(self, execute):
        baseline = None
        try:
            baseline = snapshot()
            self.receipt["before"] = baseline
            validate_snapshot(baseline)
            self.receipt["plan"] = [{"arm": arm, "argv": self.argv(arm)} for arm in ("baseline", "observed")]
            if not execute:
                self.receipt["status"] = "PREPARED_NOT_EXECUTED"
                return 0
            self.receipt["status"] = "EXECUTING_LOCAL_AB"
            self.persist()
            self.local_socket()
            self.receipt["plan"] = [{"arm": arm, "argv": self.argv(arm)} for arm in ("baseline", "observed")]
            image = self.command(["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"],
                                  COMMAND_TIMEOUT_S, "local-pinned-image-inspect")
            if not self.command_complete(image) or image["exit_code"] != 0:
                raise RuntimeError("pinned local image unavailable; no pull/install attempted")
            self.receipt["local_image_id"] = image["stdout"]["text"].strip()
            for arm in ("baseline", "observed"):
                current = snapshot()
                validate_snapshot(current)
                if current != baseline:
                    raise RuntimeError("inputs/canonical/vendor changed before " + arm)
                row = self.measurement(arm)
                row["after"] = snapshot()
                row["inputs_canonical_vendor_unchanged"] = row["after"] == baseline
                self.persist()
                if (row["classification"] == "FAILED_OR_INCOMPLETE"
                        or not row["cleanup"]["confirmed_absent"]
                        or not row["inputs_canonical_vendor_unchanged"]):
                    raise RuntimeError("incomplete arm, unproven cleanup or input drift; second arm aborted")
                # A complete JSON RED is retained and B still runs ONCE; no automatic retry.
            a, b = [row["result"] for row in self.receipt["measurements"]]
            equality = {key: a.get(key) == b.get(key) for key in
                        ("semantic_top_sha256", "audited_top_calls", "expected_top_calls", "recorded_symbols")}
            self.receipt["AB_semantic_comparison"] = equality
            passed = all(equality.values()) and all(row["result"]["pipeline_pass"] for row in self.receipt["measurements"])
            self.receipt["status"] = "PASS_LOCAL_SCOPED_AB" if passed else "RED_LOCAL_SCOPED_AB_RETAINED"
            self.receipt["statistical_overhead_guarantee"] = False
            return 0 if passed else 1
        except BaseException as exc:
            self.receipt["exception"] = type(exc).__name__ + ": " + str(exc)
            self.receipt["status"] = "FAILED_OR_INCOMPLETE_RETAINED"
            return 1
        finally:
            try:
                self.receipt["after"] = snapshot()
                self.receipt["inputs_canonical_vendor_unchanged"] = baseline is not None and self.receipt["after"] == baseline
            except BaseException as exc:
                self.receipt["final_snapshot_error"] = type(exc).__name__ + ": " + str(exc)
                self.receipt["inputs_canonical_vendor_unchanged"] = False
            if not self.receipt["inputs_canonical_vendor_unchanged"]:
                self.receipt["status"] = "FAILED_OR_INCOMPLETE_RETAINED"
            self.receipt["finished_utc"] = utc()
            self.receipt["attempted_measurements"] = len(self.receipt["measurements"])
            self.receipt["completed_measurements"] = sum(
                row.get("classification") in {"PASS_LOCAL_SCOPED", "RED_RETAINED"}
                for row in self.receipt["measurements"])
            self.persist()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="explicitly run the two reviewed LOCAL arms")
    args = parser.parse_args(argv)
    supervisor = Supervisor(args.execute)
    code = supervisor.run(args.execute)
    if not supervisor.receipt.get("inputs_canonical_vendor_unchanged"):
        code = 1
    print(json.dumps({"receipt": str(supervisor.output), "status": supervisor.receipt["status"],
                      "completed_measurements": supervisor.receipt["completed_measurements"],
                      "receipt_sha256": file_fact(supervisor.output).get("sha256"), "exit_code": code}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
