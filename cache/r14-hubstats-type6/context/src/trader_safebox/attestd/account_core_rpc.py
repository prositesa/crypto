"""Native UID1120 to Core1001 account-operation exchanges, distinct from STATUS."""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from trader_safebox.attestd import account_protocol as wire
from trader_safebox.attestd.helper_client import (
    HelperClient,
    OwnedRetainedAccountOperationResult,
    _close,
    _message,
    _read_exact,
    _rights,
    now,
)
from trader_safebox.attestd.status_core_custody import CMSG_CLOEXEC, core_custody

if TYPE_CHECKING:
    from trader_safebox.attestd.helper_client import OwnedAccountOperationResult
    from trader_safebox.attestd.spawn_profile import LaunchProfile
    from trader_safebox.vault.clock import Clock


@dataclass(frozen=True, slots=True)
class OwnedAccountCurrent:
    """DATA whose native transport provenance is retained only by its concrete RPC owner."""

    raw: bytes
    request: wire.AccountOperationRequest

    @property
    def values(self) -> dict[str, object]:
        return wire.decode(self.raw, cap=wire.RPC_BYTES)


@dataclass(frozen=True, slots=True)
class CoreDispatchClaim:
    raw: bytes
    current: OwnedAccountCurrent

    @property
    def sha256(self) -> str:
        return wire.digest(wire.decode(self.raw, cap=wire.RPC_BYTES)["core_dispatch_claim_sha256"])


@dataclass(frozen=True, slots=True)
class OwnedAccountOperationHistory:
    """Historical DATA; its actual native Core socket owner retains identity separately."""

    raw: bytes
    request: wire.AccountOperationRequest
    deadline_ns: int

    @property
    def values(self) -> dict[str, object]:
        return wire.decode(self.raw, cap=wire.RPC_BYTES)


@dataclass(frozen=True, slots=True)
class OwnedLookupHistoryAck:
    """UNKNOWN metadata persistence only. Never a clean terminal receipt."""

    raw: bytes
    history: OwnedAccountOperationHistory


_CLEAN_PHASE_COUNT = 2
_FRAME_MAX_MS = 300000  # Actual attestd_frame_timeout_ms policy ceiling, no new timeout value.


class AccountCoreRpc:
    def __init__(self, clock: Clock, *, frame_timeout_ms: int) -> None:
        wire.require(
            condition=type(frame_timeout_ms) is int and 0 < frame_timeout_ms <= _FRAME_MAX_MS
        )
        self.clock, self.frame_timeout_ms = clock, frame_timeout_ms
        self._current: dict[str, OwnedAccountCurrent] = {}
        self._history: dict[str, OwnedAccountOperationHistory] = {}
        self._claims: dict[str, CoreDispatchClaim] = {}
        self._revoked: dict[str, bytes] = {}
        self._clean_terminals: dict[
            str, tuple[bytes, OwnedAccountOperationResult, HelperClient, CoreDispatchClaim]
        ] = {}

    async def _exchange(
        self,
        action: str,
        payload: dict[str, object],
        *,
        expires_mono_ns: int | None = None,
        deadline_ns: int | None = None,
    ) -> tuple[dict[str, object], bytes, str]:
        wire.require(
            condition=action
            in {"current", "claim", "cancel", "complete", "history", "lookup-complete"}
        )
        wire.require(
            condition=(action in {"history", "lookup-complete"}) == (deadline_ns is not None)
        )
        token = secrets.token_hex(16)
        body = wire.canonical(
            {"format": f"brain.account-operation.{action}.request.v1", "nonce": token, **payload},
            cap=wire.RPC_BYTES,
        )
        started = now(self.clock)
        deadline = started + self.frame_timeout_ms * 1_000_000
        if deadline_ns is not None:
            wire.require(
                condition=type(deadline_ns) is int and started < deadline_ns <= wire.MAX_NS
            )
            deadline = deadline_ns
        if expires_mono_ns is not None:
            deadline = min(deadline, expires_mono_ns)
        with core_custody() as custody:
            raw = custody.connection
            async with asyncio.timeout(max(0, deadline - started) / 1_000_000_000):
                await asyncio.get_running_loop().sock_connect(raw, custody.path)
                peer = custody.peer()
                wire.require(condition=started <= now(self.clock) < deadline)
                await asyncio.get_running_loop().sock_sendall(
                    raw, len(body).to_bytes(4, "big") + body
                )
                custody.write_eof()
                size = int.from_bytes(await _read_exact(raw, 4, deadline, self.clock), "big")
                wire.require(condition=0 < size <= wire.RPC_BYTES)
                data = await _read_exact(raw, size, deadline, self.clock)
                tail, rights, flags = await _message(raw, 1, deadline, self.clock)
                _close(_rights(rights))
                wire.require(condition=not tail and not rights and not flags & ~CMSG_CLOEXEC)
                wire.require(
                    condition=custody.peer() == peer and started <= now(self.clock) < deadline
                )
        row = wire.decode(data, cap=wire.RPC_BYTES)
        wire.require(
            condition=row.get("format") == f"brain.account-operation.{action}.reply.v1"
            and row.get("nonce") == token
        )
        return row, data, token

    async def history(self, operation_id: str, *, deadline_ns: int) -> OwnedAccountOperationHistory:
        row, data, token = await self._exchange(
            "history",
            {"operation_id": wire.digest(operation_id)},
            deadline_ns=deadline_ns,
        )
        wire.history_reply(data, token, operation_id)
        request = wire.decode_request(wire.canonical(row["request"]))
        wire.require(condition=request.provider_id not in self._history)
        result = OwnedAccountOperationHistory(data, request, deadline_ns)
        self._history[request.provider_id] = result
        return result

    def owned_history(self, history: OwnedAccountOperationHistory) -> dict[str, object]:
        wire.require(
            condition=type(history) is OwnedAccountOperationHistory
            and self._history.get(history.request.provider_id) is history
            and now(self.clock) < history.deadline_ns
        )
        return history.values

    def retire_history(self, history: OwnedAccountOperationHistory) -> None:
        wire.require(
            condition=type(history) is OwnedAccountOperationHistory
            and self._history.get(history.request.provider_id) is history
        )
        del self._history[history.request.provider_id]

    async def complete_lookup(
        self,
        history: OwnedAccountOperationHistory,
        result: OwnedRetainedAccountOperationResult,
        *,
        helper: HelperClient,
        deadline_ns: int,
    ) -> OwnedLookupHistoryAck:
        old = self.owned_history(history)
        wire.require(
            condition=type(helper) is HelperClient
            and helper.clock is self.clock
            and type(result) is OwnedRetainedAccountOperationResult
            and result.request is history.request
            and result.claim_hash == old["core_dispatch_claim_sha256"]
            and deadline_ns == history.deadline_ns == result.deadline_ns
            and old["stage"] == "UNKNOWN"
        )
        encoded = helper.retained_result_bytes(result)
        public = wire.decode_result(encoded, history.request, result.claim_hash)
        payload = {
            "request": wire.decode(history.request.bytes()),
            "core_dispatch_claim_sha256": result.claim_hash,
            "expected_record_hash": old["record_hash"],
            "root_claim_sha256": public["root_claim_sha256"],
            "root_terminal_sha256": public["root_terminal_sha256"],
            "result": public,
        }
        _, data, token = await self._exchange("lookup-complete", payload, deadline_ns=deadline_ns)
        wire.lookup_complete_reply(data, token, old, public)
        self.owned_history(history)
        helper.retained_result_bytes(result)
        # Deliberately no clean-terminals/revocation/current/claim mutation on this path.
        return OwnedLookupHistoryAck(data, history)

    async def current(self, request: wire.AccountOperationRequest) -> OwnedAccountCurrent:
        row, data, token = await self._exchange(
            "current",
            {"request": wire.decode(request.bytes())},
            expires_mono_ns=request.expires_mono_ns,
        )
        wire.current_reply(data, token, request)
        wire.require(
            condition=wire.count(row["issued_mono_ns"])
            <= now(self.clock)
            < wire.count(row["expires_mono_ns"])
        )
        self._revoked.pop(request.provider_id, None)
        self._clean_terminals.pop(request.provider_id, None)
        result = OwnedAccountCurrent(data, request)
        self._current[request.provider_id] = result
        return result

    def owned(
        self,
        current: OwnedAccountCurrent,
        profile: LaunchProfile,
        request: wire.AccountOperationRequest,
    ) -> dict[str, object]:
        wire.require(
            condition=type(current) is OwnedAccountCurrent
            and self._current.get(request.provider_id) is current
        )
        wire.require(condition=current.request.bytes() == request.bytes())
        row = current.values
        wire.require(
            condition=(row["runner_uid"], row["cli_uid"], row["cli_version"], row["tree_sha256"])
            == (profile.runner_uid, profile.cli_uid, profile.version, profile.tree_sha256)
        )
        wire.require(condition=profile.provider == request.provider_id)
        wire.require(
            condition=wire.count(row["issued_mono_ns"])
            <= now(self.clock)
            < wire.count(row["expires_mono_ns"])
        )
        return row

    async def claim(self, request: wire.AccountOperationRequest) -> CoreDispatchClaim:
        current = self._current.get(request.provider_id)
        wire.require(condition=current is not None and current.request.bytes() == request.bytes())
        row, data, token = await self._exchange(
            "claim",
            {"request": wire.decode(request.bytes())},
            expires_mono_ns=request.expires_mono_ns,
        )
        wire.fields(
            row,
            {"format", "nonce", "request", "core_dispatch_claim_sha256", "current", "claim_state"},
        )
        wire.require(condition=wire.canonical(row["request"]) == request.bytes())
        wire.digest(row["core_dispatch_claim_sha256"])
        wire.require(
            condition=row["claim_state"] == "FRESH"
        )  # Retained/UNKNOWN never starts another Root operation.
        nested = cast("dict[str, object]", row["current"])
        nested_data = wire.canonical(nested, cap=wire.RPC_BYTES)
        wire.current_reply(nested_data, token, request)
        wire.require(condition=nested["stage"] == "DISPATCH_CLAIMED")
        previous = cast("OwnedAccountCurrent", current).values
        wire.require(
            condition=all(
                previous[key] == nested[key] for key in previous if key not in {"nonce", "stage"}
            )
        )
        owned = OwnedAccountCurrent(nested_data, request)
        self._current[request.provider_id] = owned
        claim = CoreDispatchClaim(data, owned)
        self._claims[request.provider_id] = claim
        return claim

    def owned_claim(
        self, claim: CoreDispatchClaim, request: wire.AccountOperationRequest
    ) -> OwnedAccountCurrent:
        wire.require(
            condition=type(claim) is CoreDispatchClaim
            and self._claims.get(request.provider_id) is claim
        )
        wire.require(
            condition=self._current.get(request.provider_id) is claim.current
            and claim.current.request == request
        )
        return claim.current

    async def cancel(self, request: wire.AccountOperationRequest, reason: str) -> None:
        wire.require(condition=reason in wire.CANCEL_REASONS)
        row, _, _ = await self._exchange(
            "cancel", {"request": wire.decode(request.bytes()), "reason": reason}
        )
        wire.fields(row, {"format", "nonce", "operation_id", "state", "root_cleanup"})
        wire.require(
            condition=row["operation_id"] == request.operation_id
            and row["root_cleanup"] == "NOT_ASSERTED"
        )
        wire.require(condition=row["state"] in {"REVOKED", "RETAINED_REVOKED"})
        current = self._current.get(request.provider_id)
        if current is None or current.request.bytes() == request.bytes():
            self._revoked[request.provider_id] = request.bytes()

    def revoked(self, request: wire.AccountOperationRequest) -> bool:
        """Only an exact native Core revoke ACK can populate this bounded receipt slot."""
        return self._revoked.get(request.provider_id) == request.bytes()

    async def complete(
        self, result: OwnedAccountOperationResult, *, helper: HelperClient
    ) -> dict[str, object]:
        # The helper checks actual object identity against a result retained by its own native
        # session. A decoded dict, same bytes or caller-created dataclass cannot pass this check.
        wire.require(condition=type(helper) is HelperClient and helper.clock is self.clock)
        body = helper.account_result_bytes(result)
        claim = self._claims.get(result.provider)
        wire.require(condition=claim is not None)
        actual_claim = cast("CoreDispatchClaim", claim)
        wire.decode_result(body, actual_claim.current.request, actual_claim.sha256)
        row, _, _ = await self._exchange("complete", {"result": wire.decode(body)})
        wire.fields(
            row,
            {"format", "nonce", "operation_id", "result_sha256", "completion_record_hash", "state"},
        )
        value = wire.decode(body)
        wire.require(condition=row["operation_id"] == value["operation_id"])
        wire.require(condition=row["result_sha256"] == hashlib.sha256(body).hexdigest())
        wire.digest(row["completion_record_hash"])
        wire.require(condition=row["state"] in {"COMMITTED", "RETAINED_IDENTICAL"})
        phases = cast("list[dict[str, object]]", value["phases"])
        clean = (
            value["disposition"] in {"COMPLETED", "CANCELLED"}
            and value["effect"]
            == ("REMOVED" if actual_claim.current.request.purpose == "REMOVE" else "SIGNED_OUT")
            and value["cleanup"] == "COMPLETE"
            and value["home_outcome"]
            == (
                "REMOVED_VERIFIED"
                if actual_claim.current.request.purpose == "REMOVE"
                else "UNCHANGED"
            )
            and len(phases) == _CLEAN_PHASE_COUNT
            and phases[0]["verdict"] == "LOGOUT_COMMAND_COMPLETE"
            and cast("dict[str, object]", phases[0]["terminal"])["wait_status"] == 0
            and phases[1]["verdict"] == "VERIFIED_SIGNED_OUT"
        ) or (
            value["disposition"] in {"REFUSED", "CANCELLED"}
            and value["effect"] == "NONE_PROVEN"
            and value["cleanup"] == "NOT_STARTED"
            and value["root_claim_id"] is None
            and value["root_claim_sha256"] is None
            and value["phases"] == []
            and value["home_outcome"] == "UNCHANGED"
        )
        helper.retire_account_result(result)
        if clean and self._claims.get(result.provider) is actual_claim:
            self._clean_terminals[result.provider] = (
                actual_claim.current.request.bytes(),
                result,
                helper,
                actual_claim,
            )
        return row

    def completed_clean(
        self,
        request: wire.AccountOperationRequest,
        result: OwnedAccountOperationResult,
        *,
        helper: HelperClient,
    ) -> bool:
        """Only this owner's exact native terminal ACK/result closes Core admission.

        The registry is populated after native complete/correlation validation,
        never by a decoded ACK, cancellation event or caller-provided closure flag.
        Physical cleanup is still checked independently by the execution owner.
        """
        receipt = self._clean_terminals.get(request.provider_id)
        return (
            receipt is not None
            and receipt[0] == request.bytes()
            and receipt[1] is result
            and receipt[2] is helper
            and type(helper) is HelperClient
            and helper.clock is self.clock
            and self._claims.get(request.provider_id) is receipt[3]
        )
