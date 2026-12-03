"""Independent synthetic helpers: no production scrubber is used as its own oracle."""

import base64
import binascii
from collections.abc import Iterable
from itertools import count
from urllib.parse import quote

FRAGMENT_CHARS = 10
_sequence = count()


def canary(prefix: str = "CANARY") -> str:
    """A deterministic, synthetic value, distinct on every call; never a real credential."""
    return f"{prefix}-synthetic-{next(_sequence):032x}"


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
