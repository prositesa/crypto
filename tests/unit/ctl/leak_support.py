"""Independent leak checks and the Phase 2 test date, shared by the ctl and hardening tests.

Moved here from the retired Core vault tests (P6R-08). The leak checks do NOT call the scrubbers
under test: a scrubber that is wrong would otherwise certify itself. They build their own list of
renderings of a value and also look for long fragments of each, so a truncated or re-wrapped leak
is found too.
"""

import base64
import binascii
import secrets
from collections.abc import Iterable
from urllib.parse import quote

from trader_domain.clock import NS_PER_S

# 2026-10-09T00:00:00Z (the date Phase 2 started; tests never read the host clock).
STEP_1B_NS = 1_791_504_000 * NS_PER_S
FRAGMENT_CHARS = 10  # a leak of 10 consecutive characters of a value counts as a leak
CANARY_RANDOM_BYTES = 16


def canary(prefix: str = "CANARY") -> str:
    """A random, printable secret that appears nowhere in a legitimate output."""
    return f"{prefix}{secrets.token_hex(CANARY_RANDOM_BYTES)}"


def renderings(value: bytes | str) -> set[str]:
    """The textual forms of ``value`` that a careless message could contain."""
    raw = value.encode("utf-8") if isinstance(value, str) else value
    forms = {
        base64.b64encode(raw).decode("ascii"),
        base64.urlsafe_b64encode(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii").upper(),
    }
    forms |= {form.rstrip("=") for form in forms}
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return forms
    return forms | {text, quote(text, safe="")}


def leaked_fragments(output: str, values: Iterable[bytes | str]) -> list[str]:
    """Every rendering of a value (or a 10-character fragment of one) found in ``output``."""
    found: list[str] = []
    for value in values:
        for form in renderings(value):
            if len(form) <= FRAGMENT_CHARS:
                if form in output:
                    found.append(form)
                continue
            windows = (form[i : i + FRAGMENT_CHARS] for i in range(len(form) - FRAGMENT_CHARS + 1))
            found.extend(window for window in windows if window in output)
    return found
