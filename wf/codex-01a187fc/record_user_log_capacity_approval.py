from pathlib import Path
import datetime
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/u0-9d92eeda'
decision = {'decision': 'SI9-LOG-CAPACITY-20261110', 'utc': datetime.datetime.now(datetime.UTC).isoformat(), 'user_answer': 'نعم، احفظ النسخة وارفع السعة', 'scope': 'Only preserve current router memory log in local NVMe snapshot then increase existing memory action capacity1000→4096. User executes commands one by one. Verify nonempty snapshot BEFORE resize and unchanged rules/stop-on-full=no after. No automatic shrink/clear. Supersedes KIT no-log-setting-change phrase only for this capacity step.', 'not_a_role_ACK': True, 'actual_execution': 'FIRST_COLLISION_COUNT_SENT_OUTPUT_PENDING'}
p = base / 'LOG_CAPACITY_USER_APPROVAL.json'
assert not p.exists()
p.write_text(json.dumps(decision, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')
readme = root / 'docs/spec/readme-answers.md'
raw = readme.read_bytes()
s = raw.decode('utf-8').replace('\r\n','\n')
assert 'SI9-LOG-CAPACITY-20261110' not in s
s += '\n\n## 2026-11-10 — SI9 log capacity after local preservation\n\nSI9-LOG-CAPACITY-20261110: المستخدم وافق: «نعم، احفظ النسخة وارفع السعة». النطاق المحدد: حفظ نسخة من سجل الراوتر الحالي على NVMe دون إرسال محتواه للمساعد، والتحقق من وجودها وحجمها غير الصفري، ثم رفع سعة إجراء memory الموجود من١٠٠٠ إلى٤٠٩٦ سطرًا والتحقق. ينفّذ المستخدم الأوامر واحدًا واحدًا. يتجاوز هذا فقط عبارة No log setting is changed في بروتوكول SI9، ولا يغيّر موضوعات السجل أو وجهاته أو حد٤٠٩٦ أو صلاحيات التشغيل والنشر. لا تصغير أو مسح تلقائي للسجل، ولا موافقة Root على الأدوار أو نقل الحزمة ضمن هذا القرار.\n'
assert readme.read_bytes()==raw
readme.write_text(s,encoding='utf-8',newline='\n')
hf = root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: USERAPPROVED SI9-LOG-CAPACITY-20261110: preservecurrentmemorylog locallyonNVMe BEFOREsingleexistingmemory capacity1000→4096, verify snapshotnonempty/actual4096/rulesunchanged/noStopOnFull. Scopeonlythisstep supersedesKIT No log setting is changed; floor4096held/noauto shrink/clear. Useroneatatime commandcollisioncountSENT/resultpending; no backup/resize claimed yet. ActualroleACK/transport/window stillNOTauthorizedbythisdecision.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
s=s.replace('log1000<4096HOLD/useramendmentPENDING.','log1000<4096HOLD/useramendmentAPPROVED SI9-LOG-CAPACITY-20261110/actualpreserve+resizepending.',1)
assert hf.read_bytes()==raw
hf.write_text(s,encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md','docs/spec/readme-answers.md'],['commit','-m','Record authorized log preservation and capacity increase'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
