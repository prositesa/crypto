import json, subprocess, sys
out = subprocess.run([sys.executable,"-m","ruff","check","tests/integration","--select","E501","--output-format=json"],capture_output=True,text=True,encoding="utf-8").stdout
for e in json.loads(out):
    f=e["filename"]; l=e["location"]["row"]
    line=open(f,encoding="utf-8").read().splitlines()[l-1]
    print(f.replace("\\","/").split("marketdata/")[-1], l, repr(line.strip()[:120]))
