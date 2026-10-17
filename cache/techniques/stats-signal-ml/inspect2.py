import json, sys, datetime as dt
d = sys.argv[1]
def ts(ms):
    return dt.datetime.fromtimestamp(int(ms)/1000, dt.UTC).strftime('%a %Y-%m-%d %H:%M')
def load(n):
    with open(f"{d}/{n}", encoding="utf-8") as f:
        return json.load(f)
s = load("ts.json")
print("markets", list(s["marketSchedules"]))
for k, v in s["marketSchedules"].items():
    if "EQUITY" in k and "HK" not in k:
        for x in v["sessions"][:14]:
            print(k, x["type"], ts(x["startTime"]), "->", ts(x["endTime"]))
k = load("kl_qqq.json")
print("QQQUSDT 1h bars (open time, volume, trades):")
for r in k[::4]:
    print(" ", ts(r[0]), r[5], r[8])
