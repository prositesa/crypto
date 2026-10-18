"""Scratch (SI0): derive src/trader_domain/guard_wire.py from src/trader_safebox/wire.py."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
wire = (ROOT / "src/trader_safebox/wire.py").read_text(encoding="utf-8")
codes = (ROOT / "src/trader_safebox/codes.py").read_text(encoding="utf-8")

lines = wire.split("\n")
def index(prefix):
    return next(i for i, line in enumerate(lines) if line.startswith(prefix))

enum_start = index("class Venue(StrEnum):")
ceiling_start = index("class CeilingKey(StrEnum):")
records_start = index("# The records of the ceilings and the ladders") - 1
codec_start = index("# The codec: writing") - 1

enums = "\n".join(lines[ceiling_start:records_start]).rstrip() + "\n"
records = "\n".join(lines[records_start:codec_start]).rstrip() + "\n"

def rename(text):
    text = re.sub(r"\bVenue\b", "VenueId", text)
    return re.sub(r"\bFamily\b", "ContractFamily", text)

codes_body = codes[codes.index("class RefusalKind"):].rstrip().replace("= MappingProxyType(", "= types.MappingProxyType(") + chr(10)
head = (ROOT / ".cache/p4-impl/SI0/guard_wire_head.py").read_text(encoding="utf-8")
tail = (ROOT / ".cache/p4-impl/SI0/guard_wire_codec.py").read_text(encoding="utf-8")
out = head.rstrip() + "\n\n\n" + codes_body + "\n\n" + rename(enums) + "\n\n" + rename(records) + "\n\n" + tail.lstrip()
(ROOT / "src/trader_domain/guard_wire.py").write_text(out, encoding="utf-8", newline="\n")
print("written", out.count("\n"), "lines")
