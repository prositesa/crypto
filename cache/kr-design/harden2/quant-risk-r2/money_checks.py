"""Round-2 quant: worked numbers for the KR12/KR13 goldens, the depeg total-loss path, the fee-ceiling fence and the flow rule."""
from decimal import Decimal as D, getcontext
import math
getcontext().prec = 28
# 1. KR12 basis hysteresis goldens: clear needs |1-p| < half threshold (0.005) for 3,600 s
for p in ('0.995', '0.9949', '0.9951'):
    a = abs(1 - D(p)); print('p', p, '|1-p|', a, 'below half 0.005:', a < D('0.005'))
# 2. KR12 stale-quote golden: R_agg 800 (R_usdt 600 + R_kr 200 USD), E_kr 190 USD, E_agg 482
def T(x_usdt, ekr, rkr, f_e, f_r): return x_usdt + ekr * f_e - D('0.6') * (600 + rkr * f_r)
wc = 1 / D('1.02')
for eagg in (D(482), D(481)):
    x = eagg - 190
    print('E_agg', eagg, 'T at p_last', T(x, D(190), D(200), 1, 1), 'T worst case (E and R at the equity factor 1/1.02)', round(T(x, D(190), D(200), wc, wc), 3))
# 3. KR13 depeg golden: raw-ratio measure at p 0.9887 vs W 0.01; when TWO_LEG_BLOCKED fires
p0 = D('0.9986')
for p in ('0.99', '0.9887', '0.9886'):
    r = abs(math.log(float(D(p) / p0)))
    print('p', p, 'raw ln move', round(r, 6), '>= 0.01:', r >= 0.01, 'short-leg loss USDT', round(float(D('49.68') * (p0 / D(p) - 1)), 4), '|1-p|>=0.01:', abs(1 - D(p)) >= D('0.01'))
# 4. depeg alone trips the aggregate 40 % stop near the line (core: E_kr x min(1,1/p), R_kr x min(1,1/p); guard: R_kr x max(1,1/p))
q_usdt = D('191.2'); h = D('0.005'); rkr = D('198.73'); usdt_e = D(291); usdt_r = D(600)
for p in (D('0.99864'), D('0.98')):
    ekr = q_usdt * p * (1 - h)
    fe = min(D(1), 1 / p)
    core = usdt_e + ekr * fe - D('0.6') * (usdt_r + rkr * fe)
    guard = usdt_e + ekr * fe - D('0.6') * (usdt_r + rkr * max(D(1), 1 / p))
    print('p', p, 'E_kr USD', round(ekr, 2), 'core T', round(core, 2), 'guard T', round(guard, 2), '(Kraken still holds', q_usdt, 'USDT)')
# 5. fee ceiling in the fence: core f_v 0.0006 (si 6.A) vs guard F_V 0.0010, d = 2 %, a = 0.002, fence margin 2 %
d = D('0.02'); a = D('0.002')
u = lambda f: d + f * (2 - d) + a * (1 - d)
print('u core', u(D('0.0006')), 'u guard', u(D('0.0010')), 'guard W / rE when core sizes at 0.98 rE:', round(D('0.98') * u(D('0.0010')) / u(D('0.0006')), 4))
# 6. flow rule as written: a realized loss booked as the "flow part"
E_day = D('198.73'); loss = D('-3.10')
print('realized -3.10 USD as flow: E_day', E_day + loss, 'E', E_day + loss, 'daily loss seen', (E_day + loss) - (E_day + loss), '; as PnL: daily loss seen', -loss)
# 7. ladder threshold flip on Kraken from FX alone
for p in (D('0.99864'), D('0.9950')):
    e = D(1010) * p * (1 - h); print('1,010 USDT at p', p, 'E_kr', round(e, 2), 'ladder fraction', '0.10 (above 1,000)' if e >= 1000 else '1.0 (below 1,000)')
