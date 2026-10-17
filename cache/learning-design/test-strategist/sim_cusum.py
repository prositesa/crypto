"""Scratch simulation (test strategist): CUSUM decay detector on per-trade net R.

Outcome model (discrete, no libm): win +b R with prob p, loss -1 R with prob 1-p-g,
gap loss -G R with prob g (stop slippage), minus cost c; plus uniform jitter +-j.
Lower CUSUM on standardised R detects a drop of expectancy.
"""
import math
import random
import sys
import time


def model(p, b=1.5, g=0.0, G=2.5, c=0.0, j=0.2):
    q = 1.0 - p - g
    mu = p * b - q * 1.0 - g * G - c
    ex2 = p * b * b + q + g * G * G
    # jitter uniform(-j, j) adds j^2/3 variance; cost shifts mean only
    var = ex2 - (mu + c) ** 2 + j * j / 3.0
    return {"p": p, "b": b, "g": g, "G": G, "c": c, "j": j, "mu": mu, "sd": math.sqrt(var)}


def draw(rng, m):
    u = rng.random()
    if u < m["p"]:
        x = m["b"]
    elif u < m["p"] + m["g"]:
        x = -m["G"]
    else:
        x = -1.0
    return x - m["c"] + (2.0 * rng.random() - 1.0) * m["j"]


def run_length(rng, m, k, sd0, h, cap):
    s = 0.0
    for n in range(1, cap + 1):
        s = s + (k - draw(rng, m)) / sd0
        if s < 0.0:
            s = 0.0
        elif s > h:
            return n
    return cap


def arl(seed, m, k, sd0, h, reps, cap):
    rng = random.Random(seed)
    rl = sorted(run_length(rng, m, k, sd0, h, cap) for _ in range(reps))
    mean = sum(rl) / reps
    return mean, rl[reps // 2], rl[int(reps * 0.9)], sum(1 for r in rl if r >= cap)


def siegmund(delta, h):
    b = h + 1.166
    if abs(delta) < 1e-12:
        return b * b
    return (math.exp(-2 * delta * b) + 2 * delta * b - 1) / (2 * delta * delta)


def main():
    m0 = model(0.45)            # in control, accepted edge
    print("in-control model", {k: round(v, 4) for k, v in m0.items()})
    designs = {"m1(-0.10)": model(0.36), "m0.0": model(0.40), "m(-0.25)": model(0.30)}
    for name, mm in designs.items():
        print(name, "mu", round(mm["mu"], 4), "sd", round(mm["sd"], 4))
    mu1 = designs["m1(-0.10)"]["mu"]
    k = (m0["mu"] + mu1) / 2.0
    sd0 = m0["sd"]
    kstd = (m0["mu"] - k) / sd0
    print("k_ref", round(k, 4), "k standardised", round(kstd, 4))
    t0 = time.perf_counter()
    steps = 0
    for h in (8.0, 12.0, 18.8):
        # Siegmund: in-control drift -kstd ; out-of-control drift (k - mu1)/sd0
        print(f"\nh={h}: Siegmund ARL0={siegmund(-kstd, h):.0f}")
        mean, med, p90, cens = arl(1000 + int(h), m0, k, sd0, h, 400, 40000)
        steps += int(mean * 400)
        print(f"  sim ARL0 mean={mean:.0f} median={med} p90={p90} censored={cens}")
        for name, mm in designs.items():
            d = (k - mm["mu"]) / sd0
            mean, med, p90, cens = arl(2000 + int(h), mm, k, sd0, h, 1000, 40000)
            steps += int(mean * 1000)
            print(f"  {name}: Siegmund ARL1={siegmund(d, h):.0f} sim mean={mean:.0f} median={med} p90={p90}")
    # heavy tails: same mean as m0 but 4% gap losses of -2.5R compensated by higher p
    mh = model(0.4860, g=0.04)
    print("\nheavy-tail null", {k_: round(v, 4) for k_, v in mh.items()})
    for h in (12.0, 18.8):
        mean, med, p90, cens = arl(3000 + int(h), mh, k, sd0, h, 400, 40000)
        steps += int(mean * 400)
        print(f"  h={h} ARL0 heavy tails using sd0 of the light model: mean={mean:.0f} median={med}")
        sdh = mh["sd"]
        kh = k
        mean, med, p90, cens = arl(3100 + int(h), mh, kh, sdh, h, 400, 40000)
        steps += int(mean * 400)
        print(f"  h={h} ARL0 heavy tails with re-estimated sd={sdh:.3f}: mean={mean:.0f} median={med}")
    dt = time.perf_counter() - t0
    print(f"\nsteps {steps} in {dt:.1f} s => {1e9 * dt / steps:.0f} ns per CUSUM step (Windows x86, py {sys.version.split()[0]})")


if __name__ == "__main__":
    main()
