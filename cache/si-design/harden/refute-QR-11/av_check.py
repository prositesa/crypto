# Scratch: A_v formulas vs the true worst fall of E_v = W + min(0, sum uPnL) (one pool).
# Each position: (u = uPnL at mark, X = PnL at its stop net of exit fee and slippage), u >= X.
# A position can be stopped (adds X to wallet) or still open anywhere in [X, u] (adverse only).
from fractions import Fraction as F
from itertools import product

def E(wallet, upnls):
    return wallet + min(F(0), sum(upnls, F(0)))

def true_worst_fall(pos, steps=8):
    W = F(200)
    E0 = E(W, [u for u, X in pos])
    worst = F(0)
    choices = []
    for u, X in pos:
        opts = [('closed', X)] + [('open', X + (u - X) * F(k, steps)) for k in range(steps + 1)]
        choices.append(opts)
    for combo in product(*choices):
        w = W + sum((v for kind, v in combo if kind == 'closed'), F(0))
        e = E(w, [v for kind, v in combo if kind == 'open'])
        worst = max(worst, E0 - e)
    return worst

def plan_A(pos):          # PLAN 4.5 line 427: mark to stop, summed
    return sum((u - X for u, X in pos), F(0))

def qr11_A(pos):          # QR-11 proposed fix
    U = sum((u for u, X in pos), F(0))
    return max(F(0), plan_A(pos) - max(F(0), U))

def exact_A(pos):         # proposed better fix
    U = sum((u for u, X in pos), F(0))
    return max(F(0), sum((max(F(0), -X) for u, X in pos), F(0)) + min(F(0), U))

cases = {
 "QR-11 example: +2R winner, BE stop (R=10)": [(F(20), F(0))],
 "+2R winner at top step (R=20), BE stop": [(F(40), F(0))],
 "PM-2 BE stop slightly in profit (+0.1R) + fresh 10% trade": [(F(40), F(2)), (F(0), F(-20))],
 "trailing winner u=+60 X=+20, fresh W=20": [(F(60), F(20)), (F(0), F(-20))],
 "QR-11-allowed book: winner +60/X+20 and three fresh W=20": [(F(60), F(20)), (F(0), F(-20)), (F(0), F(-20)), (F(0), F(-20))],
 "plan undercount: A u+12 X+10, B u-15 X-20": [(F(12), F(10)), (F(-15), F(-20))],
 "A u+30 X+10, B u-20 X-25": [(F(30), F(10)), (F(-20), F(-25))],
 "two losers": [(F(-5), F(-20)), (F(-3), F(-15))],
}
for name, pos in cases.items():
    print(f"{name}\n   true worst E_v fall {float(true_worst_fall(pos)):.2f} | plan {float(plan_A(pos)):.2f} | QR-11 fix {float(qr11_A(pos)):.2f} | exact {float(exact_A(pos)):.2f}")
