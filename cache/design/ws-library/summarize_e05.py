import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
print(d.pop("loop"))
for k, v in d.items():
    if "harness_exc" in v:
        print(f"{k:58s} HARNESS {v['harness_exc'][:150]}"); continue
    ex = v.get("exc", [])
    top = ex[0]["type"].split(".")[-1] + (": " + ex[0]["msg"][:70] if ex else "")
    cause = ""
    if len(ex) > 1:
        cause = " <- " + ex[1]["type"].split(".")[-1] + (f"[{ex[1].get('winerror')}]" if ex[1].get('winerror') else "") + ": " + ex[1]["msg"][:60]
    print(f"{k:58s} {v.get('phase'):8s} dt={v.get('dt')} | {top}{cause}")
    extra = {kk: v[kk] for kk in ("status", "headers", "ws_close_code", "parser_exc", "recv_exc", "n_msgs", "msgs_head", "sent") if kk in v and v[kk] not in (None, "None", [], 0)}
    print("      ", json.dumps(extra)[:330])
