"""Closed account-operation DATA specimens; no DTO is native authority."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_wire import (
    LINK_VERBS_TO_CORE,
    LINK_VERBS_TO_RUNNER,
    AccountOperationCancelV1,
    AccountOperationContextV1,
    AccountOperationCurrentV1,
    AccountOperationLookupControlV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    FrameError,
    LinkFrame,
    LinkVerb,
    SignOut,
    decode_frame,
    encode_frame,
)


def request_data() -> dict[str, object]:
    return {
        "account_operation_version": 1,
        "action": "RUN",
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ0",
        "request_id": "human-operation-1",
        "purpose": "LOGOUT",
        "operation_id": "1" * 64,
        "admin_record_hash": "2" * 64,
        "intent_record_hash": "3" * 64,
        "publication_record_hash": "4" * 64,
        "context_sha256": "5" * 64,
        "start_nonce": "6" * 32,
        "boot_id": "01234567-89ab-cdef-0123-456789abcdef",
        "time_namespace": "kernel-global",
        "issued_mono_ns": 100,
        "expires_mono_ns": 30000000100,
    }


def result_data() -> dict[str, object]:
    value = request_data()
    for key in (
        "action",
        "account_operation_version",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    ):
        value.pop(key)
    return {
        **value,
        "format": "brain.account-operation.result.v1",
        "core_dispatch_claim_sha256": "7" * 64,
        "root_claim_id": None,
        "root_claim_sha256": None,
        "disposition": "REFUSED",
        "effect": "NONE_PROVEN",
        "cleanup": "NOT_STARTED",
        "reason": "PROFILE_HELD",
        "phases": (),
        "home_custody_sha256": None,
        "home_outcome": "UNCHANGED",
        "root_terminal_sha256": None,
    }


def test_new_run_and_cancel_roundtrip_without_changing_legacy_signout() -> None:
    run = AccountOperationRequestV1.model_validate(request_data())
    cancel = AccountOperationCancelV1.model_validate(
        {**request_data(), "action": "CANCEL", "reason": "CANCELLED"}
    )
    for body in (run, cancel, SignOut(account_id=run.account_id)):
        original = LinkFrame(LinkVerb.SIGNOUT, body)
        packet = encode_frame(original)
        assert decode_frame(packet, accept=LINK_VERBS_TO_RUNNER) == original
    assert "account_operation_version" not in SignOut.model_fields
    assert run.expires_mono_ns == cancel.expires_mono_ns == 30000000100


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("account_operation_version", True),
        ("account_operation_version", "1"),
        ("purpose", "STATUS"),
        ("issued_mono_ns", True),
        ("expires_mono_ns", 100),
        ("boot_id", "0"),
        ("time_namespace", "caller-clock"),
        ("action", "RESULT"),
    ],
)
def test_closed_request_rejects_unregistered_or_renewed_identity(field: str, value: object) -> None:
    body = request_data()
    body[field] = value
    with pytest.raises(ValidationError):
        AccountOperationRequestV1.model_validate(body)


def test_extra_ready_flag_and_unhashable_discriminator_do_not_decode() -> None:
    body = request_data()
    body["ready"] = True
    with pytest.raises(ValidationError):
        AccountOperationRequestV1.model_validate(body)
    packet = encode_frame(
        LinkFrame(LinkVerb.SIGNOUT, AccountOperationRequestV1.model_validate(request_data()))
    )
    # Corrupt the actual canonical wire discriminator; no model constructor bypass.
    damaged = packet[4:].replace(b'"action":"RUN"', b'"action":{}')
    with pytest.raises(FrameError):
        decode_frame(len(damaged).to_bytes(4, "big") + damaged, accept=LINK_VERBS_TO_RUNNER)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("disposition", "COMPLETED"),
        ("effect", "SIGNED_OUT"),
        ("cleanup", "UNCONFIRMED"),
        ("reason", None),
    ],
)
def test_refusal_data_cannot_be_promoted_into_success(field: str, value: object) -> None:
    body = copy.deepcopy(result_data())
    if field == "cleanup":
        # UNCONFIRMED is valid negative DATA, but cannot be a completed outcome.
        body["disposition"] = "COMPLETED"
    body[field] = value
    with pytest.raises(ValidationError):
        AccountOperationResultV1.model_validate(body)


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("boot_id", "11234567-89ab-cdef-0123-456789abcdef"),
        ("time_namespace", "time:[1234]"),
        ("issued_mono_ns", 101),
        ("expires_mono_ns", 30000000101),
    ],
)
def test_current_cannot_renew_or_substitute_original_request_deadline(
    field: str, replacement: object
) -> None:
    request = AccountOperationRequestV1.model_validate(request_data())
    body = {
        "format": "brain.account-operation.current.reply.v1",
        "nonce": "a" * 32,
        "request": request,
        "account_add_record_hash": "b" * 64,
        **{
            key: getattr(request, key)
            for key in ("boot_id", "time_namespace", "issued_mono_ns", "expires_mono_ns")
        },
        "runner_uid": UID_OF[request.provider_id] + 30,
        "cli_uid": UID_OF[request.provider_id],
        "cli_version": "1.2.3",
        "tree_sha256": "c" * 64,
        "installation_sha256": "d" * 64,
        "budget_policy_sha256": "e" * 64,
        "release": {
            "sv": "1.2.3",
            "seq": 1,
            "bundle_sha256": "1" * 64,
            "table_sha256": "2" * 64,
            "receipt_sha256": "3" * 64,
        },
        "stage": "PUBLISHED",
    }
    assert AccountOperationCurrentV1.model_validate(body).request == request
    body[field] = replacement
    with pytest.raises(ValidationError):
        AccountOperationCurrentV1.model_validate(body)


def completed_data() -> dict[str, object]:
    terminal = {
        "type": "helper.exit",
        "version": 1,
        "reason": "EXITED",
        "wait_status": 0,
        "peak_rss_bytes": 1024,
        "cleanup": "COMPLETE",
    }
    common = {
        "stdout_bytes": 0,
        "stderr_bytes": 0,
        "stdout_sha256": "a" * 64,
        "stderr_sha256": "b" * 64,
    }
    phases = (
        {
            **common,
            "phase": "LOGOUT",
            "terminal": terminal,
            "detector_id": None,
            "detector_sha256": None,
            "verdict": "LOGOUT_COMMAND_COMPLETE",
        },
        {
            **common,
            "phase": "POST_LOGOUT_STATUS",
            "terminal": {**terminal, "wait_status": 256},
            "detector_id": "CLAUDE_AUTH_STATUS_JSON_V1",
            "detector_sha256": "c" * 64,
            "verdict": "VERIFIED_SIGNED_OUT",
        },
    )
    return {
        **result_data(),
        "disposition": "COMPLETED",
        "effect": "SIGNED_OUT",
        "cleanup": "COMPLETE",
        "reason": None,
        "phases": phases,
        "root_claim_id": "1" * 32,
        "root_claim_sha256": "d" * 64,
        "home_custody_sha256": "e" * 64,
        "root_terminal_sha256": "f" * 64,
    }


def test_captured_signedout_exit_one_is_valid_data_but_not_a_native_proof() -> None:
    result = AccountOperationResultV1.model_validate(completed_data())
    assert result.phases[1].terminal.wait_status == 256
    assert result.effect == "SIGNED_OUT"
    assert result.purpose == "LOGOUT"


@pytest.mark.parametrize("damage", ["timeout", "signal", "unknown-logout", "wrong-purpose"])
def test_positive_result_cannot_hide_failed_phase_or_wrong_physical_effect(damage: str) -> None:
    value = copy.deepcopy(completed_data())
    if damage == "wrong-purpose":
        value["purpose"] = "REMOVE"
    else:
        phases = value["phases"]
        assert isinstance(phases, tuple)
        if damage == "unknown-logout":
            phases[0]["verdict"] = "UNKNOWN"
        else:
            terminal = phases[1]["terminal"]
            if damage == "timeout":
                terminal["reason"] = "TIMEOUT"
            else:
                terminal["wait_status"] = 9
    with pytest.raises(ValidationError):
        AccountOperationResultV1.model_validate(value)


@pytest.mark.parametrize("where", ["run", "nested-result"])
def test_wire_encoder_refuses_unsafe_extra_fields_instead_of_dropping_them(where: str) -> None:
    if where == "run":
        body = AccountOperationRequestV1.model_validate(request_data()).model_copy(
            update={"ready": True}
        )
        frame = LinkFrame(LinkVerb.SIGNOUT, body)
    else:
        result = AccountOperationResultV1.model_validate(result_data()).model_copy(
            update={"ready": True}
        )
        report = AccountOperationReportV1.model_construct(
            account_operation_version=1, action="RESULT", result=result
        )
        frame = LinkFrame(LinkVerb.STATUS_REPORT, report)
    with pytest.raises(FrameError, match="BAD_BODY"):
        encode_frame(frame)


def test_protected_context_grammar_carries_original_lineage_and_rejects_extra_payload() -> None:
    value = request_data()
    for name in (
        "account_operation_version",
        "action",
        "publication_record_hash",
        "context_sha256",
    ):
        value.pop(name)
    value.update(
        format="brain.account-operation.context.v1",
        account_add_record_hash="a" * 64,
        human_device_id="synthetic-portal-device",
        cli_version="1.2.3",
        tree_sha256="b" * 64,
        installation_sha256="c" * 64,
        budget_policy_sha256="d" * 64,
    )
    assert AccountOperationContextV1.model_validate(value).expires_mono_ns == 30000000100
    value["provider_token"] = "synthetic-nonsecret-must-not-enter-context"
    with pytest.raises(ValidationError):
        AccountOperationContextV1.model_validate(value)


@pytest.mark.parametrize("disposition", ["COMPLETED", "CANCELLED"])
@pytest.mark.parametrize("purpose", ["LOGOUT", "REMOVE"])
def test_clean_terminal_relation_preserves_cancelled_physical_truth_only(
    disposition: str, purpose: str
) -> None:

    value = completed_data()
    value.update(
        purpose=purpose,
        disposition=disposition,
        effect="REMOVED" if purpose == "REMOVE" else "SIGNED_OUT",
        home_outcome="REMOVED_VERIFIED" if purpose == "REMOVE" else "UNCHANGED",
        reason="CANCELLED" if disposition == "CANCELLED" else None,
    )
    result = AccountOperationResultV1.model_validate(value)
    assert AccountOperationOwner.clean_terminal(result)
    assert result.disposition == disposition
    assert result.purpose == purpose


@pytest.mark.parametrize("disposition", ["REFUSED", "CANCELLED"])
def test_clean_not_started_relation_requires_exact_no_effect_evidence(disposition: str) -> None:

    value = result_data()
    value.update(
        disposition=disposition,
        reason="CANCELLED" if disposition == "CANCELLED" else "PROFILE_HELD",
    )
    result = AccountOperationResultV1.model_validate(value)
    assert AccountOperationOwner.clean_terminal(result)
    assert not result.phases
    assert result.root_claim_id is None
    assert result.home_outcome == "UNCHANGED"


@pytest.mark.parametrize("damage", ["unknown", "effect", "cleanup"])
def test_uncertain_terminal_relation_never_retires_provider_debt(damage: str) -> None:

    value = result_data()
    if damage == "unknown":
        value.update(disposition="UNKNOWN", reason="EFFECT_UNKNOWN")
    elif damage == "effect":
        value.update(
            disposition="UNKNOWN", effect="UNKNOWN", cleanup="COMPLETE", reason="EFFECT_UNKNOWN"
        )
    else:
        value.update(
            disposition="UNKNOWN",
            effect="UNKNOWN",
            cleanup="UNCONFIRMED",
            reason="CLEANUP_UNCONFIRMED",
        )
    assert not AccountOperationOwner.clean_terminal(AccountOperationResultV1.model_validate(value))


@pytest.mark.parametrize(
    "missing", ["phases", "root-claim", "terminal-hash", "home", "logout-status"]
)
def test_cancelled_positive_data_never_bypasses_full_physical_evidence(missing: str) -> None:
    value = completed_data()
    value.update(disposition="CANCELLED", reason="CANCELLED")
    if missing == "phases":
        value["phases"] = ()
    elif missing == "root-claim":
        value.update(root_claim_id=None, root_claim_sha256=None)
    elif missing == "terminal-hash":
        value["root_terminal_sha256"] = None
    elif missing == "home":
        value["home_custody_sha256"] = None
    else:
        phases = value["phases"]
        assert isinstance(phases, tuple)
        terminal = phases[0]["terminal"]
        assert isinstance(terminal, dict)
        terminal["wait_status"] = 256
    result = AccountOperationResultV1.model_validate(value)
    assert not AccountOperationOwner.clean_terminal(result)


def lookup_control_data() -> AccountOperationLookupControlV1:
    value = request_data()
    return AccountOperationLookupControlV1.model_validate(
        {
            "account_operation_version": 1,
            "action": "LOOKUP",
            "operation_id": value["operation_id"],
            "provider_id": value["provider_id"],
            "account_id": value["account_id"],
            "session_start_nonce": "a" * 32,
            "lookup_nonce": "b" * 32,
        },
        strict=True,
    )


def test_lookup_closed_control_and_metadata_report_roundtrip_separate_from_run() -> None:
    control = lookup_control_data()
    report = AccountOperationLookupReportV1.model_validate(
        {
            **control.model_dump(mode="python"),
            "action": "LOOKUP_RESULT",
            "record_hash": "c" * 64,
            "stage": "UNKNOWN",
            "result_sha256": "d" * 64,
        },
        strict=True,
    )
    for verb, body, accept in (
        (LinkVerb.SIGNOUT, control, LINK_VERBS_TO_RUNNER),
        (LinkVerb.STATUS_REPORT, report, LINK_VERBS_TO_CORE),
    ):
        frame = LinkFrame(verb, body)
        assert decode_frame(encode_frame(frame), accept=accept) == frame
    assert "expires_mono_ns" not in type(control).model_fields
    assert "request" not in type(control).model_fields
    assert "result" not in type(report).model_fields
    assert "effect" not in type(report).model_fields
    assert control.session_start_nonce != request_data()["start_nonce"]


@pytest.mark.parametrize(
    ("key", "invalid"),
    [
        ("account_operation_version", True),
        ("action", "RUN"),
        ("lookup_nonce", "short"),
        ("session_start_nonce", ""),
        ("operation_id", "foreign"),
        ("expires_mono_ns", 30000),
    ],
)
def test_lookup_control_refuses_invalid_or_effect_deadline_fields(
    key: str, invalid: object
) -> None:
    value = lookup_control_data().model_dump(mode="python")
    value[key] = invalid
    with pytest.raises(ValidationError):
        AccountOperationLookupControlV1.model_validate(value, strict=True)


@pytest.mark.parametrize("stage", ["TERMINAL", "APPLIED", "DISPATCH_CLAIMED"])
def test_lookup_report_cannot_claim_effect_or_terminal_stage(stage: str) -> None:
    value = {
        **lookup_control_data().model_dump(mode="python"),
        "action": "LOOKUP_RESULT",
        "record_hash": "c" * 64,
        "result_sha256": "d" * 64,
        "stage": stage,
    }
    with pytest.raises(ValidationError):
        AccountOperationLookupReportV1.model_validate(value, strict=True)


def test_unsafe_lookup_control_extra_fields_are_not_silently_lost_by_encoder() -> None:
    control = lookup_control_data()
    object.__setattr__(control, "__dict__", {**control.__dict__, "request": request_data()})
    with pytest.raises(FrameError):
        encode_frame(LinkFrame(LinkVerb.SIGNOUT, control))


def claimed_not_started_data(purpose: str, reason: str) -> dict[str, object]:
    """Negative specimen only, never a Root claim or cleanup authority."""
    return {
        **result_data(),
        "purpose": purpose,
        "disposition": "UNKNOWN",
        "effect": "UNKNOWN",
        "cleanup": "NOT_STARTED",
        "reason": reason,
        "root_claim_id": "a" * 32,
        "root_claim_sha256": "b" * 64,
        "home_custody_sha256": "c" * 64,
        "root_terminal_sha256": "d" * 64,
        "home_outcome": "UNCHANGED" if purpose == "LOGOUT" else "UNKNOWN",
    }


@pytest.mark.parametrize("purpose", ["LOGOUT", "REMOVE"])
@pytest.mark.parametrize("reason", ["EFFECT_UNKNOWN", "ROOT_IO_REFUSED"])
def test_claimed_not_started_is_only_unknown_metadata(purpose: str, reason: str) -> None:
    result = AccountOperationResultV1.model_validate(claimed_not_started_data(purpose, reason))
    assert AccountOperationResultV1.model_validate_json(result.model_dump_json()) == result
    assert result.root_claim_id is not None
    assert result.root_terminal_sha256 is not None
    assert result.cleanup == "NOT_STARTED"
    assert not result.phases
    assert not AccountOperationOwner.clean_terminal(result)


@pytest.mark.parametrize(
    ("purpose", "field", "bad"),
    [
        ("LOGOUT", "home_outcome", "UNKNOWN"),
        ("REMOVE", "home_outcome", "UNCHANGED"),
        ("LOGOUT", "reason", "PROFILE_HELD"),
        ("LOGOUT", "reason", "REQUEST_REPLAYED"),
        ("LOGOUT", "disposition", "COMPLETED"),
        ("LOGOUT", "disposition", "REFUSED"),
        ("LOGOUT", "effect", "SIGNED_OUT"),
        ("LOGOUT", "root_claim_id", None),
        ("LOGOUT", "root_claim_sha256", None),
        ("LOGOUT", "home_custody_sha256", None),
        ("LOGOUT", "root_terminal_sha256", None),
        ("LOGOUT", "phases", "valid-phases"),
    ],
)
def test_claimed_not_started_keeps_every_other_result_fence(
    purpose: str, field: str, bad: object
) -> None:
    value = claimed_not_started_data(purpose, "EFFECT_UNKNOWN")
    value[field] = completed_data()["phases"] if field == "phases" else bad
    with pytest.raises(ValidationError):
        AccountOperationResultV1.model_validate(value)
