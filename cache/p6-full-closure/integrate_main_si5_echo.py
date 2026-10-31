import hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO')
WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
E=ROOT/'.cache/p6-full-closure/si5-auth-echo-remedy-20261031'
def git(*a):return subprocess.check_output(['git',*a],cwd=WT)
def run(*a):subprocess.run(['git',*a],cwd=WT,check=True)
before=git('rev-parse','HEAD').decode().strip()
assert before=='3fb2456a12eaddf0752cb6fdabe02fb7a9d26f07'
main=git('rev-parse','origin/main').decode().strip()
assert main=='e7cd780571b82378c2933cb2051af2b279cc26b3'
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
ready=json.loads((E/'READY.json').read_text(encoding='utf-8'))
for name,pin in ready['source_pins'].items():assert hashlib.sha256((WT/name).read_bytes()).hexdigest()==pin,name
changed=git('diff','--name-only',before,'--').decode().splitlines()
assert set(changed)=={'docs/HANDOFF.md','src/trader/admin/api/api.py','src/trader/store/audit_db.py','src/trader/sys/service/admin_wiring.py','tests/unit/service/test_admin_api.py','tests/unit/service/test_admin_wiring.py'},changed
text=git('show',f'{main}:docs/HANDOFF.md').decode('utf-8')
old=next(x for x in text.splitlines() if x.startswith('| P5 SI5 session authentication echo boundary |'))
new='| P5 SI5 session authentication echo boundary | ROOT01a187fc / win-naji; codex/si5-session-secret-echo | Actual syntheticTLS causal40FAIL preserved, remedy440PASS0other on3fb/2022/ZIP0d903/raw3119, source and bounded-native review266c CLOSED0. Ordinary currentmain e7cd/Audit76 integration changes only five audit files plus coordination; both SI5 product/test pins exact. NEXT qualify new package/architecture inputs, actual nativeARM plus full x86 gate/SIZE/manualflags/finalreview/ownPR/verifiedmerge. No actual credentials/venue/LIVE/wholephase acceptance. |'
text=text.replace(old,new)
(WT/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'))
run('add','docs/HANDOFF.md');run('diff','--cached','--check');run('commit','-m','merge(main): qualify audit dependency for SI5 echo repair')
head=git('rev-parse','HEAD').decode().strip()
(E/'main-integration.json').write_text(json.dumps({'before':before,'main':main,'head':head,'si5_pins_held':ready['source_pins'],'changed_package_inputs':changed,'native_ARM_executed':False,'full_gate_executed':False,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
run('push','origin','HEAD:codex/si5-session-secret-echo')
print(json.dumps({'head':head,'SI5_two_pins_held':True,'package_inputs_need_qualification':True}))
