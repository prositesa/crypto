"""Laptop (home line) kept-alive REST round trips to the four venues' light public endpoints; budget-reserved via net.py."""
import sys, os, time, json, http.client, ssl, socket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net
T = [('binance', 'fapi.binance.com', '/fapi/v1/time'),
     ('bybit', 'api.bybit.com', '/v5/market/time'),
     ('okx', 'www.okx.com', '/api/v5/public/time'),
     ('kraken', 'futures.kraken.com', '/derivatives/api/v3/tickers/PF_XBTUSD'),
     ('kraken', 'api.kraken.com', '/0/public/Time')]
def reserve(venue, url):
    nmax, wmax = net.CAPS[venue]
    while True:
        net._acquire()
        try:
            now = time.time(); rec = net._recent(venue, now)
            if len(rec) + 1 <= nmax and (wmax is None or sum(r.get('w', 1) for r in rec) + 1 <= wmax):
                with open(net.LOG, 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'t': now, 'venue': venue, 'url': url, 'w': 1, 'kind': 'reserve-rtt'}) + chr(10))
                return
            oldest = min(r['t'] for r in rec)
        finally:
            os.remove(net.LOCK)
        time.sleep(max(0.5, 60.5 - (now - oldest)))
out = {}
for venue, host, path in T:
    t0 = time.time(); ip = socket.gethostbyname(host); dns = (time.time() - t0) * 1000
    ctx = ssl.create_default_context()
    t0 = time.time(); s = socket.create_connection((ip, 443), timeout=10); tcp = (time.time() - t0) * 1000
    t0 = time.time(); ss = ctx.wrap_socket(s, server_hostname=host); tls = (time.time() - t0) * 1000
    conn = http.client.HTTPSConnection(host, 443, context=ctx, timeout=10); conn.sock = ss
    rt = []; hdr = {}; body = None; srv = []
    for i in range(6):
        reserve(venue, 'https://' + host + path)
        t0 = time.time(); conn.request('GET', path, headers={'User-Agent': net.UA}); r = conn.getresponse(); body = r.read(); t1 = time.time()
        rt.append((t1 - t0) * 1000); hdr = dict(r.getheaders())
        try:
            j = json.loads(body); srv.append((t0, t1, j))
        except Exception: pass
        time.sleep(0.3)
    conn.close()
    rs = sorted(rt)
    out[host] = {'ip': ip, 'dns_ms': round(dns, 1), 'tcp_connect_ms': round(tcp, 1), 'tls_ms': round(tls, 1), 'req_ms': [round(x, 1) for x in rt],
                 'median_req_ms': round(rs[len(rs)//2], 1), 'min_req_ms': round(rs[0], 1),
                 'server': hdr.get('Server') or hdr.get('server'), 'cf_ray': hdr.get('CF-RAY') or hdr.get('cf-ray'),
                 'via': hdr.get('Via') or hdr.get('via'), 'x_cache': hdr.get('X-Cache') or hdr.get('x-cache'), 'pop': hdr.get('X-Amz-Cf-Pop') or hdr.get('x-amz-cf-pop')}
    # clock offset estimate from server time where available
    offs = []
    for t0, t1, j in srv:
        st_ms = None
        if 'serverTime' in j and isinstance(j['serverTime'], int): st_ms = j['serverTime']
        elif host == 'api.bybit.com': st_ms = int(j['result']['timeNano']) / 1e6
        elif host == 'www.okx.com': st_ms = int(j['data'][0]['ts'])
        elif host == 'api.kraken.com': st_ms = j['result']['unixtime'] * 1000
        elif host == 'futures.kraken.com':
            import datetime as dt
            st_ms = dt.datetime.fromisoformat(j['serverTime'].replace('Z', '+00:00')).timestamp() * 1000
        if st_ms: offs.append(st_ms - (t0 + t1) / 2 * 1000)
    if offs: out[host]['offset_ms_median'] = round(sorted(offs)[len(offs)//2], 1)
    print(host, json.dumps(out[host]), flush=True)
json.dump(out, open('rtt_laptop.json', 'w'), indent=1)
