from pathlib import Path
from datetime import UTC,datetime
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-contract-price';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/watch-order-remedy-v1';D.mkdir(exist_ok=True)
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
test='tests/unit/service/test_native_paper_contract_prices.py';old=git(W,'show','22ce24141dcae504ca9e2eb40bb92216b1f63e02:'+test);new=(W/test).read_text(encoding='utf-8')
patch='''                    listing_deadline = runtime.clock.monotonic_ns() + FUNCTIONAL_NS
                    while runtime.hub.view.symbol(BTC.symbol) is None:
                        assert runtime.clock.monotonic_ns() < listing_deadline
                        await asyncio.sleep(0.02)
                    watched = runtime.hub.watch((BTC.symbol,))
                    assert BTC.symbol in (*watched.added, *watched.already)
                    assert not watched.unknown
                    assert not watched.not_trading
                    assert not watched.over_limit'''
restored=new.replace(patch,'                    runtime.hub.watch((BTC.symbol,))').replace('                    assert candles.venue_of(BTC.symbol) is ContractVenue.USD_M\n','')
assert restored.rstrip()==old.rstrip() and new.count(patch)==1
assert not git(W,'diff','22ce24141dcae504ca9e2eb40bb92216b1f63e02','--','src','tests/unit/service/test_native_paper_initial_state.py')
rp=R/'.cache/integration/receipts/ROOT-PRICE-ROOT22-ARM.json';r=json.loads(rp.read_text(encoding='utf-8'));assert r['exit']!=0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED';raw=W/'.cache/linux-gate/ROOT-PRICE-ROOT22-ARM/run-0001/router-pytest-A.log';rp.with_suffix('.router.log').write_bytes(raw.read_bytes())
proof={'grade':'ACTUAL_WATCH_ORDER_FIXTURE_REMEDY_NOT_PRICE_ACCEPTANCE','base':'22ce24141dcae504ca9e2eb40bb92216b1f63e02','actual':'RED1/CLEAN55.04s; originalGR1passed, thenCandleStore.add_history refuseduntracked symbol. EarlierpointRoot mismatch not reproduced/notfixed; no causeupgrade.','source_contract':'MarketHub.watch synchronously_replans_andtracks onlyifresult.added; unlistedunknown nevertracks. Instrument risk-listing isnotUniverse listing; hub.start schedulesjobs withoutdata-ready promise.','exact_inverse':'Wholeprice moduleBYTEinverse byremovingONEboundedactuallistingwait+assertactualWatchResult/track; alloldoracles/privatechildliterals/4sage/1500history/priceProtect/monitoredguardhelper/productunchanged.','receipt_sha256':sha(rp),'raw_sha256':sha(rp.with_suffix('.router.log')),'static':'Ruff/format/strictmypy1PASS','native':'Onlyfailedfirstprice1 aftercurrentPG;7uncollectednotreplayed'}
(D/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
lesson='  Starting a market hub schedules its jobs, not listing readiness. A functional native test must observe the actual universe listing before watch, assert the accepted WatchResult and resulting candle tracking, then add history. Instrument risk-listing metadata is not universe membership; never repair unknown membership or tracking by hand.\n'
stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
for base in (W,R):
    a=base/'AGENTS.md';text=a.read_text(encoding='utf-8')
    if lesson not in text:text=text.replace('  (61) When durable admission requires',lesson+'  (61) When durable admission requires',1);a.write_text(text,encoding='utf-8',newline='\n')
    h=base/'docs/HANDOFF.md';before=h.read_text(encoding='utf-8')
    line=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Price22ce actualRED1/CLEAN55.04s originalGR1passed→untrackedhistory; canonicalraw/proof saved. NEWpositivefixture correctedONLYactualUniverse listingwait→assertacceptedwatch→asserttracked thenoriginalhistory. Wholemodulebyteinverse/alloracles/7uncollected/privatechildliterals/product/4sage held; static1GREEN. SOURCE_PROOF SHA{sha(D/"SOURCE_PROOF.json")}. CurrentPG thenfailedfirstprice1; earlierpointRoot mismatchstillhistoricalunresolved/nofalseagecause. E11SYSTEM implementationd21+b321 +precision real_latestP4/noH1 +genuineSENT→OUTCOMEfromactualreceipt/readback/audit released; NEWmodule/tests/3EOF disjointNOW afterclaim,9sharedfiles onlyafterUIDhandback. UIDpuredispatch2EOFcofactorcanonicaldefiningrolecensusreleased; no loose tuplegrant. ReconfirstcollectN1nativecurrentlyrunning. Whole5/6/default/economic/phasegate/release/deployOPEN.'
    after=before.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
    if base==R:
        after='\n'.join('| P5 native raw1m contract-price publication | Root fixture/native successor / E11 source/SAMEreview; PR167 DRAFT | Product734 +SAMEreviewCLOSED0/currentPG171 held; actualfirstnativeRoot mismatch74 preserved, diagnostic22ce run passedGR1 thenfaileduntrackedhistory55.04s/CLEAN. NEWactuallisting-before-watch test-onlyremedy/static1GREEN/proof held; currentPGthenfailedprice1,7uncollected remainUNRUN. Original4sage/history/priceProtect/guards held; onlySOURCEdevelopmentreleasedtoUID. Fullgates/default/merge/deploy/phaseOPEN. |' if s.startswith('| P5 native raw1m contract-price publication |') else s for s in after.splitlines())+'\n'
    assert h.read_text(encoding='utf-8')==before;h.write_text(after,encoding='utf-8',newline='\n');git(base,'add','AGENTS.md','docs/HANDOFF.md',*([test] if base==W else []));print(git(base,'commit','-m','Wait for actual listing before native candle watch and history'),flush=True);print(git(base,'push','origin','HEAD'),flush=True)
head=git(W,'rev-parse','HEAD');(D/'FROZEN.json').write_text(json.dumps({'head':head,'test_sha256':sha(W/test),'proof_sha256':sha(D/'SOURCE_PROOF.json')},indent=2)+'\n',encoding='utf-8');print('FROZEN',head,flush=True)
