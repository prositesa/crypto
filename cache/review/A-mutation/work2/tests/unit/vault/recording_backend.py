"""A fake Credential Manager that remembers which blobs were read, for the "private half" tests.

A vault-level recorder that logs ``fetch`` cannot see ``WindowsVault.exists``: that method calls
``CredRead``, which returns the whole blob (SAFE-08, F7). The record is therefore taken one level
lower, at the backend, where every blob that the operating system hands over goes through ``read``.
"""

from tests.unit.vault.support import FakeCredentialBackend

PRIVATE_ENTRY_SUFFIX = "_private"


class RecordingBackend(FakeCredentialBackend):
    """``FakeCredentialBackend`` that remembers every target whose blob was read."""

    def __init__(self) -> None:
        """Start empty, with nothing read yet."""
        super().__init__()
        self.reads: list[str] = []

    def read(self, target: str) -> str | None:
        """Record the target, then answer as the fake does."""
        self.reads.append(target)
        return super().read(target)

    def private_reads(self) -> list[str]:
        """The targets read so far that hold a private key (``<namespace>/key_<label>_private``)."""
        return [target for target in self.reads if target.endswith(PRIVATE_ENTRY_SUFFIX)]

    def forget(self) -> None:
        """Forget what was read so far (call it between set-up and the operation under test)."""
        self.reads.clear()
        self.enumerations.clear()
