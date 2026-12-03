"""Core-side prompt guard predicate built on the FN15 sink scanner (Phase 18 FN15).

``prompt_has_secret`` has the contract ``BrainRuntime`` consumes for its ``prompt_guard``
(``Callable[[str], bool]``; the runtime refuses a call with PROMPT_REFUSED and records
SECRET_IN_PROMPT unless the result is exactly ``False``): ``True`` means the text holds a
secret-shaped span and must not leave core.

It is fail-closed: anything that is not a native ``str``, any scanner error and any scanner
result that is not a tuple answer ``True``. It never raises with the text, never logs, keeps or
returns it, and performs no I/O.

This module is NOT wired: the brain service still binds ``config.secret_scan.looks_like_secret``.
The two predicates differ in both directions (tests/security/test_prompt_guard.py pins the
measured tables), so wiring is a separate reviewed decision:
- the scanner also refuses legitimate long runs: a 64-character sha256 (KEY_ID) and any run of
  40 or more ``[A-Za-z0-9+/_-]`` characters such as a long reason code (ENCODED_SECRET);
- the scanner does not refuse some bare markers the configuration guard refuses (a non-private
  PEM header, a cloud access key id, a bare header name, a placeholder assignment).
"""

from typing import Final

from trader.obs.sink_scanner import scan_text

SECRET_PRESENT: Final = True
"""The refusal answer; every failure path returns it."""


def prompt_has_secret(text: str) -> bool:
    """Return ``False`` only when the scanner finds no secret-shaped span in native ``text``."""
    if type(text) is not str:
        return SECRET_PRESENT
    try:
        findings = scan_text(text)
    except Exception:  # noqa: BLE001 - fail closed; the error may carry the text, so drop it.
        return SECRET_PRESENT
    if type(findings) is not tuple:
        return SECRET_PRESENT
    return len(findings) != 0
