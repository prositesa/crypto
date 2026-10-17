import gzip, json, glob, os, collections, sys
D = "C:/Users/NSDAA/CRYPTO/.cache/design"
def iter_texts():
    for p in sorted(glob.glob(D + "/live-shapes/captures/c*.log")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#"): continue
                parts = line.rstrip("\n").split("\t", 1)
                if len(parts) == 2:
                    yield os.path.basename(p), int(parts[0]), parts[1]
    for p in sorted(glob.glob(D + "/ws-streams/w*.jsonl.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line: continue
                d = json.loads(line)
                if d.get("k") == "t":
                    yield os.path.basename(p), d["r"], d["m"]
    for p in sorted(glob.glob(D + "/architect-module-plan/ws_ws*.jsonl")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                yield os.path.basename(p), d["wall_ns"], d["text"]
