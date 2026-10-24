from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git('diff','--cached','--name-only')
assert set(git('diff','--name-only').splitlines())<={'docs/spec/readme-answers.md'},'unexpected concurrent owned file changes'
text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: CURRENT PR9 integrateda70bb5ec, phase4 stillOPEN.
  Native KR12source0691:84PASS/all1260exact/fd8faa10; nativeR12source7098:13PASS/all1275
  exact/87d53260. Root merged exact reviewed13 KR12paths intoPR9, preservedguard/FakeGuard/
  frozen/R12blobs and complete originalbranch history; no mainmerge. Finalarchive
  linux-archives/P4-INTEGRATED-A70:1278files, manifested41db422a5a99fd292e275d59a6a11b4f5529dfa026e2277ca574fdff1837ba,
  ZIP7b925bd0cd411d7b7bf248645eecfa1ff4ec245255c0301d44947d96cebd6191.
  KR12-14-0691 terminal14KILLED_CANDIDATE,13freshbaselinegroups/fullsource/private restored,
  log80214ce1f77f8a32c460484cbfb78e6dc585f0e46573936d089e2d6bac5b5d17; independent
  actual-cause review pending, no1005credityet. first99167e66c4 remainsbounded oldsource.
  Final nativegateP4-H4-V1 running onimmutableA70; exactprocess/log/result underthatarchive.
  PublicCHECK single current-source runreleased sealedplan76d98560; no limitsrepeat, no
  fakeclock/exit3/weight. Original59acEXIT4 and differentdiagnostic retained. No router/LIVE.
  Rootclaims docs/evidence/phase-4/report.md inPR9; authorcache-onlydraft pendingadoptionafter
  thissync. NEXT raw14review/impact, publicresult, gateV1/V2samearchive, ARM/thorough/scope/
  finalreport, then authorizedverifiedagentmerge. No repeatedpassedwork withoutsourcecause.
'''
assert 'CURRENT PR9 integrateda70bb5ec' not in text;text=text.replace(marker,marker+block,1)
old=next(l for l in text.splitlines() if l.startswith('| P4 H4 final mutation campaign |'))
new='| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | Integrateda70bb5ec: KR12native84GREEN; R12native13GREEN; newKR1214terminalpeerpending. first991bounded. V1running; currentpublic/impact/V2/ARM/thorough/scope/report OPEN. |'
text=text.replace(old,new+'\n| P4 final phase report | win-naji; Codex01a16a93 ROOT; PR9 | CLAIMED docs/evidence/phase-4/report.md; current source/evidence update aftersync, no acceptance before actual exits. |',1)
p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','docs/HANDOFF.md','-m','docs: point canonical coordination at integrated phase4 verification'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=memory.read_text(encoding='utf-8')
memory.write_text(old+'\n2026-10-24 CURRENTPR9a70bb5ec integratesKR12source0691(13pinsr5) withR12repair7098.\nNativeKR1284PASS/fd8faa10/full1260; R12native13PASS/87d53260/full1275. Pureguard/FakeGuard\nunchanged. ImmutableA70archive1278, manifested41db42/ZIP7b925bd0. KR1214terminalallKILLED_CANDIDATE\n/fullrestore/log80214ce1 peeractualcausepending; doNOTclaim1005untilrootaccept. first99167e66c4\nretainedoldboundedsource, explicitAST/dependencyimpactpending. NativeV1officialgateinprogress\nunderlinux-archives/P4-INTEGRATED-A70 exactprocessfile. OnecurrentpublicCHECKreleasedplan76d98560,\nactualexit/weightpending. Original59ac4notattributed; no exit/clock/limitsrelaxation.\nRootreportclaimed; aftersyncadoptcacheproposalonlyaccuratefacts. FinalV2/ARM/thorough/scope/report\nstillOPEN, no mainmergeorphaseacceptance. Allpriorpassedproofsreusedunlessspecificsourceimpact.\n',encoding='utf-8',newline='\n')
print(git('rev-parse','HEAD'),flush=True)
