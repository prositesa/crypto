from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'e0-terminal-and-handoff-delivery'
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
assert not out.exists();out.mkdir()
r=json.loads((base/'linux-archives/P5-E0-INTEGRATED/gate-P5-E0-FINAL-result.json').read_text(encoding='utf-8'))
assert r=={'head':'1b1de34cb33b1271c7e53dedfa0841cb99e93599','exit':1,'source_unchanged':True,'log_sha256':'4b1b5beb8665bd748db0706a53621b299233591b72ad343fcbadf49c6d0ab6a1'}
receipts=[]
for tree in (root/'.claude/worktrees/codex-p5-e0-guardrails',root):
    beforehead=git(tree,'rev-parse','HEAD');assert not git(tree,'diff','--cached','--name-only')
    p=tree/'docs/HANDOFF.md';raw=p.read_bytes();text=raw.decode('utf-8')
    (out/(tree.name+'.HANDOFF.before.md')).write_bytes(raw)
    a=text.index('- **PR14 E0 original full gate53913 continues.**');b=text.index('- **PR13 / Phase6 active:**',a)
    text=text[:a]+'''- **PR14 E0 original full gate is terminal RED.** Source1b1de34c/all1283pins unchanged,
  raw4b1b5beb; A33673PASS/7FAIL, B33674PASS/6FAIL, each3knowncollect/115knownskip.
  TwoNEW unique R12 failures (3leg findings) OPEN: PAPER publicgraph A+B and explicitbook
  every-position A. Real traces show REJECTED CALC_FAILURE/LIQUIDITY_UNKNOWN and missing
  account after a native result; exact underlying cause not yet proved. handoff_audit owns
  read-only diagnosis. No merge, restart, broad retry or product-limit change.
  Focused guardrail/mutation success remains retained; full E0 task acceptance stays OPEN.
'''+text[b:]
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| P5 E0 independent guardrail preparation |'):
            parts=line.split('|');parts[3]=' TERMINAL RED original53913/source1b1de34c/all1283pins unchanged/raw4b1b5beb. A33673P/7F,B33674P/6F;2NEWuniqueR12 failures/3leg findings; handoff_audit actual-trace diagnosis OPEN. Focused29/fivecausalmutants/restored8/peer retained. No merge/restart/replay or fullE0 acceptance. ';lines[i]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    if tree==root:
        at=text.index('دليل الإغلاق:');text=text[:at]+'- 2026-10-25، بوابةPR14 انتهت RED بإخفاقين جديدين متميزين قيد التشخيص. الوكلاء الثلاثة بُلّغوا بقاعدة الاستلام والتسليم؛ حجز تشخيصPR10 وأنواعUserEvent أُطلق بعدsync68147 الناجح. لا دمج للطلبين الأحمرين.\n\n'+text[at:]
    assert p.read_bytes()==raw;p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record terminal E0 failures and current diagnostic ownership'],cwd=tree,check=True)
    branch=git(tree,'branch','--show-current');head=git(tree,'rev-parse','HEAD')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    receipts.append({'branch':branch,'before':beforehead,'head':head,'HANDOFF_sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(out/'receipt.json').write_text(json.dumps({'E0_terminal':r,'updates':receipts,'programming_rule_delivery':'PR16main0d8f68d6+ordinarymerge4branches+3agentmessages; no other active CRYPTO app thread found','source_release':'sync68147 EXIT0 up20/conflicts0','native_replays':0},indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipts),flush=True)
