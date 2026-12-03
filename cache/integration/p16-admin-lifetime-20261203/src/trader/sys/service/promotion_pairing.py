"""Live native confirmation lifetime, rechecked without I/O on the Core FULL.

The original paired issuer supplies lifetime DATA. The original session binds it
to its actual challenge/body/peer and shared mutation fence; DATA alone cannot
implement this source. No cache, ticker, renewed TTL or background task exists.
"""

from __future__ import annotations

import hmac
from typing import TYPE_CHECKING

from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import DeviceStatus, device_status

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock
    from trader_domain.promotion_pairing import NativeApprovalConfirmationV2


class NativePairingRefusedError(ValueError):
    def __init__(self) -> None:
        super().__init__("PROMOTION_ORIGINAL_PAIRING_NOT_CURRENT")


class BoundNativePairingSource:
    def __init__(
        self,
        confirmation: NativeApprovalConfirmationV2,
        clock: Clock,
        current: Callable[[], None],
        deadline_ns: int,
    ) -> None:
        self._confirmation, self._clock = confirmation, clock
        self._current, self._deadline_ns = current, deadline_ns

    def require_current(self, device_digest: str, *, deadline_ns: int) -> None:
        self._current()  # Original live peer/session AND shared revision fence.
        original = self._confirmation
        if (
            deadline_ns != self._deadline_ns
            or self._clock.monotonic_ns() >= deadline_ns
            or not hmac.compare_digest(device_digest, original.device_digest)
        ):
            raise NativePairingRefusedError
        try:
            status = device_status(
                original.pairing.record,
                self._clock.now_utc_ns() // NS_PER_MS,
                original.pairing.policy,
            )
        except (ValueError, TypeError):
            raise NativePairingRefusedError from None
        if status is not DeviceStatus.ACTIVE:
            raise NativePairingRefusedError
        self._current()


class NativePromotionPairingFactory:
    def bind(
        self,
        confirmation: NativeApprovalConfirmationV2,
        *,
        clock: Clock,
        current: Callable[[], None],
        deadline_ns: int,
    ) -> BoundNativePairingSource:
        source = BoundNativePairingSource(confirmation, clock, current, deadline_ns)
        source.require_current(confirmation.device_digest, deadline_ns=deadline_ns)
        return source
