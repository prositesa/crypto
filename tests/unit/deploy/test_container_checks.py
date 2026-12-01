# Standalone deploy tests retain the existing namespace convention.
# ruff: noqa: INP001
"""Offline adversarial control-runner tests; no Docker/service/credentials invoked."""

import ast
import base64
import copy
import gzip
import hashlib
import io
import json
import shlex
import stat
import subprocess
import tarfile
import threading
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from scripts import container_checks as checks
from scripts.deploy.build_image_context import PROVIDER_PREP_FILES, ROUTER_FILES

RUN = "1" * 16
SOURCE = "2" * 64
IMAGE = "sha256:" + "3" * 64


def fixture_key(raw: bytes) -> str:
    def encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

    return (
        "tvk1."
        + encode(raw)
        + "."
        + encode(hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4])
    )


KEYS = (fixture_key(bytes(range(32))), fixture_key(bytes(range(32, 64))))


def resource(kind: str, suffix: str, identity: str = "4" * 64) -> checks.Resource:
    return checks.Resource(kind, "cc-fixture-" + RUN + "-" + suffix, identity)


def inspection(item: checks.Resource) -> list[dict[str, object]]:
    labels = {checks.RUN_LABEL: RUN, checks.OWNER_LABEL: SOURCE}
    row: dict[str, object] = {"Id": item.identity, "Name": item.name, "Labels": labels}
    if item.kind == "container":
        row["Name"] = "/" + item.name
        row["Config"] = {"Labels": labels}
    else:
        row["Containers"] = {}
    return [row]


class FakeDocker(checks.Docker):
    def __init__(self, documents: Mapping[str, object]) -> None:
        super().__init__()
        self.documents = documents
        self.calls: list[tuple[str, ...]] = []

    def inspect(self, item: checks.Resource) -> object:
        return self.documents[item.name]

    def call(
        self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
    ) -> bytes:
        del payload, timeout
        self.calls.append(words)
        return b"removed"


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"complete": True},
        {"complete": True, "safe": 1},
        {"complete": "true", "safe": True},
        {"complete": True, "safe": True, "extra": True},
    ],
)
def test_unknown_or_spoofed_factsets_never_pass(data: object) -> None:
    result = checks.judge("C1", data, frozenset({"safe"}))
    assert result.outcome is checks.Outcome.UNQUALIFIED


def test_complete_false_and_observed_failure_are_distinct() -> None:
    assert (
        checks.judge("C1", {"complete": False, "safe": True}, frozenset({"safe"})).outcome
        is checks.Outcome.UNQUALIFIED
    )
    assert (
        checks.judge("C1", {"complete": True, "safe": False}, frozenset({"safe"})).outcome
        is checks.Outcome.FAIL
    )
    assert (
        checks.judge("C1", {"complete": True, "safe": True}, frozenset({"safe"})).outcome
        is checks.Outcome.PASS
    )


@pytest.mark.parametrize("payload", [b'{"x":1,"x":2}', b"not-json", b"\xff", b"NaN"])
def test_malformed_json_has_closed_non_echoing_error(payload: bytes) -> None:
    with pytest.raises(checks.ControlError, match="JSON_REFUSED") as caught:
        checks.strict_json(payload)
    assert payload.decode("ascii", errors="replace") not in str(caught.value)


def test_runtime_bootstrap_exception_is_narrow_and_duplicates_refused() -> None:
    env = ["PATH=/usr/bin", "TRADER_VAULT_KEY=" + KEYS[0], "TRADER_VAULT_KEY_NEXT=" + KEYS[1]]
    rows: list[dict[str, Any]] = [
        {"Image": IMAGE, "Config": {"Env": env}, "State": {"Running": True}}
    ]
    assert all(checks.runtime_metadata(rows, IMAGE, KEYS).values())
    env.append("OTHER=" + KEYS[0])
    assert checks.runtime_metadata(rows, IMAGE, KEYS)["other_env_clean"] is False
    env.pop()
    env.append("TRADER_VAULT_KEY=" + KEYS[0])
    with pytest.raises(checks.ControlError, match="RUNTIME_ENV_DUPLICATE"):
        checks.runtime_metadata(rows, IMAGE, KEYS)


@pytest.mark.parametrize(("field", "value"), [("Image", "wrong"), ("State", {"Running": "true"})])
def test_runtime_metadata_uses_native_types_and_exact_image(field: str, value: object) -> None:
    rows: list[dict[str, Any]] = [
        {
            "Image": IMAGE,
            "Config": {"Env": ["TRADER_VAULT_KEY=" + KEYS[0], "TRADER_VAULT_KEY_NEXT=" + KEYS[1]]},
            "State": {"Running": True},
        }
    ]
    rows[0][field] = value
    assert not all(checks.runtime_metadata(rows, IMAGE, KEYS).values())


@pytest.mark.parametrize("changed", ["run", "owner", "identity", "name", "labels", "shape"])
def test_cleanup_ownership_rejects_foreign_and_malformed_evidence(changed: str) -> None:
    item = resource("container", "server")
    rows: Any = inspection(item)
    if changed == "run":
        rows[0]["Config"]["Labels"][checks.RUN_LABEL] = "other"
    elif changed == "owner":
        rows[0]["Config"]["Labels"][checks.OWNER_LABEL] = "other"
    elif changed == "identity":
        rows[0]["Id"] = "5" * 64
    elif changed == "name":
        rows[0]["Name"] = "foreign"
    elif changed == "labels":
        rows[0]["Config"]["Labels"] = []
    else:
        rows = {}
    assert checks.owned(rows, item, RUN, SOURCE) is False
    docker = FakeDocker({item.name: rows})
    assert checks.cleanup(docker, [item], RUN, SOURCE) is False
    assert docker.calls == []


def test_cleanup_uses_exact_reverse_creation_order_and_refuses_occupied_network() -> None:
    net = resource("network", "net", "6" * 64)
    client, server = resource("container", "client"), resource("container", "server", "7" * 64)
    docs = {row.name: inspection(row) for row in (net, client, server)}
    docker = FakeDocker(docs)
    assert checks.cleanup(docker, [net, client, server], RUN, SOURCE) is True
    assert docker.calls == [
        ("container", "rm", "--force", "--volumes", server.name),
        ("container", "rm", "--force", "--volumes", client.name),
        ("network", "rm", net.name),
    ]
    docs[net.name][0]["Containers"] = {"foreign": {}}
    docker = FakeDocker(docs)
    assert checks.cleanup(docker, [net], RUN, SOURCE) is False
    assert docker.calls == []


@pytest.mark.parametrize("name", ["--all", "foreign", "cc-fixture-" + RUN + "-other"])
def test_resource_names_cannot_be_docker_options_or_broad_cleanup_targets(name: str) -> None:
    with pytest.raises(checks.ControlError, match="RESOURCE_IDENTITY"):
        checks.Resource("container", name, "a" * 64)


def test_docker_error_receipts_never_persist_stdout_stderr_or_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = KEYS[0].encode()

    def denied(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess((), 7, raw, raw)

    monkeypatch.setattr(subprocess, "run", denied)
    docker = checks.Docker()
    try:
        with pytest.raises(checks.ControlError, match="DOCKER_COMMAND_REFUSED") as caught:
            docker.call(("synthetic", KEYS[0]))
        encoded = json.dumps(docker.receipts)
        assert KEYS[0] not in encoded
        assert KEYS[0] not in str(caught.value)
        assert docker.receipts == [{"exit": 7, "stderr_sha256": checks.digest(raw)}]
    finally:
        docker.timer.cancel()


def pinned_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(checks, "ROOT", tmp_path / "source")
    files = {}
    for name in checks.SOURCE_FILES:
        path = checks.ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic source\n", encoding="utf-8")
        files[name] = checks.digest(path.read_bytes())
    logs = tmp_path / "artifacts/build.log"
    logs.parent.mkdir()
    logs.write_text("synthetic build\n", encoding="utf-8")
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "v": 1,
                "image_id": IMAGE,
                "files": files,
                "artifacts": [
                    {
                        "path": "artifacts/build.log",
                        "sha256": checks.digest(logs.read_bytes()),
                        "kind": "BUILD_LOG",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_manifest_detects_changed_source_and_changed_build_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = pinned_manifest(tmp_path, monkeypatch)
    files, artifacts = checks.manifest(path, IMAGE)
    # The original 29 IMAGE inputs plus both canonical pure provider policies.
    assert len(files) == 31
    assert artifacts[0][2] == "BUILD_LOG"
    artifacts[0][0].write_text("changed", encoding="utf-8")
    with pytest.raises(checks.ControlError, match="ARTIFACT_CHANGED"):
        checks.manifest(path, IMAGE)
    artifacts[0][0].write_text("synthetic build\n", encoding="utf-8")
    (checks.ROOT / checks.SOURCE_FILES[0]).write_text("changed", encoding="utf-8")
    with pytest.raises(checks.ControlError, match="SOURCE_CHANGED"):
        checks.manifest(path, IMAGE)


@pytest.mark.parametrize(
    "name",
    [
        "/unowned/artifact",
        "../artifacts/x",
        "artifacts/../x",
        "artifacts\\x",
        "artifacts//x",
        "artifacts/./x",
        "artifacts/missing",
    ],
)
def test_artifact_paths_cannot_escape_or_alias(tmp_path: Path, name: str) -> None:
    with pytest.raises(checks.ControlError, match="ARTIFACT_"):
        checks.safe_relative(tmp_path, name)


def test_manifest_link_and_hardlink_refusal(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    actual = artifacts / "actual"
    actual.write_text("fixture", encoding="utf-8")
    link = artifacts / "linked"
    link.symlink_to(actual)
    with pytest.raises(checks.ControlError, match="ARTIFACT_LINK"):
        checks.safe_relative(tmp_path, "artifacts/linked")
    link.unlink()
    link.hardlink_to(actual)
    with pytest.raises(checks.ControlError, match="ARTIFACT_LINK"):
        checks.safe_relative(tmp_path, "artifacts/linked")


def archive_fixture(path: Path, payload: bytes) -> str:
    layer_buffer = io.BytesIO()
    with tarfile.open(fileobj=layer_buffer, mode="w") as layer:
        item = tarfile.TarInfo("fixture")
        item.size = len(payload)
        layer.addfile(item, io.BytesIO(payload))
    config = json.dumps(
        {
            "rootfs": {
                "type": "layers",
                "diff_ids": ["sha256:" + checks.digest(layer_buffer.getvalue())],
            }
        }
    ).encode()
    manifest = json.dumps([{"Config": "config.json", "Layers": ["layer.tar"]}]).encode()
    with tarfile.open(path, "w") as archive:
        for name, data in (
            ("config.json", config),
            ("manifest.json", manifest),
            ("layer.tar", layer_buffer.getvalue()),
        ):
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    return "sha256:" + checks.digest(config)


@pytest.mark.parametrize(
    "leak",
    [
        b"clean",
        KEYS[0].encode(),
        KEYS[0].encode().hex().encode(),
        base64.b64encode(KEYS[0].encode()),
    ],
)
def test_layer_scan_detects_encoded_master_forms_without_extracting(
    tmp_path: Path,
    leak: bytes,
) -> None:
    path = tmp_path / "image.tar"
    image = archive_fixture(path, leak)
    observed = checks.scan_image_archive(path, image, checks.variants(KEYS))
    assert observed == {"complete": True, "config_bound": True, "no_key_in_image": leak == b"clean"}
    assert not (tmp_path / "fixture").exists()


def test_archive_config_digest_must_match_selected_image(tmp_path: Path) -> None:
    path = tmp_path / "image.tar"
    archive_fixture(path, b"clean")
    with pytest.raises(checks.ControlError, match="IMAGE_CONFIG_BINDING"):
        checks.scan_image_archive(path, IMAGE, checks.variants(KEYS))


def test_scan_handles_cross_chunk_secret_and_expired_budget() -> None:
    needle = KEYS[0].encode()
    buffer = io.BytesIO(b"x" * (1024 * 1024 - 4) + needle + b"tail")
    clean, count = checks.scan_stream(buffer, (needle,), threading.Event())
    assert clean is False
    assert count == 1024 * 1024 - 4 + len(needle) + 4
    expired = threading.Event()
    expired.set()
    with pytest.raises(checks.ControlError, match="SCAN_LIMIT"):
        checks.scan_stream(io.BytesIO(b"fixture"), (needle,), expired)


def report_fixture() -> dict[str, Any]:
    return {
        "v": 1,
        "scope": "C1_C3_C4_AFFECTED_IMAGE",
        "outcome": "PASS",
        "image_id": IMAGE,
        "source_manifest_sha256": SOURCE,
        "source_pins": dict.fromkeys(checks.SOURCE_FILES, SOURCE),
        "cases": [
            {"name": name, "outcome": "PASS", "facts": dict.fromkeys(fields, True)}
            for name, fields in sorted(checks.CASE_FIELDS.items())
        ],
        "not_measured": checks.NOT_MEASURED.copy(),
        "original_global_C3_satisfied": False,
        "phase_complete": False,
        "command_receipts": [],
        "failure": None,
        "resources": [],
    }


def test_report_schema_accepts_only_complete_scoped_claims() -> None:
    report = report_fixture()
    assert set(checks.CASE_FIELDS) == checks.REQUESTED
    assert checks.validate_report(report) == report
    report["cases"][0]["outcome"] = "UNQUALIFIED"
    report["outcome"] = "UNQUALIFIED"
    assert checks.validate_report(report) == report


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "duplicate",
        "unknown",
        "type",
        "empty_pass",
        "false_pass",
        "aggregate",
        "phase",
        "old_c3",
        "raw_receipt",
        "raw_failure",
    ],
)
def test_forged_reports_and_payload_smuggling_are_rejected(change: str) -> None:
    report = report_fixture()
    if change == "missing":
        report["cases"].pop()
    elif change == "duplicate":
        report["cases"][1] = copy.deepcopy(report["cases"][0])
    elif change == "unknown":
        report["cases"][0]["facts"][KEYS[0]] = True
    elif change == "type":
        report["cases"][0]["facts"][next(iter(report["cases"][0]["facts"]))] = 1
    elif change == "empty_pass":
        report["cases"][0]["facts"] = {}
    elif change == "false_pass":
        report["cases"][0]["facts"][next(iter(report["cases"][0]["facts"]))] = False
    elif change == "aggregate":
        report["outcome"] = "FAIL"
    elif change == "phase":
        report["phase_complete"] = True
    elif change == "old_c3":
        report["original_global_C3_satisfied"] = True
    elif change == "raw_failure":
        report["failure"] = KEYS[0]
    else:
        report["command_receipts"] = [{"exit": 0, "stderr_sha256": SOURCE, "raw": KEYS[0]}]
    with pytest.raises(checks.ControlError, match="REPORT_") as caught:
        checks.validate_report(report)
    assert KEYS[0] not in str(caught.value)


@pytest.mark.parametrize(
    ("exit_code", "expected"),
    [
        (78, checks.Outcome.FAIL),
        (None, checks.Outcome.UNQUALIFIED),
        (127, checks.Outcome.UNQUALIFIED),
    ],
)
def test_liveness_refusal_never_disappears_behind_other_control_passes(
    exit_code: int | None,
    expected: checks.Outcome,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(checks, "pause", lambda: None)

    class HealthDocker(checks.Docker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del words, payload, timeout
            self.last_exit = exit_code
            raise checks.ControlError("DOCKER_COMMAND_REFUSED")

    docker = HealthDocker()
    try:
        assert checks.health(docker, resource("container", "server")).outcome is expected
    finally:
        docker.timer.cancel()


def test_embedded_probes_parse_and_lower_uid_program_has_no_master_input() -> None:
    for program in (checks.ROOT_PROBE, checks.SSH_PROBE, checks.GROUP_PROBE, checks.CORE_PROBE):
        ast.parse(program)
    assert "TRADER_VAULT_KEY" not in checks.SSH_PROBE
    assert "fingerprints" in checks.SSH_PROBE
    assert "os.getgroups()" in checks.GROUP_PROBE
    assert "NoNewPrivs" in checks.GROUP_PROBE


def test_core_probe_drives_the_baked_watchdog_probe_on_a_receiver_shaped_stub() -> None:
    program = checks.CORE_PROBE
    # The baked supervisor's own probe and kernel, never a re-implemented argv.
    assert "image.watchdog_poll(k,image.ActiveRelease(release,0))==5" in program
    assert "k=image.load_kernel()" in program
    # Receiver layout: deploy:coresock 0750 directories and interpreter.
    assert program.count("os.chown(") == 2
    assert "image.DEPLOY_UID,image.CORESOCK_GID" in program
    assert program.count("0o750") == 4
    # Control: the same Core identity with cleared groups must be refused by the directory.
    assert "k.ServiceSpec('core',(str(stub),),release)" in program
    assert "returncode!=0" in program
    # L10 activation stays HELD: no symlink, no `current`, no key material, no bytecode.
    for absent in ("symlink", "CURRENT", "'current'", "VAULT_KEY", "/proc/1"):
        assert absent not in program
    assert "sys.dont_write_bytecode=True" in program
    assert "not os.path.lexists(release)" in program
    assert checks.CASE_FIELDS["L9_CORE_PROBE"] == checks.CORE_FACTS
    assert "L9_CORE_PROBE" in checks.REQUESTED


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (b'{"complete":true,"core_probe_delivered":true,"outsider_denied":true}', "PASS"),
        (b'{"complete":true,"core_probe_delivered":false,"outsider_denied":true}', "FAIL"),
        (b'{"complete":true,"core_probe_delivered":true,"outsider_denied":false}', "FAIL"),
        (b'{"complete":false,"core_probe_delivered":true,"outsider_denied":true}', "UNQUALIFIED"),
        (b'{"complete":false}', "UNQUALIFIED"),
        (b'{"complete":true,"core_probe_delivered":true}', "UNQUALIFIED"),
    ],
)
def test_core_probe_case_is_judged_from_the_root_program_reply(reply: bytes, expected: str) -> None:
    sent: list[tuple[tuple[str, ...], bytes | None]] = []

    class ProbeDocker(checks.Docker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del timeout
            sent.append((words, payload))
            return reply

    docker = ProbeDocker()
    try:
        session = checks.RunState(
            docker, IMAGE, [], RUN, SOURCE, "cc-fixture-" + RUN, KEYS, (), {}, ()
        )
        cases: dict[str, checks.Case] = {}
        checks._core_probe(session, resource("container", "server"), cases)
    finally:
        docker.timer.cancel()
    assert cases["L9_CORE_PROBE"].outcome.value == expected
    [(words, payload)] = sent
    assert words[:5] == ("exec", "-i", "--user", "0", "cc-fixture-" + RUN + "-server")
    assert words[-1] == checks.CORE_PROBE
    assert payload == b'{"name":"0.0.0+cc' + RUN.encode() + b'"}'
    assert KEYS[0].encode() not in payload


@pytest.mark.parametrize(
    "mutation",
    ["internal", "foreign", "network", "bind", "privileged", "caps", "published", "image"],
)
def test_namespace_profile_refuses_widened_or_foreign_resources(mutation: str) -> None:
    net = resource("network", "net", "6" * 64)
    client, server = resource("container", "client"), resource("container", "server", "7" * 64)
    docs: dict[str, Any] = {row.name: inspection(row) for row in (net, client, server)}
    docs[net.name][0].update(
        {
            "Internal": True,
            "Driver": "bridge",
            "Containers": {client.identity: {}, server.identity: {}},
        }
    )
    for item in (client, server):
        docs[item.name][0].update(
            {
                "Image": IMAGE,
                "Mounts": [{"Type": "volume"}],
                "HostConfig": {
                    "Privileged": False,
                    "Binds": None,
                    "CapAdd": None,
                    "PortBindings": {},
                    "PublishAllPorts": False,
                },
                "NetworkSettings": {"Networks": {net.name: {"NetworkID": net.identity}}},
            }
        )
    if mutation == "internal":
        docs[net.name][0]["Internal"] = False
    elif mutation == "foreign":
        docs[net.name][0]["Containers"]["foreign"] = {}
    elif mutation == "network":
        docs[server.name][0]["NetworkSettings"]["Networks"]["outside"] = {}
    elif mutation == "bind":
        docs[server.name][0]["HostConfig"]["Binds"] = ["/real/home:/home"]
    elif mutation == "privileged":
        docs[server.name][0]["HostConfig"]["Privileged"] = True
    elif mutation == "caps":
        docs[server.name][0]["HostConfig"]["CapAdd"] = ["SYS_ADMIN"]
    elif mutation == "published":
        docs[server.name][0]["HostConfig"]["PortBindings"] = {"22/tcp": []}
    else:
        docs[server.name][0]["Image"] = "other"
    docker = FakeDocker(docs)
    try:
        assert checks.isolation(docker, net, (client, server), IMAGE).outcome is checks.Outcome.FAIL
    finally:
        docker.timer.cancel()


@pytest.mark.parametrize(
    ("endpoint", "allowed"),
    [
        ("unix:///var/run/docker.sock", True),
        ("npipe:////./pipe/dockerDesktopLinuxEngine", True),
        ("tcp://127.0.0.1:2375", False),
        ("ssh://user@remote", False),
        ("npipe:////remote/pipe/docker", False),
        ("unix://relative", False),
    ],
)
def test_control_context_is_local_ipc_only(endpoint: str, *, allowed: bool) -> None:
    class ContextDocker(checks.Docker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del words, payload, timeout
            return json.dumps([{"Endpoints": {"docker": {"Host": endpoint}}}]).encode()

    docker = ContextDocker()
    try:
        if allowed:
            checks.local_context(docker)
        else:
            with pytest.raises(checks.ControlError, match="REMOTE_DOCKER_REFUSED"):
                checks.local_context(docker)
    finally:
        docker.timer.cancel()


@pytest.mark.parametrize(("kind", "suffix"), [("network", "net"), ("container", "server")])
def test_create_uses_kind_specific_cli_and_immediately_owns_exact_identity(
    kind: str, suffix: str
) -> None:
    item = resource(kind, suffix)

    class CreateDocker(FakeDocker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del payload, timeout
            self.calls.append(words)
            if words[1] == "ls":
                return b""
            if words[1] == "create":
                return item.identity.encode()
            raise AssertionError("unexpected test command")

    docker = CreateDocker({item.name: inspection(item)})
    resources: list[checks.Resource] = []
    try:
        assert checks.create_owned(docker, resources, kind, item.name, (), RUN, SOURCE) == item
        assert resources == [item]
        command = docker.calls[-1]
        if kind == "network":
            assert "--name" not in command
            assert command[-1] == item.name
        else:
            assert command[:4] == ("container", "create", "--name", item.name)
    finally:
        docker.timer.cancel()


def test_layer_tampering_cannot_keep_selected_image_config_identity(tmp_path: Path) -> None:
    path = tmp_path / "image.tar"
    image = archive_fixture(path, b"original")
    with tarfile.open(path, "r") as archive:
        entries = []
        for entry in archive:
            if entry.isfile():
                content = archive.extractfile(entry)
                assert content is not None
                entries.append((entry.name, content.read()))
    with tarfile.open(path, "w") as archive:
        for name, data in entries:
            payload = data.replace(b"original", b"modified") if name == "layer.tar" else data
            entry = tarfile.TarInfo(name)
            entry.size = len(payload)
            archive.addfile(entry, io.BytesIO(payload))
    with pytest.raises(checks.ControlError, match="LAYER_DIGEST_MISMATCH"):
        checks.scan_image_archive(path, image, checks.variants(KEYS))


def metadata_archive_fixture(path: Path, metadata: str) -> str:
    """Bind a small valid layer whose only canary is in tar metadata."""
    layer_buffer = io.BytesIO()
    innocent = b"innocent regular content\n"
    with tarfile.open(fileobj=layer_buffer, mode="w", format=tarfile.PAX_FORMAT) as layer:
        item = tarfile.TarInfo("fixture")
        item.size = len(innocent)
        layer.addfile(item, io.BytesIO(innocent))
        item = tarfile.TarInfo("metadata")
        if metadata == "symlink":
            item.type = tarfile.SYMTYPE
            item.linkname = KEYS[0]
            layer.addfile(item)
        else:
            assert metadata == "pax"
            item.pax_headers = {"SCHILY.xattr.user.fixture": KEYS[0]}
            item.size = len(innocent)
            layer.addfile(item, io.BytesIO(innocent))
    layer_bytes = layer_buffer.getvalue()
    assert KEYS[0].encode() in layer_bytes
    config = json.dumps(
        {"rootfs": {"type": "layers", "diff_ids": ["sha256:" + checks.digest(layer_bytes)]}}
    ).encode()
    manifest = json.dumps([{"Config": "config.json", "Layers": ["layer.tar"]}]).encode()
    with tarfile.open(path, "w") as archive:
        for name, data in (
            ("config.json", config),
            ("manifest.json", manifest),
            ("layer.tar", layer_bytes),
        ):
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    return "sha256:" + checks.digest(config)


@pytest.mark.parametrize("metadata", ["symlink", "pax"])
def test_valid_diff_id_cannot_hide_canary_in_layer_metadata(tmp_path: Path, metadata: str) -> None:
    path = tmp_path / "image.tar"
    image = metadata_archive_fixture(path, metadata)
    observed = checks.scan_image_archive(path, image, checks.variants(KEYS))
    assert observed["config_bound"] is True
    assert observed["complete"] is True
    assert observed["no_key_in_image"] is False
    assert not (tmp_path / "fixture").exists()
    assert not (tmp_path / "metadata").exists()


def test_log_tail_cannot_certify_complete_clean_history() -> None:
    server = resource("container", "server")
    # Only 30KiB of synthetic logs; the leak precedes the last 10000 records.
    lines = (KEYS[0].encode() + b"\n",) + (b"ok\n",) * 10001
    full_history = b"".join(lines)
    needles = checks.variants(KEYS)
    assert len(full_history) < 32 * 1024
    assert checks.contains(full_history, needles) is True
    assert checks.contains(b"".join(lines[-10000:]), needles) is False

    class LogDocker(FakeDocker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del payload, timeout
            assert words[:2] == ("container", "logs")
            assert words[-1] == server.name
            self.calls.append(words)
            self.last_exit = 0
            self.last_stderr = b"innocent stderr\n"
            if "--tail" in words:
                count = int(words[words.index("--tail") + 1])
                assert 0 < count <= len(lines)
                return b"".join(lines[-count:])
            return full_history

    docker = LogDocker({})
    prior = checks.Case(
        "C3_DATA",
        checks.Outcome.UNQUALIFIED,
        {"data_complete": True, "keys_match": True, "no_key_on_data": True, "logs_clean": False},
    )
    cases = {"C3_DATA": prior}
    session = checks.RunState(
        docker=docker,
        image=IMAGE,
        resources=[server],
        run_id=RUN,
        source_hash=SOURCE,
        prefix="cc-fixture-" + RUN,
        keys=KEYS,
        needles=needles,
        source_pins={},
        artifacts=(),
    )
    try:
        checks._logs(session, server, cases)
        assert docker.calls
        assert cases["C3_DATA"].outcome is not checks.Outcome.PASS
        assert cases["C3_DATA"].facts.get("logs_clean", False) is False
    finally:
        docker.timer.cancel()


def isolation_fixture() -> tuple[
    checks.Resource, tuple[checks.Resource, checks.Resource], dict[str, Any]
]:
    net = resource("network", "net", "6" * 64)
    client, server = resource("container", "client"), resource("container", "server", "7" * 64)
    docs: dict[str, Any] = {row.name: inspection(row) for row in (net, client, server)}
    docs[net.name][0].update(
        {
            "Internal": True,
            "Driver": "bridge",
            "Containers": {client.identity: {}, server.identity: {}},
        }
    )
    for item in (client, server):
        docs[item.name][0].update(
            {
                "Image": IMAGE,
                "Mounts": [],
                "HostConfig": {
                    "Privileged": False,
                    "Binds": None,
                    "CapAdd": None,
                    "PortBindings": {},
                    "PublishAllPorts": False,
                },
                "NetworkSettings": {"Networks": {net.name: {"NetworkID": net.identity}}},
            }
        )
    return net, (client, server), docs


@pytest.mark.parametrize("field", ["Binds", "PortBindings", "PublishAllPorts", "CapAdd"])
def test_missing_host_config_negative_is_not_observed_isolation(field: str) -> None:
    net, peers, docs = isolation_fixture()
    docker = FakeDocker(docs)
    try:
        assert checks.isolation(docker, net, peers, IMAGE).outcome is checks.Outcome.PASS
        del docs[peers[1].name][0]["HostConfig"][field]
        observed = checks.isolation(docker, net, peers, IMAGE)
        assert observed.outcome is not checks.Outcome.PASS
        assert observed.facts.get("containers_isolated", False) is False
    finally:
        docker.timer.cancel()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Binds", False),
        ("Binds", 0),
        ("Binds", ""),
        ("Binds", {}),
        ("PortBindings", False),
        ("PortBindings", 0),
        ("PortBindings", ""),
        ("PortBindings", []),
        ("PublishAllPorts", None),
        ("PublishAllPorts", 0),
        ("PublishAllPorts", ""),
        ("PublishAllPorts", []),
        ("PublishAllPorts", {}),
        ("CapAdd", False),
        ("CapAdd", 0),
        ("CapAdd", ""),
        ("CapAdd", {}),
    ],
)
def test_falsy_wrong_host_config_types_cannot_attest_isolation(field: str, value: object) -> None:
    net, peers, docs = isolation_fixture()
    docker = FakeDocker(docs)
    try:
        assert checks.isolation(docker, net, peers, IMAGE).outcome is checks.Outcome.PASS
        docs[peers[1].name][0]["HostConfig"][field] = value
        observed = checks.isolation(docker, net, peers, IMAGE)
        assert observed.outcome is not checks.Outcome.PASS
        assert observed.facts.get("containers_isolated", False) is False
    finally:
        docker.timer.cancel()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Binds", None),
        ("Binds", []),
        ("PortBindings", None),
        ("PortBindings", {}),
        ("PublishAllPorts", False),
        ("CapAdd", None),
        ("CapAdd", []),
    ],
)
def test_native_empty_host_config_facts_remain_distinct_from_missing(
    field: str, value: object
) -> None:
    net, peers, docs = isolation_fixture()
    docs[peers[1].name][0]["HostConfig"][field] = value
    docker = FakeDocker(docs)
    try:
        assert checks.isolation(docker, net, peers, IMAGE).outcome is checks.Outcome.PASS
    finally:
        docker.timer.cancel()


# OCI fixtures model the observed Docker-save index -> ARM manifest -> config chain.
OCI_INDEX = "application/vnd.oci.image.index.v1+json"
OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
OCI_CONFIG = "application/vnd.oci.image.config.v1+json"
OCI_GZIP = "application/vnd.oci.image.layer.v1.tar+gzip"
OCI_ATTESTATION = "application/vnd.docker.attestation.manifest.v1+json"


def oci_blob(blobs: dict[str, bytes], data: bytes, media: str) -> dict[str, Any]:
    identity = "sha256:" + checks.digest(data)
    blobs["blobs/sha256/" + identity.removeprefix("sha256:")] = data
    return {"mediaType": media, "digest": identity, "size": len(data)}


def oci_document(blobs: dict[str, bytes], value: object, media: str) -> dict[str, Any]:
    return oci_blob(blobs, json.dumps(value, separators=(",", ":")).encode(), media)


def oci_runtime_fixture(
    blobs: dict[str, bytes], leak: str, mutation: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], bytes]:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as layer:
        content = b"innocent layer payload"
        item = tarfile.TarInfo("fixture")
        item.size = len(content)
        layer.addfile(item, io.BytesIO(content))
    raw_layer = raw.getvalue()
    compressed = io.BytesIO()
    with gzip.GzipFile(
        fileobj=compressed, mode="wb", filename=KEYS[0] if leak == "gzip_header" else "", mtime=0
    ) as encoder:
        encoder.write(raw_layer)
    layer_descriptor = oci_blob(blobs, compressed.getvalue(), OCI_GZIP)
    if mutation == "layer_size":
        layer_descriptor["size"] += 1
    elif mutation == "layer_digest":
        layer_descriptor["digest"] = "sha256:" + "4" * 64
    config_descriptor = oci_document(
        blobs,
        {
            "architecture": "arm64",
            "os": "linux",
            "rootfs": {
                "type": "layers",
                "diff_ids": [
                    "sha256:" + ("0" * 64 if mutation == "diff_id" else checks.digest(raw_layer))
                ],
            },
        },
        OCI_CONFIG,
    )
    if mutation == "config_size":
        config_descriptor["size"] += 1
    runtime = oci_document(
        blobs,
        {
            "schemaVersion": 2,
            "mediaType": OCI_MANIFEST,
            "config": config_descriptor,
            "layers": [layer_descriptor],
        },
        OCI_MANIFEST,
    )
    runtime["platform"] = {"architecture": "arm64", "os": "linux"}
    if mutation == "platform":
        runtime["platform"]["architecture"] = "amd64"
    return runtime, config_descriptor, layer_descriptor, raw_layer


def oci_index_fixture(
    blobs: dict[str, bytes], runtime: dict[str, Any], leak: str, mutation: str
) -> dict[str, Any]:
    statement: dict[str, Any] = {
        "_type": "https://in-toto.io/Statement/v1",
        "predicateType": "https://slsa.dev/provenance/v1",
        "subject": [
            {
                "name": "synthetic image",
                "digest": {"sha256": runtime["digest"].removeprefix("sha256:")},
            }
        ],
        "predicate": {"fixture": KEYS[0] if leak == "attestation" else "innocent provenance"},
    }
    if mutation == "statement_subject":
        statement["subject"][0]["digest"]["sha256"] = "5" * 64
    statement_descriptor = oci_document(blobs, statement, "application/vnd.in-toto+json")
    statement_descriptor["annotations"] = {
        "in-toto.io/predicate-type": "https://slsa.dev/provenance/v1"
    }
    if mutation == "unknown_attestation":
        statement_descriptor["mediaType"] = "application/x-unknown"
    empty_descriptor = oci_blob(blobs, b"{}", "application/vnd.oci.empty.v1+json")
    empty_descriptor["data"] = "e30="
    subject = {k: runtime[k] for k in ("mediaType", "digest", "size")}
    if mutation == "attestation_subject":
        subject["digest"] = "sha256:" + "6" * 64
    attestation = oci_document(
        blobs,
        {
            "schemaVersion": 2,
            "mediaType": OCI_MANIFEST,
            "artifactType": OCI_ATTESTATION,
            "config": empty_descriptor,
            "layers": [statement_descriptor],
            "subject": subject,
        },
        OCI_MANIFEST,
    )
    attestation["platform"] = {"architecture": "unknown", "os": "unknown"}
    attestation["annotations"] = {
        "vnd.docker.reference.digest": runtime["digest"],
        "vnd.docker.reference.type": "attestation-manifest",
    }
    manifests = [runtime, attestation]
    if mutation == "duplicate_platform":
        manifests.append(copy.deepcopy(runtime))
    if mutation == "runtime_size":
        runtime["size"] += 1
    if mutation == "runtime_digest":
        runtime["digest"] = "sha256:" + "7" * 64
    index: dict[str, Any] = {"schemaVersion": 2, "mediaType": OCI_INDEX, "manifests": manifests}
    if leak == "index_annotation":
        index["annotations"] = {"fixture": KEYS[0]}
    return oci_document(blobs, index, OCI_INDEX)


def oci_archive_fixture(
    path: Path, *, root: str = "index", leak: str = "none", mutation: str = "none"
) -> tuple[str, dict[str, Any]]:
    """Small bound graph, compressed layer and optional known BuildKit provenance."""
    blobs: dict[str, bytes] = {}
    runtime, config_descriptor, layer_descriptor, raw_layer = oci_runtime_fixture(
        blobs, leak, mutation
    )
    manifest_row = {
        "Config": "blobs/sha256/" + config_descriptor["digest"].removeprefix("sha256:"),
        "Layers": ["blobs/sha256/" + layer_descriptor["digest"].removeprefix("sha256:")],
        "RepoTags": None,
    }
    selected = (
        oci_index_fixture(blobs, runtime, leak, mutation)
        if root == "index"
        else copy.deepcopy(runtime)
    )
    assert root in {"index", "manifest"}
    inspection = {
        "Id": selected["digest"],
        "Descriptor": {k: selected[k] for k in ("mediaType", "digest", "size")},
        "Architecture": "arm64",
        "Os": "linux",
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + checks.digest(raw_layer)]},
    }
    if mutation == "config_bytes":
        blobs[manifest_row["Config"]] += b" "
    if mutation == "compressed_bytes":
        name = next(name for name, data in blobs.items() if data[:2] == b"\x1f\x8b")
        blobs[name] += b"tampered compressed bytes"
    if mutation == "extra_blob":
        oci_blob(blobs, b"unbound metadata", "application/json")
    if mutation == "outer_layers":
        manifest_row["Layers"] = [manifest_row["Config"]]
    entries = {
        **blobs,
        "index.json": json.dumps(
            {"schemaVersion": 2, "mediaType": OCI_INDEX, "manifests": [selected]},
            separators=(",", ":"),
        ).encode(),
        "oci-layout": b'{"imageLayoutVersion":"1.0.0"}',
        "manifest.json": json.dumps([manifest_row], separators=(",", ":")).encode(),
    }
    with tarfile.open(path, "w") as archive:
        for name, data in entries.items():
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    return selected["digest"], inspection


@pytest.mark.parametrize("root", ["index", "manifest"])
def test_bound_oci_root_identity_is_not_confused_with_child_config(
    tmp_path: Path, root: str
) -> None:
    path = tmp_path / "image.tar"
    image, _inspection = oci_archive_fixture(path, root=root)
    observed = checks.scan_image_archive(path, image, checks.variants(KEYS))
    assert observed == {"complete": True, "config_bound": True, "no_key_in_image": True}
    assert not (tmp_path / "fixture").exists()


@pytest.mark.parametrize("leak", ["index_annotation", "attestation", "gzip_header"])
def test_oci_c3_covers_bound_metadata_attestation_and_compressed_bytes(
    tmp_path: Path, leak: str
) -> None:
    path = tmp_path / "image.tar"
    image, _inspection = oci_archive_fixture(path, leak=leak)
    observed = checks.scan_image_archive(path, image, checks.variants(KEYS))
    assert observed["complete"] is True
    assert observed["config_bound"] is True
    assert observed["no_key_in_image"] is False


@pytest.mark.parametrize(
    "mutation",
    [
        "layer_size",
        "layer_digest",
        "config_size",
        "runtime_size",
        "runtime_digest",
        "diff_id",
        "platform",
        "duplicate_platform",
        "attestation_subject",
        "statement_subject",
        "unknown_attestation",
        "config_bytes",
        "compressed_bytes",
        "extra_blob",
        "outer_layers",
    ],
)
def test_oci_graph_unknown_tampered_or_ambiguous_identity_is_unqualified(
    tmp_path: Path, mutation: str
) -> None:
    path = tmp_path / "image.tar"
    image, _inspection = oci_archive_fixture(path, mutation=mutation)
    with pytest.raises(checks.ControlError):
        checks.scan_image_archive(path, image, checks.variants(KEYS))


@pytest.mark.parametrize("payload", [b"unbound clean metadata", KEYS[0].encode()])
def test_legacy_config_identity_cannot_certify_unbound_extra_archive_metadata(
    tmp_path: Path, payload: bytes
) -> None:
    path = tmp_path / "image.tar"
    image = archive_fixture(path, b"innocent")
    with tarfile.open(path, "a") as archive:
        item = tarfile.TarInfo("unbound.json")
        item.size = len(payload)
        archive.addfile(item, io.BytesIO(payload))
    with pytest.raises(checks.ControlError):
        checks.scan_image_archive(path, image, checks.variants(KEYS))


@pytest.mark.parametrize(
    "mutation", ["none", "descriptor_size", "descriptor_digest", "rootfs", "platform"]
)
def test_actual_image_measurement_binds_inspected_root_descriptor_and_rootfs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    archive = tmp_path / "fixture.tar"
    image, observed = oci_archive_fixture(archive)
    if mutation == "descriptor_size":
        observed["Descriptor"]["size"] += 1
    elif mutation == "descriptor_digest":
        observed["Descriptor"]["digest"] = "sha256:" + "8" * 64
    elif mutation == "rootfs":
        observed["RootFS"]["Layers"] = ["sha256:" + "9" * 64]
    elif mutation == "platform":
        observed["Architecture"] = "amd64"
    monkeypatch.setattr(checks, "SOURCE_FILES", ())

    class ImageDocker(FakeDocker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del payload, timeout
            self.calls.append(words)
            if words == ("image", "inspect", image):
                return json.dumps([observed]).encode()
            assert words[:3] == ("image", "save", "--output")
            assert words[-1] == image
            Path(words[3]).write_bytes(archive.read_bytes())
            return b""

    docker = ImageDocker({})
    session = checks.RunState(
        docker=docker,
        image=image,
        resources=[],
        run_id=RUN,
        source_hash=SOURCE,
        prefix="cc-fixture-" + RUN,
        keys=KEYS,
        needles=checks.variants(KEYS),
        source_pins={},
        artifacts=(),
    )
    cases: dict[str, checks.Case] = {}
    try:
        if mutation == "none":
            checks._measure_image(session, cases)
            assert cases["C3_IMAGE"].outcome is checks.Outcome.PASS
        else:
            with pytest.raises(checks.ControlError):
                checks._measure_image(session, cases)
            assert "C3_IMAGE" not in cases
        assert session.resources == []
        assert all(words[:1] == ("image",) for words in docker.calls)
    finally:
        docker.timer.cancel()


@pytest.mark.parametrize("inline_data", ["%%%", "bm90LXRoZS1ydW50aW1lLWJsb2I=", None])
def test_oci_attestation_subject_inline_must_match_runtime_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inline_data: object
) -> None:
    original = oci_document

    def with_unbound_subject(blobs: dict[str, bytes], value: object, media: str) -> dict[str, Any]:
        if isinstance(value, dict) and value.get("artifactType") == OCI_ATTESTATION:
            value = copy.deepcopy(value)
            value["subject"]["data"] = inline_data
        return original(blobs, value, media)

    monkeypatch.setitem(globals(), "oci_document", with_unbound_subject)
    path = tmp_path / "inline-unbound.tar"
    image, _inspection = oci_archive_fixture(path)
    with pytest.raises(checks.ControlError, match="IMAGE_DESCRIPTOR_BINDING"):
        checks.scan_image_archive(path, image, checks.variants(KEYS))


def test_oci_attestation_subject_bound_inline_data_remains_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = oci_document

    def with_bound_subject(blobs: dict[str, bytes], value: object, media: str) -> dict[str, Any]:
        if isinstance(value, dict) and value.get("artifactType") == OCI_ATTESTATION:
            value = copy.deepcopy(value)
            subject = value["subject"]
            raw = blobs["blobs/sha256/" + subject["digest"].removeprefix("sha256:")]
            subject["data"] = base64.b64encode(raw).decode("ascii")
        return original(blobs, value, media)

    monkeypatch.setitem(globals(), "oci_document", with_bound_subject)
    path = tmp_path / "inline-bound.tar"
    image, _inspection = oci_archive_fixture(path)
    observed = checks.scan_image_archive(path, image, checks.variants(KEYS))
    assert observed == {"complete": True, "config_bound": True, "no_key_in_image": True}


def test_source_identity_covers_every_actual_router_context_input() -> None:
    assert set(checks.SOURCE_FILES) == (
        {"deploy/router/" + name for name in ROUTER_FILES} | set(PROVIDER_PREP_FILES.values())
    )


def test_baked_source_identity_covers_actual_docker_copy_destinations_and_aliases() -> None:
    dockerfile = Path(__file__).resolve().parents[3] / "deploy/router/Dockerfile"
    destinations = {}
    for line in dockerfile.read_text(encoding="utf-8").splitlines():
        if not line.startswith("COPY "):
            continue
        words = [word for word in shlex.split(line)[1:] if not word.startswith("--")]
        sources, target = words[:-1], words[-1]
        if sources[0].startswith(("safe-box-wheels/", "sbox-bootstrap/")) or sources == [
            "core-builder-subsets.json"
        ]:
            continue  # Binary/context artifacts need their separate typed provenance controls.
        for source in sources:
            path = target + source if target.endswith("/") else target
            assert path not in destinations
            destinations[path] = PROVIDER_PREP_FILES.get(source, "deploy/router/" + source)
    assert destinations == checks.BAKED_FILES


@pytest.mark.parametrize("mutation", ["approved", "archive_hash", "head_type", "files_type"])
def test_frozen_source_rejects_unproved_inventory_before_git(tmp_path: Path, mutation: str) -> None:
    archive = tmp_path / "source.zip"
    archive.write_bytes(b"public malformed source fixture")
    value: dict[str, object] = {
        "head": "not-a-commit",
        "files": {},
        "archive_sha256": checks.digest(archive.read_bytes()),
    }
    if mutation == "approved":
        value["approved"] = True
    elif mutation == "archive_hash":
        value["archive_sha256"] = "0" * 64
    elif mutation == "head_type":
        value["head"] = True
    else:
        value["files"] = []
    inventory = tmp_path / "manifest.json"
    inventory.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(checks.ControlError, match="CONTEXT_SOURCE_INVENTORY"):
        checks.frozen_context_source(inventory, archive)


@pytest.mark.parametrize("hardlink", [False, True])
def test_context_capture_refuses_real_links_without_reading_foreign_bytes(
    tmp_path: Path, hardlink: bool
) -> None:
    original = tmp_path / "public.json"
    original.write_bytes(b"{}")
    link = tmp_path / "manifest.json"
    if hardlink:
        link.hardlink_to(original)
    else:
        link.symlink_to(original)
    with pytest.raises(checks.ControlError, match="CONTEXT_INPUT_REFUSED"):
        checks._context_input(link, 1024)
    assert original.read_bytes() == b"{}"


@pytest.mark.parametrize(
    ("system", "attributes", "directory", "expected"),
    [
        (0, 0, False, True),
        (0, 0x10, False, False),
        (0, 0x10, True, True),
        (0, 0, True, False),
        (3, (stat.S_IFREG | 0o644) << 16, False, True),
        (3, (stat.S_IFLNK | 0o777) << 16, False, False),
        (3, (stat.S_IFREG | 0o755) << 16, False, False),
        (7, 0, False, False),
    ],
)
def test_git_zip_metadata_preserves_dos_variant_and_refuses_unix_link_modes(
    system: int, attributes: int, directory: bool, expected: bool
) -> None:
    row = zipfile.ZipInfo("source/" if directory else "source.py")
    row.create_system, row.external_attr = system, attributes
    assert checks._context_zip_mode(row, None if directory else "100644") is expected


def context_report_data() -> tuple[dict[str, Any], dict[str, str]]:
    """Public schema DATA only; these bytes never qualify a build or native image."""
    pins = dict.fromkeys(checks.SOURCE_FILES, SOURCE)
    prep_aliases = {source: alias for alias, source in PROVIDER_PREP_FILES.items()}
    files = {
        prep_aliases.get(name, name.removeprefix("deploy/router/")): {"sha256": pin, "size": 10}
        for name, pin in pins.items()
    }
    extras = [
        "context-manifest.json",
        "safe-box-wheels/safebox.lock",
        "sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",
        "sbox-bootstrap/source.json",
        "sbox-bootstrap/release.tar",
        "sbox-bootstrap/MANIFEST.toml",
        "sbox-bootstrap/release.json",
        "core-builder-subsets.json",
    ]
    wheels = [f"public_fixture_{i}-0-py3-none-any.whl" for i in range(4)]
    extras.extend("safe-box-wheels/" + name for name in wheels)
    files.update({name: {"sha256": SOURCE, "size": 10} for name in extras})
    baked = dict.fromkeys(checks.BAKED_FILES, SOURCE)
    baked.update({"/opt/wheels/safebox/" + name: SOURCE for name in wheels})
    baked["/opt/wheels/safebox.lock"] = SOURCE
    baked["/opt/bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl"] = SOURCE
    baked["/opt/sbox-bootstrap/source.json"] = SOURCE
    for name in ("release.tar", "MANIFEST.toml", "release.json"):
        baked["/opt/sbox-bootstrap/" + name] = SOURCE
    baked["/opt/sbox-bootstrap/core-builder-subsets.json"] = SOURCE
    return {
        "source_head": "a" * 40,
        "source_inventory_sha256": SOURCE,
        "source_archive_sha256": SOURCE,
        "files": files,
        "baked": baked,
    }, pins


@pytest.mark.parametrize(
    "mutation",
    [
        "none",
        "wheel_missing",
        "release_missing",
        "release_unmeasured",
        "size_bool",
        "alias",
        "head_bool",
        "source",
        "prep_missing",
        "prep_unbound",
        "prep_source_as_alias",
        "extra",
    ],
)
def test_current_report_cannot_hide_missing_build_inputs_or_copy_aliases(mutation: str) -> None:
    binding, pins = context_report_data()
    if mutation == "none":
        checks._report_context(binding, pins)
        return
    if mutation == "wheel_missing":
        del binding["files"]["safe-box-wheels/public_fixture_0-0-py3-none-any.whl"]
    elif mutation == "release_missing":
        del binding["files"]["sbox-bootstrap/release.tar"]
    elif mutation == "release_unmeasured":
        del binding["baked"]["/opt/sbox-bootstrap/MANIFEST.toml"]
    elif mutation == "size_bool":
        binding["files"]["Dockerfile"]["size"] = True
    elif mutation == "alias":
        del binding["baked"]["/usr/local/sbin/trader-brain"]
    elif mutation == "head_bool":
        binding["source_head"] = True
    elif mutation == "source":
        binding["files"]["brain_clock_probe.py"]["sha256"] = "f" * 64
    elif mutation == "prep_missing":
        del binding["files"]["brain_kimi_prep.py"]
    elif mutation == "prep_unbound":
        binding["files"]["brain_copilot_prep.py"]["sha256"] = "f" * 64
    elif mutation == "prep_source_as_alias":
        binding["files"]["src/trader_harness/providers/kimi/prep.py"] = binding["files"].pop(
            "brain_kimi_prep.py"
        )
    else:
        binding["approved"] = True
    with pytest.raises(checks.ControlError, match="REPORT_CONTEXT"):
        checks._report_context(binding, pins)


@pytest.mark.parametrize(
    "legacy_sources", [checks.LEGACY_V1_SOURCE_FILES, checks.LEGACY_V1_IMAGE_SOURCE_FILES]
)
def test_v2_report_requires_context_while_legacy_receipt_keeps_its_original_scope(
    legacy_sources: tuple[str, ...],
) -> None:
    assert set(legacy_sources).isdisjoint(PROVIDER_PREP_FILES.values())
    report = report_fixture()
    report["source_pins"] = dict.fromkeys(legacy_sources, SOURCE)
    assert checks.validate_report(report) == report
    report["v"] = 2
    with pytest.raises(checks.ControlError, match="REPORT_SHAPE"):
        checks.validate_report(report)
    binding, pins = context_report_data()
    report["context_binding"], report["source_pins"] = binding, pins
    assert checks.validate_report(report) == report
    report["source_pins"] = dict.fromkeys(legacy_sources, SOURCE)
    with pytest.raises(checks.ControlError, match="REPORT_SOURCE_PINS"):
        checks.validate_report(report)


def test_legacy_manifest_cannot_start_current_image_controls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = pinned_manifest(tmp_path, monkeypatch)
    output = tmp_path / "run"
    with pytest.raises(checks.ControlError, match="QUALIFIED_MANIFEST_SHAPE"):
        checks.run(IMAGE, "fixture", path, output, "desktop-linux")
    assert not output.exists()


@pytest.mark.parametrize(
    "mutation",
    [
        "none",
        "missing_bootstrap",
        "missing_release",
        "missing_release_manifest",
        "missing_release_identity",
        "missing_core_subsets",
        "missing_manifest",
        "unmeasured_copy",
    ],
)
def test_copy_census_includes_original_release_and_every_fixed_context_input(mutation: str) -> None:
    """Actual Docker producer with original release artifact DATA; no wheel/build acceptance."""
    root = Path(__file__).resolve().parents[3]
    prep_aliases = {source: alias for alias, source in PROVIDER_PREP_FILES.items()}
    files = {
        prep_aliases.get(name, name.removeprefix("deploy/router/")): b"public source fixture"
        for name in checks.SOURCE_FILES
    }
    files["Dockerfile"] = (root / "deploy/router/Dockerfile").read_bytes()
    artifacts = {
        "sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl": b"public bootstrap fixture",
        "sbox-bootstrap/source.json": b"public census fixture",
        "sbox-bootstrap/release.tar": b"public original release archive fixture",
        "sbox-bootstrap/MANIFEST.toml": b"public original manifest fixture",
        "sbox-bootstrap/release.json": b"public frozen release identity fixture",
        "safe-box-wheels/safebox.lock": b"public lock fixture",
        "core-builder-subsets.json": b"public generated subset fixture",
    }
    artifacts.update({f"safe-box-wheels/public_{i}.whl": bytes([i]) for i in range(4)})
    files.update(artifacts)
    # The generated context manifest the Dockerfile COPYs into /opt/trader (a BAKED_FILES row).
    files["context-manifest.json"] = b"public generated manifest fixture"
    if mutation == "missing_bootstrap":
        del files["sbox-bootstrap/source.json"]
    elif mutation == "missing_release":
        del files["sbox-bootstrap/release.tar"]
    elif mutation == "missing_release_manifest":
        del files["sbox-bootstrap/MANIFEST.toml"]
    elif mutation == "missing_release_identity":
        del files["sbox-bootstrap/release.json"]
    elif mutation == "missing_core_subsets":
        del files["core-builder-subsets.json"]
    elif mutation == "missing_manifest":
        del files["context-manifest.json"]
    elif mutation == "unmeasured_copy":
        files["Dockerfile"] += b"\nCOPY --chmod=0444 source.json /opt/unmeasured.json\n"
    if mutation != "none":
        with pytest.raises(checks.ControlError, match="CONTEXT_COPY_SCOPE"):
            checks._context_baked(files)
        return
    observed = checks._context_baked(files)
    expected = {
        "/opt/bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl": checks.digest(
            artifacts["sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl"]
        ),
        "/opt/sbox-bootstrap/source.json": checks.digest(artifacts["sbox-bootstrap/source.json"]),
        "/opt/wheels/safebox.lock": checks.digest(artifacts["safe-box-wheels/safebox.lock"]),
        "/opt/sbox-bootstrap/core-builder-subsets.json": checks.digest(
            artifacts["core-builder-subsets.json"]
        ),
    }
    expected.update(
        {f"/opt/wheels/safebox/public_{i}.whl": checks.digest(bytes([i])) for i in range(4)}
    )
    expected.update(
        {
            "/opt/sbox-bootstrap/" + name: checks.digest(artifacts["sbox-bootstrap/" + name])
            for name in ("release.tar", "MANIFEST.toml", "release.json")
        }
    )
    assert {name: observed[name] for name in expected} == expected
    assert observed["/opt/trader/context-manifest.json"] == checks.digest(
        b"public generated manifest fixture"
    )
    assert len(observed) == len(checks.BAKED_FILES) + len(expected)
