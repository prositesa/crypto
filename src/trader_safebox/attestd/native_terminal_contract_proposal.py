"""Original closed-execution completion on the existing framed call reply.

Only the trusted producer after HelperSession.close supplies these facts. The
receiver still authenticates its peer and binds the exact original request.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_wire import (
    BrainReason,
    NativeCallCompletionV1,
    NativeCallOutputCompletionV1,
)
from trader_domain.canonical_json import canonical_bytes
from trader_safebox.attestd.helper_client import HelperHeldError, TerminalReceipt
from trader_safebox.attestd.protocol import BoundCall, encode_call

if TYPE_CHECKING:
    from trader_safebox.attestd.server import ExecutedCall


@dataclass(frozen=True, slots=True)
class NativeCallTerminalV1:
    call_payload_sha256: str
    terminal: TerminalReceipt
    call_output_document: bytes | None = None

    def completion(self) -> NativeCallCompletionV1:
        receipt = self.terminal
        return NativeCallCompletionV1.model_validate(
            {
                "call_payload_sha256": self.call_payload_sha256,
                "reason": receipt.reason,
                "wait_status": receipt.wait_status,
                "peak_rss_bytes": receipt.peak_rss_bytes,
                "exit_code": receipt.exit_code,
                "signal": receipt.signal,
            },
            strict=True,
        )

    def completion_document(self) -> bytes:
        return canonical_bytes(self.completion().model_dump(mode="python"))

    def document(
        self,
        *,
        unavailable_reason: BrainReason | None = None,
        unavailable_code: str | None = None,
    ) -> bytes:
        document = self.call_output_document
        value = NativeCallOutputCompletionV1.model_validate(
            {
                "native_completion": self.completion(),
                "output_document": None if document is None else document.decode("ascii"),
                "output_sha256": None if document is None else hashlib.sha256(document).hexdigest(),
                "unavailable_reason": unavailable_reason,
                "unavailable_code": unavailable_code,
            },
            strict=True,
        )
        return canonical_bytes(value.model_dump(mode="python"))


def from_closed_execution(
    call: BoundCall, value: ExecutedCall, output_document: bytes | None
) -> NativeCallTerminalV1:
    terminal = value.terminal_receipt
    if terminal is None:
        raise HelperHeldError("actual original native terminal receipt unavailable")
    return NativeCallTerminalV1(
        hashlib.sha256(encode_call(call.request)).hexdigest(), terminal, output_document
    )
