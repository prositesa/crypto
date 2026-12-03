"""Private C5 codec: strict bytes/forged models, no native peer or provider authority."""

import json
from datetime import date

import pytest
from pydantic import ValidationError

from tests.unit.domain import test_brain_portal_view as portal_data
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_portal_view import PortalLastState, PortalRead
from trader_domain.brain_records import AdminVerb, ProviderBookState, SwitchReason
from trader_domain.brain_status import ProviderDisplay
from trader_domain.brain_wire import SignInState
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


def portal_read() -> aw.AdminPortalReadV2:
    return aw.AdminPortalReadV2(
        v=2,
        request_id="portal-read1",
        verb="brain.status",
        projection="private-portal/v1",
        query=PortalRead(provider_id=portal_data.P, account_id=portal_data._id(1)),
    )


def portal_reply() -> aw.AdminPortalStateV2:
    row = portal_data._account(terms=portal_data._terms(checked_utc=date(2026, 11, 13)))
    return aw.AdminPortalStateV2(
        v=2,
        request_id="portal-read1",
        verb="brain.reply",
        projection="private-portal/v1",
        query=portal_read().query,
        view=portal_data._view(accounts=(row,)),
    )


def test_private_projection_golden_is_tagged_and_bare_status_stays_legacy() -> None:
    expected = bytes.fromhex(
        "000001267b2270726f6a656374696f6e223a22707269766174652d706f7274616c2f7631222c227175657279223a7b226163636f756e745f6964223a226163635f3030303030303030303030303030303030303030303030303031222c2261667465725f6163636f756e745f6964223a6e756c6c2c2265787065637465645f6a6f75726e616c5f746970223a6e756c6c2c2265787065637465645f73657474696e67735f67656e65726174696f6e223a6e756c6c2c22706167655f73697a65223a36342c2270726f76696465725f6964223a22636c617564655f636c69222c2273657373696f6e5f6964223a6e756c6c7d2c22726571756573745f6964223a22706f7274616c2d7265616431222c2276223a322c2276657262223a22627261696e2e737461747573227d"
    )
    assert aw.encode_request(portal_read()) == expected
    assert aw.decode_request(expected) == portal_read()
    legacy = aw.AdminReadV2(v=2, request_id="portal-read1", verb="brain.status")
    old = b'{"request_id":"portal-read1","v":2,"verb":"brain.status"}'
    assert aw.encode_request(legacy) == len(old).to_bytes(4, "big") + old
    assert type(aw.decode_request(aw.encode_request(legacy))) is aw.AdminReadV2
    assert aw.PRIVATE_ADMIN_READER_REVISION == 2


def test_private_projection_dates_roundtrip_json_without_changing_legacy_pack() -> None:
    message = portal_reply()
    encoded = aw.encode_reply(message)
    decoded = aw.decode_reply(encoded)
    assert type(decoded) is aw.AdminPortalStateV2
    assert decoded == message
    assert decoded.query == portal_read().query
    assert decoded.view.accounts[0].terms.checked_utc == date(2026, 11, 13)
    assert b'"checked_utc":"2026-11-13"' in encoded
    assert portal_data._id(1) not in repr(message)
    assert b'"dispatch_capability":"UNVERIFIED"' in encoded
    assert b'"available_models":"UNKNOWN"' in encoded


@pytest.mark.parametrize(
    "attack",
    [
        "tag_missing",
        "tag_wrong",
        "v1",
        "bool",
        "float",
        "sid",
        "uid",
        "query_authority",
        "duplicate",
        "missing_query",
    ],
)
def test_private_projection_request_rejects_mixed_or_coerced_fields(attack: str) -> None:
    values = json.loads(aw.encode_request(portal_read())[4:])
    if attack == "tag_missing":
        del values["projection"]
    elif attack == "tag_wrong":
        values["projection"] = "private-portal/unsupported"
    elif attack in {"v1", "bool", "float"}:
        values["v"] = {"v1": 1, "bool": True, "float": 2.0}[attack]
    elif attack == "query_authority":
        values["query"]["authenticated"] = True
    elif attack == "missing_query":
        del values["query"]
    elif attack != "duplicate":
        values[attack] = "synthetic-private-DATA"
    payload = json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    if attack == "duplicate":
        payload = payload[:-1] + b',"v":2}'
    with pytest.raises(WireError):
        aw.decode_request(len(payload).to_bytes(4, "big") + payload)


@pytest.mark.parametrize(
    "attack", ["provider", "account", "session", "cursor", "generation", "tip", "bool_page", "date"]
)
def test_private_projection_reply_revalidates_nested_native_scope_before_dump(attack: str) -> None:
    message = portal_reply()
    if attack == "provider":
        object.__setattr__(message.query, "provider_id", ProviderId.CODEX_CLI)
    elif attack == "account":
        object.__setattr__(message.query, "account_id", portal_data._id(2))
    elif attack == "session":
        object.__setattr__(message.query, "session_id", portal_data.SID)
    elif attack == "cursor":
        object.__setattr__(message.query, "after_account_id", portal_data._id(2))
    elif attack == "generation":
        object.__setattr__(message.query, "expected_settings_generation", 3)
    elif attack == "tip":
        object.__setattr__(message.query, "expected_journal_tip", "b" * 64)
    elif attack == "bool_page":
        object.__setattr__(message.query, "page_size", True)
    else:
        object.__setattr__(message.view.accounts[0].terms, "checked_utc", "2026-11-13")
    with pytest.raises(WireError):
        aw.encode_reply(message)


def test_private_projection_envelope_cap_refuses_instead_of_truncating_rows() -> None:
    terms = portal_data._terms(reason="x" * 4096, source="y" * 4096, recheck_note="z" * 4096)
    rows = tuple(portal_data._account(index, terms=terms) for index in range(128))
    message = aw.AdminPortalStateV2(
        v=2,
        request_id="portal-read1",
        verb="brain.reply",
        projection="private-portal/v1",
        query=PortalRead(provider_id=portal_data.P, page_size=128),
        view=portal_data._view(accounts=rows, total_accounts=128),
    )
    fresh = {name: getattr(message, name) for name in type(message).model_fields}
    validated = aw._REPLY.validate_python(fresh, strict=True)
    assert type(validated) is aw.AdminPortalStateV2
    assert validated == message
    payload = canonical_bytes(validated.model_dump(mode="json", warnings="error"))
    assert len(payload) > MAX_FRAME_BYTES
    with pytest.raises(WireError, match=r"^frame size refused$"):
        aw._private_pack(validated)
    with pytest.raises(WireError, match=r"^invalid message$"):
        aw.encode_reply(message)
    assert message.view.accounts == rows
    assert len(message.view.accounts) == 128


def test_adminwire_pins_its_subject_constants() -> None:
    assert MAX_FRAME_BYTES == 262144


def signin_subscribe() -> aw.AdminSignInSubscribeV2:
    return aw.AdminSignInSubscribeV2(
        v=2,
        request_id="signin-1",
        verb="brain.stream",
        projection="private-signin/v1",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=portal_data._id(1),
        session_id=portal_data.SID,
    )


def test_closed_signin_subscribe_and_terminal_clear_have_exact_golden_bytes() -> None:
    request_body = (
        b'{"account_id":"acc_00000000000000000000000001","projection":"private-signin/v1",'
        b'"provider_id":"claude_cli","request_id":"signin-1",'
        b'"session_id":"sgn_11111111111111111111111111","v":2,"verb":"brain.stream"}'
    )
    expected = len(request_body).to_bytes(4, "big") + request_body
    request = signin_subscribe()
    assert aw.encode_request(request) == expected
    assert aw.decode_request(expected) == request
    terminal = aw.AdminSignInEventV2(
        v=2,
        request_id="signin-1",
        verb="brain.signin.view",
        projection="private-signin/v1",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=portal_data._id(1),
        session_id=portal_data.SID,
        sequence=0,
        as_of_utc_ns=1000,
        code_submissions=0,
        signin=None,
        terminal=True,
    )
    event_body = (
        b'{"account_id":"acc_00000000000000000000000001","as_of_utc_ns":1000,'
        b'"code_submissions":0,"projection":"private-signin/v1","provider_id":"claude_cli","request_id":"signin-1",'
        b'"sequence":0,"session_id":"sgn_11111111111111111111111111","signin":null,'
        b'"terminal":true,"v":2,"verb":"brain.signin.view"}'
    )
    expected_event = len(event_body).to_bytes(4, "big") + event_body
    assert aw.encode_reply(terminal) == expected_event
    assert aw.decode_reply(expected_event) == terminal
    generic = aw.AdminReadV2(v=2, request_id="signin-1", verb="brain.stream")
    assert type(aw.decode_request(aw.encode_request(generic))) is aw.AdminReadV2


def test_snapshot_v2_preserves_legacy_dates_and_provider_quota() -> None:
    legacy = portal_reply()
    read = aw.AdminPortalSnapshotReadV2(
        v=2,
        request_id=legacy.request_id,
        verb="brain.status",
        projection="private-portal/v2",
        query=legacy.query,
    )
    assert aw.encode_request(read)[4:] == aw.encode_request(portal_read())[4:].replace(
        b'"private-portal/v1"', b'"private-portal/v2"'
    )
    fact = PortalLastState(
        state=ProviderBookState.QUOTA,
        display=ProviderDisplay.RATE_LIMITED,
        at_utc_ns=1000,
        cause=None,
        until_utc_ns=None,
        disabled_reason=None,
    )
    reply = aw.AdminPortalSnapshotStateV2(
        v=2,
        request_id=read.request_id,
        verb="brain.reply",
        projection="private-portal/v2",
        query=read.query,
        view=legacy.view,
        provider_state=fact,
    )
    wire = aw.encode_reply(reply)
    assert aw.decode_reply(wire) == reply
    assert aw.decode_request(aw.encode_request(read)) == read
    assert b'"checked_utc":"2026-11-13"' in wire
    assert b'"provider_state":{"at_utc_ns":1000,"cause":null,"disabled_reason":null,' in wire
    assert b'"display":"RATE_LIMITED","state":"QUOTA","until_utc_ns":null}' in wire
    assert aw.decode_reply(aw.encode_reply(legacy)) == legacy


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider_id", "agy_cli"),
        ("session_id", None),
        ("account_id", None),
        ("v", True),
        ("query", {}),
        ("device_id", "caller-data"),
    ],
)
def test_signin_subscribe_rejects_wrong_scope_or_unlisted_fields(field: str, value: object) -> None:
    body = json.loads(aw.encode_request(signin_subscribe())[4:])
    body[field] = value
    raw = canonical_bytes(body)
    with pytest.raises(WireError):
        aw.decode_request(len(raw).to_bytes(4, "big") + raw)


@pytest.mark.parametrize(
    "attack",
    [
        "account",
        "session",
        "provider",
        "terminal",
        "stale_challenge",
        "seq_bool",
        "code_bool",
        "code_negative",
        "code_missing",
    ],
)
def test_signin_events_reject_mixed_scope_or_retained_challenges(attack: str) -> None:
    original = aw.AdminSignInEventV2(
        v=2,
        request_id="signin-1",
        verb="brain.signin.view",
        projection="private-signin/v1",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=portal_data._id(1),
        session_id=portal_data.SID,
        sequence=0,
        as_of_utc_ns=1000,
        code_submissions=0,
        signin=portal_data._signin(),
        terminal=False,
    )
    body = json.loads(aw.encode_reply(original)[4:])
    if attack == "account":
        body["signin"]["account_id"] = portal_data._id(2)
    elif attack == "session":
        body["signin"]["session_id"] = "sgn_" + "2" * 26
    elif attack == "provider":
        body["provider_id"] = "agy_cli"
    elif attack == "terminal":
        body["terminal"] = True
    elif attack == "stale_challenge":
        body["signin"]["state"] = SignInState.CODE_SUBMITTED.value
    elif attack == "seq_bool":
        body["sequence"] = True
    elif attack == "code_bool":
        body["code_submissions"] = True
    elif attack == "code_negative":
        body["code_submissions"] = -1
    else:
        body.pop("code_submissions")
    raw = canonical_bytes(body)
    with pytest.raises(WireError) as refused:
        aw.decode_reply(len(raw).to_bytes(4, "big") + raw)
    assert portal_data.URL not in str(refused.value)
    assert portal_data.USER_CODE not in str(refused.value)
