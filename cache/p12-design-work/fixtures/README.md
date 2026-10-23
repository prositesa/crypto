# P12-P4 fixtures: DSR, PBO and CPCV goldens, SL-C1 parity fixture (scratch only)

Roadmap row P12-P4 (`.cache/ROADMAP.md`), plan `.cache/p12-design/PLAN.md` section 6.0 lane P4, section 4.5
and tasks BT7 (L0 `lab_stats.py` and `lab_splits.py`), BT8 (ingest recompute) and BT16 (SL-C1 parity).

Nothing here is product code or a test. The owning tasks copy what they need into `tests/.../data/` (tests never
read `.cache`), with this README as the source note. Every value was computed here by the reference script. None
was taken from product output.

Location: the plan names `.cache/p12-design/fixtures/`. This task was told to write to
`.cache/p12-design-work/fixtures/` in the PR #4 worktree, so the files are here.

## Run it

```
C:/Python314/python.exe -I p12_fixtures.py build --research C:/Users/NSDAA/CRYPTO/.cache/research
C:/Python314/python.exe -I p12_fixtures.py check
```

`check` recomputes every JSON file from its inputs and compares the bytes with the file on disk. It also checks
the SplitMix64 seed-0 vector and the sha256 of the decompressed klines.

Final run, Python 3.14.6 on Windows: **8 checks, ALL PASS**, in about 12 s.

The reference script uses the stdlib only. It reads no clock, uses no network, no `random` and no numpy. Its
lint and type status:
- `ruff check` is clean under the project config. File-level exemptions: T201 (prints of the CLI), PLR2004 (the
  golden constants), E501 (long docstring, comment and JSON description lines, and the verbatim research copy's
  original lines) and FBT001 (only for the verbatim research copy).
- `ruff format --check` is clean. The verbatim block is fenced with `fmt: off` and `fmt: on`.
- `mypy --strict` is clean. The inline config disables only `type-arg` and `var-annotated`, which are needed by
  the verbatim functions.

| file | what | bytes |
|---|---|---|
| `p12_fixtures.py` | reference script (build and check) | |
| `dsr_goldens.json` | PSR and DSR goldens | 17,000 |
| `pbo_goldens.json` | PBO (CSCV) goldens | 105,184 |
| `cpcv_goldens.json` | CPCV designs, fallback rule, purge and embargo sets, path statistic J | 39,669 |
| `slc1_parity/slc1_parity.json` | SL-C1 parity targets, per-hour features, fired hours | 261,345 |
| `slc1_parity/{BTC,ETH}USDT-12d.json.gz` | gzip of the research 1m klines (raw sha256 in MANIFEST) | 209,129 / 217,223 |
| `slc1_parity/source/` | copies of `hour_close_momentum.py` and its `top2-12d` output | 10,345 / 17,856 |
| `MANIFEST.json` | sha256 and size of every generated JSON file and of the two source copies; the klines only by the sha256 of their decompressed bytes | 1,579 |

What `MANIFEST.json` does not cover:
- The `.gz` bytes have no sha256 of their own. gzip output can differ between zlib builds, so `check` verifies the
  decompressed bytes (`raw_sha256`) instead.
- `README.md` is not listed. It is hand-written and `check` does not regenerate it.
- `p12_fixtures.py` is not listed. If the script hashed itself, every edit of it would fail `check`, and the
  mutation check of section 5 could no longer show whether a mutation changes a golden.
- An owner who copies fixtures into `tests/.../data/` pins the copied files by their own sha256 there.

## Numbers and precision

- Rational values are written as exact `p/q` strings, computed with `fractions.Fraction`.
- Irrational values are written as decimal strings, rounded half-even to 40 places.
- Every irrational value is computed twice, at 80 and at 120 significant digits, and the two JSON outputs must be
  byte-identical.
- Phi is computed by two independent series: the erf Taylor series and Marsaglia's 2004 series. The largest
  difference between them was 6.6e-107 at 80 digits and 6.1e-147 at 120 digits.
- Phi^-1 uses Newton's method on Phi. The float start comes from `statistics.NormalDist`; the float is only a
  starting point.
- pi comes from the Gauss-Legendre iteration and is checked against 50 reference places.
- The Euler-Mascheroni constant gamma comes from Brent-McMillan algorithm B1 and is checked against 60 reference
  places.
- Float cross-check with `statistics.NormalDist` (the quant's `dsr.py` method): SR0 0.11317200186513214 and
  DSR 0.9003968344493904. These agree with the Decimal values to about 1e-15.

## 1. DSR and PSR (`dsr_goldens.json`)

Sources:
- Bailey and Lopez de Prado 2012, "The Sharpe Ratio Efficient Frontier", J. Risk 15(2): the PSR.
- Bailey and Lopez de Prado 2014, "The Deflated Sharpe Ratio", J. Portfolio Management 40(5): the DSR and its
  worked example.

Formulas:
```
PSR(SR*) = Phi( (SR - SR*) sqrt(T - 1) / sqrt(1 - g3 SR + (g4 - 1)/4 SR^2) )
SR0      = sqrt(V) ( (1 - gamma) Phi^-1(1 - 1/N) + gamma Phi^-1(1 - 1/(N e)) )
DSR      = PSR(SR0)
V        = max(cross-trial variance of the trials' SR, 1/T)          (plan 4.5)
gate     : DSR_family >= 0.95 AND DSR_global >= 0.50                 (plan 4.5, Q12)
SR needed for DSR = target: the larger root of
           ((T-1) - z^2 (g4-1)/4) SR^2 + (z^2 g3 - 2 (T-1) SR0) SR + (T-1) SR0^2 - z^2 = 0,  z = Phi^-1(target)
```

Conventions used:
- SR is per observation (per episode) and never annualised. T is the number of observations (n_eff in the
  program).
- g3 = m3 / m2^(3/2), from population central moments.
- g4 is the RAW kurtosis m4 / m2^2 (3 under normality), not the excess kurtosis.

| golden | inputs | result |
|---|---|---|
| `psr_core` (BT7 "z^2 = 200/201") | SR 1/10, SR* 0, T 101, g3 0, g4 3 | z^2 = **200/201** exactly; PSR 0.84074132780135182567... |
| `paper_worked_example` | SR 2.5/sqrt(250), T 1250, N 100, V 1/500, g3 -3, g4 10 | SR0 **0.11317200186513202887...** (0.1132); DSR **0.90039683444939096155...** (0.9004); E[max] 2.53060289320168203090... |
| `expected_max` | N = 2 ... 10^6 | E[max of N std normals] by the formula. The formula is an approximation for small N: at N = 2 it gives 0.51976, while the exact value is 1/sqrt(pi) = 0.56419 |
| `monotone_in_n` | paper example, N = 2 ... 10^6 | DSR strictly decreasing, from 0.99994 to 0.04437 |
| `hurdle_table` | V 1/T, normal, target 0.95, sd 1.3R | reproduces the plan: at T = 1,000 the mean R needed is 0.1326 (N = 10), 0.2019 (N = 1,000) and 0.2488 (N = 100,000), quoted as 0.133, 0.202 and 0.249; the fat-tail cell (N 1000, T 1000, g3 -1, g4 8) needs SR 0.1601, i.e. 0.208R |
| `v_rule` | 10 trial SRs (variance branch) and 5 trial SRs (1/T branch), T 500 | both variance conventions are given; they give DSR 0.99040 (population) against 0.98272 (sample) |
| `series_end_to_end` | 24 integers (SplitMix64 seed 2768) with a rational population sd | SR 13/20, g3 -1249/8000, g4 311383/160000, z^2 2487680000/307562927, PSR(0) 0.99777..., DSR (N 10, V 1/T) 0.92473... |
| `gate_clause` | SR 3/20, 9/100, 11/100; T 1000, g3 2/5, g4 29/20 | PASS; FAIL (family 0.9021); FAIL (global 0.1757 at N 100,000) |
| `ledger_example` | 20 trial SRs (SplitMix64 seed 7), T 500 | DSR 0.86338; mutant values: passing trials only gives 0.97854; N = 1 taken as no deflation (SR0 = 0, i.e. PSR(0)) gives 0.99998 |

The plan pins only the value z^2 = 200/201. Its original inputs are not on disk (the validation-stats report text
was not saved), so the `psr_core` inputs are a reconstruction that gives the value exactly.

## 2. PBO by CSCV (`pbo_goldens.json`)

Source: Bailey, Borwein, Lopez de Prado and Zhu 2017, "The Probability of Backtest Overfitting",
J. Computational Finance 20(4).

The algorithm, exactly as implemented:
1. The rows of M are time and the columns are candidates. CASH is a column of zeros.
2. The rows are split into S contiguous blocks of T/S rows.
3. For every combination J of S/2 blocks (in `itertools.combinations` order), the in-sample (IS) set is the pooled
   rows of J and the out-of-sample (OOS) set is the pooled rows of the complement.
4. n* is the IS-best column. Its rank is 1 + the number of columns whose OOS value is strictly below n*'s OOS
   value.
5. w = rank/(N+1) and lambda = ln(w/(1-w)), where N counts every column including CASH.
6. PBO = #{lambda <= 0} / C(S, S/2). lambda <= 0 is the same as 2 rank <= N + 1.
7. NO_EDGE is set when CASH is the IS-best in at least half of the combinations.

Two metrics are used:
- `mean`: the pooled mean.
- `sharpe`: the pooled mean divided by the pooled population sd. CASH counts as 0. The comparison is exact: signs
  first, then mean_a^2 var_b against mean_b^2 var_a.

| golden | data | PBO |
|---|---|---|
| `oracle_3x4` | the matrix of validation-stats `oracle_search.py` (seed 5), 4 blocks | **2/3**, with the per-combination (best, rank) list: (0,1)->0,1; (0,2)->2,1; (0,3)->0,3; (1,2)->0,3; (1,3)->0,2; (2,3)->2,2 |
| `cash_small` | 4 candidates + CASH, T 12, S 6 (SplitMix64 seed 217) | mean 7/10, sharpe 9/10, with per-combination IS and OOS means |
| `no_edge_small` | 4 candidates with a drift of -2 + CASH (seed 306) | CASH is the IS-best 19 of 20 times: **NO_EDGE** |
| `s12` noise | 16 candidates + CASH, T 360, S 12, 924 combinations (seed 102) | mean **221/308** (0.7175), sharpe 219/308 |
| `s12` planted | the same matrix, column 0 + 0.15R per row | mean **29/924** (0.0314), sharpe 5/154 |
| `combinatorics` | | C(12,6) = 924; C(16,8) = 12,870 (the paper prints 12,780) |

Every golden is tie-free for its metric(s): each case records `"ties": 0`.

Each case carries `mutant_values` for the mutations of plan BT7. For the S = 12 noise case with the mean metric:
- logit sign flipped: 109/308;
- strict lambda < 0: 199/308;
- combinations cut to the 462 that contain block 0: 11/14;
- CASH column dropped: 641/924.

Note: in the 3x4 golden, two of the four overfit combinations have w = 1/2 exactly. So the plan's 2/3 *requires*
lambda = 0 to count as overfit. Flipping the logit sign also gives 2/3 there, so it is the S = 12 goldens that kill
that mutation.

The noise PBO of 0.72 is one realisation. "About 0.5" is a property of the expectation (validation-stats
`pbo_null.out`: p10 0.16 to p90 0.79 for N = 10).

## 3. CPCV (`cpcv_goldens.json`)

Source: Lopez de Prado 2018, Advances in Financial Machine Learning: chapter 7 (purging and embargo) and
chapter 12 (CPCV).

Groups, splits and paths:
- There are N groups of equal TIME length L = window/N. An episode belongs to the group of its entry time.
- The splits are `combinations(range(N), k)`.
- phi = k C(N,k)/N. For each group, the splits that test it are taken in split order and given to paths 0..phi-1.

Purge, embargo and the fallback rule:
- Purge (plan): a training episode is removed if t_i < b1 and e_i + 15 s >= b0.
- Embargo: a training episode is removed if b1 <= t_i < b1 + h, with h = max(max_hold, lookback, 1% of the window).
- Fallback: N = 10 unless window/10 < 3h. In that case N = floor(window/(3h)) if that is at least 6; otherwise the
  result is NOT_APPLICABLE.

| golden | content |
|---|---|
| `designs` | N10 k2: **45 splits, 9 paths**, each group tested 9 times; N8 k2: 28 and 7; N6 k2: 15 and 5; full split lists and path-to-split tables |
| `fallback` | 9 cases: 365 d with lookback 7 d gives 10; the boundary where a group equals 3h exactly gives 10; one second more gives 9; 14 d gives 8; 20 d gives 6; 21 d gives NOT_APPLICABLE; class C hold 30 d gives NOT_APPLICABLE; 1% of the window dominating gives 10 |
| `purge_embargo_small` | 21 hand-built episodes, N 6, h 900 s. All 15 splits list the test, purged, embargoed and train sets. The boundary episodes test e + 15 = b0 (purged), e + 16 = b0 (kept), t = b1 (embargoed), t = b1 + h - 1 (embargoed) and t = b1 + h (kept). Seven splits were computed by hand and are asserted |
| `cpcv10` | 318 episodes over 365 d (SplitMix64 seed 500, plus 18 boundary episodes), N 10, k 2, h 7 d, and 3 variants with group-dependent edges. Each split selects the variant with the best train mean R. Results: 9 path means, J nearest-rank **-6055/106**, J type-7 **5993/530**. Totals over the 45 splits: 144 purged, 368 embargoed, 10,936 train. Mutant totals: no purge gives 11,080 train; embargo 0 gives 11,304 |

## 4. SL-C1 parity (`slc1_parity/`)

Plan BT16, step 2: with the RESEARCH_PARITY profile (latency 0, costs 0, fill at the signal close, exit at the bar
close; allowed only in this test), reproduce the script's gross bps on its cached top-2 12-day klines to 0.01 bps.

Inputs:
- `.cache/research/hour_close_momentum.py` (sha256 `a4dc18df...`);
- its output `hour_close_momentum-top2-12d.json` (`e79fd24d...`);
- the BTCUSDT and ETHUSDT 1m klines (`083317a6...` and `0fa1aafa...`). There are 288 complete hours per symbol,
  from 1791050400000 ms. The first-half boundary is hour index 228.

How the fixture was verified:
- The four pure functions (`hours`, `features`, `trades`, `summary`) are copied **verbatim**; an AST comparison
  with the original passed. Together with the grid loop of `main()`, they reproduce the stored output **exactly**:
  all 40 configurations, both halves, and the walk-forward choice. The walk-forward chose vol filter off, E 50,
  k 0.5, momentum: 4.09 bps in the first half and -1.70 bps in the second half (n 68).
- An exact re-computation was run: Decimal ln at 60 digits on the exact decimal prices, exact volume sums and
  exact comparisons. It fires exactly the same hours as the float script in all 40 configurations. The smallest
  margin is 8.06e-5 relative on the sigma rule (ETHUSDT, E 50, k 1.5, hour 225) and 1.35e-5 on the volume rule.
- Each half carries `gross_bps_exact_log`, which is **the parity target**, given to 30 places. It agrees with the
  float mean to 1e-9 and with the script's rounded value to 0.005.

Finding for BT16: the script's gross is a **log** return. The same trades with simple-return PnL,
(c59/c_in - 1) x 10^4, differ by up to **0.0334 bps** (vol filter, E 54, k 1.5, second half). The difference is
above the 0.01 bps tolerance in **26 of the 80 halves**.

Using simple returns for the trigger as well changes the fired hours in 10 of the 40 configurations, and the means
by up to 3.08 bps. So the Lab's parity profile must compute the gross as sign x ln(c59/c_in), or the parity
target must be redefined. Note that libm ln is banned in L0 decision paths (D-21). A Decimal ln, or a
parity-only path, is the owner's choice.

Both variants are in the file (`gross_bps_simple_pnl`, `variant_simple_trigger`, `fired_hours_simple_trigger`).
The per-hour feature table `features` is also there: open, entry and exit prices, v5, r, sigma, v5 mean and fwd.

## 5. Mutation check of the goldens

Each mutation was applied to a scratch copy of `p12_fixtures.py` (`.cache/claude-85437152/mut/p12-p4/<id>/`), and
`check` was run on it. `check` must fail.

| id | edit | result |
|---|---|---|
| M12-13 no purge | `purge = purge_on and any(` -> `purge = False and any(` | KILLED (small CPCV (1,2) purged [] != [2, 3]) |
| M12-13 embargo 0 | `b1 <= t < b1 + h` -> `b1 <= t < b1 + 0` | KILLED (small CPCV (0,1) embargoed [] != [9]) |
| M12-14 N = 1 | `sr0` returns 0 (N = 1 taken as no deflation) | KILLED (paper worked example not reproduced) |
| M12-14 passing trials only | `pvar` keeps only SR > 0 | KILLED (2 files differ) |
| M12-16 combinations cut | only the combinations that contain block 0 | KILLED (2 files differ) |
| M12-16 logit sign flipped | `2 rank <= N + 1` -> `>=` | KILLED (planted 299/308 against noise 109/308) |
| PBO boundary strict | `<=` -> `<` | KILLED (3x4 oracle) |
| CASH column dropped | CASH replaced by a copy of column 0 | KILLED (2 files differ) |
| CPCV purge tolerance 0 | `e + 15 >= b0` -> `e >= b0` | KILLED (small CPCV (1,2) purged [3] != [2, 3]) |
| CPCV paths misassigned | `paths[(p + g) % phi][g]` | KILLED (2 files differ) |
| SL-C1 simple-return PnL | `fwd = c_out/c_in - 1` | KILLED (float and exact log returns disagree) |
| SL-C1 `>` -> `>=` on the sigma rule | | **SURVIVED**: equivalent on this data, because no hour sits on the boundary (smallest margin 8.06e-5) |

11 of the 12 mutations were killed. The plan's iid-shuffle mutation belongs to the Monte Carlo goldens of BT13,
which are not part of P12-P4.

## 6. Open points for the owners (not decided here)

1. **DSR at N = 1.** The formula is undefined at N = 1, because Phi^-1(1 - 1/1) = Phi^-1(0) is -infinity.
   - Its limit as N goes to 1 from above is SR0 = -infinity, so DSR = Phi(+infinity) = 1. On the paper example,
     N = 1.01 already gives SR0 -0.0351 and DSR 0.99999998.
   - With the exact E[max of 1 draw] = 0 instead of the formula, the value is PSR(SR* = 0) = 0.99999686 on the
     paper example (`monotone_in_n.n_equals_1.psr_at_sr_star_0`, for reference only).
   - Neither value is the formula's own value at N = 1. BT7 must choose between refusing (a reason value) and
     using SR0 = 0.
2. **Variance conventions.** Neither the cross-trial variance in V (population or sample) nor the SR, skewness and
   kurtosis estimators (population or bias-corrected) are pinned. The goldens show both variance conventions where
   it matters.
3. **PBO details.**
   - The tie rule is not pinned; the goldens are tie-free.
   - Unequal blocks (T not a multiple of S) are not covered.
   - The boundary lambda = 0 counts as overfit; the plan's 2/3 pins this.
   - CASH counts in N (16 + CASH = 17).
4. **CPCV details.**
   - The right end of the embargo is half-open here.
   - Group membership is by entry time.
   - The 10th percentile on 9 paths is not pinned. Nearest-rank (-0.0571R) and type-7 (+0.0113R) differ in
     sign on the golden.
5. **SL-C1 parity arithmetic.** The parity needs log returns (section 4) and must not use libm in L0.
6. **Paper citations** are from the project plans and the quant's `dsr.py` (which reproduced 0.1132 and 0.9004).
   The papers themselves were not re-read in this task (no network was used).
7. **Platform.** Every Fraction and Decimal value is platform-independent. Only `gross_bps_float` in
   `slc1_parity.json` depends on the platform's libm `log`; it was built with the Windows UCRT. Tests should compare
   against `gross_bps_exact_log`.
   - `check` has not run on Linux. The Linux runner (`scripts/linux_gate.py pytest --leg B`, Python 3.14.8 x86_64)
     snapshots only tracked files (1,057), so the scratch path was "file not found" (exit 4).
   - Running it there needs a tracked test, which is BT7's or BT16's to add.
