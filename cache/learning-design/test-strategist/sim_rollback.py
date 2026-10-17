"""Scratch: post-change paired monitor for automatic rollback. The old version keeps running in
shadow on the same signals; D = R_new - R_old; lower CUSUM on D/sd_D with k = delta/2."""
import math
import random

from sim_seq import paired_draw


def siegmund(delta, h):
    b = h + 1.166
    return (math.exp(-2 * delta * b) + 2 * delta * b - 1) / (2 * delta * delta)


def run(seed, pc, ph, mix, k, sd, h, reps, cap):
    rng = random.Random(seed)
    out = []
    for _ in range(reps):
        s = 0.0
        n = 0
        while n < cap:
            n += 1
            xc, xh = paired_draw(rng, pc, ph, mix)
            s = max(0.0, s + (k - (xh - xc)) / sd)
            if s > h:
                break
        out.append(n)
    out.sort()
    return round(sum(out) / reps), out[reps // 2], out[int(0.9 * reps)], sum(1 for v in out if v >= cap)


def main():
    rng = random.Random(5)
    # estimate sd of the paired difference at mix 0.8, equal p
    d = [paired_draw(rng, 0.45, 0.45, 0.8) for _ in range(200000)]
    diffs = [b - a for a, b in d]
    m = sum(diffs) / len(diffs)
    sd = math.sqrt(sum((x - m) ** 2 for x in diffs) / (len(diffs) - 1))
    print("sd of paired difference (mix 0.8):", round(sd, 3))
    delta = 0.15
    k = -delta / 2.0
    kstd = delta / 2.0 / sd
    for h in (8.0, 12.0):
        print(f"h={h}: Siegmund ARL0 {siegmund(-kstd, h):.0f}, ARL1(-0.15R) {siegmund(kstd, h):.0f}")
        print("  sim neutral change   (ARL0):", run(61, 0.45, 0.45, 0.8, k, sd, h, 400, 100000))
        print("  sim change -0.15R    (ARL1):", run(62, 0.45, 0.39, 0.8, k, sd, h, 400, 100000))
        print("  sim change +0.10R (no alarm wanted):", run(63, 0.45, 0.49, 0.8, k, sd, h, 200, 20000))


if __name__ == "__main__":
    main()
