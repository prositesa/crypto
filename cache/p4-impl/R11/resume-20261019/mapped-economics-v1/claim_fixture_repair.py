import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
here=root/'.cache/p4-impl/R11/resume-20261019/mapped-economics-v1'
path='tests/unit/risk/test_verify_independence.py'
out=here/'fixture-repair-before-claim.json'
assert not out.exists()
out.write_text(json.dumps({'path':path,'sha256':hashlib.sha256((root/path).read_bytes()).hexdigest(),
    'reason':'Existing inverse reservation fixture lacks its actual CoinMappingFacts; new raw mapping gate correctly closes. Add that exact fixture row only; no assertion/gate/threshold relaxation.'},indent=2)+'\n')
hf=root/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
marker='## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
entry='''

- SAME R11 mapped-identity implementation / one verifier fixture repair CLAIM 2026-10-21
  Codex01a15df5/win-naji/main SAME claim. Actual source3 + new29-case regression implemented after claimd3caddce+ordinarysync. Original Linux run0001 RED9/1PASS proves real raw-name identity/index/fallback defects; all961 source bytes held exact before/after. Original test authoring text later recovered with exact original SHA01668cee (method disclosed, not claimed contemporaneous backup). Native29PASS/Ruff/mypy pass; source3 Ruff/format/strictmypy pass; independent actual-sourcev3 and test-sourcev1 CLOSED. Confirmed CoinKey drives exposures/stress/clusters/CVaR and canonical per-coin index, native notional unchanged; raw mapping dependencies include working/reservation and selected nonstable-pool price source with existing instrument age. Pure book remains policy-neutral and inverse>1 unproven settlement refuses.
  Whole risk Linux run0002 ACTUAL RED:2980PASS/1FAIL/0skip/deselect, Python3.14.8. Root focused-red-root-audit.json SHA d14c5c31 proves all961 unchanged and pins raw log/summary. Sole failure is test_verify_independence.py::test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget: existing fixture adds inverse BTC reservation/spec/market/fees but not CoinMappingFacts, so GateAnswer correctly refuses its closed raw gate before the intended K-headroom assertion. This is not source acceptance/fullR11; both RED runs retained.
  BEFORE-CODE widen SAME scope by ONLY tests/unit/risk/test_verify_independence.py, exactpreimage fixture-repair-before-claim.json. Root owns one fixture mapping-row addition, preserving actual symbol/venue/BTC/multiplier1/reference/time and ALL existing financial oracles, cases, assertions, guard origins and thresholds. Commit+ordinarysync this claim and reviewed source checkpoint BEFORE editing that existing test. Then run whole verifier module (new regression29 already passed in riskgroup) and final full Linux gate at clean published source. No source waiver/ledger edit/limit tuning; fullR11/engine/FeeSource/effective18P/nonflatnativeaccount/durability/Linuxvault/email delivery remain unfinished. Next dry_run candidate is CACHE ONLY, no additional tracked source scope.
'''
assert text.count(marker)==1
text=text.replace(marker,marker+entry,1)
lines=text.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B '):
        cols=line.split('|')
        cols[3]=' ACTIVE SAME R11; mapped source3+new29case actual, independent source/test CLOSED. Whole Linuxrisk run0002 RED2980PASS/1missing-map fixtureFAIL; all961stable; originalRED9/1 retained. Add ONLY existing test_verify_independence.py to five-path scope BEFOREcode, original preimage cached; fix exact inverse-reservation mapping fixture with no oracle/gate relaxation, focused verifier then fullgate. Native StageA23837/leg original epoch retained. FullR11/engine/FeeSource/effective18P/nonflataccount/durability/Linuxvault/email delivery incomplete. '
        lines[i]='|'.join(cols)
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
print(json.dumps({'sameClaim':True,'newClaimPath':path,'rootEvidence':'focused-red-root-audit.json'}))
