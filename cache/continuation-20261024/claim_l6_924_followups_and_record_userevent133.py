from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");linux=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024";out=base/"linux-runtime-reconciliation/l6-924-followup-claim";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
paths=["tests/architecture/test_import_contracts_sb.py","tests/unit/vault/test_linux_vault_vectors.py","docs/GLOSSARY.md","src/trader/admin/vault/commands.py","tests/unit/ctl/test_paper_engine_end_to_end.py"]
pins={n:sha(linux/n) for n in paths}
old=base/"linux-archives/L6-CLOSURE-SOURCE/gate-L6-CLOSURE-result.json";result=json.loads(old.read_text());assert result["exit"]==1 and result["source_unchanged"] and result["log_sha256"]=="4a07e64d19badf7f6150d07911503a2f3852535430e34b92d9e184c940c29b8b"
nat=base/"linux-archives/P5-USEREVENT-SOURCE/P5-USEREVENT133/native-verification.json";assert sha(nat)=="3a082637fc3288286842884bb734f519f969366b38e0c8e8751672018436f7ab"
claim={"status":"CLAIMED_SOURCE_AFTER_SUCCESSFUL_SYNC","runtime_base":"f713c2c1801b84774ef95332b5ad70c86f00cbcb","preimages":pins,"owners":{"ROOT":paths[:4],"handoff_audit":paths[4:]},"scope":{"SB":"Retain original safe-box violation and explicitly add new primitive-contract co-violation to only affected fixture; no production rule relaxation","UTF8":"KAT JSON read literal ASCII->UTF8 only, fixturebytesunchanged","GLOSSARY":"Remove mistaken Historicalplatform prefix only from trigger/intel ownercell; windows_utc is timewindows notWindowsOS; owner/class/reach/financialvalues restored unchanged","clipboard":"Preserve Linuxserver copyinstructions plus explicitly optional WindowsCLIENT encoding/clip safeguards to satisfy originalSAFE09 oracles; notWindowsruntime","paper":"Failure-only diagnostic same original equality/predicates; originalnotes/scalarpublicclockstates only, no financial/clockfix/limits/freshnesschange, no fullpacket/locals/credentials"},"retained":{"old924gate":result,"P5native_receipt_sha256":sha(nat)},"native_plan":"Only6deterministicfailednodes plus directlychanged copyinstructionguard; paperonlyoriginalSIMULATIONA diagnostic when source released; no successfulcohort/fullgate restart until justified"}
(out/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
prepared=[]
for number,t in enumerate((linux,root,p5)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    a=text.index("## Now (");b=text.index("## Work board (",a);prefix=text[:b]
    prefix=prefix.replace("133staticexpected, actual0/PENDING.","actual first133PASS/0FAIL/ERROR/SKIP/DESELECTED, all1294pins unchanged on971245a1.\n  Rawb8bbad93e7e240c3886cef527f0a48f8f7fe4cf9804f8a934e1fb80b8d726350, receipt3a082637.")
    prefix=prefix.replace("Original924pre-recovery A/B continues naturally; no restart/stop or acceptance donation.","""Original924pre-recovery gate is TERMINAL RED/all1301pinsunchanged,
  raw4a07e64d19badf7f6150d07911503a2f3852535430e34b92d9e184c940c29b8b:
  A34968PASS/8FAIL, B34969PASS/7FAIL,115knownWindows skips each. Thirteen new leg findings
  are six deterministic nodes inbothlegs plus paperSIMULATION inA; knownL7failure remains.
  Preserve every pass/original failure; no GREEN or silentledger addition. Six causes verified:
  SBfixture now breaks both originalSB03 and new primitivecontract; vector test uses ASCII
  contrary to existingUTF8tripwire; GLtrigger/intel ownermarkedhistorical by mistaking
  windows_utc timewindows forWindowsOS; two SAFE09client-copy instructions lost old safeguards.
  PaperCALC_FAILURE causeUNKNOWN; no risklimit/clock/freshness change justified from code alone.
  Newf713gate is stillrunning and contains these unchanged six deterministic forms; no
  restart/stop, and its verdict cannot be presumedGREEN.""")
    extra="""- **924 follow-up exact5 paths CLAIMED:** l6-924-followup-claim/claim.json records pins.
  ROOT owns SBfixture/vectorUTF8/GLownercell/commandsCLIPBOARD_NOTE; handoff owns only
  test_paper_engine_end_to_end.py failure-only originalassert diagnostic. Source AFTERsync.
  No production SB/risk rule, numeric limit, clock freshness, success predicate or original
  SAFE09 safeguard removal. Native next only failed/directlyaffected scope, no oldpasses replay.
"""
    prefix=prefix.replace("- **NEXT:**",extra+"- **NEXT:**",1)
    prefix=prefix.replace("and obtain first P5UserEvent native133 with genuine source pins.","and preserve first P5UserEvent133PASS with genuine source pins.")
    prefix=prefix.replace("فحص A/B مستمر.","البوابة القديمة أظهرت7حالات جديدة قيد الإصلاح؛ فحص المصدر المصحح ما زال جاريًا.")
    prefix=prefix.replace("- الرابعة مكتملة وPR9 مدموج.","- UserEvent في الخامسة اجتاز133حالة فعلية؛ منح STREAM وربط VenueEvents باقيان، فلا قبول كامل لـE1 بعد.\n- الرابعة مكتملة وPR9 مدموج.",1)
    text=prefix+text[b:]
    lines=text.splitlines()
    states={
    "P5 E1/E3 pure UserEvent projections":" BOUNDED FIRST NATIVE133PASS/0FAIL/ERROR/SKIP/DESELECTED971245a1/all1294pins/rawb8bbad93/receipt3a082637. Original2c46/a574unchanged/ready9c0276/peer58054 retained. SCOPE4occ3uniqueRED; STREAM78c4/VenueEvents9753unapplied/fullE1OPEN. No repeatednative/oldcohort. ",
    "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE PR18: recovery70PASS/type49GREENf713; finalgate14717+ARM68444runningf713. Old924wholegateRED13newlegfindings(6deterministicboth+paperA), raw4a07, allpassesretained; exact5followupclaimed/sourceafterSync. No ledgerwaiver/fullacceptance/merge/deploy. L7cacheprepared, routerDEFERRED. "
    }
    for task,state in states.items():
        ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1,task
        parts=lines[ids[0]].split("|");parts[3]=state;lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";marker="|---|---|---|\n";pos=text.index(marker,text.index("## Work board ("))+len(marker)
    rows="| Linux L6 924 deterministic integration failures | win-naji; Codex01a16a93 ROOT; PR18 | CLAIMED exact4 SBfixture/vectorUTF8/GLOSSARYowner/commandsCLIPBOARD_NOTE in followup-claim. Sixnodes13legfindinggroup: oldSB03co-violation preserved, UTF8literal, timewindowsownerrestoration, optionalWindowsCLIENTcopy safeguards+Linuxruntimeinstructions. Source AFTERsync; no product/limit/oldassertwaiver. |\n| Linux L6 paper SIMULATION diagnostic | win-naji; Codex01a16a93 ROOT / handoff_audit; PR18 | CLAIMED exact1 test_paper_engine_end_to_end.py63915779; originalSIMULATIONA expectedLIMIT_LIQUIDATION_BUFFER gotCALC_FAILURE. RootcauseUNKNOWN; sourceAFTERsync failure-onlynotes/scalarclock diagnostic, alloldpredicates retained/no limits/freshness/productfix yet. |\n"
    text=text[:pos]+rows+text[pos:];prepared.append((t,p,raw,text))
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: record first user-event proof and exact L6 gate follow-ups")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    (out/"receipt.json").write_text(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"preimages":pins,"source_release":"PENDING_SYNC","P5first_native133":"PASS3a082637/b8bbad93","old924gate":result},indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"preimages":pins,"nativeP5":"133PASS","old924":"RED"}),flush=True)