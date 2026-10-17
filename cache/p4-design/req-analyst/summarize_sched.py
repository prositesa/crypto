import json, sys, datetime as dt
d = json.load(open(sys.argv[1]))
print("updateTime", dt.datetime.fromtimestamp(d["updateTime"]/1000, dt.UTC).isoformat())
for g, v in d["marketSchedules"].items():
    types = {}
    for s in v["sessions"]:
        h = (s["endTime"]-s["startTime"])/3.6e6
        types.setdefault(s["type"], [0, 0.0]); types[s["type"]][0]+=1; types[s["type"]][1]+=h
    first = dt.datetime.fromtimestamp(v["sessions"][0]["startTime"]/1000, dt.UTC)
    last = dt.datetime.fromtimestamp(v["sessions"][-1]["endTime"]/1000, dt.UTC)
    print(g, first.strftime("%a %m-%d %H:%M"), "->", last.strftime("%a %m-%d %H:%M"), {k:(n, round(h,1)) for k,(n,h) in types.items()})
    if g in ("EQUITY", "COMMODITY", "FX"):
        for s in v["sessions"]:
            a = dt.datetime.fromtimestamp(s["startTime"]/1000, dt.UTC); b = dt.datetime.fromtimestamp(s["endTime"]/1000, dt.UTC)
            if a.weekday() >= 4 or b.weekday() >= 5 or a.weekday()==0:
                print("   ", s["type"], a.strftime("%a %m-%d %H:%M"), "->", b.strftime("%a %m-%d %H:%M"))
