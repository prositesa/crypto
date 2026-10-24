from pathlib import Path
import hashlib
import json
import subprocess
import tomllib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';cache=root/'.cache/continuation-20261024'
new=['tests/invariants/fakes/__init__.py','tests/invariants/fakes/fake_guard.py','tests/integration/risk/test_guard_independence.py'];manifest='src/trader_safebox/data/MANIFEST.toml'
def git(where,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=where,text=True,encoding='utf-8').strip()
assert git(tree,'diff','--name-only')==manifest
assert set(git(tree,'ls-files','--others','--exclude-standard').splitlines())==set(new)
for row in tomllib.loads((tree/manifest).read_text(encoding='utf-8'))['file']:
    if row['kind'] in {'FILE','INVARIANT'}:assert hashlib.sha256((tree/row['path']).read_bytes()).hexdigest()==row['sha256'],row['path']
assert hashlib.sha256((cache/'h4-execution/acceptance/first972.json').read_bytes()).hexdigest()=='368bf296b76acc35cee4742a90d68f31b9fd1ec4e795e2251a29d1a8c0f3c196'
block='''
- 2026-10-24 11:48UTC, Codex01a16a93 / win-naji: GUARDFIX NATIVE174 GREEN; INDEP02 BASELINE DRAFT.
  Sourcef6a2364f/1272files native P4-GUARD-REPAIRED-NATIVE:174PASS/0FAIL/0SKIP,
  logcfbff546c61a4122a020ec1619d67b80fb34be2b098cf3fecb560c9df0ed5b99; allsourcepins
  unchanged, frozen75f67054exact. Original23assertionFAIL10PASS preservede88c2c8c, no replay.
  Adopt namedFakeGuard3claimedpaths after actualclaimsync and rootfullsource read; SI1-only
  ownedpublications(no corearithmeticimports/callbacks), legitimateLIVE HUMAN.005small/.001large
  worlds, explicitdocumented.10ladder, unchanged otherhardlimits/Kelly. Newfixture-static3PASS
  ruff/format/strictmypy;2newmanifestrows only(initFILE/helperINVARIANT). Firstnative10cases
  pending; baseline identities/rawmappings mustactuallypassbeforemutantrelease. No forged
  approval/no verifierbypass. Planned actual2target entry-core human-ceiling omission changes
  evaluatorsizing+entryverifier, sameownedFakeGuard unchanged; literalINDEP02stillOPEN.
  first972368bf296 accepted:16newMVpayloads/13originalobligations; raw14strict+2INFRAstatus
  preserved, exactvalidcall/rootqualification andscopeactualimportproofb0979bb3, no own20extra.
  KR0-18-CEF terminal18strict/fullrestore; peer/rawqualification pending before990claim;
  twoexactKR1supersessions301da577 zero extra. CEF-proofscope stillbounded, KR12impactreview due.
  All6duplicatePR5/6/7/8/11/12 CLOSEDasSUPERSEDED intoPR9; oldbranches/evidence retained.
  PR11/12completeheads preservedbyordinarydocsonlymergesc3bf4e5d/f1645860, no productchange.
  PR4externallyMERGED270653e7; openPRs9and10only. No phaseacceptance inferredfromPRstate.
  KR1213thpathrisk_stateCLAIMED659f2a57/a779dbbd: typeddual unit/referenceflow, preserving
  worstreferencebooking andp_lastNAVpurpose. Syncpending/livewatcherlock firstretry; never
  deleteactivelock. Author continues other12paths andrepairs4APIr1findings4026c67b.
  NEXT actualFakeGuardbaseline+literal2targetproof, KR12 source/focusednative/14mutations/
  independentreview/affectedoldproofimpact, thenH4gate/finalVtwice/ARM/thorough/report/publicexit.
  Userautoverifiedmergeauthorized; GitHubsettingactualfalse(accountprivateplanrestriction),
  assistantwillperformverifiedmergewithoutanotherquestion. No router/LIVE deployment.
'''
arabic='\n- 2026-10-24: المرحلة الرابعة غير مقفلة: إصلاح الحارس نجح في174اختبار Linux؛ جارٍ ربطKR12 واختبار استقلال الحارس، ثم بوابات الإغلاق. الطلبات المفتوحة الآنPR9 وPR10 فقط؛ الطلبات المكررة أغلقت مع حفظ تاريخها.\n'
message=cache/'fake-guard-draft-commit.txt';message.write_text('test: add independent guard fixture and native approval boundary controls\n',encoding='utf-8')
records=[]
for current,branch in [(tree,'codex/phase4-integration'),(root,'claude/project-status-remaining-dd262f')]:
    assert git(current,'branch','--show-current')==branch and not git(current,'diff','--cached','--name-only')
    if current==root:assert not git(current,'status','--porcelain=v1')
    p=current/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
    assert 'GUARDFIX NATIVE174 GREEN; INDEP02 BASELINE DRAFT' not in text
    text=text.replace(marker,marker+block,1)
    a=next(l for l in text.splitlines() if '(Arabic summary for the user)' in l)+'\n'
    text=text.replace(a,a+arabic,1)
    old=next(l for l in text.splitlines() if l.startswith('| P4 H4 final mutation campaign |'))
    text=text.replace(old,'| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | first972 CLOSED bounded proofs. KR018terminalreviewpending/2KR1superseded0. SI1repair174nativeGREEN; namedINDEP02fixturefirstbaseline/truecoremutantpending. KR12implementation+14originalmutations, H4/finalV OPEN. |',1)
    p.write_text(text,encoding='utf-8',newline='\n')
    names=([*new,manifest] if current==tree else [])+['docs/HANDOFF.md']
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*names],cwd=current,check=True)
    assert set(git(current,'diff','--cached','--name-only').splitlines())==set(names)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=current,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=current,check=True)
    records.append({'branch':branch,'head':git(current,'rev-parse','HEAD')})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');text=memory.read_text(encoding='utf-8')
memory.write_text(text+'\n2026-10-24 CURRENT sourcef6a2364 guardrepair174nativePASS/cfbff546/full1272pinsunchanged,\nfrozen75fexact/original121ASTretained. Actualoriginal23assertFAIL10PASS/e88c2c8cpreserved.\nfirst972368bf296 adds16MVpayloads13originals,2exactsemanticINFRAstatuspreserved,scopeactualimportb097.\nKR0-18terminal18strict/fullrestorepeerpending,2KR1supersession301da5770extra. DoNOTclaim990yet.\nPR4externallyMERGED270653e7; duplicatePR5/6/7/8/11/12CLOSEDasSUPERSEDED intoPR9, allheads/history\npreserved,11/12HANDOFFtailsmergedc3bf/f164docs-only. Open9/10only; phaseacceptanceFALSE.\nNamedFakeGuard3sourcepaths adoptedreviewdraft/rootread/static3GREEN; native10baselineandliteral\nINDEP02twoactualproducerfileomissionstillOPEN. No raw-outputsimulation-only closure.\nKR12implementationauthorhandoff_audit; 13thpathrisk_stateCLAIM659f2/a779nativeflowtypeddualpurpose.\nNo p_last referenceRoverride: Rworstbookedonce; NAVunitflowp_last; aggregateR-E vsstoredtripR-E\nexplicitlydistinct. Originalsameflowdefault/bytes unchangedrequired.4APIr1gaps4026c67bbeingfixed.\nActualAllowauto-mergePATCH/readbackfalse twice,protect/rules403privateplanupgrade; userauthorized\nagentverifiedmergewithoutnewpermissionapplies. No router/LIVE. NEXTINDEP02/KR12/finalgates.\n',encoding='utf-8',newline='\n')
(cache/'phase4-fake-draft-checkpoints.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
