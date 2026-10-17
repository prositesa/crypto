"""Cost and noise of the 'real-time Monte Carlo risk engine' (T057), laptop x86 only.

10,000 paths, 6 positions, horizon 1 day. Two path models:
  A. one-step (daily) correlated normal shocks;
  B. 1440 one-minute steps (needed to see a liquidation touched intraday).
Pure Python (random.gauss) versus numpy. Also: the standard error of a
probability estimate p = 0.001 from 10,000 paths.
ARM64 Cortex-A72 is expected to be slower; this is NOT a router measurement.
"""
import math
import random
import time

N_PATHS = 10_000
N_POS = 6
STEPS = 1440

random.seed(1)
t0 = time.perf_counter()
s = 0.0
for _ in range(N_PATHS * N_POS):
    s += random.gauss(0.0, 1.0)
t_one_py = time.perf_counter() - t0
print(f"pure Python one-step: {N_PATHS*N_POS:,} draws in {t_one_py:.3f} s")

# Pure Python multi-step: measure a 1% slice and extrapolate.
slice_paths = 100
t0 = time.perf_counter()
for _ in range(slice_paths * N_POS):
    x = 0.0
    lo = 0.0
    for _ in range(STEPS):
        x += random.gauss(0.0, 1.0)
        if x < lo:
            lo = x
t_slice = time.perf_counter() - t0
print(f"pure Python 1440-step: {slice_paths} paths x {N_POS} took {t_slice:.2f} s "
      f"-> {N_PATHS} paths ~ {t_slice*N_PATHS/slice_paths:.0f} s per run")

try:
    import numpy as np
    rng = np.random.default_rng(1)
    corr = np.full((N_POS, N_POS), 0.8) + 0.2 * np.eye(N_POS)
    L = np.linalg.cholesky(corr)
    t0 = time.perf_counter()
    z = rng.standard_normal((N_PATHS, N_POS)) @ L.T
    t_one_np = time.perf_counter() - t0
    print(f"numpy one-step correlated: {t_one_np*1000:.1f} ms")
    t0 = time.perf_counter()
    worst = np.empty((N_PATHS, N_POS))
    chunk = 1000
    for i in range(0, N_PATHS, chunk):
        z = rng.standard_normal((chunk, STEPS, N_POS)) @ L.T
        path = np.cumsum(z, axis=1)
        worst[i:i+chunk] = path.min(axis=1)
    t_multi_np = time.perf_counter() - t0
    print(f"numpy 1440-step correlated with running minimum: {t_multi_np:.2f} s per run "
          f"({N_PATHS*STEPS*N_POS/1e6:.0f} M draws)")
except Exception as exc:  # numpy absent
    print("numpy unavailable:", exc)

p = 0.001
se = math.sqrt(p * (1 - p) / N_PATHS)
print(f"p=0.001 from {N_PATHS} paths: expected hits {p*N_PATHS:.0f}, SE {se:.5f} "
      f"(relative {se/p:.0%}); 95% interval ~ [{p-1.96*se:.4f}, {p+1.96*se:.4f}]")
# Probability that the estimate exceeds 0.001 when the truth is 0.0007 (false cut)
# and stays below when the truth is 0.0013 (missed cut): normal approximation.
for true_p in (0.0007, 0.0013):
    se_t = math.sqrt(true_p * (1 - true_p) / N_PATHS)
    zval = (0.001 - true_p) / se_t
    above = 0.5 * math.erfc(zval / math.sqrt(2))
    print(f"true p={true_p}: P(estimate > 0.001) ~ {above:.2f}")
