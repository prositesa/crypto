from fractions import Fraction as F
from math import floor
def L(d,m,B=3):
    k=(B+1)*d; return floor((1-k)/(k+m))
print("d1 m.005",L(F(1,100),F(5,1000)))
print("kr MM1% d.3% m.011",L(F(3,1000),F(11,1000)), "no cv", L(F(3,1000),F(10,1000)))
print("xbt d.487 m.006",L(F(487,100000),F(6,1000)),"m.005",L(F(487,100000),F(5,1000)))
print("kr d.5 mmr5",L(F(5,1000),F(51,1000)),L(F(5,1000),F(50,1000)))
print("d.5 mmr.5 m.006",L(F(5,1000),F(6,1000)), L(F(5,1000),F(5,1000)))
m=F(4,1000);Lv=21
print("lin long",float((F(1,Lv)-m)/(1-m)*100),"lin short",float((F(1,Lv)-m)/(1+m)*100),"inv long",float((1-m*Lv)/(Lv+1)*100))
# linear short liquidation distance: (1/L - m)/(1+m)
# QR2-01 golden
u=F(1,100)+F(6,10000)*F(201,100)+F(2,1000)*F(101,100)
print("u short",float(u),"N G6F",float(20/(u+F(1,100))),"N G6",float(20/u))
# PC2-07 / QR2-13
u=F(1,100)+F(6,10000)*F(199,100)+F(2,1000)*F(99,100)
N=20/u;print("u long",float(u),"N",float(N),"margin L21",float(N/21),"gap term",float(N/21+2*F(6,10000)*N),"x4",float(4*(N/21+2*F(6,10000)*N)),"x5",float(5*(N/21+2*F(6,10000)*N)))
print("L15 margin",float(N/15))
# Kraken W
print(800+F(10,10000)*159200+F(2,1000)*79200, (800+F(10,10000)*159200+F(2,1000)*79200)*F(5,1000),(800+F(6,10000)*159200+F(2,1000)*79200)*F(5,1000))
# G12
print(60001*F(1002,1000),59999*F(998,1000))
# PF_XBT short liquidation at L38 with m .0055: (1/L - m)/(1+m) vs 4d
for Lv in (38,39,40):
  print(Lv,float((F(1,Lv)-F(55,10000))/(1+F(55,10000))*100),float(4*F(487,100000)*100), float((F(1,Lv)-F(6,10000))/(1+F(6,10000))*100))
