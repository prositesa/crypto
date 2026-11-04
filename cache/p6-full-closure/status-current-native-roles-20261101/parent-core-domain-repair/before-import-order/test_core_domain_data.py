"""Pure invented metadata DATA: these controls prove no native UID/namespace fact."""

from __future__ import annotations

import copy
import json
from typing import cast

import pytest

import core_domain_data as wire

SHA = "a" * 64


def record() -> dict[str, object]:
    identity = {
        "pid": 19,
        "start_ticks": 100,
        "uids": [1001] * 4,
        "gids": [1001] * 4,
        "groups": [1004, 1110],
        "caps": {name: 0 for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")},
        "nnp": 1,
    }
    return {
        "format": wire.FORMAT,
        "purpose": "FIXTURE_DATA_ONLY",
        "boot_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "time_namespace": "time:[1234]",
        "namespaces": {"pid": "pid:[21]", "mnt": "mnt:[22]", "user": "user:[23]"},
        "identity": identity,
        "reader_sha256": SHA,
        "role_closed_identity": copy.deepcopy(identity),
        "raw_wait_status": 0,
        "fd_inventory_held": True,
        "pidfd_closed": True,
        "channel_closed": True,
    }


@pytest.mark.parametrize("domain", ["time:[1234]", "kernel-global"])
def test_exact_fixture_data_roundtrip_is_not_authority(domain: str) -> None:
    value = record()
    value["time_namespace"] = domain
    encoded = wire.encode(value, SHA)
    assert len(encoded) == int.from_bytes(encoded[:4], "big") + 4
    assert wire.decode(encoded, SHA) == value
    assert value["purpose"] == "FIXTURE_DATA_ONLY"


@pytest.mark.parametrize(
    "fault",
    [
        "uid",
        "gid",
        "groups",
        "caps",
        "nnp",
        "pid",
        "birth",
        "bool-status",
        "failed-status",
        "fd",
        "channel",
        "inventory",
        "closed-identity",
        "domain",
        "boot",
        "source",
        "unknown",
        "purpose",
        "namespace",
    ],
)
def test_closed_provenance_fields_refuse_invalid_DATA(fault: str) -> None:
    value = record()
    own = cast("dict[str, object]", value["identity"])
    if fault == "uid":
        own["uids"] = [1000] * 4
    elif fault == "gid":
        own["gids"] = [1000] * 4
    elif fault == "groups":
        own["groups"] = [1110]
    elif fault == "caps":
        cast("dict[str, object]", own["caps"])["CapBnd"] = 1
    elif fault == "nnp":
        own["nnp"] = True
    elif fault == "pid":
        own["pid"] = 0
    elif fault == "birth":
        own["start_ticks"] = -1
    elif fault in {"bool-status", "failed-status"}:
        value["raw_wait_status"] = False if fault == "bool-status" else 256
    elif fault in {"fd", "channel", "inventory"}:
        value[
            {"fd": "pidfd_closed", "channel": "channel_closed", "inventory": "fd_inventory_held"}[
                fault
            ]
        ] = False
    elif fault == "closed-identity":
        cast("dict[str, object]", value["role_closed_identity"])["pid"] = 20
    elif fault == "domain":
        value["time_namespace"] = "global"
    elif fault == "boot":
        value["boot_id"] = "not-a-boot"
    elif fault == "source":
        value["reader_sha256"] = "b" * 64
    elif fault == "unknown":
        value["verified"] = True
    elif fault == "purpose":
        value["purpose"] = "ACCOUNT_READY"
    else:
        cast("dict[str, object]", value["namespaces"])["pid"] = "pid:[0]"
    with pytest.raises(wire.DomainDataError, match="^CORE_DOMAIN_DATA_REFUSED$"):
        wire.encode(value, SHA)


@pytest.mark.parametrize(
    "fault", ["truncated", "trailing", "oversize", "duplicate", "space", "float", "nan"]
)
def test_framing_canonical_EOF_and_numbers_refuse(fault: str) -> None:
    value = record()
    raw = wire.canonical(value)
    if fault == "truncated":
        frame = wire.encode(value, SHA)[:-1]
    elif fault == "trailing":
        frame = wire.encode(value, SHA) + b"R"
    elif fault == "oversize":
        frame = (wire.CAP + 1).to_bytes(4, "big") + b"x" * (wire.CAP + 1)
    else:
        if fault == "duplicate":
            raw = raw.replace(b"{", b'{"format":"duplicate",', 1)
        elif fault == "space":
            raw = json.dumps(value).encode("ascii")
        else:
            raw = raw.replace(
                b'"raw_wait_status":0',
                b'"raw_wait_status":' + (b"0.0" if fault == "float" else b"NaN"),
            )
        frame = len(raw).to_bytes(4, "big") + raw
    with pytest.raises(wire.DomainDataError):
        wire.decode(frame, SHA)
