"""Observation probe: a user-chosen passphrase with spaces, per framing (synthetic value)."""

import sys
from pathlib import Path

TIP = Path(__file__).resolve().parent.parent / "tip"
sys.path[:0] = [str(TIP / "src"), str(TIP)]

from trader.adapters.base.transport.scrub import PatternScrubber  # noqa: E402
from trader.obs.sink_scanner import redact_text  # noqa: E402

PP = "Tr4der pass phrase"
for text in (
    "OK-ACCESS-PASSPHRASE: " + PP,
    "{'OK-ACCESS-PASSPHRASE': '" + PP + "'}",
    '{"passphrase": "' + PP + '"}',
    "passphrase=" + PP,
):
    out = redact_text(text)
    print(f"{text.replace(PP, '<pp>')!r:45} scanner_leaks_tail={'pass phrase' in out}")
try:
    scrub = PatternScrubber()
    out = scrub.scrub("OK-ACCESS-PASSPHRASE: " + PP)
    print("transport scrubber, raw header line: leaks_tail=", "pass phrase" in out)
except Exception as exc:  # noqa: BLE001
    print("transport scrubber not constructible without args:", type(exc).__name__)
