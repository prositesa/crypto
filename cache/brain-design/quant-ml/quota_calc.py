"""Scratch arithmetic (stdlib): calls and tokens of the early brain per provider. ESTIMATES only.

Token sizes are assumptions to be replaced by the first day's measured `usage` fields.
"""

CADENCES_MIN = (15, 30, 60)
SYMBOLS = 3
DEBATE_CAP_PER_DAY = 24
DEBATE_CALLS = 4  # bull, bear, risk, final

# assumption ranges (tokens)
FORECAST_IN = (10_000, 22_000)  # 3-symbol pack ~5.5k + instructions/schema ~1.5k + agent overhead 3k-15k
FORECAST_OUT = (1_000, 6_000)  # 3 forecasts ~0.8k + reasoning tokens 0-5k
DEBATE_IN = (8_000, 20_000)
DEBATE_OUT = (1_000, 4_000)

for cad in CADENCES_MIN:
    per_day = 24 * 60 // cad
    per_5h = 5 * 60 // cad
    print(f"cadence {cad} min: forecast calls per brain {per_day}/day, {per_5h}/5h, {per_day * 7}/week")
    lo_in = per_day * FORECAST_IN[0]
    hi_in = per_day * FORECAST_IN[1]
    lo_out = per_day * FORECAST_OUT[0]
    hi_out = per_day * FORECAST_OUT[1]
    print(f"   forecast tokens/day per brain: in {lo_in/1e6:.2f}-{hi_in/1e6:.2f} M, out {lo_out/1e6:.3f}-{hi_out/1e6:.3f} M")

# two-brain start (Claude + Gemini): each takes 2 of the 4 debate roles
deb_calls_each = DEBATE_CAP_PER_DAY * DEBATE_CALLS // 2
print(f"debate at cap {DEBATE_CAP_PER_DAY}/day, two brains: +{deb_calls_each} calls/day each")
print(f"   +{deb_calls_each*DEBATE_IN[0]/1e6:.2f}-{deb_calls_each*DEBATE_IN[1]/1e6:.2f} M in per brain")

# Copilot Pro: 1,500 credits x $0.01 = $15 of API-list-priced tokens per month.
# EXAMPLE prices only (UNVERIFIED for the model Copilot picks): $1.25 / M in, $10 / M out.
for pin, pout in ((1.25, 10.0), (3.0, 15.0)):
    for tin, tout in ((10_000, 1_000), (16_000, 3_000), (22_000, 6_000)):
        usd = tin * pin / 1e6 + tout * pout / 1e6
        credits = usd / 0.01
        calls_month = 1500 / credits
        print(f"copilot example price in {pin} out {pout}, call {tin}/{tout}: {credits:.1f} credits/call, "
              f"{calls_month:.0f} calls/month = one call every {30*24*60/calls_month:.0f} min")

# local model: ESTIMATE prefill and decode speeds on a Cortex-A72-class CPU (UNVERIFIED)
for prefill_tps, decode_tps in ((20, 3), (50, 6)):
    for tin, tout in ((7_000, 800), (3_000, 400)):
        sec = tin / prefill_tps + tout / decode_tps
        print(f"local prefill {prefill_tps} t/s decode {decode_tps} t/s, {tin}/{tout} tokens: {sec/60:.1f} min/call")
