import json, subprocess, sys
paths = sys.argv[1:] or ["src"]
out = subprocess.run([r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe","-m","ruff","check",*paths,"--output-format","json"],capture_output=True,text=True).stdout
data = json.loads(out or "[]")
for d in data:
    f = d["filename"]; row = d["location"]["row"]
    line = open(f,encoding="utf-8").read().splitlines()[row-1]
    print(f"{f.split('CRYPTO')[-1]}:{row}: {d['code']} {d['message'][:60]} | {line[:150]}")
print(len(data), "findings")
