import re
from pathlib import Path

for path in list(Path("tests/unit/ctl").glob("test_market_*.py")) + [Path("tests/architecture/rules/scope.py"), Path("src/trader/admin/ctl/market_real_wiring.py")]:
    text = path.read_text(encoding="utf-8")
    out = []
    changed = False
    for line in text.split("\n"):
        if re.match(r"^# --- .* -{5,}$", line) and len(line) > 100:
            line = line[:100].rstrip("-").rstrip() 
            line = line + " " + "-" * max(0, 100 - len(line) - 1)
            changed = True
        out.append(line)
    if changed:
        path.write_text("\n".join(out), encoding="utf-8", newline="\n")
