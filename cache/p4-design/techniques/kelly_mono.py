"""Scratch: search a counterexample where adding a LOSING trade raises the LCB quarter-Kelly cap."""
import math, random, statistics as st
def tq(n):  # one-sided 0.90 t quantile, rough table/normal approx
    return 1.2816 + 1.0/ (4*(n-1)) * (1.2816**3 + 1.2816)  # Cornish-Fisher style correction
def f(rs, kappa=0.25):
    n=len(rs); mu=st.fmean(rs); s=st.stdev(rs)
    lb=mu - tq(n)*s/math.sqrt(n)
    return kappa*max(0.0,lb)/(s*s+mu*mu)
rng=random.Random(7); found=None; worst=0
for trial in range(20000):
    n=rng.choice([30,50,80,120,200,400])
    p=rng.uniform(0.45,0.7); b=rng.uniform(1.0,3.0)
    rs=[(b if rng.random()<p else -1.0)+rng.uniform(-0.1,0.1) for _ in range(n)]
    base=f(rs)
    if base<=0: continue
    for loss in (-0.01,-0.05,-0.2,-0.5,-1.0):
        new=f(rs+[loss])
        if new>base and new/base-1>worst:
            worst=new/base-1; found=(n,round(p,3),round(b,2),loss,round(base,5),round(new,5))
print("max relative rise after one loss:", round(worst,4), "example (n,p,b,loss,before,after):", found)

# targeted: scratch-heavy samples (many near-zero results, few big wins, some full losses)
worst=0; found=None
for n_scr in (50,100,200,400,800):
    for n_win in (5,10,20,40):
        for n_loss in (0,5,10,20,40):
            for w in (2.0,3.0,5.0,8.0):
                for scr in (-0.02,0.0,0.02,0.05):
                    rs=[scr]*n_scr+[w]*n_win+[-1.0]*n_loss
                    if len(rs)<30: continue
                    base=f(rs)
                    if base<=0: continue
                    for loss in (-0.001,-0.01,-0.02,-0.05):
                        new=f(rs+[loss])
                        if new>base and new/base-1>worst:
                            worst=new/base-1; found=(n_scr,n_win,n_loss,w,scr,loss,round(base,6),round(new,6))
print("targeted: max relative rise after one loss:", round(worst,5), found)
