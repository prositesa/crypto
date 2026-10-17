"""Compare current exchangeInfo symbols with the archive's symbol folders (survivorship)."""
import json, sys, collections, datetime as dt
live, out = sys.argv[1], sys.argv[2]
fx = json.load(open(f"{live}/fapi_exinfo.json", encoding="utf-8")); dx = json.load(open(f"{live}/dapi_exinfo.json", encoding="utf-8"))
def rows(x, host):
    for s in x["symbols"]:
        st = s.get("status") or s.get("contractStatus")
        yield host, s["symbol"], s.get("contractType"), st, s.get("onboardDate"), s.get("deliveryDate"), s.get("quoteAsset"), s.get("underlyingType")
R = list(rows(fx, "um")) + list(rows(dx, "cm"))
c = collections.Counter((h, ct, st) for h, sy, ct, st, *_ in R)
for k, v in sorted(c.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), str(kv[0][2]))): print(k, v)
trading = [r for r in R if r[3] == "TRADING"]
print("TRADING total", len(trading), collections.Counter((r[0], r[2]) for r in trading))
print("um TRADING quote assets", collections.Counter(r[6] for r in trading if r[0]=="um"))
print("um TRADING underlyingType", collections.Counter(r[7] for r in trading if r[0]=="um"))
arch_um = {p.rstrip('/').split('/')[-1] for p in json.load(open(f"{out}/um_monthly_klines_syms.json", encoding="utf-8"))["prefixes"]}
arch_um_d = {p.rstrip('/').split('/')[-1] for p in json.load(open(f"{out}/um_daily_klines_syms.json", encoding="utf-8"))["prefixes"]}
arch_cm = {p.rstrip('/').split('/')[-1] for p in json.load(open(f"{out}/cm_monthly_klines_syms.json", encoding="utf-8"))["prefixes"]}
ex_um = {r[1] for r in R if r[0]=="um"}; ex_cm = {r[1] for r in R if r[0]=="cm"}
tr_um = {r[1] for r in trading if r[0]=="um"}; tr_cm = {r[1] for r in trading if r[0]=="cm"}
print("archive um monthly folders", len(arch_um), "daily", len(arch_um_d), "union", len(arch_um|arch_um_d))
print("um exchangeInfo rows", len(ex_um), "TRADING", len(tr_um))
print("um TRADING missing from archive (monthly|daily):", len(tr_um - (arch_um|arch_um_d)), sorted(tr_um - (arch_um|arch_um_d))[:40])
print("um TRADING only in daily (new listings):", len(tr_um & (arch_um_d - arch_um)))
gone = (arch_um|arch_um_d) - tr_um
print("um archive folders NOT currently TRADING:", len(gone))
inexinfo_not_trading = gone & ex_um
print("   of which still in exchangeInfo with non-TRADING status:", len(inexinfo_not_trading))
print("   absent from exchangeInfo entirely:", len(gone - ex_um))
und = [s for s in gone if "_" in s]; perp = [s for s in gone if "_" not in s]
print("   dated (quarterly) symbols:", len(und), "  non-dated (perpetual-like):", len(perp))
print("   sample non-dated gone:", sorted(perp)[:60])
print("cm archive", len(arch_cm), "cm exch", len(ex_cm), "cm TRADING", len(tr_cm), "cm gone", len(arch_cm - tr_cm), "cm trading missing", sorted(tr_cm - arch_cm))
json.dump({"um_gone": sorted(gone), "um_trading": sorted(tr_um), "cm_trading": sorted(tr_cm), "cm_gone": sorted(arch_cm - tr_cm)}, open(f"{out}/universe.json","w",encoding="utf-8"))
# onboard dates distribution of TRADING um
od = sorted((r[4], r[1]) for r in trading if r[0]=="um" and r[4])
yrs = collections.Counter(dt.datetime.fromtimestamp(o/1000, dt.UTC).year for o,_ in od)
print("um TRADING onboard years", sorted(yrs.items()))
