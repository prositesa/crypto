# ruff: noqa: INP001, S101, SLF001, PLR2004
"""Source proposal; execute only after P6 owner integrates on native Linux.

These tests isolate call ordering and refusal transitions. They do not replace
native no-follow/FS/reap tests, authoritative gates, or the existing installer tests.
"""

from types import SimpleNamespace

import pytest
from deploy.router import brain_cli_install as installer
from deploy.router import supervisor as k
from deploy.router import supervisor_image as image


def intent() -> k.CliInstallIntent:
    return k.CliInstallIntent(
        "1" * 32,
        "2" * 64,
        64,
        "3" * 64,
        "4" * 64,
        42,
        77,
        "11111111-1111-1111-1111-111111111111",
        "pid:[1]",
    )


def test_intent_rejects_caller_path_or_changed_row() -> None:
    raw = intent().to_bytes()
    assert k.CliInstallIntent.from_bytes(raw) == intent()
    for mutated in (
        raw.replace(b'"claude_cli"', b'"codex_cli"'),
        raw.replace(b'"2.1.292"', b'"2.1.293"'),
        raw.replace(b'"format":', b'"path":"/tmp/bundle","format":'),
        raw[:-1],
    ):
        with pytest.raises(k.SupervisorError):
            k.CliInstallIntent.from_bytes(mutated)


def kernel_owner(
    monkeypatch: pytest.MonkeyPatch, *, fail: bool = False
) -> tuple[k.Supervisor, list[str]]:
    order: list[str] = []
    ticket = intent()
    child = k.Child(55, 56, None, 57)
    generation = SimpleNamespace()

    class Owner:
        install_timeout_ms = 500

        def admit_install(self, _generation: object, _now: int) -> k.CliInstallIntent:
            order.append("durable-admit")
            return ticket

        def start_install(
            self, _generation: object, _intent: object, _now: int, publish: object
        ) -> None:
            order.append("fork")
            publish(child)
            order.append("close-incoming")
            if fail:
                raise OSError("incoming close unconfirmed")

        def unknown_install(self, _intent: object) -> None:
            order.append("unknown")

        def install_status(self, *, accepted: bool) -> dict[str, object]:
            return {"accepted": accepted}

    root = object.__new__(k.Supervisor)
    root._cli_install_owner = Owner()
    root._installation_run = None
    root._installation_held = False
    root._installation_lease = None
    root._installation_publication = None
    root._pid_receipt_confirmed = True
    root._helper_cleanup_until = None
    root.stopping_at = None
    root._generation = lambda _now: generation
    root._installation_cancel = lambda _run, _now: order.append("cancel-owned-child")
    monkeypatch.setattr(k, "_source_root_peer", lambda _connection: (1, (), 99))
    monkeypatch.setattr(k.os, "close", lambda _fd: None)
    monkeypatch.setattr(k.os, "waitid", lambda *_args: None)
    monkeypatch.setattr(k.os, "get_blocking", lambda _fd: False)
    monkeypatch.setattr(k.os, "get_inheritable", lambda _fd: False)
    return root, order


def test_explicit_event_admits_before_fork_and_retains_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, order = kernel_owner(monkeypatch)
    assert root._cli_install_request(object(), "cli-install", 100) == {"accepted": True}
    assert order == ["durable-admit", "fork", "close-incoming"]
    assert root._installation_run.intent == intent()


def test_post_fork_close_failure_keeps_child_and_latches_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, order = kernel_owner(monkeypatch, fail=True)
    with pytest.raises(OSError, match="incoming close unconfirmed"):
        root._cli_install_request(object(), "cli-install", 100)
    assert order == ["durable-admit", "fork", "close-incoming", "unknown", "cancel-owned-child"]
    assert root._installation_run.child.pid == 55
    assert root._installation_held


def test_status_never_admits_or_forks(monkeypatch: pytest.MonkeyPatch) -> None:
    root, order = kernel_owner(monkeypatch)
    root._cli_install_request(object(), "cli-install-status", 100)
    assert order == []
    assert root._installation_run is None


def test_intent_publication_failure_latches_before_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    owner = object.__new__(image.BrainCliInstallRequestOwner)
    owner._kernel = k
    owner._install_latched = owner._install_preparing = False
    owner._install_stage = "UNARMED"
    owner._common = lambda _generation: None
    row = SimpleNamespace(tar_sha256="3" * 64, installed_tree_sha256="4" * 64)
    owner._installer = SimpleNamespace(
        _approved=lambda *_args: row,
        _read_intake=lambda *_args: b"a" * 64,
        CliInstallError=installer.CliInstallError,
    )
    owner._install_fact = lambda *_args: (_ for _ in ()).throw(OSError("fsync"))
    monkeypatch.setattr(
        k,
        "image_role_identity",
        lambda _pid: (
            "11111111-1111-1111-1111-111111111111",
            42,
            77,
            1,
            "pid:[1]",
        ),
    )
    with pytest.raises(OSError, match="fsync"):
        owner.admit_install(SimpleNamespace(ready_mono_ns=10), 20)
    assert owner._install_latched
    assert owner._install_stage == "UNKNOWN_HELD"
    assert owner.admit_install(SimpleNamespace(ready_mono_ns=10), 20) is None


def test_consumer_uses_original_installer_with_bound_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    ticket = intent()
    calls: list[object] = []
    monkeypatch.setattr(installer, "_handoff_context", lambda: (ticket, b"intent"))
    monkeypatch.setattr(installer, "_handoff_kernel", lambda: k)
    monkeypatch.setattr(installer, "_handoff_record", calls.append)

    def original(
        provider: str, version: str, *, expected_bundle: tuple[str, int]
    ) -> dict[str, str]:
        calls.append((provider, version, expected_bundle))
        return {"status": "CLI_TREE_INSTALLED", "installed_tree_sha256": ticket.tree_sha256}

    monkeypatch.setattr(installer, "install_from_intake", original)
    result = installer.install_from_handoff()
    assert calls == [
        ("claude_cli", "2.1.292", (ticket.bundle_sha256, ticket.bundle_bytes)),
        b"intent",
    ]
    assert result["operation_id"] == ticket.operation_id
    assert result["activated"] is result["executed"] is False


def test_finish_retires_every_descriptor_when_unknown_journal_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _order = kernel_owner(monkeypatch)
    closed: list[int] = []
    root._generation = lambda _now: None
    root._cli_install_owner.unknown_install = lambda _intent: (_ for _ in ()).throw(
        OSError("unknown fsync")
    )
    run = k._InstallationRun(k.Child(55, 56, None, 57), object(), None, 1, 2, intent=intent())
    run.wait_status, run.eof = 1, True
    root._installation_run = run
    monkeypatch.setattr(k.os, "close", closed.append)
    with pytest.raises(ExceptionGroup, match="finish and journal failures"):
        root._cli_install_finish(run, 100)
    assert closed == [56, 57]
    assert run.child.log_fd == -1
    assert run.child.pid_fd is None
    assert root._installation_run is None
    assert root._installation_held


def test_cancel_signals_owned_child_despite_unknown_journal_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _order = kernel_owner(monkeypatch)
    root._installation_owner = SimpleNamespace(helper_cleanup_timeout_ms=20)
    root._installation_cancel = k.Supervisor._installation_cancel.__get__(root)
    root._installation_retry = lambda _now: 200
    root._installation_capture = lambda _run: None
    root._cli_install_owner.unknown_install = lambda _intent: (_ for _ in ()).throw(
        OSError("unknown fsync")
    )
    signals: list[int] = []
    monkeypatch.setattr(k, "_signal_group", lambda pid, _number: signals.append(pid))
    run = k._InstallationRun(k.Child(55, 56, None, 57), object(), None, 1, 2, intent=intent())
    with pytest.raises(OSError, match="unknown fsync"):
        root._installation_cancel(run, 100)
    assert run.cancelled_at == 100
    assert run.cleanup_deadline == 20_000_100
    assert signals == [55]
