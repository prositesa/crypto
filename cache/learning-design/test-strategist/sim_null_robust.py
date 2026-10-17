"""Scratch: does the CUSUM keep its false-alarm budget on harder nulls (same mean 0.125 R)?
(a) heavy tails: 4% gap losses of -2.5 R; (b) serially correlated outcomes: win prob switches
between 0.40 and 0.50 with mean dwell 50 trades; (c) sigma under-estimated by 20%."""
import random

from sim_cusum import model, draw

K = 0.0125
H = 18.8          # ARL0 ~ 1965 (Siegmund) on the light-tailed iid null


def rl_iid(rng, m, sd0, cap=60000, wins=None):
    s = 0.0
    for n in range(1, cap + 1):
        x = draw(rng, m)
        if wins is not None:
            x = max(wins[0], min(wins[1], x))
        s = max(0.0, s + (K - x) / sd0)
        if s > H:
            return n
    return cap


def rl_switch(rng, sd0, dwell=50, cap=60000):
    s = 0.0
    p = 0.40 if rng.random() < 0.5 else 0.50
    for n in range(1, cap + 1):
        if rng.random() < 1.0 / dwell:
            p = 0.90 - p
        x = (1.5 if rng.random() < p else -1.0) + (2 * rng.random() - 1) * 0.2
        s = max(0.0, s + (K - x) / sd0)
        if s > H:
            return n
    return cap


def summary(v):
    v = sorted(v)
    return round(sum(v) / len(v)), v[len(v) // 2]


def main():
    m0 = model(0.45)
    sd0 = m0["sd"]
    rng = random.Random(77)
    print("iid light null (reference):", summary([rl_iid(rng, m0, sd0) for _ in range(400)]))
    mh = model(0.474, g=0.04)
    print("heavy-tail null mu", round(mh["mu"], 4), "sd", round(mh["sd"], 3))
    print("  with light sd0:", summary([rl_iid(rng, mh, sd0) for _ in range(400)]))
    print("  with its own sd:", summary([rl_iid(rng, mh, mh["sd"]) for _ in range(400)]))
    print("serially correlated null (p 0.40/0.50, dwell 50):", summary([rl_switch(rng, sd0) for _ in range(400)]))
    print("serially correlated null (dwell 200):", summary([rl_switch(rng, sd0, dwell=200) for _ in range(400)]))
    print("sigma under-estimated 20% (iid):", summary([rl_iid(rng, m0, sd0 * 0.8) for _ in range(400)]))


if __name__ == "__main__":
    main()
