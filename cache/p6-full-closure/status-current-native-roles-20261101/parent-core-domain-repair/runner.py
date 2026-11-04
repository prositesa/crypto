"""ROOT-run only: two exact owned slots, two volumes, no foreign inspection."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

assert sys.dont_write_bytecode  # Before any frozen Gate/source module is loaded.
HERE = Path(__file__).resolve().parent


def load(path: Any, name: Any, pin: Any) -> Any:
    assert hashlib.sha256(path.read_bytes()).hexdigest() == pin
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def docker(*args: str) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(
        ["docker", *args],
        capture_output=True,
        check=False,
        timeout=30,
        encoding="utf-8",
        errors="strict",
    )
    assert len(done.stdout.encode("utf-8")) + len(done.stderr.encode("utf-8")) <= 262144
    return done


def success(*args: str) -> str:
    done = docker(*args)
    assert done.returncode == 0
    return done.stdout.strip()


def native_source(path: Any) -> Any:
    normalized = path.replace("\\", "/").rstrip("/")
    if re.match(r"^[A-Za-z]:/", normalized):
        drive, tail = normalized[0].lower(), normalized[2:]
        return {
            normalized.lower(),
            ("/run/desktop/mnt/host/" + drive + tail).lower(),
            ("/host_mnt/" + drive + tail).lower(),
        }
    return {normalized}


class Owned:
    def __init__(
        self, gate: Any, resource: Any, prepared: Any, output: Any, inspect_format: Any
    ) -> None:
        self.gate, self.resource, self.prepared, self.output = gate, resource, prepared, output
        self.inspect_format = inspect_format
        self.nonce = secrets.token_hex(12)
        self.label = "P6-STATUS-ROLES-" + self.nonce
        self.labels = {"trader.root-audit.owner": self.label, "trader.root-audit.nonce": self.nonce}
        self.volumes: dict[str, Any] = {}
        self.containers: dict[str, Any] = {}
        self.logs: list[Any] = []
        self.cleanup: dict[str, Any] = {"containers": {}, "volumes": {}}
        self.checkpoint()

    def checkpoint(self) -> None:
        rows = {
            role: {
                key: value
                for key, value in owned.items()
                if key in ("id", "slot", "initial_inspect")
            }
            for role, owned in self.containers.items()
        }
        value = {
            "owner": self.label,
            "nonce": self.nonce,
            "volumes": self.volumes,
            "containers": rows,
            "cleanup": self.cleanup,
            "foreign_touches": 0,
        }
        (self.output / "ownership.json").write_bytes(
            (json.dumps(value, indent=2) + "\n").encode("utf-8")
        )

    def volume(self, purpose: Any) -> Any:
        name = "trader-p6-status-" + purpose + "-" + self.nonce
        assert (
            success("volume", "ls", "--filter", "name=^" + name + "$", "--format", "{{.Name}}")
            == ""
        )
        args = ["volume", "create"]
        for key, value in self.labels.items():
            args += ["--label", key + "=" + value]
        assert success(*args, name) == name
        self.volumes[name] = None  # Exact returned fresh name remains owned on inspect failure.
        self.checkpoint()
        row = self.volume_info(name)
        self.volumes[name] = row
        self.checkpoint()
        return name

    def volume_info(self, name: Any) -> Any:
        fmt = (
            '{"name":{{json .Name}},"driver":{{json .Driver}},"scope":{{json .Scope}},'
            '"created":{{json .CreatedAt}},"labels":{{json .Labels}},"options":{{json .Options}},'
            '"mountpoint":{{json .Mountpoint}}}'
        )
        row = json.loads(success("volume", "inspect", "--format", fmt, name))
        return self.resource.volume_identity(row, name, self.labels)

    def inspect(self, role: Any, profile: Any = True, *, ownership_only: bool = False) -> Any:
        owned = self.containers[role]
        row = json.loads(success("inspect", "--format", self.inspect_format, owned["id"]))
        assert type(row) is dict
        assert row["id"] == owned["id"] and row["name"] == "/" + owned["slot"]
        assert row["owner"] == row["label"] == self.label and row["step"] == role
        assert row["image"] == self.prepared["image"] and type(row["running"]) is bool
        if ownership_only:
            return row
        row = self.resource.normalize_inspected_mount_metadata(row)
        mounts = {m["destination"]: m for m in row["mounts"]}
        assert len(mounts) == len(row["mounts"]) == 7 and set(mounts) == set(owned["mounts"])
        for destination, (kind, rw, source) in owned["mounts"].items():
            actual = mounts[destination]
            assert actual["type"] == kind and actual["rw"] is rw
            if kind == "volume":
                assert actual["name"] == source
                assert actual["source"] == self.volumes[source]["mountpoint"]
            else:
                assert actual["name"] == "" and actual["source"].replace(
                    "\\", "/"
                ).lower() in native_source(source)
        if profile:
            self.resource.resource_profile(row)
            assert row["pid_mode"] == "" and row["open_stdin"] is True and row["tty"] is False
            assert (
                row["cap_drop"] in (None, [])
                and row["cpu_quota"] == row["cpu_period"] == row["nano_cpus"] == 0
            )
            assert row["cpuset_cpus"] == "" and row["readonly_rootfs"] is False
            assert row["tmpfs"] == {} and set(row["configured_volumes"]) <= set(mounts)
        return row

    def start(self, role: Any, context: Any, installation: Any, deadline: Any) -> Any:
        gate = self.gate
        bound = self.prepared["bound"]
        projection = Path(self.prepared["projection"])
        expected = {
            "/src": ("bind", False, str(projection / "source")),
            "/root-clock-frozen-manifest.json": ("bind", False, str(projection / "manifest.json")),
            "/witness": ("bind", False, str(bound / "witness")),
            "/scratch": ("volume", True, context),
            "/run/trader-brain-context": ("volume", role == "core", context),
            "/installation-prepare": ("volume", True, installation),
            "/run/trader-brain-installed": ("volume", False, installation),
        }
        mounts = tuple(
            gate.Mount(target=target, source=source, kind=kind, readonly=not rw)
            for target, (kind, rw, source) in expected.items()
        )
        command = gate.inner_command(
            "run",
            rest=(
                gate.VENV_PYTHON,
                "-I",
                "-B",
                "/witness/container_driver.py",
                role,
                self.prepared["witness_pins"]["binding.json"],
            ),
        )
        command = (command[0], "-B", *command[1:])
        spec = gate.ContainerSpec(
            image=self.prepared["image"],
            command=command,
            user="0:0",
            mounts=mounts,
            labels=(
                (gate.LABEL_KEY, "1"),
                (gate.LABEL_KEY + ".label", self.label),
                (gate.LABEL_KEY + ".step", role),
                ("trader.root-audit.owner", self.label),
            ),
        )
        log = (self.output / (role + ".log")).open("xb")
        self.logs.append(log)
        while time.monotonic() < deadline:
            for index in range(6):
                assert time.monotonic() < deadline
                slot = "trader-linux-slot-" + str(index)
                args = gate.create_args(spec, slot)
                assert args.count("--rm") == 1
                args.remove("--rm")
                args.insert(2, "--interactive")
                made = docker(*args[1:])
                if made.returncode == 0:
                    cid = made.stdout.strip()
                    assert re.fullmatch(r"[0-9a-f]{64}", cid)
                    self.containers[role] = {
                        "id": cid,
                        "slot": slot,
                        "log": log,
                        "mounts": expected,
                    }
                    # Immediate start is the ONLY operation after receiving the CID.
                    process = subprocess.Popen(
                        ["docker", "start", "--attach", "--interactive", cid],
                        stdin=subprocess.PIPE,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                    self.containers[role]["process"] = process
                    self.checkpoint()
                    self.containers[role]["initial_inspect"] = self.inspect(role)
                    self.checkpoint()
                    return
                assert "already in use" in made.stderr
            time.sleep(min(10, max(0, deadline - time.monotonic())))
        log.close()
        raise RuntimeError("SAME_SIX_SLOTS_BUSY")

    def send(self, role: Any, command: Any, eof: Any = False) -> Any:
        pipe = self.containers[role]["process"].stdin
        assert pipe is not None and command in (b"R", b"F")
        pipe.write(command)
        pipe.flush()
        if eof:
            pipe.close()

    def send_domain(self, role: Any, frame: Any, codec: Any, reader_pin: Any) -> Any:
        """Send only the closed DATA frame measured by this owned Core process."""
        assert role in ("core", "sbox") and role in self.containers
        assert type(frame) is bytes and 4 < len(frame) <= 4100
        measured = [row for row in self.rows("core") if row["event"] == "driver.core-measurement"]
        assert len(measured) == 1
        row = measured[0]
        assert row["measurement_process_reaped"] is True and row["reader_sha256"] == reader_pin
        value = codec.decode(frame, reader_pin)
        assert value == row["data"] and codec.encode(value, reader_pin) == frame
        assert hashlib.sha256(frame).hexdigest() == row["frame_sha256"]
        assert self.inspect(role)["running"] is True
        process = self.containers[role]["process"]
        pipe = process.stdin
        assert process.poll() is None and pipe is not None and not pipe.closed
        assert pipe.write(frame) == len(frame)
        pipe.flush()

    def rows(self, role: Any) -> Any:
        path = self.output / (role + ".log")
        assert path.stat().st_size <= 4 * 1024**2
        result = []
        for raw in path.read_bytes().splitlines(keepends=True):
            if raw.startswith(b"{") and raw.endswith(b"\n"):
                value = json.loads(raw)
                assert type(value) is dict and type(value.get("event")) is str
                result.append(value)
        assert len(result) <= 32
        return result

    def wait_event(self, role: Any, name: Any, deadline: Any) -> Any:
        while time.monotonic() < deadline:
            matches = [row for row in self.rows(role) if row["event"] == name]
            if matches:
                assert len(matches) == 1
                return matches[0]
            assert self.containers[role]["process"].poll() is None
            time.sleep(0.05)
        raise RuntimeError("OWNED_PHASE_DEADLINE")

    def retire(self, role: Any) -> Any:
        owned = self.containers[role]
        if role in self.cleanup["containers"]:
            return
        row = self.inspect(
            role, profile=False, ownership_only=True
        )  # Exact ownership is required even after native RED.
        if row["running"]:
            signalled = docker("kill", "--signal", "TERM", owned["id"])
            if signalled.returncode != 0:
                assert not self.inspect(role, profile=False, ownership_only=True)["running"]
            try:
                owned["process"].wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.inspect(role, profile=False, ownership_only=True)
                success("kill", owned["id"])
                owned["process"].wait(timeout=15)
            row = self.inspect(role, profile=False, ownership_only=True)
        assert not row["running"] and row["state"] in ("created", "exited", "dead")
        if "process" in owned:
            owned["process"].wait(timeout=15)
        owned["log"].close()
        pipe = owned["process"].stdin if "process" in owned else None
        if pipe is not None:
            pipe.close()
        qualification_error = None
        try:
            qualified_row = self.inspect(role)
        except BaseException as error:
            qualification_error = type(error).__name__
        else:
            row = qualified_row
        # Qualification failure never prevents exact owned-CID removal.
        success("rm", owned["id"])
        absent = docker("inspect", owned["id"])
        assert absent.returncode == 1 and absent.stdout.strip() == "[]"
        assert (
            absent.stderr.strip().casefold() == ("error: no such object: " + owned["id"]).casefold()
        )
        self.cleanup["containers"][role] = {
            "id": owned["id"],
            "qualification_held": qualification_error is None,
            "qualification_error": qualification_error,
            "final_inspect": row,
            "attach_exit": owned["process"].returncode if "process" in owned else None,
            "removed": True,
        }

    def close(self) -> Any:
        errors = []
        for role in reversed(self.containers):
            try:
                self.retire(role)
            except BaseException as error:
                errors.append(type(error).__name__)
        for name, initial in self.volumes.items():
            try:
                actual = self.volume_info(name)
                assert initial is None or actual == initial
                success("volume", "rm", name)
                assert (
                    success(
                        "volume", "ls", "--filter", "name=^" + name + "$", "--format", "{{.Name}}"
                    )
                    == ""
                )
                self.cleanup["volumes"][name] = {"identity": actual, "removed": True}
            except BaseException as error:
                errors.append(type(error).__name__)
        for log in self.logs:
            log.close()
        self.cleanup["errors"] = errors
        self.checkpoint()
        return (
            not errors
            and len(self.cleanup["containers"]) == len(self.containers)
            and len(self.cleanup["volumes"]) == len(self.volumes)
        )


def main() -> Any:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before = {
        name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
        for name in ("runner.py", "judge.py", "prepare.py")
    }
    document = json.loads(args.prepared.read_text(encoding="utf-8"))
    assert set(document) == set(
        "format projection binding witness_pins host_pins image resource_sha256 projection_only native_executed source".split()
    )
    assert document["projection_only"] is True and document["native_executed"] is False
    assert document["format"] == "p6.status-roles.prepared.v1" and document["host_pins"] == before
    prepared = {**document, "bound": args.prepared.resolve().parent}
    prep = load(HERE / "prepare.py", "status_role_inputs", before["prepare.py"])
    assert (
        document["image"] == prep.IMAGE
        and document["resource_sha256"] == prep.REFS["owned_context_resource.py"]
    )
    value, manifest_pin, zip_pin = prep.validate(Path(document["projection"]))
    assert (manifest_pin, zip_pin) == (
        document["binding"]["manifest_sha256"],
        document["binding"]["archive_sha256"],
    )
    assert value["files"] == document["source"]
    assert all(
        prep.sha(prepared["bound"] / "witness" / name) == pin
        for name, pin in document["witness_pins"].items()
    )
    reference = prep.REFERENCE / "owned_context_resource.py"
    resource = load(reference, "status_role_resources", document["resource_sha256"])
    assert resource.IMAGE == document["image"]
    tree = ast.parse(reference.read_text(encoding="utf-8"))
    literal = next(
        n.value.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Constant)
        and isinstance(n.value.value, str)
        and any(isinstance(t, ast.Name) and t.id == "inspect_format" for t in n.targets)
    )
    inspect_format = literal[:-1] + (
        ',"pid_mode":{{json .HostConfig.PidMode}},"open_stdin":{{json .Config.OpenStdin}},'
        '"tty":{{json .Config.Tty}},"cap_drop":{{json .HostConfig.CapDrop}},"cpu_quota":{{json .HostConfig.CpuQuota}},'
        '"cpu_period":{{json .HostConfig.CpuPeriod}},"nano_cpus":{{json .HostConfig.NanoCpus}},"cpuset_cpus":{{json .HostConfig.CpusetCpus}}}'
    )
    gate = load(
        Path(document["projection"]) / "source/scripts/linux_gate.py",
        "status_role_gate",
        value["files"]["scripts/linux_gate.py"],
    )
    assert (
        gate.SLOT_COUNT,
        gate.SLOT_PREFIX,
        gate.SLOT_WAIT_S,
        gate.SLOT_POLL_S,
        gate.MEMORY_LIMIT,
    ) == (6, "trader-linux-slot-", 7200, 10, "4g")
    output = args.output.resolve()
    assert output.parent == HERE and re.fullmatch(
        r"P6-STATUS-ROLES-[A-Za-z0-9_-]{1,64}", output.name
    )
    assert args.prepared.resolve().parent.parent == HERE
    output.mkdir(exist_ok=False)
    image_before = success(
        "image",
        "inspect",
        document["image"],
        "--format",
        "{{json .Id}}|{{json .Architecture}}|{{json .Os}}",
    )
    assert image_before == '"' + document["image"] + '"|"amd64"|"linux"'
    owner = Owned(gate, resource, prepared, output, inspect_format)
    result: dict[str, Any] = {
        "qualified": False,
        "target_or_factory_acceptance": False,
        "error_class": None,
    }
    started = time.monotonic()
    try:
        context, installation = owner.volume("context"), owner.volume("installed")
        slot_deadline = started + 7200
        for role in ("core", "sbox"):
            owner.start(role, context, installation, slot_deadline)
            owner.wait_event(role, "driver.armed", slot_deadline)
        result["slot_wait_seconds"] = time.monotonic() - started
        native_deadline = time.monotonic() + 300
        judge = load(HERE / "judge.py", "status_role_judge", before["judge.py"])
        for role in ("core", "sbox"):
            armed = judge.armed(
                owner.rows(role),
                role,
                {**document["binding"], "witness_pins": document["witness_pins"]},
            )
            assert (
                armed["manifest_sha256"] == manifest_pin
                and armed["instrumentation"] == document["witness_pins"]
            )
        measured = judge.event(owner.rows("core"), "driver.core-measurement")
        codec = load(
            args.prepared.parent / "witness" / "core_domain_data.py",
            "fixture_domain_codec",
            document["witness_pins"]["core_domain_data.py"],
        )
        reader_pin = value["files"]["src/trader/sys/service/brain_installation.py"]
        domain_frame = codec.encode(measured["data"], reader_pin)
        assert measured["measurement_process_reaped"] is True
        assert measured["reader_sha256"] == reader_pin
        assert hashlib.sha256(domain_frame).hexdigest() == measured["frame_sha256"]
        owner.send("sbox", b"R")
        owner.send_domain("sbox", domain_frame, codec, reader_pin)
        receipt = owner.wait_event(
            "sbox", "fixture.prepared", min(native_deadline, time.monotonic() + 15)
        )
        domain_judge = load(
            args.prepared.parent / "witness" / "domain_judge.py",
            "fixture_domain_judge",
            document["witness_pins"]["domain_judge.py"],
        )
        judge.prepared(domain_judge.prepared_legacy(receipt, measured["data"], reader_pin))
        owner.wait_event("sbox", "fixture.prep-reaped", min(native_deadline, time.monotonic() + 15))
        a, b = (
            judge.event(owner.rows(role), "driver.armed")["mounts"] for role in ("core", "sbox")
        )
        for path in ("/scratch", "/installation-prepare"):
            assert (a[path]["device_number"], a[path]["inode"]) == (
                b[path]["device_number"],
                b[path]["inode"],
            )
        owner.send("core", b"R")
        owner.send_domain("core", domain_frame, codec, reader_pin)
        owner.wait_event("core", "core.ready", min(native_deadline, time.monotonic() + 15))
        owner.send("sbox", b"R", eof=True)
        quiescent = owner.wait_event(
            "sbox", "root.done", min(native_deadline, time.monotonic() + 15)
        )
        assert quiescent["mode"] == "sbox"
        assert quiescent["owned_children_reaped"] is True
        assert quiescent["owned_fds_closed"] is True
        # These frozen role markers follow both exact native child reaps.
        role_events = owner.rows("sbox")
        assert len([row for row in role_events if row.get("event") == "role.closed"]) == 2
        assert len([row for row in role_events if row.get("event") == "forbidden.done"]) == 1
        reaped = [row for row in role_events if row.get("event") == "role.reaped"]
        assert len(reaped) == 2 and {row["role"] for row in reaped} == {"sbox", "forbidden"}
        assert all(
            row["native_wait_status"] == 0
            and row["pidfd_closed"] is True
            and row["channel_closed"] is True
            for row in reaped
        )
        closed_pids = {
            row["identity"]["pid"] for row in role_events if row.get("event") == "role.closed"
        }
        assert {row["pid"] for row in reaped} == closed_pids
        # Core stop precedes slow Root source/instrumentation post-hashes.
        owner.send("core", b"F", eof=True)
        owner.containers["sbox"]["process"].wait(
            timeout=max(0.01, min(45, native_deadline - time.monotonic()))
        )
        owner.retire("sbox")
        owner.containers["core"]["process"].wait(
            timeout=max(0.01, min(45, native_deadline - time.monotonic()))
        )
        owner.retire("core")
        assert all(
            row["qualification_held"] is True
            and row["attach_exit"] == 0
            and row["final_inspect"]["exit_code"] == 0
            and row["final_inspect"]["oom"] is False
            for row in owner.cleanup["containers"].values()
        )
        result["gate_projection"] = {}
        for role in ("core", "sbox"):
            marker = gate.RESULT_MARKER.encode("utf-8")
            lines = [
                line[len(marker) :]
                for line in (output / (role + ".log")).read_bytes().splitlines()
                if line.startswith(marker)
            ]
            assert len(lines) == 1
            native = json.loads(lines[0])
            judge.closed(native, "started_utc machine python max_rss_kib steps")
            assert native["python"] == "3.14.8" and native["machine"] == "x86_64"
            assert set(native["steps"]) == {"snapshot", "install", "run"}
            assert all(
                type(step["exit"]) is int and step["exit"] == 0 for step in native["steps"].values()
            )
            snapshot = native["steps"]["snapshot"]
            assert type(snapshot["files"]) is int and snapshot["files"] == 2226
            assert type(snapshot["skipped"]) is int and snapshot["skipped"] == 0
            result["gate_projection"][role] = {
                "files": 2226,
                "skipped": 0,
                "three_steps_exit0": True,
                "python": native["python"],
                "machine": native["machine"],
            }
        checked_core, checked_sbox = domain_judge.project_and_verify(
            owner.rows("core"), owner.rows("sbox"), reader_pin
        )
        result["proof"] = judge.judge(
            checked_core,
            checked_sbox,
            {**document["binding"], "witness_pins": document["witness_pins"]},
        )
        result["qualified"] = True
    except BaseException as error:
        result["error_class"] = type(error).__name__
    finally:
        result["resource_cleanup"] = owner.close()
        result["owned_resources"] = owner.cleanup
        try:
            assert prep.validate(Path(document["projection"]))[1:] == (manifest_pin, zip_pin)
            assert all(prep.sha(HERE / name) == pin for name, pin in before.items())
            assert all(
                prep.sha(prepared["bound"] / "witness" / name) == pin
                for name, pin in document["witness_pins"].items()
            )
            assert (
                success(
                    "image",
                    "inspect",
                    document["image"],
                    "--format",
                    "{{json .Id}}|{{json .Architecture}}|{{json .Os}}",
                )
                == image_before
            )
            result["source_image_instrumentation_held"] = True
        except BaseException as error:
            result["source_image_instrumentation_held"] = False
            result["after_error_class"] = type(error).__name__
        result["qualified"] = (
            result["qualified"]
            and result["resource_cleanup"]
            and result["source_image_instrumentation_held"]
        )
        prep.save(output / "result.json", result)
    return 0 if result["qualified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
