import json, sys, collections
d = json.load(open(sys.argv[1]))
ins = [i for i in d["instruments"] if i.get("symbol","").startswith("PF_")]
plats = set(p for i in ins for p in i.get("platformsPermitted") or [])
sa_ok = [i for i in ins if "SA" not in (i.get("countriesBanned") or []) and not i.get("isExpired")]
print("PF not SA-banned", len(sa_ok), "of", len(ins))
excl = [i["symbol"] for i in sa_ok if "payward_digital_solutions" in i["platformsPermitted"] and len(i["platformsPermitted"])==1]
print("payward-only, SA ok:", len(excl), excl[:20])
for p in sorted(plats):
    if p=="payward_digital_solutions": continue
    diff = [i["symbol"] for i in sa_ok if "payward_digital_solutions" in i["platformsPermitted"] and p not in i["platformsPermitted"]]
    print(f"permitted to payward but not {p}: {len(diff)}", diff[:6])
x=[i for i in ins if i["symbol"]=="PF_XBTUSD"][0]; print("XBT perm", x["platformsPermitted"], "banned", x["countriesBanned"])
# admitted set per plan approx (crypto, tradfi false)
