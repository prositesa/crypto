# Cooperative full and incremental audit verification

Claim: Root main b05f82262, goal B in the existing natural producer claims packet.

`AuditLog(handle, clock, *, abort_check=None)` retains every existing integrity
condition and default full/incremental verification behavior. A trusted optional
synchronous non-reentrant check can return None or raise to stop verification.
It cannot supply a verified head, skip a row, approve data or cap history.

Checks run before incremental admission and each verification batch, before each
row and after its complete canonical/hash verification. A raised exception
propagates unchanged. No partially verified head enters the writer cache: only a
fully completed original verification may update it. Reader verification remains
full from genesis and never borrows writer cached trust. A fresh verification can
recover after abort; corrupted rows must still refuse with or without a check.

This is cooperative interruption at explicit work boundaries. It cannot promise
hard wall completion inside a huge individual JSON/hash operation or kernel I/O.
The API creates no duration/default/Clock authority, financial truth or new audit
writer. Tests are additional Store API tests over real native rows, never moved
from the complete preserved admin consumer module. It is independent of A and C.
