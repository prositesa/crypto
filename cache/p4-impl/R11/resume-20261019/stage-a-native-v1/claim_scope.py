import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
here=root/'.cache/p4-impl/R11/resume-20261019/stage-a-native-v1'
paths=['src/trader_domain/coin_map.py','tests/unit/venues/coin_support.py','tests/unit/venues/test_coin_map.py','tests/unit/venues/data/README.md','tests/unit/venues/data/binance_instruments_mv2.json','tests/unit/venues/data/bybit_instruments_mv2.json','tests/unit/venues/data/okx_instruments_mv2.json','tests/unit/venues/data/tickers_mv2.json','src/trader/config/keys.py','src/trader/config/registry.py','config/settings/defaults.export.toml','tests/unit/config/test_map_keys.py','tests/unit/config/test_defaults.py','tests/unit/config/test_properties.py','docs/GLOSSARY.md','src/trader_domain/risk_evaluate.py','src/trader/risk/stage_a.py','tests/unit/risk/test_stage_a.py','tests/unit/risk/test_derive_mapped.py','src/trader/risk/inputs.py','src/trader/admin/ctl/market_source.py','tests/unit/ctl/test_stage_a_wiring.py']
pins={p:hashlib.sha256((root/p).read_bytes()).hexdigest() if (root/p).is_file() else None for p in paths}
(here/'claimed-source-preimages.json').write_text(json.dumps(pins,indent=2)+'\n')
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes(); text=raw.decode('utf-8')
marker='## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert text.count(marker)==1
entry='''

- SAME R11 native StageA + genuine CoinMap implementation CLAIM 2026-10-21
  User explicitly requests finish native Stage A and coin mapping within SAME R11, continuing through completion. Codex01a15d74/win-naji/main retains existing claim/checkouts/Claude memory. Start ordinarysync succeeded0conflicts/WIP0; router unreachable, no deploy. Reuse completed MarketHub38/fullgate23583 prior epochs. BEFORE-CODE exact22-path scope in .cache/p4-impl/R11/resume-20261019/stage-a-native-v1/claimed-source-preimages.json. Root owns new risk/inputs.py, existing admin/ctl/market_source.py bridge and new tests/unit/ctl/test_stage_a_wiring.py. coin_map_restore owns recovered pure coin_map+its original tests/support/4fixtures/README, four original MAP class-C registry keys/namespace, defaults export, glossary and affected config expectations only. stage_a_review owns optional instrument_references extension in risk_evaluate.py and StageACapture/stage_a.py plus new test_derive_mapped.py/appended test_stage_a.py. No concurrent shared-file edits; peers review other domains only after source completion.
  Domain policy: reference H1/D1 gives one dimensionless volatility/scenario per CoinKey; actual instrument decision bars give ATR in its own price units. Original derive_inputs call/serialization remains unchanged when optional mapping absent; never duplicate CoinSeries or relabel bars. Restore original MV2 core from preserved patch0bbc7179; fix demonstrated Decimal-context defects with adversarial tests, no new policy numbers. Native collector constructs map only from same owner's listings/actual data and original configured map.* values, retains real SystemClock/source/config/book chronology, performs fresh coverage observation with original bracket instead of retagging OwnedSeries(None). Candidate plus genuine retained account/reservation symbol coverage, absence/conflict/incomplete facts fail closed; no donated map/frame/method/time, new config DTO or source-authority flag. Existing nonflat real-account lifecycle, downstream multiplier economics/full engine/admission/FeeSource remain distinct obligations, not manufactured by this collection scope.
  Next after claim commit+sync: adopt/review original mapper and bounded optional derive extension in disjoint files; root builds authentic collector/bridge and meaningful same-bundle tests including multi-instrument reserved book, mutation/currentness and original-context capture; static/focused Linux checks, independent review, then authoritative full gate before accepting current source integration. No limit/ledger/seed/timeout waivers, no LIVE/mail/accounts/router writes. Same HANDOFF/decision files/memory updated at checkpoints, no stop for routine approvals.
'''
text=text.replace(marker,marker+entry,1)
old='ACTIVE same successor2026-10-21; genuineMarketHub-only2controls COMPLETE/'
assert text.count(old)==1
text=text.replace(old,'ACTIVE nativeStageA+CoinMap22path claimed2026-10-21 BEFOREcode; genuineMarketHub-only2controls COMPLETE/',1)
hf.write_bytes(text.encode('utf-8'))
answers=root/'docs/spec/readme-answers.md'; before=answers.read_bytes()
assert b'Native Stage A continuation to completion (2026-10-21)' not in before
answers.write_bytes(before+b'\n\n## Native Stage A continuation to completion (2026-10-21)\n\n| User instruction | Handling |\n|---|---|\n| Continue connecting Stage A to actual sources and coin mapping within R11, through completion | Continue SAME original checkout/main/claim/shared memory; reuse preserved MV2 core and existing proven statistics. Complete actual source ownership, mapping and validation without routine approval questions or claiming absent downstream execution. Product limits and existing launch decisions remain binding. |\n')
print(json.dumps({'claimedPaths':len(paths),'sameClaim':True}))
