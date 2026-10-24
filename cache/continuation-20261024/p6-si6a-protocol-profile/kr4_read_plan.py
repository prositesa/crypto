from pathlib import Path
import sys
sys.stdout.reconfigure(encoding="utf-8")
root=Path(r"C:/Users/NSDAA/CRYPTO")
si=(root/".cache/si-design/PLAN.md").read_text(encoding="utf-8").splitlines()
for first,last in [(740,820),(1982,2015)]:
    print("SI",first,last)
    for number in range(first,last+1):
        print(f"{number}: {si[number-1]}")
brain=(root/".cache/brain-design/PLAN.md").read_text(encoding="utf-8").splitlines()
for index,line in enumerate(brain):
    if "AMENDMENT 6" in line and "(" not in line and ("2026" in line or line.startswith("AMENDMENT")):
        print("BRAIN AMD6",index+1)
        for offset,text in enumerate(brain[index:index+28],index+1):
            print(f"{offset}: {text}")
