import json, collections, datetime
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%m-%d %H:%M:%S')
L = lambda n: json.load(open(n, encoding='utf-8'))
for n in ['47_oiHist_btc_5m_l500','48_lsGlobal_btc_5m_l500','49_taker_btc_5m_l500','51_basis_btc_cq_5m','52_oiHist_xau_1h','53_oiHist_btcq_1h']:
    j = L(f'out/{n}.json')
    print("==", n, len(j))
    print("   first", json.dumps(j[0])); print("   last ", json.dumps(j[-1]))
    print("   types", {k: type(v).__name__ for k, v in j[0].items()})
    k = 'timestamp'
    print("   span", ts(j[0][k]), "->", ts(j[-1][k]), "gaps", collections.Counter(b[k]-a[k] for a, b in zip(j, j[1:])).most_common(3))
print("== topLSAcct without key:", open('out/50_topLSAcct_btc_nokey.json').read())
print("== old40d:", open('out/54_oiHist_btc_1d_old40d.json').read())
