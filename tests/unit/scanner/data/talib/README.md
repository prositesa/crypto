# TA-Lib C comparison fixtures

These two shared libraries are the exact C-library members of the pinned public
TA-Lib 0.6.8 CPython 3.14 manylinux wheels. `manifest.json` binds each parent
wheel, exact ZIP member, extracted bytes, immutable upstream commits and licence.
The only ELF `DT_NEEDED` entry is `libc.so.6`; there is no RPATH/RUNPATH.
The Python extension and its Python dependencies are not loaded or installed.
The C library is BSD-3-Clause; its licence is retained in `LICENSE.ta-lib`.

`talib_reference.py` loads the fixture matching the actual Linux machine by its
absolute path. No host fallback, download, phase cache or skip is used. Ordinary
`test_talib_comparison.py` runs through the existing official `qualify.py` x86 and
test2 paths. Windows is static preparation only.

`goldens.json` contains **hand-derived** rational identities, verified against
actual C execution in official Linux x86 A/B and native test2 A/B: all 37 cases
passed in every leg on source `e2b102694d`. The receipt/archive identities are in
`docs/evidence/phase-10/report.md`. Expected vectors are not described as captured
or generated TA-Lib output. Tests compare varied series using outward binary64
operation bounds and retain explicit product/native policy differences.

Intentional differences are tested explicitly: native ATR consumes the first
bar, whereas the product includes its high-low range in the first 14 ranges.
The comparison also records raw native output and an explicit dummy preceding
bar, H=L=C=the first close, which reproduces that seed without changing either
implementation. Native flat/near-zero RSI returns zero; product flat RSI is
unknown (`None`) and an exact tiny positive change remains 100. No native answer
is silently repaired to conceal those policies. Native ADX14 seeds 13 directional
movements and smooths before movement14; the existing versioned product seeds all
14 and requires 29 bars (native first output is at index27). A nonuniform hand
fixture gives native100/27 versus product0, so the difference cannot be hidden by
rounding tolerance. Flat and one-directional trend controls agree at0 and100.

EMA20/ATR14/RSI14 reference windows end at s-1 and use at most 150 bars. EMA50
uses at most 300 completed higher-timeframe bars, including h, and compares h
with h-3. Donchian uses MAX/MIN of the 20 preceding bars, excluding the evaluated
bar. Warm-up, future/older-history leakage, gaps, forming/mixed bars, NaN input,
short arrays and the explicit seed/flat policies remain distinct observations.
