import json
from collections import Counter

D = "C:/Users/NSDAA/CRYPTO/.cache/design/"
for p in ["dq-rules/ws_c3.jsonl", "dq-rules/ws_c2.jsonl", "dq-rules/ws_c8.jsonl"]:
    for line in open(D + p, encoding="utf-8"):
        r = json.loads(line)
        if r["kind"] == "snapshot":
            print(p, {k: v for k, v in r.items() if k not in ("bids", "asks")})
            break
kinds = Counter()
for line in open(D + "architect-module-plan/ws_ws3_public_stream_combined.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if "text" not in r:
        print("ws3 non-text row", {k: (str(v)[:100]) for k, v in r.items()})
    else:
        t = json.loads(r["text"])
        kinds[t.get("stream", "?")] += 1
print("ws3 streams", kinds)
import glob, os
for f in sorted(glob.glob(D + "architect-module-plan/*")):
    print(os.path.basename(f), os.path.getsize(f))
