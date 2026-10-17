from fractions import Fraction as F
from math import floor
m = F(5,1000); B = 3
def L_plan(d): return min(50, floor(1/((B+1)*d + m)))
def L_fix(d): return min(50, floor((1-(B+1)*d)/((B+1)*d + m)))
def inv_long(L, mmr): return (F(1)/L - mmr)/(1 + F(1)/L)
def inv_short(L, mmr): return (F(1)/L - mmr)/(1 - F(1)/L)
def lin_long(L, mmr): return (F(1)/L - mmr)/(1 - mmr)
def lin_short(L, mmr): return (F(1)/L - mmr)/(1 + mmr)
worst = {}
for mmr in [F(0), F(4,1000), F(5,1000)]:
    for k in range(1, 2400):
        d = F(k, 10000)   # 0.01% .. 24%
        L = L_plan(d)
        if L < 1: continue
        need = (B+1)*d
        for name, fn in [("inv_long",inv_long),("inv_short",inv_short),("lin_long",lin_long),("lin_short",lin_short)]:
            if name=="inv_short" and L==1: continue
            dist = fn(L, mmr)
            if dist < need:
                beyond = (dist - d)/d
                key=(name,mmr)
                if key not in worst or beyond < worst[key][1]:
                    worst[key]=(d,beyond,L,dist)
                worst.setdefault((name,mmr,'count'),[0])[0]+=1
for k,v in sorted(worst.items(), key=lambda x: str(x[0])):
    if len(k)==3: print(k, "breach count", v[0])
    else: print(k, "worst: d=%.4f%% L=%d liq from entry %.3f%% beyond stop %.3f x d" % (float(v[0])*100, v[2], float(v[3])*100, float(v[1])))
# examples
for d in [F(1,100),F(15,1000),F(2,100),F(5,100),F(8,100)]:
    L=L_plan(d); Lf=L_fix(d)
    print("d=%s L_plan=%d invlong dist %.3f%% need %.2f%% | L_fix=%d invlong dist %.3f%%" % (float(d)*100, L, float(inv_long(L,F(4,1000)))*100, float(4*d)*100, Lf, float(inv_long(Lf,F(4,1000)))*100 if Lf>=1 else -1))
# fix check over grid with mmr<=m
bad=0
for k in range(1,2400):
    d=F(k,10000); Lf=L_fix(d)
    if Lf<1: continue
    for mmr in [F(0),F(4,1000),F(5,1000)]:
        if inv_long(Lf,mmr) < 4*d: bad+=1
print("fix breaches:", bad)
# (b) units
P=F(80000); S=P*F(99,100); n=2; CS=100
W=n*CS*(abs(P-S)/min(P,S) + 2*F(6,10000)+F(2,1000))
print("W expr", float(W), "USD; if valued at index again:", float(W*P))
# coin loss valued
coin_loss = n*CS*(1/S - 1/P)
print("coin loss", float(coin_loss), "BTC; x S =", float(coin_loss*S), "x P =", float(coin_loss*P))
print("== uniform bound L <= floor((1-4d)/(4d+m)) over all four cases")
bad={}
cost=0
for k in range(1,2400):
    d=F(k,10000); Lu=L_fix(d)
    if Lu<1: continue
    if Lu < L_plan(d): cost+=1
    for mmr in [F(0),F(4,1000),F(5,1000)]:
        for name, fn in [("inv_long",inv_long),("inv_short",inv_short),("lin_long",lin_long),("lin_short",lin_short)]:
            if name=="inv_short" and Lu==1: continue
            if fn(Lu,mmr) < 4*d: bad[name]=bad.get(name,0)+1
print("uniform breaches", bad, "grid points where uniform is lower than plan:", cost)
for d in [F(2,1000),F(5,1000),F(1,100),F(3,100),F(1237,10000)]:
    print("d=%.2f%% plan L %d uniform L %d" % (float(d)*100, L_plan(d), L_fix(d)))
