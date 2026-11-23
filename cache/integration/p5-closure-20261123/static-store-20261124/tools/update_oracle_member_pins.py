import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
rows = json.loads((ROOT / ".cache/static-closure-store/independent-oracle-pins.json").read_text(encoding="utf-8"))
pattern = re.compile(r"    assert ((RiskCode|RefusalReason)\.([A-Z_]+))(?:\.value)? == ([^\n]+)")
changed = []
for row in rows:
    path = ROOT / row["path"]
    source = path.read_text(encoding="utf-8")
    def replacement(match):
        name = match[2].lower() + "_" + match[3].lower()
        return f"    {name}: str = {match[1]}\n    assert {name} == {match[4]}"
    after = pattern.sub(replacement, source)
    if after != source:
        path.write_text(after, encoding="utf-8", newline="\n")
        changed.append(row["path"])
print(json.dumps(changed))
