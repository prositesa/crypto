# Throwaway, no network. A "write" arrives every 2 ms (sleep until arrival, so the GIL is free),
# then runs a ~25 us CPU stage. Latency = done - scheduled arrival. A side thread decodes
# Binance-like all-market frames (mark and ticker) RATE times per second, with light per-row work.
import json, threading, time, random, sys
random.seed(1)
N=650
MF=json.dumps([{"e":"markPriceUpdate","E":1,"s":f"S{i}USDT","p":f"{random.random()*1e3:.8f}","ap":"1.0","P":"1.0","i":"1.0","r":f"{random.random()/1e3:.8f}","T":1} for i in range(N)])
TF=json.dumps([{"e":"24hrTicker","E":1,"s":f"S{i}USDT","p":"1.0","P":"0.5","w":"10.1","c":"10.2","Q":"3","o":"10.0","h":"11","l":"9","v":"123456.7","q":"1234567.8","O":0,"C":1,"F":1,"L":2,"n":100} for i in range(N)])
RATE=float(sys.argv[1]) if len(sys.argv)>1 else 10.0
DUR=float(sys.argv[2]) if len(sys.argv)>2 else 20.0
stop=False
def market():
    while not stop:
        a=json.loads(MF); b=json.loads(TF)
        d={r["s"]:(r["p"],r["r"],r["T"]) for r in a}; e={r["s"]:(r["c"],r["q"]) for r in b}
        time.sleep(1.0/RATE)
def task():
    s=0
    for i in range(400): s+=i*i
def run(dur):
    out=[]; t0=time.perf_counter(); k=0
    while True:
        k+=1; arr=t0+k*0.002
        now=time.perf_counter()
        if now>t0+dur: break
        if arr>now: time.sleep(arr-now)
        task(); out.append(time.perf_counter()-arr)
    out.sort(); q=lambda p: round(out[min(len(out)-1,int(len(out)*p))]*1e3,3)
    return dict(n=len(out), p50=q(.5), p99=q(.99), p999=q(.999), max=round(out[-1]*1e3,3))
print("switchinterval s", sys.getswitchinterval())
print("alone ms", run(DUR))
th=threading.Thread(target=market,daemon=True); th.start()
print(f"with market thread at {RATE}/s ms", run(DUR))
stop=True
