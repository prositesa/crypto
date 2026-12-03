"""Paired current STATUS v2 DATA only; no permit, native peer or completed receipt."""

import hashlib
import json
from enum import IntEnum
from typing import Literal

import pytest
from pydantic import ValidationError

from trader_domain import brain_wire as bw
from trader_domain.brain_catalog import ProviderId
from trader_domain.canonical_json import canonical_bytes

Kind = Literal["check", "report"]
_ACCOUNT = "acc_" + "0" * 26
_OPERATION = "a" * 64
_CONTEXT = "b" * 64
_GOLDEN = {
    "check": "9cc002962c7fd7e98eb148a963bf089daac94eb2c5a74c28ad88a998115147cd",
    "report": "a5757070de293337f402321dffd5d467f2c76dc476c7582cac71092077c04ae3",
}


def _fields(kind: Kind, **changes: object) -> dict[str, object]:
    values: dict[str, object] = {
        "operation_version": 2,
        "account_id": _ACCOUNT,
        "operation_id": _OPERATION,
        "context_sha256": _CONTEXT,
    }
    if kind == "report":
        values.update(
            provider_id=ProviderId.CODEX_CLI,
            installed=True,
            cli_version="0.162.1",
            tree_sha256="c" * 64,
            version_ok=True,
            signed_in=True,
            auth_method="chatgpt",
            reason=None,
            observed_utc_ns=17,
        )
    values.update(changes)
    return values


def _model(kind: Kind) -> type[bw.WireModel]:
    return bw.AccountStatusCheckV2 if kind == "check" else bw.AccountStatusReportV2


def _verb(kind: Kind) -> bw.LinkVerb:
    return bw.LinkVerb.ACCOUNT_CHECK if kind == "check" else bw.LinkVerb.STATUS_REPORT


def _accept(kind: Kind) -> frozenset[bw.LinkVerb]:
    return bw.LINK_VERBS_TO_RUNNER if kind == "check" else bw.LINK_VERBS_TO_CORE


def _payload(kind: Kind, fields: dict[str, object]) -> bytes:
    return canonical_bytes({"body": fields, "v": 1, "verb": _verb(kind)})


def _frame(payload: bytes) -> bytes:
    return len(payload).to_bytes(bw.FRAME_HEADER_BYTES, "big") + payload


@pytest.mark.parametrize("kind", ["check", "report"])
def test_current_v2_has_literal_golden_exact_keys_and_original_frame_direction(kind: Kind) -> None:
    fields = _fields(kind)
    model = _model(kind)
    assert set(model.model_fields) == set(fields)
    assert all(item.is_required() for item in model.model_fields.values())
    assert "session_id" not in fields
    assert not issubclass(model, bw.ProviderStatusReport)
    body = model.model_validate(fields, strict=True)
    native = bw.LinkFrame(_verb(kind), body)
    payload = _payload(kind, fields)
    independent = json.dumps(
        {"body": fields, "v": 1, "verb": _verb(kind)},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    assert payload == independent
    assert hashlib.sha256(payload).hexdigest() == _GOLDEN[kind]
    encoded = bw.encode_frame(native)
    assert encoded == _frame(payload)
    assert bw.decode_frame(encoded, accept=_accept(kind)) == native
    assert type(bw.decode_frame(encoded, accept=_accept(kind)).body) is model
    opposite = bw.LINK_VERBS_TO_CORE if kind == "check" else bw.LINK_VERBS_TO_RUNNER
    with pytest.raises(bw.FrameError) as wrong_direction:
        bw.decode_frame(encoded, accept=opposite)
    assert wrong_direction.value.fault is bw.FrameFault.UNKNOWN_VERB


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize("version", [True, False, 1, 0, 3, -1, 2.0, "2", None])
def test_current_operation_version_requires_native_integer_two(kind: Kind, version: object) -> None:
    model = _model(kind)
    assert (
        model.model_validate(_fields(kind), strict=True).model_dump(mode="python")[
            "operation_version"
        ]
        == 2
    )
    with pytest.raises(ValidationError):
        model.model_validate(_fields(kind, operation_version=version), strict=True)


@pytest.mark.parametrize("kind", ["check", "report"])
def test_integer_enum_cannot_escape_current_version_during_encode(kind: Kind) -> None:
    class Two(IntEnum):
        VALUE = 2

    model = _model(kind)
    with pytest.raises(ValidationError):
        model.model_validate(_fields(kind, operation_version=Two.VALUE), strict=True)
    body = model.model_validate(_fields(kind), strict=True)
    native = bw.LinkFrame(_verb(kind), body)
    object.__setattr__(body, "operation_version", Two.VALUE)
    with pytest.raises(bw.FrameError) as error:
        bw.encode_frame(native)
    assert error.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize(
    "extra", ["session_id", "core_signin_session_id", "context_ref", "paired", "model"]
)
def test_foreign_signin_or_authority_fields_are_refused(kind: Kind, extra: str) -> None:
    marker = "SYNTHETIC_PRIVATE_FIELD_DATA"
    fields = _fields(kind, **{extra: marker})
    model = _model(kind)
    with pytest.raises(ValidationError):
        model.model_validate(fields, strict=True)
    with pytest.raises(bw.FrameError) as error:
        bw.decode_frame(_frame(_payload(kind, fields)), accept=_accept(kind))
    assert error.value.fault is bw.FrameFault.BAD_BODY
    assert marker not in str(error.value)


@pytest.mark.parametrize("kind", ["check", "report"])
def test_missing_fields_and_mutated_model_cannot_silently_drop_data(kind: Kind) -> None:
    fields = _fields(kind)
    model = _model(kind)
    for key in fields:
        with pytest.raises(ValidationError) as error:
            model.model_validate({k: v for k, v in fields.items() if k != key}, strict=True)
        assert any(item["loc"] == (key,) for item in error.value.errors())
    native = bw.LinkFrame(_verb(kind), model.model_validate(fields, strict=True))
    object.__setattr__(native.body, "session_id", "sgn_" + "0" * 26)
    with pytest.raises(bw.FrameError) as encoded:
        bw.encode_frame(native)
    assert encoded.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
def test_old_v1_bytes_and_validator_stay_distinct_from_current_v2(kind: Kind) -> None:
    old_model = bw.AccountStatusCheckV1 if kind == "check" else bw.AccountStatusReportV1
    old_fields = _fields(kind, operation_version=1, session_id="sgn_" + "1" * 26)
    old = bw.LinkFrame(_verb(kind), old_model.model_validate(old_fields, strict=True))
    expected = _frame(_payload(kind, old_fields))
    assert bw.encode_frame(old) == expected
    assert type(bw.decode_frame(expected, accept=_accept(kind)).body) is old_model
    # Change only the version of a fully valid old record: a missing SID must
    # not hide an accidentally widened original version1 validator.
    with pytest.raises(ValidationError):
        old_model.model_validate({**old_fields, "operation_version": 2}, strict=True)
    with pytest.raises(ValidationError):
        old_model.model_validate(_fields(kind), strict=True)
    with pytest.raises(ValidationError):
        _model(kind).model_validate(old_fields, strict=True)
    with pytest.raises(bw.FrameError) as missing_sid:
        bw.decode_frame(
            _frame(_payload(kind, _fields(kind, operation_version=1))), accept=_accept(kind)
        )
    assert missing_sid.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize("fault", ["duplicate", "whitespace", "float", "unknown_version"])
def test_new_frames_refuse_ambiguous_noncanonical_and_unsupported_versions(
    kind: Kind, fault: str
) -> None:
    payload = _payload(kind, _fields(kind))
    if fault == "duplicate":
        payload = payload.replace(
            b'"operation_version":2', b'"operation_version":2,"operation_version":2'
        )
    elif fault == "whitespace":
        payload = b" " + payload
    elif fault == "float":
        payload = payload.replace(b'"operation_version":2', b'"operation_version":2.0')
    else:
        payload = _payload(kind, _fields(kind, operation_version=3))
    with pytest.raises(bw.FrameError):
        bw.decode_frame(_frame(payload), accept=_accept(kind))


def test_current_report_reuses_original_installed_consistency_without_legacy_inheritance() -> None:
    fields = _fields("report", installed=False)
    with pytest.raises(ValidationError):
        bw.AccountStatusReportV2.model_validate(fields, strict=True)
    with pytest.raises(ValidationError):
        bw.ProviderStatusReport.model_validate(
            {name: fields[name] for name in bw.ProviderStatusReport.model_fields}, strict=True
        )


def test_current_account_status_wire_pins_its_subject_constants() -> None:
    assert set(bw.LINK_VERBS_TO_CORE) == {
        "hello",
        "call.result",
        "signin.event",
        "status.report",
        "install.event",
    }
    assert set(bw.LINK_VERBS_TO_RUNNER) == {
        "call.request",
        "call.cancel",
        "signin.start",
        "signin.code",
        "signin.cancel",
        "signout",
        "account.check",
        "probe.canary",
        "call.invoke.v1",
        "call.invoke.v2",
    }
