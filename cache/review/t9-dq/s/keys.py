from trader.config.keys import PHASE_3_KEYS
for k in PHASE_3_KEYS:
    d = k.default
    print(k.name, d.value if d.kind.value == "VALUE" else d, [getattr(k, a, None) for a in ("minimum", "maximum", "low", "high", "lo", "hi")], type(k).__name__)
print(len(PHASE_3_KEYS))
