"""Closed STATUS codec DATA only; no Session, receipt, CLI or readiness proof.

Synthetic identity/version values exercise only L0 construction and bytes. The
runtime/server/real producer and cleanup consumers are deliberately not invoked.
"""

from enum import IntEnum
from typing import Literal

import pytest
from pydantic import ValidationError

from trader_domain import brain_wire as bw
from trader_domain.brain_catalog import ProviderId
from trader_domain.canonical_json import canonical_bytes

Kind = Literal["check", "report"]
_ACCOUNT = "acc_" + "0" * 26
_SESSION = "sgn_" + "1" * 26
_OPERATION = "a" * 64
_CONTEXT = "b" * 64
_TREE = "c" * 64
_CHECK_FIELDS = {"operation_version", "account_id", "session_id", "operation_id", "context_sha256"}
_REPORT_FIELDS = {
    "operation_version",
    "session_id",
    "operation_id",
    "context_sha256",
    "provider_id",
    "account_id",
    "installed",
    "cli_version",
    "tree_sha256",
    "version_ok",
    "signed_in",
    "auth_method",
    "reason",
    "observed_utc_ns",
}


def _fields(kind: Kind, **changes: object) -> dict[str, object]:
    values: dict[str, object] = {
        "operation_version": 1,
        "account_id": _ACCOUNT,
        "session_id": _SESSION,
        "operation_id": _OPERATION,
        "context_sha256": _CONTEXT,
    }
    if kind == "report":
        values.update(
            provider_id=ProviderId.CODEX_CLI,
            installed=True,
            cli_version="0.162.1",
            tree_sha256=_TREE,
            version_ok=True,
            signed_in=True,
            auth_method="chatgpt",
            reason=None,
            observed_utc_ns=17,
        )
    values.update(changes)
    return values


def _model(kind: Kind) -> type[bw.WireModel]:
    return bw.AccountStatusCheckV1 if kind == "check" else bw.AccountStatusReportV1


def _verb(kind: Kind) -> bw.LinkVerb:
    return bw.LinkVerb.ACCOUNT_CHECK if kind == "check" else bw.LinkVerb.STATUS_REPORT


def _accept(kind: Kind) -> frozenset[bw.LinkVerb]:
    return bw.LINK_VERBS_TO_RUNNER if kind == "check" else bw.LINK_VERBS_TO_CORE


def _is_legacy_report(value: object) -> bool:
    return isinstance(value, bw.ProviderStatusReport)


def _is_status_operation(value: object) -> bool:
    return isinstance(value, (bw.AccountStatusCheckV1, bw.AccountStatusReportV1))


def _frame(kind: Kind) -> bw.LinkFrame:
    return bw.LinkFrame(_verb(kind), _model(kind).model_validate(_fields(kind), strict=True))


def _framed(payload: bytes) -> bytes:
    return len(payload).to_bytes(bw.FRAME_HEADER_BYTES, "big") + payload


def _wire(kind: Kind, fields: dict[str, object]) -> bytes:
    return _framed(canonical_bytes({"body": fields, "v": 1, "verb": _verb(kind)}))


@pytest.mark.parametrize("kind", ["check", "report"])
def test_operation_models_have_only_the_exact_required_fields(kind: Kind) -> None:
    model = _model(kind)
    expected = _CHECK_FIELDS if kind == "check" else _REPORT_FIELDS
    assert set(model.model_fields) == expected
    assert all(field.is_required() for field in model.model_fields.values())
    assert not issubclass(model, bw.ProviderStatusReport)
    assert not _is_legacy_report(_frame(kind).body)
    assert bw.WIRE_VERSION == 1
    assert bw.MAX_ACCOUNT_STATUS_BYTES == 8192
    assert bw.MAX_FRAME_BYTES == 512 * 1024


@pytest.mark.parametrize("kind", ["check", "report"])
def test_new_operation_round_trips_in_the_existing_canonical_envelope(kind: Kind) -> None:
    frame = _frame(kind)
    encoded = bw.encode_frame(frame)
    expected = _wire(kind, _fields(kind))
    assert encoded == expected
    decoded = bw.decode_frame(expected, accept=_accept(kind))
    assert type(decoded.body) is _model(kind)
    assert decoded == frame
    assert bw.encode_frame(decoded) == expected
    assert len(expected) - bw.FRAME_HEADER_BYTES <= bw.MAX_FRAME_BYTES


@pytest.mark.parametrize("kind", ["check", "report"])
def test_direction_tables_and_foreign_verb_body_pairs_remain_closed(kind: Kind) -> None:
    frame = _frame(kind)
    wrong_direction = bw.LINK_VERBS_TO_CORE if kind == "check" else bw.LINK_VERBS_TO_RUNNER
    with pytest.raises(bw.FrameError) as caught:
        bw.decode_frame(bw.encode_frame(frame), accept=wrong_direction)
    assert caught.value.fault is bw.FrameFault.UNKNOWN_VERB
    foreign = bw.LinkVerb.STATUS_REPORT if kind == "check" else bw.LinkVerb.ACCOUNT_CHECK
    with pytest.raises(bw.FrameError) as caught:
        bw.LinkFrame(foreign, frame.body)
    assert caught.value.fault is bw.FrameFault.BAD_BODY
    object.__setattr__(frame, "verb", foreign)
    with pytest.raises(bw.FrameError) as caught:
        bw.encode_frame(frame)
    assert caught.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize(
    "bad_version",
    [True, False, 0, 2, -1, 1.0, "1", None],
    ids=["true", "false", "zero", "two", "negative", "float", "text", "null"],
)
def test_operation_version_requires_exact_native_integer_one(
    kind: Kind, bad_version: object
) -> None:
    with pytest.raises(ValidationError):
        _model(kind).model_validate(_fields(kind, operation_version=bad_version), strict=True)


@pytest.mark.parametrize("kind", ["check", "report"])
def test_integer_enum_is_not_native_operation_version_or_an_encode_escape(kind: Kind) -> None:
    class One(IntEnum):
        VALUE = 1

    with pytest.raises(ValidationError):
        _model(kind).model_validate(_fields(kind, operation_version=One.VALUE), strict=True)
    frame = _frame(kind)
    object.__setattr__(frame.body, "operation_version", One.VALUE)
    with pytest.raises(bw.FrameError) as caught:
        bw.encode_frame(frame)
    assert caught.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
def test_missing_fields_and_nullable_account_are_never_defaults(kind: Kind) -> None:
    fields = _fields(kind)
    for name in fields:
        missing = {key: value for key, value in fields.items() if key != name}
        with pytest.raises(ValidationError) as absent:
            _model(kind).model_validate(missing, strict=True)
        assert any(error["loc"] == (name,) for error in absent.value.errors())
    with pytest.raises(ValidationError):
        _model(kind).model_validate(_fields(kind, account_id=None), strict=True)
    with pytest.raises(bw.FrameError) as caught:
        bw.decode_frame(_wire(kind, _fields(kind, account_id=None)), accept=_accept(kind))
    assert caught.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
def test_unrecognized_authority_or_path_fields_are_refused_without_values(kind: Kind) -> None:
    marker = "SYNTHETIC_PRIVATE_INPUT_DATA"
    for name in ("context_ref", "runner_uid", "start_nonce", "model", "path", "terminal", "human"):
        fields = _fields(kind, **{name: marker})
        with pytest.raises(ValidationError):
            _model(kind).model_validate(fields, strict=True)
        with pytest.raises(bw.FrameError) as caught:
            bw.decode_frame(_wire(kind, fields), accept=_accept(kind))
        assert caught.value.fault is bw.FrameFault.BAD_BODY
        assert marker not in str(caught.value)


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize("bad_version", [True, 0, "1", None])
def test_malformed_versioned_body_never_calls_the_legacy_decoder(
    kind: Kind,
    bad_version: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_legacy(*_args: object, **_kwargs: object) -> bw.WireModel:
        raise AssertionError("a malformed versioned body reached the legacy decoder")

    legacy = bw.AccountCheck if kind == "check" else bw.ProviderStatusReport
    monkeypatch.setattr(legacy, "model_validate_json", forbidden_legacy)
    with pytest.raises(bw.FrameError) as caught:
        bw.decode_frame(
            _wire(kind, _fields(kind, operation_version=bad_version)), accept=_accept(kind)
        )
    assert caught.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
def test_unversioned_partial_operation_cannot_become_a_versioned_message(kind: Kind) -> None:
    fields = _fields(kind)
    fields.pop("operation_version")
    with pytest.raises(bw.FrameError) as caught:
        bw.decode_frame(_wire(kind, fields), accept=_accept(kind))
    assert caught.value.fault is bw.FrameFault.BAD_BODY
    # An exact old shape is still old DATA, never an implicit V1 status permission.
    legacy_fields: dict[str, object]
    legacy_type: type[bw.WireModel]
    if kind == "check":
        legacy_fields = {"account_id": _ACCOUNT}
        legacy_type = bw.AccountCheck
    else:
        legacy_fields = {name: fields[name] for name in bw.ProviderStatusReport.model_fields}
        legacy_type = bw.ProviderStatusReport
    decoded = bw.decode_frame(_wire(kind, legacy_fields), accept=_accept(kind))
    assert type(decoded.body) is legacy_type
    assert not _is_status_operation(decoded.body)


@pytest.mark.parametrize(
    "changes",
    [
        {"installed": False},
        {"cli_version": None},
        {"tree_sha256": None},
        {"installed": False, "cli_version": None, "tree_sha256": None},
    ],
)
def test_new_report_preserves_existing_installed_value_consistency(
    changes: dict[str, object],
) -> None:
    fields = _fields("report", **changes)
    projected = {name: fields[name] for name in bw.ProviderStatusReport.model_fields}
    with pytest.raises(ValidationError):
        bw.ProviderStatusReport.model_validate(projected, strict=True)
    with pytest.raises(ValidationError):
        bw.AccountStatusReportV1.model_validate(fields, strict=True)


@pytest.mark.parametrize("signed_in", [False, None])
def test_unknown_or_signed_out_report_remains_data_without_a_pass(signed_in: bool | None) -> None:
    fields = _fields(
        "report", signed_in=signed_in, auth_method=None, reason=bw.BrainReason.NOT_SIGNED_IN
    )
    report = bw.AccountStatusReportV1.model_validate(fields, strict=True)
    decoded = bw.decode_frame(
        bw.encode_frame(bw.LinkFrame(bw.LinkVerb.STATUS_REPORT, report)),
        accept=bw.LINK_VERBS_TO_CORE,
    )
    assert type(decoded.body) is bw.AccountStatusReportV1
    assert decoded.body.signed_in is signed_in
    assert decoded.body.reason is bw.BrainReason.NOT_SIGNED_IN
    assert not _is_legacy_report(decoded.body)


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize(
    "corruption",
    [
        "copy-extra",
        "copy-invalid",
        "construct-missing",
        "construct-version",
        "dict-extra",
        "extra-slot",
    ],
)
def test_unsafe_model_construction_and_mutation_cannot_bypass_encode(
    kind: Kind, corruption: str
) -> None:
    frame = _frame(kind)
    if corruption == "copy-extra":
        body = frame.body.model_copy(update={"unexpected": "SYNTHETIC_DATA"})
    elif corruption == "copy-invalid":
        body = frame.body.model_copy(update={"account_id": None})
    elif corruption == "construct-missing":
        data = _fields(kind)
        data.pop("session_id")
        body = _model(kind).model_construct(_fields_set=set(data), **data)
    elif corruption == "construct-version":
        body = _model(kind).model_construct(
            _fields_set=set(_fields(kind)), **_fields(kind, operation_version=True)
        )
    elif corruption == "dict-extra":
        body = frame.body
        body.__dict__["unexpected"] = "SYNTHETIC_DATA"
    else:
        body = frame.body
        object.__setattr__(body, "__pydantic_extra__", {"unexpected": "SYNTHETIC_DATA"})
    object.__setattr__(frame, "body", body)
    with pytest.raises(bw.FrameError) as caught:
        bw.encode_frame(frame)
    assert caught.value.fault is bw.FrameFault.BAD_BODY
    assert "SYNTHETIC_DATA" not in str(caught.value)


@pytest.mark.parametrize("kind", ["check", "report"])
def test_new_type_subclasses_never_enter_exact_frame_admission(kind: Kind) -> None:
    class DerivedCheck(bw.AccountStatusCheckV1):
        pass

    class DerivedReport(bw.AccountStatusReportV1):
        pass

    derived = DerivedCheck if kind == "check" else DerivedReport
    body = derived.model_validate(_fields(kind), strict=True)
    with pytest.raises(bw.FrameError) as caught:
        bw.LinkFrame(_verb(kind), body)
    assert caught.value.fault is bw.FrameFault.BAD_BODY
    frame = _frame(kind)
    object.__setattr__(frame, "body", body)
    with pytest.raises(bw.FrameError) as caught:
        bw.encode_frame(frame)
    assert caught.value.fault is bw.FrameFault.BAD_BODY


@pytest.mark.parametrize("kind", ["check", "report"])
def test_operation_body_cap_is_inclusive_and_never_changes_legacy_caps(
    kind: Kind,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = _frame(kind)
    raw = bw.encode_frame(frame)
    size = len(canonical_bytes(_fields(kind)))
    assert size < bw.MAX_ACCOUNT_STATUS_BYTES == 8192
    # A tightened unit-only ceiling exercises the real bound on valid small DATA.
    # It never widens production8192 or fabricates a valid oversized field.
    monkeypatch.setattr(bw, "MAX_ACCOUNT_STATUS_BYTES", size)
    assert bw.encode_frame(frame) == raw
    assert bw.decode_frame(raw, accept=_accept(kind)) == frame
    monkeypatch.setattr(bw, "MAX_ACCOUNT_STATUS_BYTES", size - 1)
    for action in (
        lambda: bw.encode_frame(frame),
        lambda: bw.decode_frame(raw, accept=_accept(kind)),
    ):
        with pytest.raises(bw.FrameError) as caught:
            action()
        assert caught.value.fault is bw.FrameFault.TOO_LARGE
    legacy = bw.LinkFrame(bw.LinkVerb.ACCOUNT_CHECK, bw.AccountCheck(account_id=_ACCOUNT))
    monkeypatch.setattr(bw, "MAX_ACCOUNT_STATUS_BYTES", 1)
    old = bw.encode_frame(legacy)
    assert bw.decode_frame(old, accept=bw.LINK_VERBS_TO_RUNNER) == legacy


@pytest.mark.parametrize("kind", ["check", "report"])
@pytest.mark.parametrize(
    "fault",
    ["duplicate", "fraction", "nan", "infinity", "BOM", "UTF8", "junk", "whitespace", "escaped"],
)
def test_noncanonical_or_ambiguous_wire_bytes_never_enter_an_operation(
    kind: Kind, fault: str
) -> None:
    payload = _wire(kind, _fields(kind))[bw.FRAME_HEADER_BYTES :]
    expected = bw.FrameFault.NOT_JSON
    if fault == "duplicate":
        payload = payload.replace(
            b'"operation_version":1', b'"operation_version":1,"operation_version":1'
        )
    elif fault in {"fraction", "nan", "infinity"}:
        token = {"fraction": b"1.0", "nan": b"NaN", "infinity": b"Infinity"}[fault]
        payload = payload.replace(b'"operation_version":1', b'"operation_version":' + token)
    elif fault == "BOM":
        payload = b"\xef\xbb\xbf" + payload
    elif fault == "UTF8":
        payload = payload.replace(b'"operation_id":"a', b'"operation_id":"\xff')
    elif fault == "junk":
        payload += b"{}"
    elif fault == "whitespace":
        payload = b" " + payload
        expected = bw.FrameFault.NOT_CANONICAL
    else:
        payload = payload.replace(b'"account_id":"acc_', b'"account_id":"\\u0061cc_')
        expected = bw.FrameFault.NOT_CANONICAL
    with pytest.raises(bw.FrameError) as caught:
        bw.decode_frame(_framed(payload), accept=_accept(kind))
    assert caught.value.fault is expected


def test_legacy_check_and_report_mapping_and_exact_golden_bytes_stay_unchanged() -> None:
    assert bw.LINK_BODY_MODELS[bw.LinkVerb.ACCOUNT_CHECK] is bw.AccountCheck
    assert bw.LINK_BODY_MODELS[bw.LinkVerb.STATUS_REPORT] is bw.ProviderStatusReport
    check_payload = (
        '{"body":{"account_id":"' + _ACCOUNT + '"},"v":1,"verb":"account.check"}'
    ).encode("ascii")
    check = bw.LinkFrame(bw.LinkVerb.ACCOUNT_CHECK, bw.AccountCheck(account_id=_ACCOUNT))
    assert bw.encode_frame(check) == _framed(check_payload)
    report_fields = {name: _fields("report")[name] for name in bw.ProviderStatusReport.model_fields}
    report = bw.ProviderStatusReport.model_validate(report_fields, strict=True)
    report_payload = (
        '{"body":{"account_id":"' + _ACCOUNT + '","auth_method":"chatgpt","cli_version":"0.162.1",'
        '"installed":true,"observed_utc_ns":17,"provider_id":"codex_cli","reason":null,'
        '"signed_in":true,"tree_sha256":"'
        + _TREE
        + '","version_ok":true},"v":1,"verb":"status.report"}'
    ).encode("ascii")
    assert bw.encode_frame(bw.LinkFrame(bw.LinkVerb.STATUS_REPORT, report)) == _framed(
        report_payload
    )
    decoded = bw.decode_frame(_framed(report_payload), accept=bw.LINK_VERBS_TO_CORE)
    assert type(decoded.body) is bw.ProviderStatusReport
    assert not _is_status_operation(decoded.body)
