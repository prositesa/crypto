import json, sys, time
sys.path.insert(0, ".cache/design/dq-rules")
import rest
st, h, b, rec = rest.get("fapi.binance.com", "/fapi/v1/tradingSchedule", save="fapi_tradingSchedule.json")
print(rec["n"], st, rec["bytes"], "w", rec["used_weight_1m"], rec["rtt_ms"])
j = json.loads(b)
print(list(j.keys()), j.get("updateTime"))
ms = j["marketSchedules"]
print(type(ms), list(ms.keys()) if isinstance(ms, dict) else None)
def hm(ms_): return time.strftime("%a %m-%d %H:%M", time.gmtime(ms_/1000))
for k, v in ms.items():
    print("==", k, type(v), list(v.keys()) if isinstance(v, dict) else len(v))
    sess = v.get("sessions") if isinstance(v, dict) else v
    for s in (sess or [])[:12]:
        print("   ", {kk: (hm(vv) if kk in ("startTime","endTime") else vv) for kk,vv in s.items()})
