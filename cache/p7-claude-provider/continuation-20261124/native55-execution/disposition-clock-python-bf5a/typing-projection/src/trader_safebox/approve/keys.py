"""SI4 fixed durable approval-key producer over the accepted SafeBox vault.

Owner: si-design SI4/1859 and PC2-09/901-907. Explicit initialization creates
one Ed25519 pair inside FileVault; reads and signatures never create or repair
it. SI6A/SI13/SI9 own approval policy, trust pins, exports and repinning.
Only public metadata and signatures leave this module. Native private-key
objects remain in vault/keys.py; every borrowed opaque signer is closed.
"""

from typing import NoReturn

from trader_safebox.vault.errors import KeyMismatchError
from trader_safebox.vault.keys import GeneratedKey, KeyAlgorithm, KeyManager, SigningKey

_LABEL = "approval"
_REFUSED = "approval key refused"
_NO_EXPORT = "approval key producer cannot be copied or pickled"


class ApprovalKeyProducer:
    """Fixed internal identity, with an explicit create operation and no authority flags."""

    __slots__ = ("_manager",)

    def __init__(self, manager: KeyManager) -> None:
        if type(manager) is not KeyManager:
            raise KeyMismatchError(_REFUSED)
        self._manager = manager

    def create(self) -> GeneratedKey:
        """Explicitly create the fixed pair once; propagate existing/uncertain/CAS refusal."""
        return self._manager.generate(_LABEL, KeyAlgorithm.ED25519)

    def _signer(self) -> SigningKey:
        key = self._manager.signer(_LABEL)
        accepted = False
        try:
            if key.algorithm is not KeyAlgorithm.ED25519:
                raise KeyMismatchError(_REFUSED)
            accepted = True
            return key
        finally:
            if not accepted:
                key.close()

    def public_key(self) -> GeneratedKey:
        """Read a real private/public pair and bind the separately read public identity."""
        key = self._signer()
        try:
            public = self._manager.public_key(_LABEL)
            if (
                public.algorithm is not KeyAlgorithm.ED25519
                or public.fingerprint_sha256 != key.fingerprint_sha256
            ):
                raise KeyMismatchError(_REFUSED)
            return public
        finally:
            key.close()

    def sign(self, canonical: bytes) -> bytes:
        """Sign caller-owned canonical bytes; the caller supplies its authorization policy."""
        if type(canonical) is not bytes:
            raise KeyMismatchError(_REFUSED)
        key = self._signer()
        try:
            return key.sign(canonical)
        finally:
            key.close()

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"

    def __copy__(self) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        del memo
        raise TypeError(_NO_EXPORT)

    def __reduce__(self) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        del protocol
        raise TypeError(_NO_EXPORT)
