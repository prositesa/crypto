import http.client, json, ssl, time
c = http.client.HTTPSConnection("fapi.binance.com", 443, timeout=20, context=ssl.create_default_context())
for i in range(2):
    t0 = time.time_ns(); c.request("GET", "/fapi/v1/time"); r = c.getresponse(); b = r.read(); t1 = time.time_ns()
    st = json.loads(b)["serverTime"]
    print("binance fapi time: rtt_ms", (t1-t0)/1e6, "offset_ms server-localmid", st - (t0+t1)/2e6, "weight", r.getheader("X-MBX-USED-WEIGHT-1M"))
c.close()
