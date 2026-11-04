import hashlib,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/project-status-remaining-dd262f'
assert hashlib.sha256((B/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest()=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert not git(W,'status','--porcelain')
assert git(W,'rev-parse','HEAD')=='8c6bb70d3732f03f01268e4e22d60119fc4fca6d'
git(W,'switch','-c','codex/p5-native-risk-reads','codex/p5-e17-risk-state-read')
h=B/'docs/HANDOFF.md';s=h.read_text(encoding='utf-8')
entry='- **P5 E17 actual native risk read source CLAIM (ROOT01a187fc / win-naji):** Newcodex/p5-native-risk-reads/reusedclean codecWT/8c6refpreserved. Lease risk_publication.py boundedread-onlyhead observer +NEWnative_risk_reads.py/test_native_risk_reads.py; actualDurableRiskPublication+ExecutionStoreRuntime SAMEoriginalwriter/nativepublishedstates/registeredremainingwait. EffectiveP5a370E17/AM5; nofakeproducer/newlimits/workinglimitrebuild/dispatch/grants/newkeys/otherfiles. NEXT source+meaningfulrealStore tests/static/native/CORE400/SAMEreview/gates; actualservicebinding/fullphaseOPEN.\n\n'
marker='## Now (current entries only; 2026-11-04)\n\n';assert s.count(marker)==1;s=s.replace(marker,marker+entry)
i=s.index('| Phase 5 full closure |');s=s[:i]+'| P5 E17 actual native risk read source | ROOT01a187fc / win-naji; codex/p5-native-risk-reads | CLAIM actualdurablepublication/sharednativewriter/boundedreadonlyhead/nativeRiskState projection; no newlimits/grants. Source/native/review/gates/servicebindingOPEN. |\n'+s[i:]
for root in (B,W):
    (root/'docs/HANDOFF.md').write_bytes(s.encode('utf-8'));git(root,'add','docs/HANDOFF.md');git(root,'commit','-m','docs: claim actual Store owned native risk read source')
print('Claim committed on main and disjoint source branch before implementation.')
