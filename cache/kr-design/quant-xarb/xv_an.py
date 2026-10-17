"""Cross-venue 1m analysis: deviation level, fast deviations, persistence, lead-lag, coarse convergence backtest."""
import sys, os, json, math, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
H = 'hist/'
def load_series(venue, c, tag):
    s = {}; v = {}
    if venue == 'kr':
        for x in json.load(open(f'{H}kr_trade1m_{c}_{tag}.json')):
            t = x['time'] // 60000; s[t] = float(x['close']); v[t] = float(x['volume'])
    elif venue == 'bn':
        for x in json.load(open(f'{H}bn_1m_{c}_{tag}.json')):
            t = x[0] // 60000; s[t] = float(x[4]); v[t] = float(x[5])
    elif venue == 'by':
        for x in json.load(open(f'{H}by_1m_{c}_{tag}.json')):
            t = int(x[0]) // 60000; s[t] = float(x[4]); v[t] = float(x[5])
    elif venue == 'ok':
        for x in json.load(open(f'{H}ok_1m_{c}_{tag}.json')):
            t = int(x[0]) // 60000; s[t] = float(x[4]); v[t] = float(x[5])
    return s, v
def q(xs, p):
    xs = sorted(xs); 
    if not xs: return float('nan')
    return xs[min(len(xs) - 1, int(p * len(xs)))]
def corr(a, b):
    ma, mb = st.mean(a), st.mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else float('nan')
def analyze(c, va, vb, tag_a, tag_b, cost_bps, base_win=60, thetas=(10, 15, 20, 30, 50)):
    A, Av = load_series(va, c, tag_a); B, Bv = load_series(vb, c, tag_b)
    ts = sorted(t for t in A if t in B and Av.get(t, 0) > 0 and Bv.get(t, 0) > 0)
    if len(ts) < 200: return None
    d = {t: 1e4 * math.log(A[t] / B[t]) for t in ts}
    out = {'coin': c, 'pair': f'{va}-{vb}', 'minutes': len(ts), 'days': round((ts[-1] - ts[0]) / 1440, 2)}
    dv = [d[t] for t in ts]
    out['level_mean_bps'] = round(st.mean(dv), 2); out['level_sd_bps'] = round(st.pstdev(dv), 2)
    # fast deviation vs trailing median
    z = {}
    for i, t in enumerate(ts):
        w = [d[x] for x in ts[max(0, i - base_win):i] if t - x <= base_win]
        if len(w) >= base_win // 2: z[t] = d[t] - st.median(w)
    zv = list(z.values())
    out['z_abs_q50_q90_q99_q999_max'] = [round(q([abs(x) for x in zv], p), 1) for p in (0.5, 0.9, 0.99, 0.999)] + [round(max(abs(x) for x in zv), 1)]
    per_day = len(zv) / 1440
    out['minutes_per_day_abs_z_over'] = {th: round(sum(abs(x) > th for x in zv) / per_day, 2) for th in thetas}
    # AR(1) of z at 1 min
    zt = sorted(z)
    pairs = [(z[t], z[t + 1]) for t in zt if t + 1 in z]
    out['z_ar1'] = round(corr([p[0] for p in pairs], [p[1] for p in pairs]), 3)
    # persistence of episodes |z|>th: run lengths
    runs = {}
    for th in thetas:
        L = []; cur = 0; prev = None
        for t in zt:
            if abs(z[t]) > th and (prev is not None and t == prev + 1 and cur > 0 or cur == 0):
                cur = cur + 1 if abs(z[t]) > th else 0
            if abs(z[t]) <= th or (prev is not None and t != prev + 1):
                if cur: L.append(cur)
                cur = 1 if abs(z[t]) > th else 0
            prev = t
        if cur: L.append(cur)
        runs[th] = [len(L), round(st.mean(L), 2) if L else 0, max(L) if L else 0]
    out['episodes_n_meanlen_maxlen_min'] = runs
    # lead-lag on 1m log returns
    ra = {t: math.log(A[t] / A[t - 1]) for t in ts if t - 1 in A and Av.get(t - 1, 0) > 0}
    rb = {t: math.log(B[t] / B[t - 1]) for t in ts if t - 1 in B}
    ll = {}
    for k in (-2, -1, 0, 1, 2):
        xs = [(ra[t], rb[t - k]) for t in ra if (t - k) in rb]
        ll[k] = round(corr([x[0] for x in xs], [x[1] for x in xs]), 3)
    out['corr_rA_t_vs_rB_t-k'] = ll  # k>0: B leads A by k minutes
    # coarse convergence backtest: detect at t close, enter at t+1 close, exit when |z|<th/3 or t+1+30
    bt = {}
    for th in thetas:
        trades = []; t_busy = -1
        for t in zt:
            if t <= t_busy or abs(z[t]) <= th or (t + 1) not in d: continue
            s = 1 if z[t] > 0 else -1  # A rich: short A, long B -> gain when d falls
            base = d[t] - z[t]
            e = d[t + 1]; ex = None
            for k in range(2, 32):
                if (t + k) not in d: continue
                ex = d[t + k]
                if abs(d[t + k] - base) < th / 3: break
            if ex is None: continue
            trades.append(s * (e - ex)); t_busy = t + k
        if trades:
            bt[th] = {'n': len(trades), 'per_day': round(len(trades) / (len(ts) / 1440), 2), 'gross_mean_bps': round(st.mean(trades), 2),
                      'net_mean_bps': round(st.mean(trades) - cost_bps, 2), 'win_net': round(sum(x > cost_bps for x in trades) / len(trades), 2)}
    out['convergence_bt_cost_%gbps' % cost_bps] = bt
    return out
if __name__ == '__main__':
    COINS = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'LINK', 'SUI', 'AVAX']
    res = []
    spec = sys.argv[1] if len(sys.argv) > 1 else 'kr-bn-7d'
    for c in COINS:
        try:
            if spec == 'kr-bn-7d': r = analyze(c, 'kr', 'bn', '7d', '7d', float(sys.argv[2]) if len(sys.argv) > 2 else 20.0)
            elif spec == 'kr-bn-crash': r = analyze(c, 'kr', 'bn', 'crash', 'crash', 20.0, base_win=30, thetas=(10, 20, 30, 50, 100, 200))
            elif spec == 'by-bn-crash': r = analyze(c, 'by', 'bn', 'crash', 'crash', 21.0, base_win=30, thetas=(10, 20, 30, 50, 100, 200))
            elif spec == 'ok-bn-crash': r = analyze(c, 'ok', 'bn', 'crash', 'crash', 20.0, base_win=30, thetas=(10, 20, 30, 50, 100, 200))
            elif spec == 'kr-by-3d': r = analyze(c, 'kr', 'by', '7d', '3d', 21.0)
            elif spec == 'by-bn-3d': r = analyze(c, 'by', 'bn', '3d', '7d', 21.0)
            elif spec == 'ok-bn-1d': r = analyze(c, 'ok', 'bn', '1d', '7d', 20.0)
            elif spec == 'kr-ok-1d': r = analyze(c, 'kr', 'ok', '7d', '1d', 20.0)
        except FileNotFoundError as e:
            r = None; print('missing', c, e)
        if r: res.append(r); print(json.dumps(r))
    json.dump(res, open(f'xv_{spec}.json', 'w'), indent=1)
