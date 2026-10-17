from fractions import Fraction as F
from math import floor
def si_L(d, MM, cv=F(0)):
    m = max(F(5,1000), MM+cv)
    if 4*d >= 1: return 0
    return min(50, floor((1-4*d)/(4*d+m)))
def kr_L(d, MM, side, fv=F(10,10000)):
    m = MM+fv
    k = (1-m) if side=='long' else (1+m)
    return min(50, floor(1/(4*d*k+m)))
def liq(L, m, side):
    return (F(1,L)-m)/((1-m) if side=='long' else (1+m))
# golden
d=F(487,100000); MM=F(5,1000)
L=si_L(d,MM); print('si L',L, 'kr short L', kr_L(d,MM,'short'))
for mm in (F(5,1000), F(55,10000), F(6,1000)):
    print(' m',float(mm),'short liq', float(liq(L,mm,'short'))*100, '4d', float(4*d)*100)
for name,MM in (('XBT',F(5,1000)),('WIF',F(1,100))):
  for fee in (F(5,10000),F(6,10000),F(10,10000)):
    for side in ('long','short'):
        bad=0; n=0
        for bp in range(5,601):  # d 0.05%..6% step 0.01
            d=F(bp,10000); L=si_L(d,MM)
            if L<1: continue
            n+=1
            if liq(L,MM+fee,side) < 4*d: bad+=1
        print(name,'fee',float(fee),side,'bad',bad,'of',n)
print('--- worst buffer multiple (liq-d)/d among si-admitted L, Kraken model m=MM+0.0005')
for name,MM in (('XBT',F(5,1000)),('WIF',F(1,100))):
    w=None
    for bp in range(5,601):
        d=F(bp,10000); L=si_L(d,MM)
        if L<1: continue
        for side in ('long','short'):
            r=(liq(L,MM+F(5,10000),side)-d)/d
            if w is None or r<w[0]: w=(r,float(d),L,side)
    print(name, float(w[0]), w[1:])
