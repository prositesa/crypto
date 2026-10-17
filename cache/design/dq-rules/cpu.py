import json, time
raw = open(".cache/design/dq-rules/fapi_premiumIndex.json","rb").read()
t=time.perf_counter()
for _ in range(200): json.loads(raw)
dt=(time.perf_counter()-t)/200*1000
print(f"json.loads of {len(raw)//1024} KB array ({len(json.loads(raw))} rows): {dt:.2f} ms each; 2 arrays/s ~ {dt*0.8*2:.1f} ms/s of one core")
msg = '{"stream":"btcusdt@depth@100ms","data":{"e":"depthUpdate","E":1,"T":1,"s":"BTCUSDT","U":1,"u":2,"pu":0,"b":[["82757.20","1.5"]],"a":[["82757.30","2.1"]]}}'
t=time.perf_counter()
for _ in range(100000): json.loads(msg)
print(f"json.loads of one small depth message: {(time.perf_counter()-t)/100000*1e6:.1f} us -> 500 msg/s = {(time.perf_counter()-t)/100000*500*1000:.1f} ms/s")
