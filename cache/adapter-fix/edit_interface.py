import pathlib

p = pathlib.Path("src/trader/adapters/base/interface.py")
s = p.read_text(encoding="utf-8")

old = '''Engines never import this package (AR-R-01): they take an adapter by injection.
"""

from typing import Final, Protocol, runtime_checkable
'''
new = '''Engines never import this package (AR-R-01): they take an adapter by injection.

Beside the Protocol sits an OPTIONAL one, ``DiagnosticsSource``: what an adapter noticed about its
own reads without being asked for it (an enumeration value it did not know, a symbol it had to skip,
how old the listing was). It makes no request. It is separate from ``ExchangeAdapter`` so that a fake
or another venue need not implement it, and a reader asks ``isinstance(adapter, DiagnosticsSource)``
(review finding F5: these facts were collected inside ``BinanceAdapter`` where nothing read them).
"""

from dataclasses import dataclass
from typing import Final, Protocol, runtime_checkable
'''
assert old in s
s = s.replace(old, new, 1)

old = '''"""The coroutine methods of ``ExchangeAdapter``. A test pins the Protocol to this tuple."""
'''
new = '''"""The coroutine methods of ``ExchangeAdapter``. A test pins the Protocol to this tuple."""


@dataclass(frozen=True, slots=True)
class UnknownValue:
    """An enumeration value the adapter did not know, kept as UNKNOWN in the model (BX-DC-18).

    ``value`` is exchange text (untrusted), already cut short and reduced to printable characters
    by the adapter; show it through a console-safe renderer.
    """

    operation: str
    field: str
    value: str


@dataclass(frozen=True, slots=True)
class ReadDiagnostics:
    """What the latest reads of an adapter noticed. An empty value means "nothing noticed".

    * ``info_lag_ms``: the exchange time now minus the ``serverTime`` inside the last listing
      (``exchangeInfo``), in milliseconds. A listing that is hours old can be a cached copy
      (docs/evidence/phase-2/public-probes.md, probes 7 and 8). None: no listing was read, or no
      usable clock offset existed to compute it.
    * ``skipped_symbols``: symbols of the last listing that could not be parsed and are not TRADING;
      they are absent from ``ExchangeInfo``, which callers must read as "not tradable".
    * ``unknown_values``: enumeration values met in the latest read of each operation.
    """

    info_lag_ms: int | None = None
    skipped_symbols: tuple[str, ...] = ()
    unknown_values: tuple[UnknownValue, ...] = ()
'''
assert old in s
s = s.replace(old, new, 1)

s = s.rstrip("\n") + '''


@runtime_checkable
class DiagnosticsSource(Protocol):
    """An adapter that can say what its reads noticed. Optional: ``ExchangeAdapter`` does not need it."""

    def diagnostics(self) -> ReadDiagnostics:
        """What the latest reads noticed (see ``ReadDiagnostics``). Makes no request."""
        ...
'''
p.write_text(s, encoding="utf-8", newline="\n")

# exports
p = pathlib.Path("src/trader/adapters/base/__init__.py")
s = p.read_text(encoding="utf-8")
old = "from trader.adapters.base.interface import READ_METHODS, ExchangeAdapter\n"
new = '''from trader.adapters.base.interface import (
    READ_METHODS,
    DiagnosticsSource,
    ExchangeAdapter,
    ReadDiagnostics,
    UnknownValue,
)
'''
assert old in s
s = s.replace(old, new, 1)
old = '''    "AdapterCapabilities",
    "ExchangeAdapter",
    "ReadOnlyAdapterView",
    "ReadOnlyCapability",
    "WriteSurfaceError",
'''
new = '''    "AdapterCapabilities",
    "DiagnosticsSource",
    "ExchangeAdapter",
    "ReadDiagnostics",
    "ReadOnlyAdapterView",
    "ReadOnlyCapability",
    "UnknownValue",
    "WriteSurfaceError",
'''
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
