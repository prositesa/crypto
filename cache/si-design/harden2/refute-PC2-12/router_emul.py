# Throwaway, no network. Emulates the ROUTER hold lengths on this x86 box: the market thread makes
# ONE json.loads per stream per second on a document built from K real captured frames, so one C
# call holds the GIL about as long as the router's measured single-frame decode (2.56 ms mark,
# 1.72 ms ticker), then does per-row Python work on all rows. Writes arrive as a Poisson process
# (independent of the frames), wait on a select (GIL free), then run a CPU stage with two GIL
# releases (os.write to a pipe = journal/commit stand-in). Latency = done - arrival.
import json, os, random, select, sys, threading, time
from pathlib import Path
random.seed(7)
H = Path("/home/user/crypto/.cache/p10-design/marketdata-feasibility")
mk=[];tk=[]
for line in (H/"cap/f_market.jsonl").read_text().splitlines():
    x=json.loads(line)
    if "m" in x:
        m=x["m"]
        if m.startswith('{"stream":"!markPrice@arr@1s"'): mk.append(m)
        elif m.startswith('{"stream":"!ticker@arr"'): tk.append(m)
KM=int(sys.argv[1]) if len(sys.argv)>1 else 4
KT=int(sys.argv[2]) if len(sys.argv)>2 else 4
DUR=float(sys.argv[3]) if len(sys.argv)>3 else 60
RATE=float(sys.argv[4]) if len(sys.argv)>4 else 1.0
MDOC="["+",".join(mk[50:50+KM])+"]"; TDOC="["+",".join(tk[30:30+KT])+"]"
def hold(s,k=20):
    b=1e9
    for _ in range(k):
        a=time.perf_counter(); json.loads(s); b=min(b,time.perf_counter()-a)
    return round(b*1e3,2)
print("single-call hold ms mark/ticker", hold(MDOC), hold(TDOC), "rate", RATE)
stop=False
def market():
    nxt=time.perf_counter()
    while not stop:
        a=json.loads(MDOC)
        d={}
        for f in a:
            for r in f["data"]: d[r["s"]]=(r["p"],r["r"],r["T"])
        time.sleep(0.4/RATE)
        b=json.loads(TDOC)
        e={}
        for f in b:
            for r in f["data"]: e[r["s"]]=(r["c"],r["q"])
        nxt+=1.0/RATE; dt=nxt-time.perf_counter()
        if dt>0: time.sleep(dt)
rp,wp=os.pipe(); os.set_blocking(rp,False)
def drain():
    while not stop:
        try: os.read(rp,65536)
        except BlockingIOError: time.sleep(0.001)
def stage():
    s=0
    for i in range(2000): s+=i*i      # ~100-150 us here
    os.write(wp,b"x"*64)              # GIL release 1
    for i in range(2000): s+=i*i
    os.write(wp,b"y"*64)              # GIL release 2
def run(dur):
    out=[]; t0=time.perf_counter(); t=t0
    while True:
        t+=random.expovariate(1/0.010)
        if t>t0+dur: break
        now=time.perf_counter()
        if t>now: select.select([],[],[],t-now)
        stage(); out.append(time.perf_counter()-t)
    out.sort(); q=lambda p: round(out[min(len(out)-1,int(len(out)*p))]*1e3,3)
    return dict(n=len(out), p50=q(.5), p99=q(.99), p999=q(.999), p9999=q(.9999), max=round(out[-1]*1e3,3))
threading.Thread(target=drain,daemon=True).start()
print("alone", run(DUR))
threading.Thread(target=market,daemon=True).start()
print("with market thread", run(DUR))
stop=True
