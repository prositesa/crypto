# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Public planning DATA, actual parser/process/file causals; never Root/slot approval."""

from __future__ import annotations

import copy
import fnmatch
import hashlib
import json
import os
import signal
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from scripts.deploy import build_image_context as build
from tests.conftest import PROJECT_ROOT
from tests.unit.deploy.test_image_channel_profile import CompositionData


def _source() -> dict[str, bytes]:
    return {path: (PROJECT_ROOT / path).read_bytes() for path in build.CORE_TABLES.values()}


def _canonical(body: object) -> bytes:
    return (json.dumps(body, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def test_real_core_vocabulary_keeps_all_six_fields_sources_and_shared_bybit_aliases() -> None:
    source = _source()
    raw = build.core_builder_subsets(source)
    body = image._registry_rows(raw, build=True)
    assert body["sources"] == {
        name: hashlib.sha256(data).hexdigest() for name, data in source.items()
    }
    assert raw == _canonical(body)
    registries = cast("list[dict[str, object]]", body["registries"])
    assert [record["venue"] for record in registries] == ["BINANCE", "BYBIT", "OKX"]
    bybit = cast("list[dict[str, object]]", registries[1]["rows"])
    aliases = [row for row in bybit if row["endpoint_id"] == "BY-ORDER-CREATE"]
    assert [row["operation"] for row in aliases] == ["ORDER_NEW", "ALGO_NEW"]
    assert all(set(row) == set(image._REGISTRY_FIELDS) for row in bybit)
    assert all(row["algo_params_verified"] is None for row in bybit)


def test_actual_dockerignore_admits_only_fixed_generated_bootstrap_and_registry_inputs() -> None:
    """Source contract for the restricted pattern subset, not a real Docker build receipt.

    Matches include parents and later rules win, as Docker's patternmatcher does.
    Real image build/native installed custody remain separate required evidence.
    """
    dockerignore = (PROJECT_ROOT / "deploy/router/.dockerignore").read_text(encoding="utf-8")
    patterns = [
        line.strip()
        for line in dockerignore.splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert patterns[0] == "*"
    assert patterns[-8:] == [
        "!core-builder-subsets.json",
        "!sbox-bootstrap/",
        "sbox-bootstrap/*",
        "!sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",
        "!sbox-bootstrap/source.json",
        "!sbox-bootstrap/release.tar",
        "!sbox-bootstrap/MANIFEST.toml",
        "!sbox-bootstrap/release.json",
    ]

    def excluded(name: str) -> bool:
        # Only these literal/slash/star patterns are in the checked source subset.
        result = False
        parts = name.split("/")
        candidates = ["/".join(parts[:index]) for index in range(1, len(parts) + 1)]
        for raw in patterns:
            include = raw.startswith("!")
            pattern = raw.removeprefix("!").rstrip("/")
            if any(
                len(candidate.split("/")) == len(pattern.split("/"))
                and all(
                    fnmatch.fnmatchcase(part, glob)
                    for part, glob in zip(candidate.split("/"), pattern.split("/"), strict=True)
                )
                for candidate in candidates
            ):
                result = not include
        return result

    for name in [
        "core-builder-subsets.json",
        "sbox-bootstrap/source.json",
        "sbox-bootstrap/release.tar",
        "sbox-bootstrap/MANIFEST.toml",
        "sbox-bootstrap/release.json",
        "sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",
    ]:
        assert not excluded(name)
    for name in [
        ".env",
        "home/key",
        ".cache/private",
        "core-builder-subsets.json.bak",
        "sbox-bootstrap/unreviewed.whl",
        "sbox-bootstrap/source.json.bak",
        "sbox-bootstrap/home/key",
    ]:
        assert excluded(name)
    dockerfile = (PROJECT_ROOT / "deploy/router/Dockerfile").read_text(encoding="utf-8")
    assert (
        "COPY --chown=0:0 --chmod=0444 core-builder-subsets.json "
        "/opt/sbox-bootstrap/core-builder-subsets.json" in dockerfile
    )
    assert (
        "COPY --chmod=0444 sbox-bootstrap/source.json /opt/sbox-bootstrap/source.json" in dockerfile
    )


@pytest.mark.parametrize("damage", ["missing", "call", "integer", "duplicate", "alias"])
def test_closed_build_decoder_never_executes_or_accepts_malformed_vocabulary(damage: str) -> None:
    source = _source()
    # Establish the genuine original table reaches this decoder before damage.
    assert (
        json.loads(build.core_builder_subsets(source))["format"] == "trader.core-builder-subsets.v1"
    )
    name = build.CORE_TABLES["BYBIT"]
    if damage == "missing":
        del source[name]
    elif damage == "call":
        source[name] = b"WRITE_TABLE: tuple = (WriteRow(*unknown()),)\n"
    elif damage == "integer":
        source[name] = source[name].replace(b", None", b", 1", 1)
    elif damage == "duplicate":
        source[name] = (
            b"WRITE_TABLE: tuple = (\n"
            + 2 * b"WriteRow('D','BYBIT_LINEAR','ORDER_NEW','POST','/x',None),\n"
            + b")\n"
        )
    else:
        source[name] = b"_SEGMENT: str = __import__('os').getcwd()\nWRITE_TABLE: tuple = ()\n"
    with pytest.raises(build.ContextError):
        build.core_builder_subsets(source)


def test_actual_original_coin_m_algo_keyword_false_is_preserved_without_proof_promotion() -> None:
    source = _source()
    assert source[build.CORE_TABLES["BINANCE"]].count(b"algo_params_verified=False") == 2
    body = json.loads(build.core_builder_subsets(source))
    rows = body["registries"][0]["rows"]
    original = [
        row for row in rows if row["endpoint_id"] in {"BN-CM-ALGO-NEW", "BN-CM-ALGO-CANCEL"}
    ]
    assert [row["endpoint_id"] for row in original] == ["BN-CM-ALGO-NEW", "BN-CM-ALGO-CANCEL"]
    assert all(row["algo_params_verified"] is False for row in original)


@pytest.mark.parametrize("damage", ["wrong-keyword", "duplicate", "unpack", "call", "integer"])
def test_original_keyword_shape_refuses_unknown_duplicate_dynamic_or_integer_arguments(
    damage: str,
) -> None:
    source = _source()
    assert (
        json.loads(build.core_builder_subsets(source))["format"] == "trader.core-builder-subsets.v1"
    )
    replacement = {
        "wrong-keyword": b"unknown=False",
        "duplicate": b"None, algo_params_verified=False",
        "unpack": b"**{'algo_params_verified':False}",
        "call": b"algo_params_verified=unknown()",
        "integer": b"algo_params_verified=0",
    }[damage]
    name = build.CORE_TABLES["BINANCE"]
    source[name] = source[name].replace(b"algo_params_verified=False", replacement, 1)
    with pytest.raises(build.ContextError):
        build.core_builder_subsets(source)


def _parser_script(artifact: Path) -> str:
    """Only replace the fixed public input pathname for an ordinary parser DATA test."""
    fixed = "Path('/opt/sbox-bootstrap/core-builder-subsets.json')"
    assert image._REGISTRY_PROBE.count(fixed) == 1
    return image._REGISTRY_PROBE.replace(fixed, f"Path({str(artifact)!r})")


def test_actual_original_allowlist_parser_projects_real_rows_and_original_json_hashes(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "public-subsets.json"
    original = build.core_builder_subsets(_source())
    artifact.write_bytes(original)
    result = subprocess.run(  # guard-ok: JSON parser only; no child process
        [sys.executable, "-I", "-B", "-c", _parser_script(artifact)],
        capture_output=True,
        check=False,
        timeout=image.PROBE_SECONDS,
    )
    assert result.returncode == 0
    assert result.stderr == b""
    actual = image._registry_rows(result.stdout, build=False)
    expected = json.loads(original)
    for record, vocabulary in zip(
        cast("list[dict[str, object]]", actual["registries"]), expected["registries"], strict=True
    ):
        venue = cast("str", record["venue"]).lower()
        raw = (PROJECT_ROOT / "src/trader_safebox/data/allowlist" / (venue + ".json")).read_bytes()
        assert record["source_sha256"] == hashlib.sha256(raw).hexdigest()
        native = json.loads(raw)
        expected_rows = []
        for row in vocabulary["rows"]:
            source = next(item for item in native["rows"] if item["id"] == row["endpoint_id"])
            assert source["method"] == row["method"]
            assert source["path"] == row["path"]
            assert row["segment"] in source["segments"]
            if source["enabled"] and source["licensed"] and source["minter"] != "GUARD":
                expected_rows.append(row)
        assert record["rows"] == expected_rows
        assert [row["algo_params_verified"] for row in record["rows"]] == [
            row["algo_params_verified"] for row in expected_rows
        ]
    assert artifact.read_bytes() == original
    assert set(actual) == {"format", "registries"}


@pytest.mark.parametrize("damage", ["path", "segment", "missing", "alias-conflict"])
def test_actual_original_parser_refuses_wrong_rows_before_any_metadata_output(
    tmp_path: Path,
    damage: str,
) -> None:
    body = json.loads(build.core_builder_subsets(_source()))
    row = body["registries"][1]["rows"][0]
    if damage == "path":
        row["path"] = "/wrong"
    elif damage == "segment":
        row["segment"] = "USD_M"
    elif damage == "missing":
        row["endpoint_id"] = "ABSENT"
    else:
        body["registries"][1]["rows"][1]["path"] = "/wrong"
    artifact = tmp_path / "public-subsets.json"
    artifact.write_bytes(_canonical(body))
    result = subprocess.run(  # guard-ok: JSON parser refusal; no child process
        [sys.executable, "-I", "-B", "-c", _parser_script(artifact)],
        capture_output=True,
        check=False,
        timeout=image.PROBE_SECONDS,
    )
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == b""


@pytest.mark.parametrize("damage", ["bool-int", "extra", "duplicate", "alias", "newline"])
def test_closed_registry_schema_keeps_types_aliases_and_canonical_bytes(damage: str) -> None:
    raw = build.core_builder_subsets(_source())
    body = json.loads(raw)
    if damage == "bool-int":
        body["registries"][0]["rows"][0]["algo_params_verified"] = 1
    elif damage == "extra":
        body["ready"] = True
    elif damage == "duplicate":
        body["registries"][0]["rows"].append(copy.deepcopy(body["registries"][0]["rows"][0]))
    elif damage == "alias":
        body["registries"][1]["rows"][1]["algo_params_verified"] = True
    else:
        raw = raw.rstrip(b"\n")
    if damage != "newline":
        raw = _canonical(body)
    with pytest.raises(image.ImageError):
        image._registry_rows(raw, build=True)


def test_actual_nonroot_cannot_start_installed_parser_or_open_protected_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert os.geteuid() != 0
    entered = []
    monkeypatch.setattr(image, "_sbox_program", lambda: entered.append("forbidden"))
    with pytest.raises(image.ImageError, match="root required"):
        image._installed_registry(cast("image.Kernel", kernel))
    assert entered == []


def test_real_service_spec_preserves_sbox_identity_no_key_fd_or_environment_donor() -> None:
    spec = kernel.ServiceSpec(
        "sbox",
        ("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-c", image._REGISTRY_PROBE),
        Path("/"),
    )
    assert "--reuid=1010" in spec.command()
    assert "--regid=1010" in spec.command()
    assert "--clear-groups" in spec.command()
    assert "--no-new-privs" in spec.command()
    assert "--bounding-set=-all" in spec.command()
    assert spec.supplementary_groups == ()
    assert (
        spec.environment() == kernel.ServiceSpec("sbox", ("/public-DATA",), Path("/")).environment()
    )
    assert "TRADER_VAULT_KEY" not in spec.environment()
    assert image.PROBE_SECONDS == 60


def test_data_registry_failure_withdraws_policy_before_one_ssh_maintenance_constructor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CompositionData(monkeypatch)
    policy_type = image._ImageChannelPolicy

    def refuse(_self: object) -> None:
        data.events.append("registry.refuse.DATA")
        raise image.ImageError("DATA registry unavailable")

    monkeypatch.setattr(policy_type, "publish_registry", refuse)
    data.run()
    assert data.constructors == [True]
    assert data.events.index("registry.refuse.DATA") < data.events.index("channel.close")
    assert data.events.index("channel.close") < data.events.index("constructor.maintenance")
    assert data.events.count("channel.close") == 1
    assert data.events.count("keys.close") == 1
    assert "serve" in data.events


def test_data_registry_and_policy_retirements_are_independent_even_after_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = image._ImageChannelPolicy.__new__(image._ImageChannelPolicy)
    owner.closed, owner.cleanup_failed = False, False
    owner.fds = [71, 72]
    events = []

    def refuse() -> None:
        events.append("registry.close.DATA")
        raise OSError("DATA registry retirement uncertainty")

    owner.registry = cast("image._ImageRegistryMetadata", SimpleNamespace(close=refuse))
    monkeypatch.setattr(owner, "_withdraw", lambda: events.append("policy.withdraw.DATA"))
    monkeypatch.setattr(image, "os", SimpleNamespace(close=events.append))
    with pytest.raises(image.ImageError, match="retirement unconfirmed"):
        owner.close()
    assert events == ["registry.close.DATA", "policy.withdraw.DATA", 72, 71]
    assert owner.closed
    assert owner.cleanup_failed
    assert owner.fds == []
    with pytest.raises(image.ImageError, match="remains unconfirmed"):
        owner.close()
    assert events == ["registry.close.DATA", "policy.withdraw.DATA", 72, 71]


def _registry_files_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[image._ImageRegistryMetadata, int]:
    """Real file I/O with explicit ownership projection, never native Root admission."""
    owner = image._ImageChannelPolicy.__new__(image._ImageChannelPolicy)
    owner.directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    owner.kernel = cast("image.Kernel", object())
    monkeypatch.setattr(owner, "_check", lambda: None)  # Isolated publication DATA only.
    body = json.loads(build.core_builder_subsets(_source()))
    del body["sources"]
    body["format"] = "trader.sbox-registry-metadata.v1"
    for record in body["registries"]:
        path = (
            PROJECT_ROOT / "src/trader_safebox/data/allowlist" / (record["venue"].lower() + ".json")
        )
        record["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    raw = _canonical(body)
    image._registry_rows(raw, build=False)
    monkeypatch.setattr(image, "_installed_registry", lambda _kernel: raw)

    def projection(info: os.stat_result) -> os.stat_result:
        fields = list(info)
        fields[4], fields[5] = 0, image.CORE_UID  # DATA, no native UID claim.
        return os.stat_result(fields)

    ports = SimpleNamespace(
        **{
            name: getattr(os, name)
            for name in (
                "open",
                "close",
                "write",
                "read",
                "fsync",
                "replace",
                "unlink",
                "fchmod",
                "dup",
                "O_RDONLY",
                "O_NONBLOCK",
                "O_NOFOLLOW",
                "O_CLOEXEC",
                "O_WRONLY",
                "O_CREAT",
                "O_EXCL",
            )
        }
    )
    ports.fstat = lambda fd: projection(os.fstat(fd))
    ports.stat = lambda name, **kwargs: projection(os.stat(name, **kwargs))  # noqa: PTH116 -- Native dir_fd/follow_symlinks DATA port.
    ports.fchown = lambda _fd, _uid, _gid: None  # No real chown; only the projection above.
    monkeypatch.setattr(image, "os", ports)
    return image._ImageRegistryMetadata(owner), owner.directory


def test_data_actual_file_publication_and_conditional_retirement_keep_all_original_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry, fd = _registry_files_data(tmp_path, monkeypatch)
    try:
        assert not (tmp_path / "registry.json").exists()
        registry.publish()
        assert (tmp_path / "registry.json").read_bytes() == registry.raw
        assert stat.S_IMODE((tmp_path / "registry.json").stat().st_mode) == 0o440
        assert (tmp_path / "registry.json").stat().st_nlink == 1
        assert registry.publication is not None
        assert registry.held is not None
        assert image._role_stat(os.fstat(registry.held))[:3] == registry.publication[:3]
        assert not list(tmp_path.glob(".registry-*"))
        registry.close()
        assert cast("object", registry.publication) is None
        assert cast("object", registry.held) is None
        assert not (tmp_path / "registry.json").exists()
    finally:
        os.close(fd)


@pytest.mark.parametrize("foreign", ["inode", "bytes", "hardlink", "symlink", "mode"])
def test_data_actual_file_refusal_preserves_foreign_or_unsafe_registry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    foreign: str,
) -> None:
    registry, fd = _registry_files_data(tmp_path, monkeypatch)
    path = tmp_path / "registry.json"
    try:
        registry.publish()
        own = registry.publication
        if foreign in {"inode", "bytes", "symlink"}:
            path.unlink()
            if foreign == "symlink":
                target = tmp_path / "public-foreign"
                target.write_bytes(registry.raw)
                path.symlink_to(target)
            else:
                path.write_bytes(registry.raw if foreign == "inode" else b"PUBLIC_FOREIGN\n")
                path.chmod(0o440)
        elif foreign == "hardlink":
            os.link(path, tmp_path / "public-extra-link")
        else:
            path.chmod(0o640)
        before = path.lstat()
        contents = path.read_bytes()
        with pytest.raises(image.ImageError):
            registry.close()
        assert registry.publication == own
        assert image._role_stat(path.lstat()) == image._role_stat(before)
        assert path.lstat().st_mtime_ns == before.st_mtime_ns
        assert path.lstat().st_ctime_ns == before.st_ctime_ns
        assert path.read_bytes() == contents
    finally:
        os.close(fd)


@pytest.mark.parametrize("outcome", ["valid", "oversize", "nonzero", "malformed"])
def test_actual_same_uid_probe_process_is_reaped_before_return_or_refusal(  # noqa: C901, PLR0915 -- One complete atomic/lifetime witness with independent cleanup.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    """Actual process/pipe/pidfd lifecycle, with explicit DATA installation/UID ports.

    This does not prove a Root caller, UID1010 transition or installed custody.
    The real production ServiceSpec is asserted before the test-only same-UID exec.
    """
    original = build.core_builder_subsets(_source())
    artifact = tmp_path / "public-subsets.json"
    artifact.write_bytes(original)
    events: list[str] = []
    children: list[kernel.Child] = []

    def regular(path: Path, uid: int, mode: int) -> bytes:
        assert uid == 0
        assert mode == 0o444
        if path == image._REGISTRY_SUBSETS:
            return original
        fixed = Path(
            "/opt/sbox-bootstrap/venv/lib/python3.14/site-packages/trader_safebox/data/allowlist"
        )
        assert path.parent == fixed
        return (PROJECT_ROOT / "src/trader_safebox/data/allowlist" / path.name).read_bytes()

    def spawn(
        argv: tuple[str, ...],
        cwd: Path,
        env: dict[str, str],
        incoming: int | None,
        *,
        track_pidfd: bool,
    ) -> kernel.Child:
        assert "--reuid=1010" in argv
        assert "--regid=1010" in argv
        assert "--clear-groups" in argv
        assert "--no-new-privs" in argv
        assert cwd == Path("/")
        assert incoming is None
        assert track_pidfd is True
        assert events == ["census.DATA"]
        events.append("spawn.same-uid.DATA")
        script = _parser_script(artifact)
        if outcome == "oversize":
            script = "import os,signal; os.write(1,b'X'*65537); signal.pause()"
        elif outcome == "nonzero":
            script = "raise SystemExit(1)"
        elif outcome == "malformed":
            script = "print('PUBLIC_MALFORMED')"
        child = kernel._fork_exec(
            (sys.executable, "-I", "-B", "-c", script), cwd, env, None, track_pidfd=True
        )
        children.append(child)
        return child

    monkeypatch.setattr(
        image, "_channel_native", lambda _kernel: None
    )  # DATA, never Root approval.
    monkeypatch.setattr(image, "_sbox_program", lambda: events.append("census.DATA"))
    monkeypatch.setattr(image, "_regular", regular)
    ports = cast(
        "image.Kernel",
        SimpleNamespace(
            ServiceSpec=kernel.ServiceSpec,
            NativeClock=kernel.NativeClock,
            _fork_exec=spawn,
        ),
    )
    try:
        if outcome == "valid":
            raw = image._installed_registry(ports)
            assert (
                image._registry_rows(raw, build=False)["format"]
                == "trader.sbox-registry-metadata.v1"
            )
            assert events == ["census.DATA", "spawn.same-uid.DATA", "census.DATA"]
        else:
            with pytest.raises(image.ImageError):
                image._installed_registry(ports)
        assert len(children) == 1
        child = children[0]
        with pytest.raises(ChildProcessError):
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        for fd in (child.log_fd, child.pid_fd):
            assert fd is not None
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(fd)
    finally:
        # This fixture never signals a numeric PID after a consumed wait truth.
        for child in children:
            try:
                found, _ = os.waitpid(child.pid, os.WNOHANG)
            except ChildProcessError:
                continue
            else:
                if found == 0:
                    os.kill(child.pid, signal.SIGKILL)  # Unreaped owned child; no PID reuse.
                    os.waitpid(child.pid, 0)
