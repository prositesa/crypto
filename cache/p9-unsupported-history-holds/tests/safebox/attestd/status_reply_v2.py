"""Test-side strict decoder of the version2 STATUS reply (the round-trip oracle of the tests).

attestd only encodes this reply (``status_protocol.encode_status_reply_v2``); its production
consumer is trader_harness's own decoder, which the import contracts keep off the safe box. This
closed decoder exists only so the tests can read back and refuse the exact wire bytes.
"""

from typing import Final, cast

from trader_safebox.attestd.helper_client import HelperError, decode_terminal
from trader_safebox.attestd.status_protocol import (
    _ACCOUNT,
    _MAX_NS,
    _OUTPUT,
    _REFUSED,
    _SHA,
    _TOKEN,
    STDERR_CAP,
    STDOUT_CAP,
    AccountStatusRequestV2,
    StatusOutputV2,
    StatusProtocolError,
    StatusRefusedV2,
    _count,
    _object,
    _text,
    encode_status_reply_v2,
)

_CURRENT_OUTPUT: Final = _OUTPUT - {"session_id"}
_CURRENT_REFUSED: Final = _REFUSED - {"session_id"}


def decode_status_reply_v2(raw: bytes) -> StatusOutputV2 | StatusRefusedV2:
    row = _object(raw)
    if type(row.get("version")) is not str or row["version"] != "2":
        raise StatusProtocolError("invalid current STATUS reply version")
    kind = row.get("type")
    if (kind == "account.status.output" and set(row) != _CURRENT_OUTPUT) or (
        kind == "account.status.refused" and set(row) != _CURRENT_REFUSED
    ):
        raise StatusProtocolError("invalid current STATUS reply schema")
    if type(kind) is not str or kind not in {"account.status.output", "account.status.refused"}:
        raise StatusProtocolError("invalid current STATUS reply type")
    request = AccountStatusRequestV2(
        _text(row["account_id"], _ACCOUNT),
        _text(row["operation_id"], _SHA),
        _text(row["context_sha256"], _SHA),
    )
    provider = _text(row["provider_id"], _TOKEN)
    uid = _count(row["runner_uid"], _MAX_NS)
    if kind == "account.status.refused":
        value: StatusOutputV2 | StatusRefusedV2 = StatusRefusedV2(
            provider, uid, request, cast("str", row["code"])
        )
    else:
        if type(row["terminal"]) is not dict:
            raise StatusProtocolError("invalid current STATUS terminal schema")
        try:
            terminal = decode_terminal(cast("dict[str, object]", row["terminal"]))
        except HelperError:
            raise StatusProtocolError("invalid current STATUS terminal") from None
        value = StatusOutputV2(
            provider,
            uid,
            request,
            _text(row["cli_version"], _TOKEN),
            _text(row["tree_sha256"], _SHA),
            terminal,
            cast("str | None", row["output_stop"]),
            _count(row["stdout_bytes"], STDOUT_CAP),
            _count(row["stderr_bytes"], STDERR_CAP),
            _text(row["stdout_sha256"], _SHA),
            _text(row["stderr_sha256"], _SHA),
        )
    if encode_status_reply_v2(value) != raw:
        raise StatusProtocolError("invalid current STATUS reply encoding")
    return value
