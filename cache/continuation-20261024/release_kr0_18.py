from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO');area=root/'.cache/continuation-20261024/h4-execution';bundle=area/'bundles/KR0-18-CEF';pack=area/'packs/kr0-18-cef'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
pin=sha(bundle/'bundle.json');assert pin=='c7c8bc1ab9e448b1c363c268bed7683c5f73086ec658bdc16ee21153abcc583f'
assert sha(pack/'finalization.json')=='4261a40e01d28a084535dc18da80ac32f3c38c00d79e9afbcbb60c8be20409b9'
assert sha(area/'packs/kr0-proposal/kr4-source-review.json')=='5d82ff3f84ed77e07af1f303c1136d5107521b9b5c91deca6a7cffd9d7908e73'
assert sha(area/'acceptance/first956.json')=='6f3e01e221de5a999e1d969dc871c5ca76bd5a682a2272fab6f3d2e1c43094a1'
frozen={'release':'BOUNDED_H4_PACK','bundle_sha256':pin,'source_head':'cef0f2a9ab1b2dae56a2bbc97db867409796cc79','root_read':'All18 actual body diffs: venue/unit/credential mappings, Binance boundary, exact Kraken private-host/path/frame scanner faults, TOML indep membership, native venue scanner settlement consumer. Exact original named tests retained. Independent review5d82ff3f/prepare4261a40e and complete-payload dedup against956 confirm no completed producer replay. Validatedv2scratchdriver unchanged; baseline/import/private/source restore contracts retained.','excluded_originals':['H4-KR0-K0-10','H4-KR0-KR0R-9'],'resources_unchanged':True,'acceptance':False}
p=bundle/'root-frozen-review.json';assert not p.exists();p.write_text(json.dumps(frozen,indent=2)+'\n',encoding='utf-8')
supersessions={'status':'ROOT_APPROVED_EXACT_LATER_PLAN_SUPERSESSION_ZERO_CREDIT','original_evidence':{'path':str(pack/'two-supersessions-proposed.json'),'sha256':sha(pack/'two-supersessions-proposed.json')},'dispositions':[{'id':'H4-KR0-K0-10','status':'SUPERSEDED','credit':0,'authority':'KR0 PLAN1026 UNKNOWN-only untilKR1; KR1 PLAN1101 CRYPTO_PERPETUAL+UNKNOWN is required. Original placeholder fault is obsolete; no reverting producer or transplanting old tests. Current native family test explicitly admits both and refuses every otherfamily.'},{'id':'H4-KR0-KR0R-9','status':'SUPERSEDED','credit':0,'authority':'KR0 temporary allowed-kernel insertion consumer replaced by KR1 PLAN1111 required real kraken_isolated_line and risk_money table binding. Current actual allowed-kernel/native name-existence/isolated liquidation tests replace obsolete placeholder. No mutation kill/equivalence credit granted.'}],'original_rows_unchanged':True,'scope_claim':'18 eligible actual trials plus2 exact later-plan supersessions represent original20, not20runtimekills'}
p=pack/'root-two-supersessions.json';assert not p.exists();p.write_text(json.dumps(supersessions,indent=2)+'\n',encoding='utf-8')
wrapper=root/'.cache/continuation-20261024/run_phase4_recovery_pack.py';text=wrapper.read_text(encoding='utf-8');needle="'MV0-M08-FOUR-SPELLINGS-CEF'}";assert text.count(needle)==1
wrapper.write_text(text.replace(needle,"'MV0-M08-FOUR-SPELLINGS-CEF','KR0-18-CEF'}",1),encoding='utf-8',newline='\n')
print(json.dumps({'released18':pin,'supersessions2_zero_credit_sha256':sha(p),'test_execution':0}),flush=True)
