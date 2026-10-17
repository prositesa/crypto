import json, sys, datetime, collections
d = json.load(sys.stdin)
print("updateTime", d.get("updateTime"))
ms = d.get("marketSchedules", {})
now = datetime.datetime(2026,10,15,11,40,tzinfo=datetime.timezone.utc).timestamp()*1000
for mk, v in ms.items():
    ss = v.get("sessions", [])
    types = collections.Counter(s["type"] for s in ss)
    cur = [s for s in ss if s["startTime"] <= now < s["endTime"]]
    print(mk, "n", len(ss), dict(types), "current:", [(c["type"], datetime.datetime.utcfromtimestamp(c["startTime"]/1000).isoformat(), datetime.datetime.utcfromtimestamp(c["endTime"]/1000).isoformat()) for c in cur])
    if mk == "EQUITY":
        for s in ss[:12]: print("   ", s["type"], datetime.datetime.utcfromtimestamp(s["startTime"]/1000).isoformat(), "->", datetime.datetime.utcfromtimestamp(s["endTime"]/1000).isoformat())
