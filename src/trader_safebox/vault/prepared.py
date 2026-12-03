"""One vault-owned prepared key as the original read-only KeySource interface.

The constructor takes ownership of a freshly loaded/consumed original holder,
never a holder borrowed from the active VaultKeys cache. It adds no key store,
generation, READY result, approval, permission verdict or activation capability.
The caller finishes its owned reads before closing this source; close is not an
in-flight read drain or an activation safe point.

Staged asymmetric keys still come from KeyManager.signer(staged=True), including
its actual private/public pair check and original load_generation. Sealed HMAC
intake still comes from SealedIntake.consume; it remains unsaved and has no load
generation. Kraken intake supplies the same decoded HmacSigningKey used by the
native base64-secret loader; this source does not decode or re-encode it again.
Immutable SDK/Python copies cannot be promised erased.
"""

from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING, Self

from trader_safebox.vault.errors import KeyMismatchError
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from trader_safebox.vault.intake import SealedIntake
    from trader_safebox.vault.keys import HmacSigningKey, SigningKey


class PreparedKeySource:
    """A single fixed venue and one owned opaque holder for in-box signed reads.

    Construction transfers the fresh holder's lifetime to this object, including
    cleanup on refusal. No key bytes or wire representation are exposed. Equal
    DATA is not an authority proof; only the existing signer/checker owns those
    operations. This source must not replace the active production KeySource.
    """

    __slots__ = ("_holder", "_lock", "_venue")

    def __init__(self, *, venue: Venue, holder: SigningKey | HmacSigningKey) -> None:
        if type(venue) is not Venue:
            holder.close()
            raise KeyMismatchError("prepared key venue refused")
        try:
            _ = holder.api_key_id
            lock = Lock()
        except BaseException:
            holder.close()
            raise
        self._venue = venue
        self._holder: SigningKey | HmacSigningKey | None = holder
        self._lock = lock

    @classmethod
    def from_intake(
        cls,
        intake: SealedIntake,
        envelope: bytes,
        *,
        device_binding: bytes,
    ) -> Self:
        """Consume the original one-shot intake; derive venue from its bound offer.

        The original intake owns device DATA, TTL, envelope/credential validation
        and decryption. Neither the offer nor a successful consume grants paired
        HUMAN authority, a passing private check or permission to activate.
        """
        try:
            venue = Venue(intake.offer.venue.upper())
        except ValueError:
            raise KeyMismatchError("prepared key venue refused") from None
        holder = intake.consume(envelope, device_binding=device_binding)
        result: Self | None = None
        try:
            result = cls(venue=venue, holder=holder)
            return result
        finally:
            if result is None:
                holder.close()

    def key(self, venue: Venue) -> SigningKey | HmacSigningKey | None:
        """The same original holder for its one venue, or None after close."""
        with self._lock:
            return self._holder if venue == self._venue else None

    def close(self) -> None:
        """Detach once, then wipe the owned original holder outside the lock."""
        with self._lock:
            holder, self._holder = self._holder, None
        if holder is not None:
            holder.close()

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, spec: str) -> str:
        del spec
        return "***"
