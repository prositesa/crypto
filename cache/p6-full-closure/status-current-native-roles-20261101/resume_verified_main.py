import hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/wf_9d669769-6a3-9'
O=pathlib.Path(__file__).parent/'current-main84-integration'
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
before=git(W,'rev-parse','HEAD'); incoming=git(W,'rev-parse','MERGE_HEAD')
p=W/'src/trader/sys/service/app.py';s=p.read_text(encoding='utf-8')
changes=[('<<<<<<< HEAD\nfrom trader.sys.service.brain import BrainFactory, BrainService, bind_market, production_brain\n=======\nfrom trader.sys.service.admin_composition import AdminServerFactory\n>>>>>>> main','from trader.sys.service.admin_composition import AdminServerFactory\nfrom trader.sys.service.brain import BrainFactory, BrainService, bind_market, production_brain'),('<<<<<<< HEAD\n        brain_factory=production_brain,\n=======\n        server_factory=AdminServerFactory(store),\n>>>>>>> main','        brain_factory=production_brain,\n        server_factory=AdminServerFactory(store),')]
for a,b in changes:assert s.count(a)==1;s=s.replace(a,b)
assert '<<<<<<<' not in s;p.write_bytes(s.encode('utf-8'))
text=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 actual current-main integration CURRENT'):
        lines[i]='- **P6 actual current-main integration CURRENT (ROOT01a187fc / win-naji):** Actualmain84union/factory81+SI5echo77+fills82+journal84; app.py conflict preserved then combined SAMEproduction_brain and SAMEAdminServerFactory(store)/sharedclockstore, no permission/default redesign. Prior430/native73ab/SAMEactual8a232 remain own inputs, no blankettransfer. NEXTexactchangedinput/static/affected app+admin+brain+echo+architecture qualification/SAMEreview; full6factory/P0/SIZE/gates/releaseOPEN.'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('P6actualboundednativequeryQUALIFIED73ab/SAMEactualreview8a232closed/source+ownedcleanupheld/targetfactoryOPEN','P6actualboundednativequeryQUALIFIED73ab/SAME8a232; actualmain84integration/affectedqualificationNEXT/targetfactoryOPEN')
new='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(new.encode('utf-8'))
    git(root,'add','docs/HANDOFF.md',*(['src/trader/sys/service/app.py'] if root==W else []))
    git(root,'commit','-m','merge: preserve brain and admin factories on actual main84 inputs' if root==W else 'docs: record Phase6 actual main84 factory convergence')
head=git(W,'rev-parse','HEAD')
proof={'before':before,'incoming_main':incoming,'head':head,'actual_native_source':'3ab9010c517d5be1c150672814099ff463e48411','native_transfer_claim':False,'same_actual_review_sha256':'8a232452afb751e6e606e43ae361e4189617cd26ccfa5f5de00f4bd7dec946da','delta':git(W,'diff','--name-status',before,head),'raw':git(W,'diff','--raw',before,head),'app_conflicts':'Both existing imports and both actual factory fields retained; stage1/2/3 preserved','affected_qualification_unrun':True,'phase_closed':False}
(O/'INTEGRATED-CURRENT-INPUTS.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
