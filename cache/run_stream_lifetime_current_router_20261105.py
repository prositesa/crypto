from pathlib import Path
import subprocess,sys,json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/stream-delivery-lifetime';archive=root/'.cache/continuation-20261024/linux-archives/P5-STREAM-LIFETIME-f9c92'
plan=json.loads((root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/lifecycle-delivery-v2-successor-20261105/NATIVE_PLAN.json').read_text(encoding='utf-8'))
selectors=[plan['new_selector'],*plan['old_affected_selectors']]
assert len(selectors)==4
(archive/'ROOT-native-order-disposition.json').write_bytes(json.dumps({'status':'FIRST_TARGET_ARM_SCOPE_NEW9_PLUS_OLD3_FILES','reason':'DockerexclusiveUID59205 remains unchanged; releasedrouter afterBridge1386strictcleanup, ARMfirst avoidscompetingx86jobs','original_plan':'x86 thenARM advisory order changed byRoot forindependenthardware; both required, x86 remainsUNRUN','producer_baseline':'missingnewAPI is not qualifiedunsafeB2acceptance; no favourabletoken shim','input_scope':'PR103 contains oldmainBybitdecoder/fixtures; futureB2integration mustqualify changedBybitinputs; no B2positivefactory/wallet/Clockproof','phase_closed':False},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/run_existing_tree_router.py'),str(tree),str(archive),'P5-STREAM-LIFETIME-NEW9-OLD3-ARM',*selectors],cwd=root,check=True)
