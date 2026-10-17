"""Scratch arithmetic for the learning requirements list (stdlib only). Not a performance claim."""
import math
from statistics import NormalDist
N = NormalDist()
z = N.inv_cdf

def n_expectancy(mean, sd, alpha=0.10, power=0.80):
    # one-sided test of mean R > 0
    return ((z(1-alpha) + z(power)) * sd / mean) ** 2

print("n trades to detect expectancy (one-sided 90%, power 80%):")
for mean, sd in [(0.05,1.2),(0.10,1.2),(0.10,1.5),(0.20,1.5),(0.30,2.0)]:
    print(f"  mean {mean}R sd {sd}R -> n = {n_expectancy(mean, sd):7.0f}   (95%/50% power: {((1.645*sd/mean)**2):7.0f})")

print("days to that n at trades/day (independent trades):")
for rate in (5, 20, 50, 100):
    print(f"  {rate}/day: mean0.10 sd1.5 -> {n_expectancy(0.10,1.5)/rate:6.1f} days")

print("design effect DEFF = 1+(m-1)rho, n_eff = n/DEFF")
for m, rho in [(1,0),(4,0.3),(6,0.6),(10,0.6)]:
    deff = 1+(m-1)*rho
    print(f"  cluster m={m} rho={rho}: DEFF={deff:.2f}")

# MinTRL (per-trade Sharpe = mean/sd), skew, excess kurt
def mintrl(sr, c=0.0, skew=0.0, kurt=3.0, alpha=0.05):
    return 1 + (1 - skew*sr + (kurt-1)/4*sr*sr) * (z(1-alpha)/(sr-c))**2
for sr, sk, ku in [(0.0667,0,3),(0.0667,1.0,6),(0.0667,-1.0,9),(0.15,0,3)]:
    print(f"  MinTRL sr={sr} skew={sk} kurt={ku}: {mintrl(sr,0,sk,ku):.0f} trades (95%)")

# expected max Sharpe of N unskilled trials (Bailey & LdP 2014), var of SR estimates V
g = 0.5772156649
def emax(Ntr, V):
    return math.sqrt(V)*((1-g)*z(1-1/Ntr) + g*z(1-1/(Ntr*math.e)))
for Ntr in (10, 100, 1000):
    # per-trade SR estimates over T=300 trades: V ~ 1/T
    print(f"  E[max SR] N={Ntr}, T=300 trades: {emax(Ntr, 1/300):.3f} per trade")

# mSPRT normal mixture closed form (sigma known, H=N(0,tau^2)), reject when Lambda >= 1/alpha
def msprt_lambda(n, xbar, sigma, tau):
    a = sigma**2; b = sigma**2 + n*tau**2
    return math.sqrt(a/b) * math.exp(n*n*tau*tau*xbar*xbar/(2*a*b))
for n in (100, 300, 600, 1000, 2000):
    lam = msprt_lambda(n, 0.10, 1.5, 0.15)
    print(f"  mSPRT n={n} xbar=0.10 sd=1.5 tau=0.15: Lambda={lam:8.2f}  reject@alpha0.05 if >=20: {lam>=20}")

# CUSUM on standardized R: k, h
print("CUSUM: k=0.5 h=4 ARL0~168, h=5 ARL0~465 (Markov-chain values from SigmaXL/MetricGate)")

print("mSPRT first n where Lambda >= 1/alpha (sd 1.5, tau 0.3):")
for xbar in (0.10, 0.20, 0.30, -0.30, -0.50):
    for alpha in (0.05, 0.20):
        n = 1
        while msprt_lambda(n, abs(xbar), 1.5, 0.3) < 1/alpha and n < 100000:
            n += 1
        print(f"  xbar={xbar:+.2f} alpha={alpha}: n={n}")
