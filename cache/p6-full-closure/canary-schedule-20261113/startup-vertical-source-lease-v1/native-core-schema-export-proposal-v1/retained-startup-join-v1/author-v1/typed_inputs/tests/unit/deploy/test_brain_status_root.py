# ruff: noqa: INP001
"""STATUS DATA units, not native Root/authentication/factory/CLI/ARM acceptance.

The context IO/measurement ports below use real tester-owned files and declared
sample kernel DATA. They do not replace getuid, SO_PEERCRED, stat or production
custody predicates. Native Root/mount/lease/ACK/claim-fsync acceptance is separate.
The actual no-replace syscall and held-descriptor lifecycle use owned native FDs.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from deploy.router import brain_account_homes as homes
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper

_PROVIDER = "codex_cli"
_ACCOUNT = "acc_" + "0" * 26
_BOOT = "12345678-1234-1234-1234-123456789abc"
_ISSUED = 1_000_000_000
_EXPIRES = _ISSUED + 12_000_000_000


def _raw(row: dict[str, object]) -> bytes:
    return (
        json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def _row() -> dict[str, object]:
    row: dict[str, object] = {
        "format": "brain.account-status-context.v1",
        "purpose": "POST_SIGNIN_STATUS",
        "provider_id": _PROVIDER,
        "runner_uid": 1133,
        "account_id": _ACCOUNT,
        "core_signin_session_id": "sgn_" + "1" * 26,
        "account_add_record_hash": "a" * 64,
        "signin_admin_record_hash": "b" * 64,
        "boot_id": _BOOT,
        "time_namespace": "kernel-global",
        "issued_mono_ns": _ISSUED,
        "expires_mono_ns": _EXPIRES,
        "start_nonce": "c" * 32,
    }
    identity = {
        "format": "brain.post-signin-status-id.v1",
        **{
            name: row[name]
            for name in (
                "provider_id",
                "account_id",
                "core_signin_session_id",
                "signin_admin_record_hash",
                "start_nonce",
            )
        },
    }
    row["operation_id"] = hashlib.sha256(_raw(identity)[:-1]).hexdigest()
    return row


def _decode(
    raw: bytes, *, reference: str = "status/codex_cli.json", account: str = _ACCOUNT
) -> homes.AccountContext:
    return homes.decode_context(
        raw,
        provider=_PROVIDER,
        account_id=account,
        mode="CALL",
        kind="STATUS",
        model="",
        reference=reference,
        sha256=hashlib.sha256(raw).hexdigest(),
        stamp=homes.KernelStamp(_BOOT, "kernel-global", _ISSUED + 1),
    )


def _profile() -> policy._Profile:
    # Frozen-profile DATA only: neither an approved release nor an executed CLI.
    return policy._Profile(
        _PROVIDER,
        1103,
        Path("/data/bin/codex/fixture/bin/codex"),
        "0.162.1",
        "d" * 64,
        10000,
        ("--model", "{model}"),
        (("HOME", "{home}"), ("TMPDIR", "{tmp}")),
        "[A-Za-z0-9_.-]+",
        "STDIN",
        (helper.AccountEntry("dir", ".codex", frozenset({0o700})),),
        (("STATUS", ("login", "status")),),
        None,
    )


def _request(**changes: object) -> dict[str, object]:
    return {
        "helper_mode": "CALL",
        "provider": _PROVIDER,
        "kind": "STATUS",
        "system": "",
        "prompt": "",
        "schema_id": "",
        "schema": "",
        "timeout_ms": 5000,
        **changes,
    }


def _policy(owner: homes.AccountHomes | None = None) -> policy.RootPolicy:
    # Exercise builders/account ports, never bypass _current to claim approval.
    value = object.__new__(policy.RootPolicy)
    value.account_homes = owner
    value.profiles = (_profile(),)
    return value


@dataclass
class ContextData:
    owner: homes.AccountHomes
    path: Path
    clock: list[int]


@pytest.fixture
def context_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ContextData:
    path = tmp_path / "public-context-DATA.json"
    path.write_bytes(_raw(_row()))
    path.chmod(0o444)
    clock = [_ISSUED + 1]
    value = object.__new__(homes.AccountHomes)

    def stamp() -> homes.KernelStamp:
        return homes.KernelStamp(_BOOT, "kernel-global", clock[0])

    def read(reference: str) -> bytes:
        assert reference == "status/codex_cli.json"
        return path.read_bytes()  # Declared DATA IO seam, no mount/custody claim.

    monkeypatch.setattr(value, "_stamp", stamp)
    monkeypatch.setattr(homes, "_read_context", read)
    return ContextData(value, path, clock)


def test_status_document_binds_exact_operation_and_is_immutable() -> None:
    row = _row()
    context = _decode(_raw(row))
    assert len(row) == 14
    assert context.operation_id == row["operation_id"]
    assert (context.mode, context.kind, context.model) == ("CALL", "STATUS", "")
    assert context.reference == "status/codex_cli.json"
    assert context.operation_id != row["core_signin_session_id"]
    with pytest.raises(TypeError):
        context.values["purpose"] = "LOGIN"  # type: ignore[index]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", "brain.account-login-context.v1"),
        ("purpose", "LOGIN"),
        ("runner_uid", True),
        ("runner_uid", 1131),
        ("provider_id", "claude_cli"),
        ("account_id", "acc_" + "2" * 26),
        ("core_signin_session_id", "cal_" + "1" * 26),
        ("account_add_record_hash", "unknown"),
        ("signin_admin_record_hash", "d" * 64),
        ("operation_id", "0" * 64),
        ("start_nonce", "e" * 32),
        ("boot_id", "00000000-0000-0000-0000-000000000000"),
        ("time_namespace", "time:[7]"),
        ("issued_mono_ns", True),
        ("expires_mono_ns", _ISSUED),
        ("expires_mono_ns", _ISSUED + homes.STAGING_CEILING_NS + 1),
    ],
)
def test_status_document_refuses_foreign_or_contradictory_lineage(
    field: str, value: object
) -> None:
    row = _row()
    row[field] = value
    with pytest.raises(homes.AccountError):
        _decode(_raw(row))


@pytest.mark.parametrize(
    "fault", ["extra", "missing", "noncanonical", "duplicate", "reference", "hash", "model"]
)
def test_status_closed_schema_and_reference_do_not_fallback(fault: str) -> None:
    row = _row()
    raw = _raw(row)
    if fault == "extra":
        row["model"] = "not-a-status-field"
        raw = _raw(row)
    elif fault == "missing":
        del row["purpose"]
        raw = _raw(row)
    elif fault == "noncanonical":
        raw = json.dumps(row).encode("ascii")
    elif fault == "duplicate":
        raw = raw[:-2] + b',"purpose":"POST_SIGNIN_STATUS"}\n'
    with pytest.raises(homes.AccountError):
        homes.decode_context(
            raw,
            provider=_PROVIDER,
            account_id=_ACCOUNT,
            mode="CALL",
            kind="STATUS",
            model="forbidden" if fault == "model" else "",
            reference="login/codex_cli.json" if fault == "reference" else "status/codex_cli.json",
            sha256="f" * 64 if fault == "hash" else hashlib.sha256(raw).hexdigest(),
            stamp=homes.KernelStamp(_BOOT, "kernel-global", _ISSUED + 1),
        )


def test_status_builder_is_model_free_bound_and_cannot_provision(context_data: ContextData) -> None:
    selected = _policy(context_data.owner)
    launch = selected._status(_request(), _profile())
    assert (launch.kind, launch.model, launch.timeout_ms, launch.account) == (
        "STATUS",
        "",
        5000,
        _profile().account,
    )
    assert launch.prompt == launch.system == launch.schema == b""
    raw = context_data.path.read_bytes()
    bound = selected._bound_launch(
        {
            "helper_version": 2,
            "account_id": _ACCOUNT,
            "context_ref": "status/codex_cli.json",
            "context_sha256": hashlib.sha256(raw).hexdigest(),
        },
        launch,
    )
    assert bound.home == Path("/home/ai/codex/accounts") / _ACCOUNT / "home"
    assert isinstance(bound.account_context, homes.AccountContext)
    assert bound.home_custody is None  # Selection is not preparation or a HOME proof.
    with pytest.raises(helper.HeldError):
        selected.status_fence(bound)  # No actual registered held HOME/claim.


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "gpt-DATA"},
        {"timeout_ms": True},
        {"timeout_ms": 0},
        {"timeout_ms": 300001},
        {"prompt": "unauthorized"},
        {"system": "x"},
        {"schema": "{}"},
        {"schema_id": "x"},
    ],
)
def test_status_builder_refuses_data_models_and_widened_timeouts(
    changes: dict[str, object],
) -> None:
    with pytest.raises(helper.HelperError):
        _policy()._status(_request(**changes), _profile())


@pytest.mark.parametrize(
    "fault", ["timeout-absent", "command-absent", "argv-model", "env-model", "owner-absent"]
)
def test_status_missing_production_prerequisite_stays_held(fault: str) -> None:
    value = _request()
    row = _profile()
    if fault == "timeout-absent":
        del value["timeout_ms"]
    if fault == "command-absent":
        row = replace(row, commands=())
    if fault == "argv-model":
        row = replace(row, commands=(("STATUS", ("login", "{model}")),))
    if fault == "env-model":
        row = replace(row, env=(("EXTRA", "{model}"),))
    if fault == "owner-absent":
        launch = _policy()._status(value, row)
        with pytest.raises(helper.HeldError):
            _policy()._bound_launch(
                {
                    "helper_version": 2,
                    "account_id": _ACCOUNT,
                    "context_ref": "status/codex_cli.json",
                    "context_sha256": "a" * 64,
                },
                launch,
            )
    else:
        with pytest.raises(helper.HelperError):
            _policy()._status(value, row)


def test_status_timeout_reads_current_file_and_only_narrows(context_data: ContextData) -> None:
    selected = _policy(context_data.owner)
    launch = selected._status(_request(), _profile())
    launch = replace(launch, account_context=_decode(context_data.path.read_bytes()))
    assert selected.status_timeout(launch) == 5000
    context_data.clock[0] = _EXPIRES - 1_500_000
    assert selected.status_timeout(launch) == 1
    context_data.clock[0] = _EXPIRES - 1
    with pytest.raises(helper.HeldError):
        selected.status_timeout(launch)
    context_data.clock[0] = _ISSUED + 1
    row = _row()
    row["start_nonce"] = "f" * 32
    context_data.path.chmod(0o600)
    context_data.path.write_bytes(_raw(row))
    context_data.path.chmod(0o444)
    with pytest.raises(helper.HeldError):
        selected.status_timeout(launch)


@pytest.mark.parametrize("result", [True, 0, -1, 5001, None])
def test_helper_rejects_missing_or_non_narrowing_status_deadline(result: object) -> None:
    class DataDeadline:
        def status_timeout(self, _launch: helper.Launch) -> object:
            return result

    launch = _policy()._status(_request(), _profile())
    with pytest.raises(helper.HeldError):
        helper._status_timeout(DataDeadline(), launch, 5000)  # type: ignore[arg-type]  # DATA deadline port, no Root factory.


@pytest.mark.parametrize("target_kind", ["regular", "symlink", "hardlink"])
def test_real_no_replace_preserves_existing_claim_or_alias(
    tmp_path: Path, target_kind: str
) -> None:
    # Native syscall primitive with owned tester DATA, not Root claim acceptance.
    source = tmp_path / "new"
    source.write_bytes(b"new-status-claim-DATA")
    target = tmp_path / "claim.json"
    other = tmp_path / "old"
    other.write_bytes(b"unknown-prior-claim")
    if target_kind == "regular":
        target.write_bytes(b"unknown-prior-claim")
    elif target_kind == "symlink":
        target.symlink_to(other)
    else:
        os.link(other, target)
    before = target.lstat()
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(homes.AccountHeldError, match="ACCOUNT_RECORD_ALREADY_EXISTS"):
            homes._rename_new(directory, "new", "claim.json")
        after = target.lstat()
        assert (after.st_dev, after.st_ino, after.st_mode, after.st_nlink) == (
            before.st_dev,
            before.st_ino,
            before.st_mode,
            before.st_nlink,
        )
        assert target.read_bytes() == b"unknown-prior-claim"
        assert source.read_bytes() == b"new-status-claim-DATA"
    finally:
        os.close(directory)


def test_status_claim_custody_owns_and_closes_real_descriptors(tmp_path: Path) -> None:
    context = _decode(_raw(_row()))
    directory = tmp_path / "held-DATA"
    directory.mkdir(mode=0o700)
    path = directory / "claim.json"
    path.write_bytes(b"claim-DATA")
    path.chmod(0o444)
    root = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    home = os.dup(root)
    catalog = os.dup(root)
    binding = homes._DirectoryBinding(
        directory, home, os.geteuid(), 0o700, (os.fstat(home).st_dev, os.fstat(home).st_ino)
    )
    custody = homes.StatusHomeIdentity(
        context, (binding,), b"catalog-DATA", catalog, root, "claim.json", b"claim-DATA"
    )
    owned = (home, catalog, custody.claim_descriptor, custody.claims_descriptor)
    assert all(os.fstat(fd).st_ino > 0 for fd in owned)
    custody.close()
    custody.close()
    for fd in owned:
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(fd)
        assert caught.value.errno == errno.EBADF
    assert os.fstat(root).st_ino == directory.stat().st_ino
    os.close(root)


@pytest.mark.parametrize("raw", [0, 256])
@pytest.mark.parametrize("fail", [False, True])
def test_status_postrun_fence_precedes_any_exited_observation(raw: int, fail: bool) -> None:
    class FenceData:
        def resolve(self, _request: bytes) -> helper.Launch:
            raise helper.HeldError("DATA has no production authority")

        def verify_tree(self, _launch: helper.Launch) -> None:
            raise helper.HeldError("DATA has no release approval")

        def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
            raise helper.HeldError("DATA cannot spawn a CLI")

        def status_fence(self, selected: helper.Launch) -> None:
            calls.append(selected)
            if fail:
                raise helper.HeldError("DATA changed current context")

    calls: list[helper.Launch] = []
    launch = _policy()._status(_request(), _profile())
    result = helper.Exit("EXITED", raw, 19)
    if fail:
        with pytest.raises(helper.HeldError):
            helper._status_result(FenceData(), launch, result)
    else:
        assert helper._status_result(FenceData(), launch, result) is result
    assert calls == [launch]
    assert result.wait_status == raw


def test_status_cancellation_preserves_terminal_cleanup_fact_without_success_fence() -> None:
    class AbsentFence:
        def resolve(self, _request: bytes) -> helper.Launch:
            raise helper.HeldError("DATA only")

        def verify_tree(self, _launch: helper.Launch) -> None:
            raise helper.HeldError("DATA only")

        def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
            raise helper.HeldError("DATA only")

    launch = _policy()._status(_request(), _profile())
    result = helper.Exit("CANCELLED", 15, 19)
    assert helper._status_result(AbsentFence(), launch, result) is result
    with pytest.raises(helper.HeldError):
        helper._status_result(AbsentFence(), launch, helper.Exit("EXITED", 0, 19))


@pytest.mark.parametrize("fault", ["closed", "whitespace", "newline", "escaped", "oversize"])
def test_status_private_metadata_requires_canonical_bounded_bytes(fault: str) -> None:
    value = _request()
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if fault == "whitespace":
        raw = json.dumps(value).encode("ascii")
    elif fault == "newline":
        raw += b"\n"
    elif fault == "escaped":
        raw = raw.replace(b'"CALL"', b'"\\u0043ALL"')
    elif fault == "oversize":
        raw += b" " * homes.CONTEXT_CAP
    if fault == "closed":
        policy._status_request(raw, value)
    else:
        with pytest.raises(helper.HelperError):
            policy._status_request(raw, value)
