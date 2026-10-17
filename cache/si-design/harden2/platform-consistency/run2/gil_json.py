# Throwaway, no network. Does a json.loads of an all-market frame in a side thread
# delay a short task on the main thread (CPython GIL)? Synthetic Binance-like frames.
import json, threading, time, random, sys
random.seed(1)
def mark_frame(n=650):
    return json.dumps([{"e":"markPriceUpdate","E":1760000000000,"s":f"SYM{i}USDT","p":f"{random.random()*1000:.8f}",
        "ap":f"{random.random()*1000:.8f}","P":f"{random.random()*1000:.8f}","i":f"{random.random()*1000:.8f}",
        "r":f"{random.random()/1000:.8f}","T":1760003600000} for i in range(n)])
def ticker_frame(n=650):
    return json.dumps([{"e":"24hrTicker","E":1760000000000,"s":f"SYM{i}USDT","p":"1.0","P":"0.5","w":"10.1","c":"10.2",
        "Q":"3","o":"10.0","h":"11","l":"9","v":"123456.7","q":"1234567.8","O":0,"C":1,"F":1,"L":2,"n":100} for i in range(n)])
MF, TF = mark_frame(), ticker_frame()
print("frame bytes mark/ticker", len(MF), len(TF), file=sys.stderr)
def decode_cost(s, k=50):
    t=time.perf_counter()
    for _ in range(k): json.loads(s)
    return (time.perf_counter()-t)/k*1e6
print("decode us mark/ticker", round(decode_cost(MF)), round(decode_cost(TF)))
stop=False
def market():
    while not stop:
        a=json.loads(MF); b=json.loads(TF)
        # minimal per-row Python work, as a guard view would do
        d={r["s"]:(r["p"],r["r"],r["T"]) for r in a}
        e={r["s"]:(r["c"],r["q"]) for r in b}
        time.sleep(0.02)   # 50 frames/s of each: compressed version of 1/s to collect samples quickly
def task():
    # a gate-like CPU stage: ~20-30 us of pure Python
    s=0
    for i in range(400): s+=i*i
    return s
def run(n=20000):
    out=[]
    for _ in range(n):
        t=time.perf_counter()
        time.sleep(0)  # yield like an event loop would; the GIL re-acquire wait is inside the measurement
        task(); out.append(time.perf_counter()-t)
    out.sort()
    q=lambda p: round(out[min(len(out)-1,int(len(out)*p))]*1e6,1)
    return q(0.5), q(0.99), q(0.999), round(out[-1]*1e6,1)
print("task alone p50/p99/p99.9/max us", run())
th=threading.Thread(target=market); th.start(); time.sleep(0.1)
print("task with market thread p50/p99/p99.9/max us", run())
stop=True; th.join()
