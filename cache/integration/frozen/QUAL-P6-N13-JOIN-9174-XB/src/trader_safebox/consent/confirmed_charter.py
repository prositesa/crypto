"""Confirmed-slot view of the existing SafeBox charter store."""

from __future__ import annotations

import hashlib
import re
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader_safebox.attestd.confirmed_slot import RootConfirmedSlotReader
from trader_safebox.attestd.export import validate_archive
from trader_safebox.consent.charter import CharterError, CharterRevision, CharterStore

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_safebox.gate.admission import AcceptedConnection
    from trader_safebox.gate.web import LeaseWebHandler

_ARTIFACT = "src/trader_safebox/data/BRAIN_CHARTER_V1.txt"
_REQUEST = "trader.sbox.charter-confirm-request.v1"
_REPLY = "trader.sbox.charter-confirmed.v1"
_OPERATION = re.compile(r"[0-9a-f]{32}\Z")


class ConfirmedCharter:
    """Only a current Root-confirmed slot can expose the durable charter head."""

    def __init__(self, store: CharterStore) -> None:
        if type(store) is not CharterStore:
            raise CharterError
        self._store = store
        self._slot: RootConfirmedSlotReader | None = None
        self._pending: tuple[str, str, str, RootConfirmedSlotReader] | None = None
        self._status = {"state": "HELD", "reason": "SLOT_UNCONFIRMED"}

    def confirm(
        self, lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
    ) -> Mapping[str, object]:
        if self._slot is not None or self._pending is not None:
            raise CharterError
        if (
            set(payload) != {"format", "operation_id"}
            or payload["format"] != _REQUEST
            or type(payload["operation_id"]) is not str
            or _OPERATION.fullmatch(payload["operation_id"]) is None
        ):
            raise CharterError
        reader = RootConfirmedSlotReader()
        with reader.confirmed_charter(lease, payload, descriptors) as slot:
            if hashlib.sha256(slot.archive).hexdigest() != slot.bundle_sha256:
                raise CharterError
            contents = dict(validate_archive(slot.archive, slot.manifest))
            try:
                history = self._store.history()
            except CharterError:
                history = ()
            # The ledger binds the original baseline to IMAGE init. A later
            # release may legitimately ship revised default text; preserve the
            # user's actual history while validating the current release archive.
            matched = bool(history) and type(contents.get(_ARTIFACT)) is bytes
            candidate = (slot.sv, slot.bundle_sha256, payload["operation_id"], reader)
        if not matched:
            self._status = {"state": "HELD", "reason": "HISTORY_UNAVAILABLE_OR_DIFFERENT"}
            return {
                "format": _REPLY,
                "operation_id": candidate[2],
                "sv": candidate[0],
                **self._status,
            }
        # The root socket publishes this only after it closes its received FDs.
        self._pending = candidate
        return {
            "format": _REPLY,
            "operation_id": candidate[2],
            "sv": candidate[0],
            "state": "READY",
            "reason": "CONFIRMED_SLOT",
        }

    def complete(self, answer: Mapping[str, object]) -> Mapping[str, object]:
        candidate, self._pending = self._pending, None
        if candidate is not None:
            if (
                answer.get("operation_id") != candidate[2]
                or answer.get("sv") != candidate[0]
                or answer.get("state") != "READY"
            ):
                raise CharterError
            if not candidate[3].charter_current():
                raise CharterError
            self._slot = candidate[3]
            self._status = {"state": "READY", "reason": "CONFIRMED_SLOT"}
        return answer

    def status(self) -> Mapping[str, str]:
        if self._slot is not None and not self._slot.charter_current():
            return {"state": "HELD", "reason": "SLOT_CHANGED"}
        return dict(self._status)

    def history(self) -> tuple[CharterRevision, ...]:
        token = self._slot
        if token is None or not token.charter_current():
            raise CharterError
        result = self._store.history()
        if self._slot is not token or not token.charter_current():
            raise CharterError
        return result

    def read_core(self) -> bytes:
        return self.history()[-1].core

    def handlers(self) -> Mapping[str, LeaseWebHandler]:
        return MappingProxyType({"charter.approve": self.approve, "charter.reject": self.reject})

    def approve(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object]:
        slot = self._slot
        if slot is None or not slot.charter_current():
            return {"type": "charter.refused", "format": 1, "code": "HELD"}
        answer = self._store.approve(lease, cookie, args)
        if self._slot is not slot or not slot.charter_current():
            self._slot = None
            self._status = {"state": "HELD", "reason": "SLOT_CHANGED"}
        return answer  # A completed durable receipt remains visible.

    def reject(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object]:
        slot = self._slot
        if slot is None or not slot.charter_current():
            return {"type": "charter.refused", "format": 1, "code": "HELD"}
        answer = self._store.reject(lease, cookie, args)
        if self._slot is not slot or not slot.charter_current():
            self._slot = None
            self._status = {"state": "HELD", "reason": "SLOT_CHANGED"}
        return answer  # A completed durable receipt remains visible.
