"""Wave 3: every one of the 36 registry defaults changed by one step; the default pins must fail."""

import re
from pathlib import Path

KEYS = "src/trader/config/keys.py"
SOURCE = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/t9-dq/clean") / KEYS
text = SOURCE.read_text(encoding="utf-8")
MUTANTS: list[dict] = []
pattern = re.compile(r'(?P<head>\(\n    "(?P<name>data\.[a-z_.]+)",\n    default=)(?P<value>[0-9_.]+)(?P<tail>,)')
for match in pattern.finditer(text):
    name = match.group("name")
    if name == "data.exchange_info.refresh_s":
        continue
    raw = match.group("value")
    if "." in raw:
        new_value = repr(round(float(raw) + 0.01, 3))
    else:
        number = int(raw.replace("_", ""))
        new_value = str(number + 1)
    old = match.group(0)
    new = match.group("head") + new_value + match.group("tail")
    MUTANTS.append(
        {
            "id": "D:" + name,
            "desc": f"default of {name} {raw} -> {new_value}",
            "file": KEYS,
            "old": old,
            "new": new,
            "targets": ["tests/unit/config/test_defaults.py", "tests/unit/config/test_market_data_keys.py"],
        }
    )
