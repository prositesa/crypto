"""Independent Core DATA/custody tests; synthetic rows are not approved releases."""

from __future__ import annotations

import copy
import hashlib
from dataclasses import fields
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from pathlib import Path

import pytest
from deploy.router import brain_release as release_producer

from trader.sys.service import brain_installation as installation
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_specs import SPECS
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock

_BOOT = "01234567-89ab-cdef-0123-456789abcdef"
_NOW = 1_000_000_000
_TIME = "time:[12345]"


def _projection() -> dict[str, object]:
    release: dict[str, object] = {
        "sv": "1.2.3",
        "seq": 7,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
        "receipt_sha256": "c" * 64,
    }
    observations = [
        {
            "format": "brain.startup.v1",
            "provider_id": provider.value,
            "runner_uid": UID_OF[provider] + 30,
            "cli_uid": UID_OF[provider],
            **release,
            "tree_pin_sha256": "d" * 64,
            "tree_sha256": "d" * 64,
            "cli_version": SPECS[provider].version_pin,
            "stdout_sha256": "e" * 64,
            "stderr_sha256": "f" * 64,
            "measured_mono_ns": _NOW - 1,
        }
        for provider in (ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI)
    ]
    return {
        "format": "brain.installation.v1",
        "boot_id": _BOOT,
        "time_namespace": _TIME,
        "published_mono_ns": _NOW,
        "observation_max_age_ms": 300_000,
        "release": release,
        "observations": observations,
    }


def _decode(value: dict[str, object]) -> object:
    return installation.decode_specs(
        canonical_bytes(value) + b"\n",
        now_mono_ns=_NOW,
        boot_id=_BOOT,
        time_namespace=_TIME,
        max_age_ms=300_000,
    )


def test_only_actual_projection_tree_changes_existing_spec_fields_and_absent_stays_absent() -> None:
    value = _projection()
    result = installation.decode_specs(
        canonical_bytes(value) + b"\n",
        now_mono_ns=_NOW,
        boot_id=_BOOT,
        time_namespace=_TIME,
        max_age_ms=300_000,
    )
    assert set(result) == {ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI}
    assert ProviderId.AGY_CLI not in result
    for provider, spec in result.items():
        assert spec.tree_sha256 == "d" * 64
        assert SPECS[provider].tree_sha256 is None
        for field in fields(spec):
            if field.name != "tree_sha256":
                assert getattr(spec, field.name) == getattr(SPECS[provider], field.name)
    with pytest.raises(TypeError):
        result[ProviderId.AGY_CLI] = SPECS[ProviderId.AGY_CLI]  # type: ignore[index]


_DELETE = object()


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("approved",), True),
        (("format",), "unknown"),
        (("boot_id",), "f" * 36),
        (("time_namespace",), "time:[9999]"),
        (("observations",), []),
        (("observations", 0, "stdout_sha256"), _DELETE),
        (("observations", 0, "model"), "invented"),
        (("observations", 0, "tree_sha256"), "0" * 64),
        (("observations", 0, "cli_uid"), 1103),
        (("observations", 0, "cli_uid"), True),
        (("observations", 0, "runner_uid"), 1101),
        (("observations", 0, "cli_version"), "999.0.0"),
        (("observations", 0, "receipt_sha256"), "0" * 64),
        (("observations", 0, "seq"), True),
        (("observations", 0, "stdout_sha256"), "G" * 64),
        (("observations", 0, "provider_id"), "ollama"),
        (("published_mono_ns",), _NOW + 1),
        (("observations", 0, "measured_mono_ns"), False),
        (("observation_max_age_ms",), True),
        (("observation_max_age_ms",), 0),
        (("release", "approved"), True),
    ],
)
def test_closed_projection_rejects_partial_mismatched_or_fabricated_rows(
    path: tuple[str | int, ...],
    bad: object,
) -> None:
    value = _projection()
    target: object = value
    for part in path[:-1]:
        target = (
            cast("dict[str, object]", target)[part]
            if type(part) is str
            else cast("list[object]", target)[cast("int", part)]
        )
    leaf = cast("str", path[-1])
    if bad is _DELETE:
        cast("dict[str, object]", target).pop(leaf)
    else:
        cast("dict[str, object]", target)[leaf] = bad
    with pytest.raises(installation.InstallationUnavailableError):
        _decode(value)


@pytest.mark.parametrize("duplicate", [False, True])
def test_duplicate_or_unsorted_provider_list_refuses_without_partial_result(
    duplicate: bool,
) -> None:
    value = _projection()
    rows = cast("list[dict[str, object]]", value["observations"])
    if duplicate:
        rows.append(copy.deepcopy(rows[0]))
    else:
        rows.reverse()
    with pytest.raises(installation.InstallationUnavailableError):
        _decode(value)


def test_stale_observation_refuses_even_when_projection_was_just_published() -> None:
    value = _projection()
    value["observation_max_age_ms"] = 1
    cast("list[dict[str, object]]", value["observations"])[0]["measured_mono_ns"] = 0
    with pytest.raises(installation.InstallationUnavailableError):
        _decode(value)


@pytest.mark.parametrize(
    "kind", ["no-lf", "whitespace", "duplicate", "bool-max", "widen", "stale-max"]
)
def test_noncanonical_data_and_caller_ceiling_cannot_extend_trusted_freshness(kind: str) -> None:
    raw = canonical_bytes(_projection()) + b"\n"
    now = _NOW
    age: int = 300_000
    if kind == "no-lf":
        raw = raw[:-1]
    elif kind == "whitespace":
        raw = b" " + raw
    elif kind == "duplicate":
        raw = raw.replace(b'"seq":7', b'"seq":7,"seq":7', 1)
    elif kind == "bool-max":
        age = True
    elif kind == "widen":
        now += 300_001 * 1_000_000
        age = 600_000
    else:
        now += 2_000_000
        age = 1
    with pytest.raises(installation.InstallationUnavailableError):
        installation.decode_specs(
            raw, now_mono_ns=now, boot_id=_BOOT, time_namespace=_TIME, max_age_ms=age
        )


def test_actual_mount_parser_demands_exact_single_readonly_mount() -> None:
    row = "1 2 0:3 / /run/trader-brain-installed ro,relatime - tmpfs none rw\n"
    assert installation.readonly_mount(row)
    assert not installation.readonly_mount(row + row)
    assert not installation.readonly_mount(row.replace("ro,relatime", "rw,relatime"))
    assert not installation.readonly_mount(row.replace("/run/trader-brain-installed", "/run"))


def test_missing_readonly_mount_refuses_before_any_projection_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Declared mount DATA fixture, not a claimed kernel/RouterOS mount observation.
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(
        "1 2 0:3 / /run/trader-brain-installed rw - tmpfs none rw\n", encoding="utf-8"
    )
    monkeypatch.setattr(installation, "MOUNTINFO", mountinfo)

    def forbidden() -> None:
        raise AssertionError("unsafe mount must refuse before opening projection")

    monkeypatch.setattr(installation, "_protected_projection", forbidden)
    with pytest.raises(installation.InstallationUnavailableError, match="SHARED_RO_MOUNT_REQUIRED"):
        installation.installed_specs(ManualClock(0), max_age_ms=300_000)


def _projection_for_producer_slot(sv: str) -> dict[str, object]:
    """Synthetic producer-shaped receipt DATA, never a signature/approval claim."""
    value = _projection()
    receipt = release_producer._canonical(
        {
            "format": 1,
            "sv": sv,
            "seq": 7,
            "bundle_sha256": "a" * 64,
            "table_sha256": "b" * 64,
        }
    )
    digest = hashlib.sha256(receipt).hexdigest()
    release = cast("dict[str, object]", value["release"])
    release.update({"sv": sv, "receipt_sha256": digest})
    for row in cast("list[dict[str, object]]", value["observations"]):
        row.update({"sv": sv, "receipt_sha256": digest})
    return value


@pytest.mark.parametrize("sv", ["offline-fixture-1", "sv-1", "s" * 64, "1" + "v" * 63])
def test_core_accepts_actual_release_producer_slot_grammar(sv: str) -> None:
    # This exercises the real producer's closed statement codec, not a copied regex.
    statement = release_producer._canonical({"sv": sv, "seq": 7, "bundle_sha256": "a" * 64})
    assert release_producer._statement(statement) == (sv, "a" * 64, 7)
    result = installation.decode_specs(
        canonical_bytes(_projection_for_producer_slot(sv)) + b"\n",
        now_mono_ns=_NOW,
        boot_id=_BOOT,
        time_namespace=_TIME,
        max_age_ms=300_000,
    )
    assert set(result) == {ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI}
    assert all(spec.tree_sha256 == "d" * 64 for spec in result.values())


@pytest.mark.parametrize("sv", ["../sv-1", "sv/1", "sv\\1", "/sv-1", "1" + "v" * 64])
def test_core_rejects_slots_refused_by_actual_release_producer(sv: str) -> None:
    statement = release_producer._canonical({"sv": sv, "seq": 7, "bundle_sha256": "a" * 64})
    with pytest.raises(release_producer.ReleaseError):
        release_producer._statement(statement)
    with pytest.raises(installation.InstallationUnavailableError):
        installation.decode_specs(
            canonical_bytes(_projection_for_producer_slot(sv)) + b"\n",
            now_mono_ns=_NOW,
            boot_id=_BOOT,
            time_namespace=_TIME,
            max_age_ms=300_000,
        )
