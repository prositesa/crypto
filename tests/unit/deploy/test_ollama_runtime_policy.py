# Standalone IMAGE tests follow the existing deploy namespace convention.
# ruff: noqa: INP001
"""Closed optional DATA and caller projection; no HUMAN source or runtime grant."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_root_policy as root
from deploy.router import brain_runtime_policy as policy
from deploy.router import brain_spawn_helper as helper
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from tests.unit.deploy.test_brain_runtime_policy import _EXPECTED, _canonical

if TYPE_CHECKING:
    from collections.abc import Iterator

_LOCAL: dict[str, int] = {
    "num_thread": 3,
    "num_ctx": 8192,
    "num_predict": 512,
    "timeout_s": 120,
    "max_response_bytes": 131072,
}
_FLAGS = (
    "--local-num-thread",
    "3",
    "--local-num-ctx",
    "8192",
    "--local-num-predict",
    "512",
    "--local-timeout-s",
    "120",
    "--local-max-response-bytes",
    "131072",
)


def test_absent_local_block_preserves_exact_old_v1_bytes_and_clock_budgets() -> None:
    original = _canonical(_EXPECTED)
    assert policy.defaults().encode() == original
    decoded = policy.decode(original)
    assert decoded.ollama_local_limits is None
    assert decoded.encode() == original
    assert root._decode_clock_budgets(original) == (5000, 120000)
    with pytest.raises(policy.RuntimePolicyError) as missing:
        decoded.ollama_runner_arguments()
    assert missing.value.args == ("RUNTIME_POLICY_LOCAL_LIMITS_UNAVAILABLE",)


def test_explicit_closed_local_values_round_trip_without_changing_transport() -> None:
    data = _canonical({**_EXPECTED, "ollama_local_limits": _LOCAL})
    decoded = policy.decode(data)
    assert decoded.ollama_local_limits == policy.OllamaLocalLimits(3, 8192, 512, 120, 131072)
    assert decoded.encode() == data
    assert decoded.runner_arguments() == policy.defaults().runner_arguments()
    assert decoded.version_arguments() == policy.defaults().version_arguments()
    assert decoded.ollama_runner_arguments() == _FLAGS
    assert root._decode_clock_budgets(data) == (5000, 120000)


@pytest.mark.parametrize("field", tuple(_LOCAL))
def test_each_missing_local_field_is_refused_without_defaults(field: str) -> None:
    values = dict(_LOCAL)
    del values[field]
    data = _canonical({**_EXPECTED, "ollama_local_limits": values})
    with pytest.raises(policy.RuntimePolicyError) as refused:
        policy.decode(data)
    assert refused.value.args == ("RUNTIME_POLICY_SCHEMA_REFUSED",)
    with pytest.raises(helper.HeldError):
        root._decode_clock_budgets(data)


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("num_thread", 1, 16),
        ("num_ctx", 1, 131072),
        ("num_predict", 1, 32768),
        ("timeout_s", 60, 900),
        ("max_response_bytes", 1, 4194304),
    ],
)
def test_local_values_keep_exact_strict_engineering_bounds(field: str, low: int, high: int) -> None:
    for valid in (low, high):
        data = _canonical({**_EXPECTED, "ollama_local_limits": {**_LOCAL, field: valid}})
        assert policy.decode(data).encode() == data
        assert root._decode_clock_budgets(data) == (5000, 120000)
    for invalid in (low - 1, high + 1, True, False, None, "1", 1.0):
        data = _canonical({**_EXPECTED, "ollama_local_limits": {**_LOCAL, field: invalid}})
        with pytest.raises(policy.RuntimePolicyError) as refused:
            policy.decode(data)
        assert refused.value.args == ("RUNTIME_POLICY_VALUE_REFUSED",)
        expected = helper.HelperError if type(invalid) is float else helper.HeldError
        with pytest.raises(expected) as root_refusal:
            root._decode_clock_budgets(data)
        assert root_refusal.value.args == (
            "non-finite or floating policy value"
            if type(invalid) is float
            else "protected Ollama limit value unavailable",
        )


@pytest.mark.parametrize("value", [None, True, [], {}, {**_LOCAL, "model": "caller"}])
def test_null_partial_extra_or_nonobject_block_never_grants_authority(value: object) -> None:
    data = _canonical({**_EXPECTED, "ollama_local_limits": value})
    with pytest.raises(policy.RuntimePolicyError) as refused:
        policy.decode(data)
    assert refused.value.args == ("RUNTIME_POLICY_SCHEMA_REFUSED",)
    with pytest.raises(helper.HeldError):
        root._decode_clock_budgets(data)


def test_nested_duplicate_and_noncanonical_values_remain_refused() -> None:
    original = _canonical({**_EXPECTED, "ollama_local_limits": _LOCAL})
    duplicate = original.replace(b'"num_thread":3', b'"num_thread":3,"num_thread":3')
    for data in (duplicate, b" " + original, original.rstrip(b"\n")):
        with pytest.raises(policy.RuntimePolicyError) as refused:
            policy.decode(data)
        assert refused.value.args == ("RUNTIME_POLICY_SCHEMA_REFUSED",)
        with pytest.raises((helper.HelperError, helper.HeldError)):
            root._decode_clock_budgets(data)


def test_publish_uses_original_publication_path_and_only_explicit_local_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []

    @contextmanager
    def parent() -> Iterator[int]:
        events.append("parent")
        yield 42

    def publish(directory: int, data: bytes) -> None:
        assert directory == 42
        events.append(data)

    monkeypatch.setattr(policy, "_require_root", lambda: events.append("root"))
    monkeypatch.setattr(policy, "_parent", parent)
    monkeypatch.setattr(policy, "_read_existing", lambda _directory: None)
    monkeypatch.setattr(policy, "_publish_absent", publish)
    assert policy.publish() == Path("/run/brain/runtime-policy.json")
    assert events == ["root", "parent", _canonical(_EXPECTED)]
    events.clear()
    local = policy.OllamaLocalLimits(3, 8192, 512, 120, 131072)
    assert policy.publish(ollama_local_limits=local) == Path("/run/brain/runtime-policy.json")
    assert events == ["root", "parent", _canonical({**_EXPECTED, "ollama_local_limits": _LOCAL})]


def _services() -> tuple[image.ActiveRelease, image.BrainRelease]:
    return (
        image.ActiveRelease(Path("/data/releases/9.8.7"), 1700000000),
        image.BrainRelease(Path("/opt/brain-sb/1.2.3"), "1.2.3", 4, "a" * 64, "b" * 64),
    )


def test_original_brain_services_adds_five_flags_only_to_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = replace(
        policy.defaults(), ollama_local_limits=policy.OllamaLocalLimits.from_fields(_LOCAL)
    )
    loads: list[str] = []

    def load() -> policy.RuntimePolicy:
        loads.append("protected policy")
        return settings

    monkeypatch.setattr(image._RUNTIME_POLICY, "load", load)
    program, trusted = _services()
    services = image.brain_services(
        cast("image.Kernel", kernel), program, trusted, ("codex_cli", "ollama")
    )
    assert loads == ["protected policy"]
    remote, local = services.specs[-2:]
    assert remote.name == "runner@codex_cli"
    assert local.name == "runner@ollama"
    assert remote.argv[-10:] == policy.defaults().runner_arguments()
    assert local.argv[-20:] == (*policy.defaults().runner_arguments(), *_FLAGS)
    assert not any(argument.startswith("--local-") for argument in remote.argv)


def test_nonollama_uses_unchanged_flags_without_reading_local_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden() -> policy.RuntimePolicy:
        raise AssertionError("non-Ollama must not read optional local policy")

    monkeypatch.setattr(image._RUNTIME_POLICY, "load", forbidden)
    program, trusted = _services()
    services = image.brain_services(cast("image.Kernel", kernel), program, trusted, ("codex_cli",))
    assert services.specs[-1].argv[-10:] == policy.defaults().runner_arguments()


def test_ollama_missing_values_remains_held_before_service_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(image._RUNTIME_POLICY, "load", policy.defaults)
    program, trusted = _services()
    with pytest.raises(image.ImageError) as held:
        image.brain_services(cast("image.Kernel", kernel), program, trusted, ("ollama",))
    assert held.value.args == ("IMAGE Ollama local settings unavailable",)
