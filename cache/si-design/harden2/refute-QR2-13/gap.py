from fractions import Fraction as F
import math
f=F(6,10000); a=F(2,1000); m=F(5,1000); E=200; W=F(20)
def Lmax(d):
    if 4*d>=1: return 0
    return min(50, math.floor((1-4*d)/(4*d+m)))
def old(d): return min(50, math.floor(1/(4*d+m)))
for dpct in ["0.05","0.08","0.1","0.2","0.3","0.5","1","1.5","2","3","4","4.5","5"]:
    d=F(dpct)/100
    uP = d + f*(2-d) + a*(1-d)   # long, linear
    N = W/uP
    L=Lmax(d); Lo=old(d)
    marg = N/L
    two = min(2*marg, E)
    floorf=(4*d+m)/(d+2*f+a)
    print(f"d {dpct}%: N {float(N):8.1f} L {L:2d} (old {Lo:2d}) margin {float(marg):6.1f} = {float(marg/W):.2f}xW (plan floor {float(floorf):.2f}) two {float(two/E*100):5.1f}% of E_v")
# lower leverage chosen at d 1%: margin per position so two fill the venue
d=F(1,100); uP=d+f*(2-d)+a*(1-d); N=W/uP
for L in [21,16,15,10]:
    print("d 1% L",L,"margin",float(N/L),"two",float(min(2*N/L,E)/E*100),"% ; liq dist ~",float((1/F(L)-m)*100),"%")
