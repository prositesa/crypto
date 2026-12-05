"""Private C5 codec: strict bytes/forged models, no native peer or provider authority."""

import json

import pytest
from pydantic import ValidationError

from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_records import AdminVerb, SwitchReason
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES, READ_ONLY_VERBS, WireError


def write() -> aw.AdminWrite:
    return aw.AdminWrite(
        v=1,
        request_id="admin-1",
        verb=AdminVerb.CYCLE_SET,
        device_id="synthetic-portal",
        provider_id=None,
        if_settings_sha256="a" * 64,
        changes=(aw.SettingChange(key="ai.early.cadence_s", value=1200),),
    )


def test_exact_private_verbs_and_canonical_roundtrip_leave_public_table_unchanged() -> None:
    assert aw.READ_VERBS == (
        "brain.status",
        "brain.stream",
        "brain.scoreboard",
        "brain.calibration",
        "brain.log",
        "brain.discussion",
    )
    assert tuple(v.value for v in AdminVerb) == (
        "brain.provider.enable",
        "brain.provider.disable",
        "brain.account.add",
        "brain.signin.start",
        "brain.signin.code",
        "brain.signin.cancel",
        "brain.account.activate",
        "brain.account.signout",
        "brain.account.remove",
        "brain.test",
        "brain.roles.set",
        "brain.cycle.set",
        "brain.cli.activate",
    )
    assert READ_ONLY_VERBS == (
        "health",
        "market.snapshot",
        "market.subscribe",
        "trade.universe",
        "trade.detail",
    )
    for message in (write(), aw.AdminRead(v=1, request_id="read-1", verb="brain.status")):
        encoded = aw.encode_request(message)
        assert aw.decode_request(encoded) == message
        assert encoded[4:] == canonical_bytes(message.model_dump(mode="python"))
        assert aw.is_brain_frame(encoded)


@pytest.mark.parametrize(
    "attack",
    [
        "bool_version",
        "actor",
        "uid",
        "credential",
        "verb",
        "missing",
        "float",
        "duplicate",
        "oversize_text",
    ],
)
def test_client_cannot_add_identity_secret_unknown_verb_or_coerce_value(attack: str) -> None:
    values = json.loads(aw.encode_request(write())[4:])
    if attack == "bool_version":
        values["v"] = True
    elif attack == "actor":
        values["actor"] = "HUMAN"
    elif attack == "uid":
        values["uid"] = 1002
    elif attack == "credential":
        values["code"] = "synthetic-never-a-code-field"
    elif attack == "verb":
        values["verb"] = "brain.go_live"
    elif attack == "missing":
        del values["device_id"]
    elif attack == "float":
        values["changes"][0]["value"] = 1200.0
    elif attack == "duplicate":
        values["changes"] *= 2
    else:
        values["changes"][0]["value"] = "x" * 129
    # Ordinary JSON preserves the float witness; canonical framing is checked too.
    payload = json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(WireError):
        aw.decode_request(len(payload).to_bytes(4, "big") + payload)


@pytest.mark.parametrize("attack", ["top", "nested", "provider_enum", "verb_enum"])
def test_existing_frozen_instances_reenter_native_and_nested_validation(attack: str) -> None:
    message = write()
    if attack == "top":
        object.__setattr__(message, "v", True)
    elif attack == "nested":
        object.__setattr__(message.changes[0], "value", 1.25)
    elif attack == "provider_enum":
        object.__setattr__(message, "provider_id", ProviderId.CLAUDE_CLI.value)
    else:
        object.__setattr__(message, "verb", AdminVerb.CYCLE_SET.value)
    with pytest.raises(WireError):
        aw.encode_request(message)


@pytest.mark.parametrize("attack", ["duplicate_json", "whitespace", "truncated", "zero", "cap"])
def test_frame_bounds_and_canonical_json_are_enforced_before_authority(attack: str) -> None:
    frame = aw.encode_request(write())
    if attack == "duplicate_json":
        body = frame[4:-1] + b',"v":1}'
        frame = len(body).to_bytes(4, "big") + body
    elif attack == "whitespace":
        body = frame[4:] + b" "
        frame = len(body).to_bytes(4, "big") + body
    elif attack == "truncated":
        frame = frame[:-1]
    elif attack == "zero":
        frame = bytes(4)
    else:
        frame = (MAX_FRAME_BYTES + 1).to_bytes(4, "big")
    with pytest.raises(WireError):
        aw.decode_request(frame)


def test_changes_cap_and_native_types_have_no_unbounded_arbitrary_json_container() -> None:
    with pytest.raises(ValidationError):
        aw.AdminWrite(
            v=1,
            request_id="bound",
            verb=AdminVerb.CYCLE_SET,
            device_id="synthetic-portal",
            provider_id=None,
            if_settings_sha256="a" * 64,
            changes=tuple(aw.SettingChange(key=f"ai.test.n{i}", value=i) for i in range(65)),
        )
    with pytest.raises(ValidationError):
        aw.SettingChange.model_validate(
            {"key": "ai.early.cadence_s", "value": {"unbounded": [1, 2]}}
        )


def test_private_v2_tuple_roundtrip_does_not_expand_scalar_v1() -> None:
    message = aw.AdminWriteV2(
        v=2,
        request_id="tuple-2",
        verb=AdminVerb.CYCLE_SET,
        device_id="synthetic-portal",
        provider_id=None,
        if_settings_sha256="a" * 64,
        changes=(
            aw.SettingChangeV2(key="ai.early.symbols", value=("BTCUSDT", "ETHUSDT")),
            aw.SettingChangeV2(key="ai.early.horizons_s", value=(3600, 14400)),
        ),
    )
    frame = aw.encode_request(message)
    assert aw.decode_request(frame) == message
    raw = json.loads(frame[4:])
    raw["v"] = 1
    payload = canonical_bytes(raw)
    with pytest.raises(WireError):
        aw.decode_request(len(payload).to_bytes(4, "big") + payload)
    for value in ((True,), (1.5,), ("x", 1), ("x",) * 9):
        with pytest.raises(ValidationError):
            aw.SettingChangeV2.model_validate(
                {"key": "ai.early.symbols", "value": value}, strict=True
            )


@pytest.mark.parametrize("field", ["v", "storage_revision", "settings_revision"])
def test_private_v2_reply_rejects_boolean_revision(field: str) -> None:
    body = {
        "v": 2,
        "request_id": "reply-2",
        "verb": "brain.reply",
        "state": "CURRENT",
        "generation": 0,
        "settings_sha256": "a" * 64,
        "journal_hash": "0" * 64,
        "values": (),
        "dispatch_capability": "UNVERIFIED",
        "storage_revision": 2,
        "settings_revision": 2,
    }
    body[field] = True
    with pytest.raises(ValidationError):
        aw.AdminStateV2.model_validate(body, strict=True)


CODE = "Synthetic-PasteCode-7Q2xK9"
SESSION = "sgn_" + "0" * 26
ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"


def action(verb: AdminVerb, **fields: object) -> aw.AdminActionV2:
    body: dict[str, object] = {
        "v": 2,
        "request_id": "action-2",
        "verb": verb,
        "device_id": "synthetic-portal",
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": None,
        "plan": None,
        "switch_reason": None,
        "session_id": None,
    }
    body.update(fields)
    return aw.AdminActionV2.model_validate(body, strict=True)


@pytest.mark.parametrize(
    ("verb", "fields"),
    [
        (AdminVerb.ACCOUNT_ADD, {"plan": VendorPlan.CLAUDE_TEAM}),
        (AdminVerb.ACCOUNT_ACTIVATE, {"account_id": ACCOUNT, "switch_reason": SwitchReason.OTHER}),
        (AdminVerb.ACCOUNT_REMOVE, {"account_id": ACCOUNT}),
        (AdminVerb.ACCOUNT_SIGNOUT, {"account_id": ACCOUNT}),
        (AdminVerb.SIGNIN_START, {"account_id": ACCOUNT}),
        (AdminVerb.SIGNIN_CANCEL, {"session_id": SESSION}),
    ],
)
def test_each_action_carries_exactly_its_fields_and_roundtrips(
    verb: AdminVerb, fields: dict[str, object]
) -> None:
    message = action(verb, **fields)
    frame = aw.encode_request(message)
    assert aw.decode_request(frame) == message
    assert aw.is_brain_frame(frame)
    extra: dict[str, object] = (
        {"plan": VendorPlan.CLAUDE_TEAM} if "plan" not in fields else {"account_id": ACCOUNT}
    )
    with pytest.raises(ValidationError):
        action(verb, **fields, **extra)
    with pytest.raises(ValidationError):
        action(verb)
    for missing in fields:
        # A non-empty SUBSET of the verb's fields is refused too, one field at a time.
        with pytest.raises(ValidationError):
            action(verb, **{name: value for name, value in fields.items() if name != missing})


@pytest.mark.parametrize(
    "verb",
    [
        AdminVerb.PROVIDER_ENABLE,
        AdminVerb.CYCLE_SET,
        AdminVerb.SIGNIN_CODE,
        AdminVerb.TEST,
        AdminVerb.CLI_ACTIVATE,
    ],
)
def test_settings_code_test_and_cli_verbs_are_not_actions(verb: AdminVerb) -> None:
    assert verb not in aw.ACTION_VERBS
    with pytest.raises(ValidationError):
        action(verb, account_id=ACCOUNT)


def test_pasted_code_is_bounded_and_never_in_repr_errors_or_other_messages() -> None:
    message = aw.AdminSignInCodeV2(
        v=2,
        request_id="code-2",
        verb="brain.signin.code",
        device_id="synthetic-portal",
        provider_id=ProviderId.CLAUDE_CLI,
        session_id=SESSION,
        code=CODE,
    )
    frame = aw.encode_request(message)
    assert aw.decode_request(frame) == message
    assert CODE not in repr(message)
    for bad in ("short7x", "has a space-1234", "x" * 2049, CODE + "é"):
        with pytest.raises(ValidationError) as caught:
            aw.AdminSignInCodeV2.model_validate({**message.model_dump(), "code": bad}, strict=True)
        assert bad not in str(caught.value)
    assert "code" not in aw.AdminActionV2.model_fields
    assert "code" not in aw.AdminWriteV2.model_fields
    raw = json.loads(frame[4:])
    raw["code"] = "Leaked code 12345"
    payload = canonical_bytes(raw)
    with pytest.raises(WireError) as error:
        aw.decode_request(len(payload).to_bytes(4, "big") + payload)
    assert "Leaked" not in str(error.value)


def test_action_reply_defers_only_a_switch_and_v1_refusals_keep_their_five_codes() -> None:
    body: dict[str, object] = {
        "v": 2,
        "request_id": "reply-2",
        "verb": "brain.action",
        "action": AdminVerb.ACCOUNT_ACTIVATE,
        "state": "DEFERRED",
        "journal_hash": "a" * 64,
        "accounts_sha256": "b" * 64,
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "session_id": None,
        "effective_utc_ns": None,
    }
    reply = aw.AdminActionStateV2.model_validate(body, strict=True)
    assert aw.decode_reply(aw.encode_reply(reply)) == reply
    for verb in (AdminVerb.ACCOUNT_ADD, AdminVerb.SIGNIN_CODE):
        with pytest.raises(ValidationError):
            aw.AdminActionStateV2.model_validate({**body, "action": verb}, strict=True)
    with pytest.raises(ValidationError):
        aw.AdminActionStateV2.model_validate(
            {**body, "action": AdminVerb.CYCLE_SET, "state": "APPLIED"}, strict=True
        )
    with pytest.raises(ValidationError):
        aw.AdminRefused.model_validate(
            {"v": 1, "request_id": "old", "verb": "brain.refused", "code": "SWITCH_TOO_SOON"},
            strict=True,
        )
    new = aw.AdminRefusedV2(v=2, request_id="new", verb="brain.refused", code="SWITCH_TOO_SOON")
    assert aw.decode_reply(aw.encode_reply(new)) == new
