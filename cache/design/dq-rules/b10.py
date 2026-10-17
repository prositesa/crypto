import json, collections
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c5.jsonl", encoding="utf-8")]
for r in recs:
    if r["kind"] in ("send","ctl","wsping","bad"): print(r["kind"], r.get("frame") or r.get("j") or r)
msgs=[r for r in recs if r["kind"]=="msg"]
print(collections.Counter(m["st"] for m in msgs))
# messages after UNSUBSCRIBE
