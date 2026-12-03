"""Original closed-execution completion on the existing framed call reply.

Only the trusted producer after HelperSession.close supplies these facts. The
receiver still authenticates its peer and binds the exact original request.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from trader_safebox.attestd.helper_client import (
    HelperHeldError,
    TerminalReceipt,
    decode_terminal,
)
from trader_safebox.attestd.protocol import BoundCall, ProtocolError, encode_call

if TYPE_CHECKING:
    from trader_safebox.attestd.server import ExecutedCall


type CompletionUnavailableReason = Literal[
    "PROV.SANDBOX_UNAVAILABLE", "PROV.CLI_ERROR", "PROV.CANCELLED"
]
type CompletionUnavailableCode = Literal["native_output_unavailable", "attestation_unacknowledged"]

_UNAVAILABLE_REASONS: Final = frozenset(
    {"PROV.SANDBOX_UNAVAILABLE", "PROV.CLI_ERROR", "PROV.CANCELLED"}
)
_UNAVAILABLE_CODES: Final = frozenset({"native_output_unavailable", "attestation_unacknowledged"})
_PAYLOAD_SHA256: Final = re.compile(r"[0-9a-f]{64}")
MAX_OUTPUT_DOCUMENT_BYTES: Final = 512 * 1024
"""The existing completion companion's ASCII output-document field bound."""


def _document(value: dict[str, object]) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


@dataclass(frozen=True, slots=True)
class NativeCallTerminalV1:
    call_payload_sha256: str
    terminal: TerminalReceipt
    call_output_document: bytes | None = None

    def completion(self) -> dict[str, object]:
        receipt = self.terminal
        checked = decode_terminal(
            {
                "type": "helper.exit",
                "version": 1,
                "reason": receipt.reason,
                "wait_status": receipt.wait_status,
                "peak_rss_bytes": receipt.peak_rss_bytes,
                "cleanup": "COMPLETE",
            }
        )
        if (
            type(self.call_payload_sha256) is not str
            or _PAYLOAD_SHA256.fullmatch(self.call_payload_sha256) is None
            or type(receipt.exit_code) is not type(checked.exit_code)
            or receipt.exit_code != checked.exit_code
            or type(receipt.signal) is not type(checked.signal)
            or receipt.signal != checked.signal
        ):
            raise ProtocolError("invalid original native completion")
        return {
            "call_payload_sha256": self.call_payload_sha256,
            "reason": receipt.reason,
            "wait_status": receipt.wait_status,
            "peak_rss_bytes": receipt.peak_rss_bytes,
            "exit_code": receipt.exit_code,
            "signal": receipt.signal,
        }

    def completion_document(self) -> bytes:
        return _document(self.completion())

    def document(
        self,
        *,
        unavailable_reason: CompletionUnavailableReason | None = None,
        unavailable_code: CompletionUnavailableCode | None = None,
    ) -> bytes:
        document = self.call_output_document
        if document is None:
            if (
                unavailable_reason not in _UNAVAILABLE_REASONS
                or unavailable_code not in _UNAVAILABLE_CODES
            ):
                raise ProtocolError("completion without output requires its actual refusal")
        elif (
            type(document) is not bytes
            or len(document) > MAX_OUTPUT_DOCUMENT_BYTES
            or not document.isascii()
            or unavailable_reason is not None
            or unavailable_code is not None
        ):
            raise ProtocolError("invalid completion output document")
        return _document(
            {
                "type": "call.output",
                "version": "1",
                "native_completion": self.completion(),
                "output_document": None if document is None else document.decode("ascii"),
                "output_sha256": None if document is None else hashlib.sha256(document).hexdigest(),
                "unavailable_reason": unavailable_reason,
                "unavailable_code": unavailable_code,
            }
        )


def from_closed_execution(
    call: BoundCall, value: ExecutedCall, output_document: bytes | None
) -> NativeCallTerminalV1:
    terminal = value.terminal_receipt
    if terminal is None:
        raise HelperHeldError("actual original native terminal receipt unavailable")
    return NativeCallTerminalV1(
        hashlib.sha256(encode_call(call.request)).hexdigest(), terminal, output_document
    )
