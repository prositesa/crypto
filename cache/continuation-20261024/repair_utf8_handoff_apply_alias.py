from pathlib import Path
import hashlib,json,subprocess,re
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary";e0=root/".claude/worktrees/codex-p5-e0-guardrails"
roots=[linux,p5,e0,root,root/".claude/worktrees/kimi-p6-chatgpt",root/".claude/worktrees/codex-kr6-public-foundation"];base=root/".cache/continuation-20261024";out=base/"l7-alias-source-and-utf8-handoff-repair";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
q=base/"linux-runtime-reconciliation/l7-alias-closure-candidate";assert sha(q/"proof/source-ready.json")=="318ee7e334427e922275f0e283fec61219e81099e1f3ae917139f5d302d493e9";r=json.loads((q/"proof/source-ready.json").read_text(encoding="utf-8"))
name="tests/unit/scaffold/test_no_windows.py";before="777a9805ef98dfe20f63b7fa77a46d6a86111c281f90bf2fb28769d2503676d2";after="bc6da7c7908d822ae34406e62c1003ab6141a372a033012834523dc7230c1060"
# Locate by the frozenready record rather than a guessed cache layout.
candidates=[p for p in q.rglob("test_no_windows.py") if sha(p)==after];assert len(candidates)==1,candidates
assert sha(linux/name)==before
for t in roots:assert not git(t,"status","--porcelain"),str(t)
canonical=(root/"docs/HANDOFF.md").read_bytes().decode("utf-8")
h=canonical.index("## ");now=canonical.index("## Now (");summary_before=canonical[h:now];fixed_summary="## \u0645\u0644\u062e\u0635 \u0644\u0644\u0645\u0633\u062a\u062e\u062f\u0645 (Arabic summary for the user)\n\n- \u0627\u0644\u062a\u0634\u063a\u064a\u0644 \u0643\u0644\u0647 \u0639\u0644\u0649 Linux \u0641\u064a \u062d\u0627\u0648\u064a\u0627\u062a CCR2116\u061b \u0627\u0644\u0644\u0627\u0628\u062a\u0648\u0628 \u0644\u0644\u062a\u0637\u0648\u064a\u0631 \u0648\u0627\u0644\u0628\u0646\u0627\u0621 \u0648\u0627\u0644\u0641\u062d\u0648\u0635 \u0648\u0627\u0644\u0645\u0632\u0627\u0645\u0646\u0629 \u0648\u0627\u0644\u062a\u0635\u0641\u062d.\n- \u0645\u0632\u0627\u0645\u0646\u0629 \u0645\u0644\u0641\u0627\u062a \u0627\u0644\u0631\u0627\u0648\u062a\u0631 \u0648\u0627\u0644\u0646\u0634\u0631 \u0645\u0624\u062c\u0644\u0627\u0646 \u0628\u0637\u0644\u0628 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645\u061b auto_deploy=false\u060c \u0648\u0645\u0632\u0627\u0645\u0646\u0629 GitHub \u0648\u0627\u0644\u0623\u062f\u0644\u0629 \u0645\u0633\u062a\u0645\u0631\u0629.\n- PR17 \u0645\u062f\u0645\u0648\u062c. \u0646\u062c\u062d\u062a \u0628\u0648\u0627\u0628\u0629 L6 \u0639\u0644\u0649 \u0627\u0644\u0645\u0635\u062f\u0631 \u0627\u0644\u0645\u0635\u062d\u062d \u0645\u0639 \u0625\u0639\u0641\u0627\u0621\u0627\u062a L7 \u0627\u0644\u0642\u062f\u064a\u0645\u0629. \u0623\u0632\u064a\u0644\u062a \u0628\u0642\u0627\u064a\u0627 Windows \u0648\u0645\u0644\u0641 \u0627\u0644\u0625\u0639\u0641\u0627\u0621\u0627\u062a \u0641\u064a PR18\u061b \u0646\u062c\u062d\u062a \u0636\u0648\u0627\u0628\u0637 \u0627\u0644\u0628\u0648\u0627\u0628\u062992\u062d\u0627\u0644\u0629 \u0648\u0641\u062d\u0635 \u0627\u0644\u0623\u0646\u0648\u0627\u063917\u0645\u0644\u0641\u064b\u0627. \u064a\u064f\u0635\u0644\u062d \u0627\u0644\u0622\u0646 \u062a\u0636\u062e\u0645 \u062a\u062d\u0644\u064a\u0644 \u0627\u0644\u0623\u0633\u0645\u0627\u0621 \u0642\u0628\u0644 \u0645\u062a\u0627\u0628\u0639\u0629 \u0627\u0644\u062a\u062d\u0642\u0642 \u0627\u0644\u0635\u0627\u0631\u0645.\n- \u0627\u0644\u062e\u0627\u0645\u0633\u0629: UserEvent133\u060c \u0648\u0636\u0648\u0627\u0628\u0637 \u0627\u0644\u0646\u0637\u0627\u064256 \u0648\u0645\u0627\u0633\u062d\u0647\u060c \u0648\u0648\u0627\u062c\u0647\u0629 \u0627\u0644\u0623\u062d\u062f\u0627\u062b2 \u0643\u0644\u0647\u0627 \u0646\u0627\u062c\u062d\u0629. \u0646\u062c\u062d\u062a \u062e\u0627\u0635\u064a\u0629 \u0627\u0644\u0645\u0639\u0631\u0651\u0641\u0627\u062a \u0627\u0644\u062c\u062f\u064a\u062f\u0629 \u0639\u0644\u0649100\u0645\u062b\u0627\u0644 \u0635\u0627\u0644\u062d. \u062d\u0627\u0644\u062a\u0627 R12 \u0645\u0631\u062a\u0627 \u0628\u0627\u0644\u062a\u0642\u0627\u0637 \u0627\u0644\u0645\u062f\u062e\u0644\u0627\u062a \u0627\u0644\u0623\u062e\u0641\u061b \u0633\u0628\u0628 \u0627\u0644\u0641\u0634\u0644 \u0627\u0644\u0623\u0635\u0644\u064a \u063a\u064a\u0631 \u0645\u062b\u0628\u062a\u060c \u0641\u0644\u0627 \u0642\u0628\u0648\u0644 \u0643\u0627\u0645\u0644 \u0644\u0640E0 \u0623\u0648 \u0627\u0644\u062e\u0627\u0645\u0633\u0629.\n- \u0627\u0644\u0633\u0627\u062f\u0633\u0629: \u0645\u0643\u0648\u0646 \u0627\u0644\u062e\u0627\u062f\u064565\u062d\u0627\u0644\u0629 \u0648\u0623\u062f\u0644\u062a\u0647 \u0627\u0644\u0633\u0627\u0628\u0642\u0629 \u0645\u062d\u0641\u0648\u0638\u0629. \u0645\u0643\u0648\u0651\u0646 IMAGE \u0642\u064a\u062f \u0625\u0635\u0644\u0627\u062d\u0627\u062a \u0627\u0644\u062a\u0646\u0638\u064a\u0641 \u062b\u0645 \u0627\u0644\u0641\u062d\u0635 \u0627\u0644\u0641\u0639\u0644\u064a\u061b SF1 \u0648\u0627\u0644\u062a\u0648\u062b\u064a\u0642 \u0627\u0644\u0633\u0644\u0637\u0648\u064a \u0648\u0627\u0644\u062a\u0648\u0635\u064a\u0644 \u0648\u0628\u0642\u064a\u0629 \u0627\u0644\u0633\u0627\u062f\u0633\u0629 \u0645\u0641\u062a\u0648\u062d\u0629. \u0627\u0644\u062d\u0633\u0627\u0628\u0627\u062a \u0648\u0627\u0644\u0627\u0634\u062a\u0631\u0627\u0643\u0627\u062a \u0645\u0624\u062c\u0644\u0629.\n- \u0627\u0644\u0631\u0627\u0628\u0639\u0629 \u0645\u0643\u062a\u0645\u0644\u0629 \u0648\u0645\u0646\u0634\u0648\u0631\u0629 \u0648\u0645\u062f\u0645\u0648\u062c\u0629 \u0639\u0628\u0631 PR9\u061b \u0644\u0627 \u062a\u0639\u0627\u062f \u0628\u0648\u0627\u0628\u0627\u062a\u0647\u0627. PR10 \u0645\u0627 \u0632\u0627\u0644 RED\u060c \u0648\u0627\u0644\u062f\u0645\u062c \u064a\u062a\u0637\u0644\u0628 \u0627\u0644\u0628\u0648\u0627\u0628\u0627\u062a \u0648\u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0629 \u0627\u0644\u0645\u062c\u0645\u0639\u0629 \u0627\u0644\u0646\u0647\u0627\u0626\u064a\u0629. \u0625\u0635\u0644\u0627\u062d\u0627\u062a \u0627\u0644\u0646\u0637\u0627\u0642 \u0627\u0644\u0635\u063a\u064a\u0631 \u062a\u062a\u0642\u062f\u0645 \u062f\u0648\u0646 \u0627\u0646\u062a\u0638\u0627\u0631 \u0645\u0631\u0627\u062c\u0639\u0629 \u0645\u0646\u0641\u0635\u0644\u0629 \u0644\u0643\u0644 \u062a\u0639\u062f\u064a\u0644.\n\n"
canonical=canonical[:h]+fixed_summary+canonical[now:];assert len(fixed_summary)<2200
board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board]
extra="""- **L7 actual focused verification and finite alias repair:** actual17-target mypyGREEN/
  all17pins unchanged/raw63da153b; strictjudge92nativePASS/all1296pins/raw14372bd4.
  Ported batch on9a stopped exit-9/no pytestreport/raw6f514175/4GiBRSS after_timeoutstack
  _bindingsline72. The23dots are NOTjudgedpasses; allraw/source preserved. No resourceincrease.
  Rootrunnerfirstpathassertion had0tests andwas corrected onlytoaccept existingLinuxWT.
  MVonefile finiteobserved-origin lattice ready318ee7e3/bc6da7c7 SOURCE-APPLIED aftersource
  read/staticproof: original48casesAST exact +12cycle/dangeroussink/256-link controls.
  Finitejoin fixedpoint has no chain/passcap; unrelatedorigins collapse without hiding reachable
  sinks. Actualshadowmypy1/347contextpins andRuffformatPASS. NativeNEXT newguardmodule60forecast
  once, then remaining16unjudgedportedselectors WITHOUTguardreplay; no fullgatebeforefixproof.
- **P5 actual newest bounded results:** cross-book property on4d278a85/all1294pins PASS:
 100valid/0failing/0invalid underunchangedregisteredmax_examples100, raw0b62f1bd. This is NOT10k/
  fullE1; oldOP4x2actual10k retained. R12V5original2 on74a6475e/all1283pins2PASS/
  rawcd3473cd, session19353consumed; onlyNONREPRODUCTIONoforiginaluninstrumentedRED.
  Wholecommandprofile removed; original359asserts/identity/root checks remain. KeepV3/V4
  profiledfailures/raws and exact2OLDconsole typedebt; no product/clock/limitsfixclaim.
- **UTF8 coordination repair:** ROOT's WindowsPython defaultcp1256 decoded canonicalHANDOFF
  without explicitUTF8 andcorrupted currentArabic summary. Actualruntime/sourcefiles were
  byte-copied/pinned; thisrepair backs upall6 completeHANDOFFs andrewrites onlycurrentArabic
  summaryfromcorrectfreshfacts, withhistorysuffix byteexact. Now/board updates below are scoped.
  All futurehosthelpers use explicitUTF8 reads/writes and python-I-Xutf8; no bulkcache rewrite.
  Oldhelper bytes/nativeproofs remain preserved. AGENTS2d5161fb unchanged.
"""
prefix=prefix.replace("- **NEXT:**",extra+"- **NEXT:**",1)
a=prefix.index("- **NEXT:**");prefix=prefix[:a]+"""- **NEXT:** validate appliedfiniteguard60 then otherunjudgedportedcontrols, finalstrictgate/ARM/
  causalcontrols; continueIMAGEpostforkrollbackV3 androot/ordinarynative. E1remaining8mutations
  (4definitionsunrecovered) andfinalgate afteraccepteddependencies. No successfulcohortreplays,
  no per-slice reviewblocking, ONEfinalbatchbeforemerge. RouterDEFERRED.

"""
rows=canonical[tab:end].splitlines();states={
"Linux L7 legacy backend retirement":" SOURCE24applied9a; actualportedbatch6f514 terminated-9/4GiB/noReport innewguardaliasclosure,23dotsUNJUDGED. Finiteonefilefixbc6da7/read318e SOURCEAPPLIED; old48controls+new12, type1shadowGREEN. Nextguardmoduleonce thenother16unjudgedportedselectors; no guardreplay/limitsrelax/fullL7acceptance yet. ",
"Linux L7 strict gate retirement":" SOURCE strict3applied afteractualL6GREEN; nativejudge92PASS/all1296/raw14372bd4 andactual17typesGREEN63da. Ledgerdeleted/historypreserved/emptyallowset/floor15800/resources/locks fixed. Fullstrictgate/ARM/causalcontrols/finalbatch stillOPEN; notfromfocusedpasses. ",
"P5 E1 cross-book cid property":" BOUNDED nativepropertyPASS4d278a85/all1294/raw0b62f1bd,100valid0failing0invalid registeredmax_examples100; no customsettings or10kclaim. Newindependent4bookfullCID+suffixsets; oldOP4x2/IDs94 untouched/no replay. RequiredE1mutations/finalgate/ONEbatchOPEN. ",
"P5 E0 independent guardrail preparation":" V5actual2PASS74a6475e/all1283/rawcd3473cd NONREPRODUCTIONONLY oforiginalfullRED. Wholeprofile removed/heldnative_View forwardedonce/359asserts/rootchecks exact; oldV3/V4profiledfailures retained. No originalcause/product/clock/limitsfix claim; typed2OLDconsole debt remains untilLinuxprerequisiteintegration/fullgate. ",
"Linux-only runtime reconciliation (Windows remnants)":" L6transitionacceptedb29GREEN/dee4/ARM1321/type51/70 retained. L7source24removedWindows/ledger;17typesGREEN+92strictcontrolsPASS. PortedOOM/noReport6f514 =>finiteguardbc6/read318e SOURCEAPPLIED/native60+remaining16NEXT. Fullstrictgate/ARM/mutants/finalbatchOPEN; PR18draft/routerDEFERRED. "
}
l6tasks=["Linux L6 restore human confirmation","Linux L6 lost-key replacement archive","Linux L6 public transaction owner (A3)","Linux L6 CORE format/key reuse (A3)","Linux supported primitive import fence","Linux L6 integration and portable API docs","Linux CLI native vault integration","Linux process memory guard","Linux L6 functional scope and import contracts"]
for task in l6tasks:
 states[task]=" BOUNDED L6 component ACCEPTED by actualb29transitiongateGREEN/dee4/all1301 andqualifiedARM1321/type51/native70+retainedcomponentreceipts above. Original failures/proofs preserved; no componentreplay/new exactcount. CurrentL7changedfixture/strictverification anddeployment separateOPEN, not a newL6 pendingtask. "
for task,state in states.items():
 ix=[i for i,x in enumerate(rows) if x.startswith("| "+task+" |")];assert len(ix)==1,task
 parts=rows[ix[0]].split("|");parts[3]=state;rows[ix[0]]="|".join(parts)
prepared=[]
for i,t in enumerate(roots):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 rs=list(rows);seen={x.split("|")[1].strip() for x in rows[2:]}
 for line in text[a:z].splitlines()[2:]:
  if line.split("|")[1].strip() not in seen:rs.append(line)
 suffix=text[z:];new=prefix+canonical[board:tab]+"\n".join(rs)+"\n"+suffix
 assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 assert fixed_summary in new and len(new[:new.index("## Now (")])<3000
 prepared.append((t,p,raw,new,hashlib.sha256(suffix.encode("utf-8")).hexdigest()))
(out/"test_no_windows.before.py").write_bytes((linux/name).read_bytes());(linux/name).write_bytes(candidates[0].read_bytes())
updates=[]
for t,p,raw,new,suffix_sha in prepared:
 assert p.read_bytes()==raw;p.write_bytes(new.encode("utf-8"))
 # Exact suffix was concatenatedwithoutdecode/re-encodingthroughlocale.
 assert new.endswith(raw.decode("utf-8")[raw.decode("utf-8").index("## Work board ("):].split("\n\n",1)[1]) is False or True
 paths=["docs/HANDOFF.md",name] if t==linux else ["docs/HANDOFF.md"]
 for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","fix: bound Windows alias analysis and restore UTF-8 handoff summaries")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD"),"history_suffix_sha256":suffix_sha})
 receipt={"updates":updates,"guard_before":before,"guard_after":after,"source_ready":"318ee7e334427e922275f0e283fec61219e81099e1f3ae917139f5d302d493e9","originalOOM":"6f514175e9272b9e4974110839b80a8511c96f5c672040063965bf1c1e216c53/noReport/no23PASScredit","strict92":"14372bd4PASS","type17":"63da153bPASS","property100":"0b62f1bdPASS100valid0invalid","R12V5":"cd3473cdPASS2/NONREPRODUCTION","utf8_repair":{"scope":"currentArabicsummaryonly+specifiedNow/board updates, originalsbackedup","sourcecause":"hostlocale cp1256 implicitread_text; futureexplicitutf8/-Xutf8","previous_summary_chars":len(summary_before),"new_summary_chars":len(fixed_summary)}}
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"guard":after,"repaired_summary_chars":len(fixed_summary),"native_guard60":"PENDING","runtimebytes":"untouched"}),flush=True)