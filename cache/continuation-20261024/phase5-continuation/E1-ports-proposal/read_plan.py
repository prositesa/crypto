from pathlib import Path
import sys
sys.stdout.reconfigure(encoding="utf-8")
lines=Path(r"C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md").read_text(encoding="utf-8").splitlines()
for first,last in [(192,225),(300,365),(1041,1081),(2028,2085),(2133,2189)]:
    print("PLAN",first,last)
    for number in range(first,last+1):
        print(f"{number}: {lines[number-1]}")
