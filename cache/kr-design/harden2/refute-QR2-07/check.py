from decimal import Decimal as D
q=D('191.2'); h=D('0.005'); rkr_usd=D('198.73'); ue=D(291); ur=D(600)
def plan(p):
    ekr=q*p*(1-h); fe=min(D(1),1/p)
    core=ue+ekr*fe-D('0.6')*(ur+rkr_usd*fe)
    guard=ue+ekr*fe-D('0.6')*(ur+rkr_usd*max(D(1),1/p))
    return round(core,3), round(guard,3)
def fixed(p):
    # USDT row in USDT units: quantity x (collateral/value); R_kr_agg booked in USDT at activation (200 x 0.995)
    ekr_agg=q*(1-h); rkr_agg=D(200)*(1-h)
    return round(ue+ekr_agg-D('0.6')*(ur+rkr_agg),3)
for p in ('1.02','1.0','0.99864','0.99','0.98','0.95'):
    p=D(p); print('p',p,'plan core/guard T',plan(p),'fixed T',fixed(p))
# find p where guard / core first trips (T<=0) in plan
import itertools
for name,idx in (('core',0),('guard',1)):
    p=D('0.99864')
    while plan(p)[idx]>0: p-=D('0.0001')
    print(name,'trips at p <=',p)
