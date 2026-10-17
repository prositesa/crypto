"""Scratch: stopping times for PrPl-EB confidence sequence (Waudby-Smith & Ramdas, Thm 2, eq 13-15)
on paired differences, and CUSUM ARL for decay detection. Pure stdlib, deterministic seeds."""
import math, random, statistics, sys

def prpl_eb_stop(xs, alpha, c=0.5, need_lower_above=None, nmax=None):
    # xs in [0,1]; returns first t where lower bound of CS > need_lower_above (mapped)
    s_lx = 0.0; s_l = 0.0; s_vpsi = 0.0
    mu_hat_prev = 0.5; sig2_prev = 0.25
    sum_x = 0.0; sum_sq = 0.0
    low_run = -1e9
    for t, x in enumerate(xs, start=1):
        lam = min(math.sqrt(2*math.log(2/alpha)/(sig2_prev*t*math.log(1+t))), c)
        v = 4*(x - mu_hat_prev)**2
        psi = (-math.log(1-lam) - lam)/4
        s_lx += lam*x; s_l += lam; s_vpsi += v*psi
        center = s_lx/s_l; half = (math.log(2/alpha)+s_vpsi)/s_l
        low_run = max(low_run, center-half)
        # update predictable estimates for next step
        sum_x += x
        mu_hat = (0.5+sum_x)/(t+1)
        sum_sq += (x-mu_hat)**2
        sig2 = (0.25+sum_sq)/(t+1)
        mu_hat_prev, sig2_prev = mu_hat, sig2
        if need_lower_above is not None and low_run > need_lower_above:
            return t
    return None

def stop_times(delta, sd, alpha=0.10, clip=4.0, runs=400, nmax=20000, seed=1):
    rnd = random.Random(seed)
    out = []
    zero = (0+clip)/(2*clip)
    for r in range(runs):
        def gen():
            for _ in range(nmax):
                d = rnd.gauss(delta, sd)
                # fat tails: 5% of draws from a t-like scale mixture
                if rnd.random() < 0.05: d = rnd.gauss(delta, 3*sd)
                d = max(-clip, min(clip, d))
                yield (d+clip)/(2*clip)
        t = prpl_eb_stop(gen(), alpha, need_lower_above=zero)
        out.append(t if t is not None else nmax)
    out.sort()
    return out[len(out)//2], out[int(0.9*len(out))], sum(1 for x in out if x>=nmax)/len(out)

def fixed_n(delta, sd, z=1.2816):
    return math.ceil((z*sd/delta)**2)

def cusum_arl(mu, mu0, mu1, sd, h, runs=2000, cap=100000, seed=7):
    # lower-side CUSUM detecting a drop from mu0 to mu1 (in R units)
    k = (mu0+mu1)/2
    rnd = random.Random(seed); lens=[]
    for _ in range(runs):
        s=0.0
        for n in range(1, cap+1):
            x = rnd.gauss(mu, sd)
            s = max(0.0, s + (k - x))
            if s > h: lens.append(n); break
        else: lens.append(cap)
    return statistics.mean(lens), sorted(lens)[len(lens)//2]

if __name__ == "__main__":
    which = sys.argv[1]
    if which == "cs":
        for sd in (0.5, 1.0):
            for delta in (0.05, 0.10, 0.20):
                med, p90, fail = stop_times(delta, sd, runs=200, nmax=30000)
                print(f"sd_d={sd} delta={delta}: CS stop median={med} p90={p90} not_by_cap={fail:.2f}; fixed-n 90%LCB n={fixed_n(delta, sd)}")
    if which == "null":
        # false promotion under delta=0 within 30000
        rnd_runs=300
        med, p90, fail = stop_times(0.0, 1.0, runs=rnd_runs, nmax=20000, seed=3)
        print("null: fraction that never crossed (should be >= 0.95):", fail)
    if which == "cusum":
        sd=1.2; mu0=0.10; mu1=-0.15
        for h in (4.0, 6.0, 8.0, 10.0):
            a0 = cusum_arl(mu0, mu0, mu1, sd, h, runs=600)
            a1 = cusum_arl(mu1, mu0, mu1, sd, h, runs=600)
            a2 = cusum_arl(-0.30, mu0, mu1, sd, h, runs=600)
            print(f"h={h}R: ARL0(mean,med)={a0[0]:.0f},{a0[1]} ARL1(mu=-0.15)={a1[0]:.0f},{a1[1]} ARL(mu=-0.30)={a2[0]:.0f},{a2[1]}")

if __name__ == "__main__" and sys.argv[1] == "cusum2":
    sd=1.2; mu0=0.10; mu1=-0.15
    for h in (12.0, 14.0, 16.0):
        a0 = cusum_arl(mu0, mu0, mu1, sd, h, runs=500)
        a1 = cusum_arl(mu1, mu0, mu1, sd, h, runs=500)
        a2 = cusum_arl(-0.30, mu0, mu1, sd, h, runs=500)
        print(f"h={h}R: ARL0(mean,med)={a0[0]:.0f},{a0[1]} ARL1(mu=-0.15)={a1[0]:.0f},{a1[1]} ARL(mu=-0.30)={a2[0]:.0f},{a2[1]}")

if __name__ == "__main__" and sys.argv[1] == "cs2":
    import functools
    for clip, c in ((2.0, 0.75), (1.5, 0.75)):
        def st(delta, sd, runs=200, nmax=30000, seed=1):
            rnd = random.Random(seed); out=[]
            zero = 0.5
            for r in range(runs):
                def gen():
                    for _ in range(nmax):
                        d = rnd.gauss(delta, sd)
                        if rnd.random() < 0.05: d = rnd.gauss(delta, 3*sd)
                        d = max(-clip, min(clip, d))
                        yield (d+clip)/(2*clip)
                t = prpl_eb_stop(gen(), 0.10, c=c, need_lower_above=zero)
                out.append(t if t is not None else nmax)
            out.sort(); return out[len(out)//2], out[int(0.9*len(out))]
        for sd in (0.5, 1.0):
            for delta in (0.10, 0.20):
                med, p90 = st(delta, sd)
                print(f"clip={clip} c={c} sd_d={sd} delta={delta}: median={med} p90={p90}; fixed-n one-sided95 n={math.ceil((1.645*sd/delta)**2)}")
    # null check for clip 2.0
    rnd = random.Random(11); cross=0; R=300
    for r in range(R):
        def gen():
            for _ in range(5000):
                d = rnd.gauss(0.0, 1.0)
                if rnd.random() < 0.05: d = rnd.gauss(0.0, 3.0)
                d = max(-2.0, min(2.0, d)); yield (d+2.0)/4.0
        if prpl_eb_stop(gen(), 0.10, c=0.75, need_lower_above=0.5) is not None: cross+=1
    print("null false-cross fraction within 5000 (bound alpha/2=0.05):", cross/R)
