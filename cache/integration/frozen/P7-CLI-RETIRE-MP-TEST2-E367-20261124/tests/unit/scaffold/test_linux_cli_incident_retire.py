"""Closed incident protocol DATA tests; no native Root/cleanup acceptance is supplied."""

from __future__ import annotations

import json
import shlex
from copy import deepcopy
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from scripts import linux_cli_incident_retire as incident
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from pathlib import Path

RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
LEGACY_RUN = "ROOT-SI9-ADV12-D856-R2-ARM-A--role-b9a7bf04603a4c8d4fe0b20efac2b0cb"
CENSUS_SHA = "a" * 64
PROGRAM_SHA = "b" * 64
SOURCE_HEAD = "c" * 40


def _ack() -> dict[str, object]:
    return {
        "format": "linux-gate.cli-incident-retire-ack.v1",
        "run": RUN,
        "target": "test2",
        "dev": 27,
        "ino": 36966953,
        "census_sha256": CENSUS_SHA,
        "program_sha256": PROGRAM_SHA,
        "source_head": SOURCE_HEAD,
    }


def _parse_ack(raw: bytes) -> dict[str, object]:
    return incident.parse_ack(
        raw,
        census_sha256=CENSUS_SHA,
        program_sha256=PROGRAM_SHA,
        source_head=SOURCE_HEAD,
    )


def _census() -> dict[str, object]:
    # These nested rows are declared parser DATA, not native custody/authentication.
    return {
        "format": "linux-gate.cli-incident-census.v1",
        "run": RUN,
        "target": "test2",
        "dev": 27,
        "ino": 36966953,
        "program_sha256": PROGRAM_SHA,
        "source_head": SOURCE_HEAD,
        "state": {
            "credentials": {"uid": [0, 0, 0], "gid": [0, 0, 0]},
            "boot_id": "bf5edb1e-b251-441e-b85f-64aefc464634",
            "namespaces": {},
            "bootstrap": {},
            "owner": {},
            "lock": {},
            "marker": {},
            "created": {},
            "owner_dead": True,
            "temp_absent": True,
            "entries": {"declared_test_data": {}},
            "prefixes_absent": True,
        },
    }


def _parse_census(raw: bytes) -> dict[str, object]:
    return incident.parse_census(raw, program_sha256=PROGRAM_SHA, source_head=SOURCE_HEAD)


def test_ack_requires_exact_current_census_program_and_source_binding() -> None:
    body = _ack()
    assert _parse_ack(incident.canonical(body)) == body
    for changed in (
        {"census_sha256": "d" * 64},
        {"program_sha256": "e" * 64},
        {"source_head": "f" * 40},
    ):
        with pytest.raises(ValueError, match="ROOT_ACK") as caught:
            _parse_ack(incident.canonical({**body, **changed}))
        assert caught.value.args == ("ROOT_ACK",)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", "linux-gate.role-retire-root-ack.v1"),
        ("run", LEGACY_RUN),
        ("run", RUN + "-other"),
        ("target", "test"),
        ("target", "test3"),
        ("target", "trader-vps"),
        ("dev", 28),
        ("dev", True),
        ("ino", 36966954),
        ("ino", "36966953"),
        ("census_sha256", "a" * 63),
        ("program_sha256", "B" * 64),
        ("source_head", "not-a-commit"),
    ],
)
def test_ack_rejects_other_incident_identity_or_unknown_binding(field: str, value: object) -> None:
    with pytest.raises(ValueError, match="ROOT_ACK") as caught:
        _parse_ack(incident.canonical({**_ack(), field: value}))
    assert caught.value.args == ("ROOT_ACK",)


@pytest.mark.parametrize("change", ["missing", "extra", "duplicate", "pretty", "invalid"])
def test_ack_rejects_ambiguous_or_noncanonical_external_bytes(change: str) -> None:
    body = _ack()
    if change == "missing":
        del body["census_sha256"]
        raw = incident.canonical(body)
    elif change == "extra":
        raw = incident.canonical({**body, "approved": True})
    elif change == "duplicate":
        raw = incident.canonical(body)[:-1] + b',"run":' + json.dumps(RUN).encode() + b"}"
    elif change == "pretty":
        raw = json.dumps(body, indent=2).encode()
    else:
        raw = b"not JSON"
    with pytest.raises(ValueError, match="ROOT_ACK") as caught:
        _parse_ack(raw)
    assert caught.value.args == ("ROOT_ACK",)


def test_census_parser_checks_binding_without_claiming_nested_data_native_auth() -> None:
    body = _census()
    assert _parse_census(incident.canonical(body)) == body
    for changed in (
        {"run": LEGACY_RUN},
        {"target": "test3"},
        {"dev": 28},
        {"ino": 36966954},
        {"program_sha256": "d" * 64},
        {"source_head": "e" * 40},
        {"unknown": True},
    ):
        with pytest.raises(ValueError, match="CENSUS") as caught:
            _parse_census(incident.canonical({**body, **changed}))
        assert caught.value.args == ("CENSUS",)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("owner_dead", False),
        ("temp_absent", False),
        ("prefixes_absent", False),
        ("credentials", {"uid": [1000, 1000, 1000], "gid": [0, 0, 0]}),
        ("boot_id", "unknown"),
        ("entries", {}),
        ("entries", []),
        ("marker", None),
        ("unknown", True),
    ],
)
def test_census_refuses_missing_required_fact_or_unbounded_record_shape(
    field: str, value: object
) -> None:
    body = deepcopy(_census())
    state = body["state"]
    assert isinstance(state, dict)
    state[field] = value
    with pytest.raises(ValueError, match="CENSUS") as caught:
        _parse_census(incident.canonical(body))
    assert caught.value.args == ("CENSUS",)


@pytest.mark.parametrize(
    ("phase", "census_sha", "head"),
    [
        ("other", None, SOURCE_HEAD),
        ("census", CENSUS_SHA, SOURCE_HEAD),
        ("retire", None, SOURCE_HEAD),
        ("retire", "bad", SOURCE_HEAD),
        ("census", None, "bad"),
    ],
)
def test_closed_command_refuses_invalid_phase_hash_or_source_before_remote(
    phase: str, census_sha: str | None, head: str
) -> None:
    with pytest.raises(ValueError, match="ARGUMENTS") as caught:
        incident.command(phase, census_sha256=census_sha, source_head=head)
    assert caught.value.args == ("ARGUMENTS",)


@pytest.mark.parametrize(("phase", "digest"), [("census", None), ("retire", CENSUS_SHA)])
def test_closed_command_uses_only_fixed_python_entry_and_bound_arguments(
    phase: str, digest: str | None
) -> None:
    words = shlex.split(incident.command(phase, census_sha256=digest, source_head=SOURCE_HEAD))
    assert words[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert phase in words[7:]
    assert SOURCE_HEAD in words[7:]
    assert len(words) <= 11


@pytest.mark.parametrize(
    ("phase", "has_ack"), [("other", False), ("census", True), ("retire", False)]
)
def test_invalid_phase_ack_combination_refuses_before_any_contact(
    tmp_path: Path, phase: str, has_ack: bool
) -> None:
    def forbidden_link(_name: str = "test2") -> None:
        raise AssertionError("invalid phase attempted router contact")

    tool = SimpleNamespace(EXIT_INFRA=3, RouterLink=SimpleNamespace(default=forbidden_link))
    ack = tmp_path / "root-ack.json" if has_ack else None
    assert (
        incident.main(phase, tmp_path / "evidence", ack, cast("ModuleType", tool))
        == tool.EXIT_INFRA
    )


@pytest.mark.parametrize(
    ("host", "port", "name"),
    [
        ("root@172.31.0.3", 22, "test"),
        ("root@172.31.0.5", 22, "test3"),
        ("root@172.31.0.2", 22, "test2"),
        ("root@172.31.0.9", 22, "test2"),
        ("root@trader-test2", 22, "test2"),
        ("root@172.31.0.4", True, "test2"),
        ("root@172.31.0.4", 22, "test3"),
    ],
)
def test_wrong_closed_incident_endpoint_refuses_before_target_probe_or_remote(
    tmp_path: Path, host: str, port: object, name: str
) -> None:
    """Routing DATA only; rejected endpoints never receive even the read-only probe."""
    contacts: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> None:
        contacts.append("contact")
        raise AssertionError("wrong endpoint reached a target probe or remote")

    endpoint = SimpleNamespace(host=host, port=port, name=name)
    link = SimpleNamespace(target=endpoint, remote=forbidden)
    tool = SimpleNamespace(
        EXIT_INFRA=3,
        InfraError=gate.InfraError,
        UsageError=gate.UsageError,
        RouterTarget=gate.RouterTarget,
        RouterLink=SimpleNamespace(default=lambda _name: link),
        _role_git_bytes=lambda *_arguments: SOURCE_HEAD.encode("ascii"),
        check_target=forbidden,
    )
    assert (
        incident.main("census", tmp_path / "evidence", None, cast("ModuleType", tool))
        == tool.EXIT_INFRA
    )
    assert contacts == []


def test_new_cli_is_separate_and_legacy_d856_refusal_is_unchanged(tmp_path: Path) -> None:
    values = gate._parser().parse_args(
        ["router-cli-incident-retire", "--phase", "census", "--evidence", str(tmp_path)]
    )
    assert (values.command, values.phase, values.evidence) == (
        "router-cli-incident-retire",
        "census",
        tmp_path,
    )
    with pytest.raises(gate.UsageError):
        gate.router_role_retire_main("census", RUN, tmp_path, None)
    with pytest.raises(SystemExit) as caught:
        gate._parser().parse_args(
            [
                "router-cli-incident-retire",
                "--phase",
                "census",
                "--evidence",
                str(tmp_path),
                "--target",
                "test",
            ]
        )
    assert caught.value.code == 2
