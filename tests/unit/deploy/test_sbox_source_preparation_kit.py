# Existing deploy tests use namespace imports without a package initializer.
# ruff: noqa: INP001
"""Public kit ordering and closed wrapper DATA routing, not native Root authority."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest
from deploy.router import supervisor_image as image


def test_interim_kit_keeps_readonly_v0_and_prepare_between_brain_and_vps_stop() -> None:
    text = Path("deploy/router/SI9_SOURCE_PREPARATION.md").read_text(encoding="utf-8")
    observe = text.index("## V0: observe only")
    transition = text.index("## V1:")
    brain = text.index("1. Stop Brain", transition)
    prepare = text.index("trader-vault prepare-sbox-import", brain)
    vps = text.index("6. Stop VPS", prepare)
    move = text.index("V2 move the original environment", vps)
    assert observe < transition < brain < prepare < vps < move
    assert "five-second vault lock" in text
    assert "It does not reseal data" in text
    assert "generation, ciphertext, backups and previous images" in text
    assert "UNKNOWN_HELD" in text
    assert "final keyless architecture policy is a separate unimplemented" in text


@pytest.mark.parametrize(
    ("stage", "expected"), [("QUIESCING", 78), ("UNKNOWN_HELD", 78), ("PREPARED", 0)]
)
@pytest.mark.parametrize(
    ("arguments", "verb"),
    [
        (("prepare-sbox-import",), "sbox-source-prepare"),
        (("prepare-sbox-import", "status"), "sbox-source-status"),
    ],
)
def test_wrapper_routes_only_closed_transition_and_does_not_claim_held_success(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stage: str,
    expected: int,
    arguments: tuple[str, ...],
    verb: str,
) -> None:
    calls: list[str] = []
    data_kernel = object()
    monkeypatch.setattr(image, "load_kernel", lambda: data_kernel)
    reply: dict[str, object] = {
        "format": "trader.vps.sbox-source.v1",
        "operation_id": "a" * 32,
        "stage": stage,
        "generation": None,
        "accepted": True,
    }

    def exchange(actual: image.Kernel, selected: str) -> dict[str, object]:
        assert actual is cast("image.Kernel", data_kernel)
        calls.append(selected)
        return reply

    monkeypatch.setattr(image, "_source_control", exchange)
    assert image._wrapper("vault", arguments) == expected
    assert calls == [verb]
    assert json.loads(capsys.readouterr().out) == reply


@pytest.mark.parametrize(
    "arguments",
    [
        ("prepare-sbox-import", "/caller/path"),
        ("prepare-sbox-import", "status", "extra"),
        ("prepare-sbox-import", "--pid=1"),
    ],
)
def test_transition_wrapper_rejects_caller_authority_before_kernel_load(
    monkeypatch: pytest.MonkeyPatch,
    arguments: tuple[str, ...],
) -> None:
    def forbidden() -> image.Kernel:
        raise AssertionError("rejected caller data must not load native kernel")

    monkeypatch.setattr(image, "load_kernel", forbidden)
    with pytest.raises(image.ImageError, match="arguments refused"):
        image._wrapper("vault", arguments)



def test_kit_keeps_actual_storage_layout_as_deployment_hold_not_runtime_repair() -> None:
    text = Path("deploy/router/SI9_SOURCE_PREPARATION.md").read_text(encoding="utf-8")
    assert "UID1000:GID1000" in text
    assert "mode750" in text
    assert "`/data/state` absent" in text
    assert "Migration use must stay HELD" in text
    assert "Do not auto-chown, adopt, move or redesign existing production data" in text
    assert "Docker and trader-test fixtures do not prove" in text
