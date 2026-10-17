import json, collections, datetime
ei = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
S = {s['symbol']: s for s in ei['symbols']}
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%m-%d %H:%M:%S')
fi = json.load(open('out/36_fundingInfo.json', encoding='utf-8'))
print("fundingInfo rows", len(fi), "keys", list(fi[0].keys()), fi[0])
fam = collections.Counter(((S[r['symbol']]['contractType'], S[r['symbol']]['status']) if r['symbol'] in S else ('UNKNOWN','-')) for r in fi)
print(fam)
print("intervals", collections.Counter(r['fundingIntervalHours'] for r in fi))
print("caps", collections.Counter((r['adjustedFundingRateCap'], r['adjustedFundingRateFloor']) for r in fi).most_common(6))
trad = [s for s,x in S.items() if x['status']=='TRADING']
infos = {r['symbol'] for r in fi}
print("TRADING symbols absent from fundingInfo:", [s for s in trad if s not in infos][:20], len([s for s in trad if s not in infos]))
print("TradFi in fundingInfo:", collections.Counter(r['fundingIntervalHours'] for r in fi if r['symbol'] in S and S[r['symbol']]['contractType']=='TRADIFI_PERPETUAL'))
print("types", {k: type(v).__name__ for k, v in fi[0].items()})
# premiumIndex nextFundingTime vs interval
pi = {r['symbol']: r for r in json.load(open('out/35_premIdx_all_r2.json', encoding='utf-8'))}
mism = collections.Counter()
now = pi['BTCUSDT']['time']
for r in fi:
    s = r['symbol']
    if s in pi and pi[s]['nextFundingTime']:
        mism[(r['fundingIntervalHours'], ts(pi[s]['nextFundingTime'])[6:11])] += 1
print("interval vs nextFundingTime hh:mm:", mism.most_common(10))
print("--- fundingRate BTCUSDT default")
fr = json.load(open('out/37_fundingRate_btc.json', encoding='utf-8'))
print(len(fr), fr[0], fr[-1], {k: type(v).__name__ for k, v in fr[0].items()})
print("   spacing hours", collections.Counter((b['fundingTime']-a['fundingTime'])//3600000 for a, b in zip(fr, fr[1:])))
print("   span:", ts(fr[0]['fundingTime']), "->", ts(fr[-1]['fundingTime']))
print("--- fundingRate no symbol limit=3")
print(open('out/38_fundingRate_nosym_l3.json').read())
pb = pi['BTCUSDT']; print("premiumIndex BTCUSDT", pb)
print("premium all  interestRate set:", collections.Counter(r['interestRate'] for r in pi.values()).most_common(3))
