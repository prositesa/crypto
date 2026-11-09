from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-contract-price';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/unissued-owner-remedy-v1'
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source='src/trader/sys/service/paper_contract_prices.py';test='tests/unit/service/test_native_paper_contract_prices.py';base='35e25694f74b4417ce006c634ac53450d6f316d6'
def no_require(text):
    tree=ast.parse(text);tree.body=[n for n in tree.body if not isinstance(n,ast.FunctionDef) or n.name!='_require'];return ast.dump(tree,include_attributes=False)
assert no_require(git(W,'show',base+':'+source))==no_require((W/source).read_text(encoding='utf-8'))
old=git(W,'show',base+':'+test);new=(W/test).read_text(encoding='utf-8');addition='''                        retained_origin = object.__getattribute__(prices, "_origin")
                        try:
                            object.__delattr__(prices, "_origin")
                            with pytest.raises(
                                PaperContractPriceUnavailableError,
                                match=r"^PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED$",
                            ):
                                prices.latest(BTC)
                        finally:
                            object.__setattr__(prices, "_origin", retained_origin)
                        assert prices.latest(BTC) == original
''';assert new.count(addition)==1 and new.replace(addition,'').rstrip()==old.rstrip()
assert set(git(W,'diff','--name-only',base,'--','src').splitlines())=={source}
proof={'grade':'ACTUAL_UNISSUED_OWNER_GUARD_REPAIR_SOURCE_ONLY','base':base,'source':'_require only changed; all other wholemodule AST exact. Class/layout/Code guards precede registry. Absentcompletedissuer refusesbeforeoriginalmemberdescriptorread; onlythatbuiltindescriptor AttributeError normalizesOWNER_REQUIRED. Issuedweakref/origintype/exactreference checks preserved.','test':'Existingcopy/unissuedshellnegative retained; addedgenuineissuedowner missing_slot refusal+exactoriginrestoration/healthyread, wholeothermodulebytes exact. NoSourcegrant/data/4sage/priceProtect/math/default change.','static':'Ruff/format/strictmypy2PASS','native':'Failedfirstprice1 next;7uncollected remain, socketdebtseparate.','review':'Originalintegratedreview reusedforunchangedsource; THIS_require delta supplementalSOURCEreviewOPEN beforemerge.'}
(D/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
lesson='  A constructor-shaped native shell may have uninitialized slots. Authenticate its actual completed-instance registry before reading the original slot descriptor; normalize only a missing builtin slot to the same strict domain refusal. Keep copy/unissued-shell controls and a genuine issued missing-slot/refusal/restoration control.\n'
stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
for root in (W,R):
    a=root/'AGENTS.md';text=a.read_text(encoding='utf-8')
    if lesson not in text:text=text.replace('  (60) Keep causal diagnostics',lesson+'  (60) Keep causal diagnostics',1);a.write_text(text,encoding='utf-8',newline='\n')
    h=root/'docs/HANDOFF.md';before=h.read_text(encoding='utf-8');line=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Rootprice actual_require repair source/static2GREEN: authenticatecompleted_ISSUED beforebuiltinslotread; narrowmissing-slotAttributeError→sameOWNER_REQUIRED, originalclass/layout/weakref/origin invariantsheld. Genuineissuedmissing-slot/refusal+exactrestoration addedbesideoldcopy/shellcontrol. Only_require sourceASTdelta/allotherproductexact35; wholeotherpricecasebytes/oracles/4sage held. SOURCE_PROOF SHA{sha(D/"SOURCE_PROOF.json")}. CurrentPG thenfailedprice1;7uncollected stillUNRUN/socketteardowndebtseparate. SAMEreview additional_require SOURCEsupplementOPEN beforemerge, unchanged7sourcespriorreviewreused. E11actualSYSTEM7-filehandbackc16 nowowns9sharedsource; UIDNEWtests only, Root/P6clockperfSourceRecon remainsseparate. No full5/6/default/deployacceptance.'
    after=before.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);assert h.read_text(encoding='utf-8')==before;h.write_text(after,encoding='utf-8',newline='\n');git(root,'add','AGENTS.md','docs/HANDOFF.md',*([source,test] if root==W else []));print(git(root,'commit','-m','Refuse unissued price readers before accessing uninitialized slots'),flush=True);print(git(root,'push','origin','HEAD'),flush=True)
head=git(W,'rev-parse','HEAD');(D/'FROZEN.json').write_text(json.dumps({'head':head,'source_sha256':sha(W/source),'test_sha256':sha(W/test),'proof_sha256':sha(D/'SOURCE_PROOF.json')},indent=2)+'\n',encoding='utf-8');print('FROZEN',head,flush=True)
