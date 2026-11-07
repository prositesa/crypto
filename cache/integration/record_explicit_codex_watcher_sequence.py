from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
answers=ROOT/'docs/spec/readme-answers.md'; before=answers.read_bytes(); text=before.decode('utf-8')
heading='## 2026-11-07 — Live coordination: each assistant watches for messages addressed to it'
assert text.count(heading)==1
addition='\nCodex startup clarification (user, 2026-11-07): run `C:/Python314/python.exe -I _wf/codex-01a187fc/watch_inbox.py --once`, read every existing addressed request and act or answer in HANDOFF before `--ack`. Do not use `--seed` to mark old requests read. While working, use `--once` between steps and at least every two minutes, or background `--loop 90`; handle a new request in the next step before acknowledging it. Replies start `ANSWER <date time> TO CLAUDE:`. Exact-head merge ACKs follow actual TRAIN6C GREEN plus the current router source receipt; E17 and staged-MV21 signatures are answered when their actual files arrive. This is ongoing coordination, not permission to waive gates or to claim a phase complete.\n'
start=text.index(heading); end=text.find('\n## ',start+len(heading)); end=len(text) if end<0 else end
assert addition.strip() not in text
text=text[:end].rstrip()+'\n'+addition+text[end:]
handoff=ROOT/'docs/HANDOFF.md'; hb=handoff.read_bytes(); ht=hb.decode('utf-8')
body='EXPLICIT USER WATCHER SEQUENCE RECORDED: Root ran --once first, read all26 old addressed lines and answered in pushed HANDOFF before --ack; --seed never used. Actual --loop90 sessions plus --once at meaningful steps keep active work synchronized. Latest constructor/staged-registry/PAPER ownership answers received and answered, exact15 merge heads prequalified but no ACK while actual full/native terminal receipts pending. Actual E17/MV21 signature files still awaited; do not invent API bytes. Readme-answers existing live-coordination section now records the explicit CLI/ack/no-seed instruction. Current policy rules4-14 read; isolated source fixes carry subsequent same-error lessons. Next exact Root step is actual signature response or terminal TRAIN6C/router receipt qualification immediately on arrival, while P6/UID/E11 own disjoint active source. No phase5/6 closure/deploy/LIVE/power claim.'
label='ROOT live inbox answer'; lines=ht.splitlines()
ns=[i for i,s in enumerate(lines) if s.startswith('- **'+label+' CURRENT:')]; rs=[i for i,s in enumerate(lines) if s.startswith('| ROOT live inbox / E17 producer ABI |')]
assert len(ns)==len(rs)==1
lines[ns[0]]='- **'+label+' CURRENT:** '+body
lines[rs[0]]='| ROOT live inbox / E17 producer ABI | Root01a187fc / UID / Claude85437152 / win-naji | '+body+' |'
ht='\n'.join(lines)+'\n'
assert answers.read_bytes()==before and handoff.read_bytes()==hb
answers.write_text(text,encoding='utf-8',newline='\n'); handoff.write_text(ht,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/spec/readme-answers.md','docs/HANDOFF.md'],['git','commit','-m','docs: record explicit inbox read answer acknowledge sequence'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print(head)
