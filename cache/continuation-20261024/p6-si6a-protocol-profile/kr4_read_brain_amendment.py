from pathlib import Path
import sys
sys.stdout.reconfigure(encoding="utf-8")
lines=Path(r"C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md").read_text(encoding="utf-8").splitlines()
for index in range(1557,1583):
    print(f"{index+1}: {lines[index]}")
