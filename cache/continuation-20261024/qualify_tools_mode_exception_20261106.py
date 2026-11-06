from pathlib import Path
import subprocess,json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';E=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/current-main-integration-20261106/tools-remedy'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def c(*args):return subprocess.check_output(args,cwd=W,encoding='utf-8').strip()
p=W/'deploy/router/supervisor_image.py';b=E/'before/deploy/router/supervisor_image.py';old=p.read_bytes();assert b.read_bytes() in [old,old.replace(b'# ruff: noqa: EXE001 -- Source snapshots are 0644; Docker COPY makes trader-release 0755.\n',b'')];p.write_bytes(b.read_bytes())
doc=W/'docs/HANDOFF.md';raw=doc.read_bytes();lines=raw.decode('utf-8').splitlines();note=(' Root preciseadditional configlease pyproject.toml ONEper-file EXE001 exception for dualuseIMAGEsource. Firsthoststaticstopped unused-noqa/RUF100 becauseWindowsdoesnotapplyUnixexecutablebitcheck; rawretained, no native/commit/readiness fallthrough. Attemptedsourceheader exception removed andsupervisor_image.py restoredBYTEEXACT1f5. ActualDockerCOPYtarget0755 andtest snapshotFILE_MODE0644 areexistingcontract, not productiondefect. ExistingstrictEXE rulesremainelsewhere; noRUF100ignore, runnerpermissionchanges or productionpinchanges. Fourtestrepairs preservedWIP; configurationeditnextafterthisclaim. ToolsremainRED/pendingLinuxrecheck; dependentnativehasNOTstarted.')
for prefix in ['- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT','| P6 integrated high-priority fixture regressions |']:
 i=next(i for i,x in enumerate(lines) if x.startswith(prefix));lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)');lines.insert(i+2,'- ROOT أُعيد ملف الصورة إلى بايتاته الأصلية؛ اختلاف صلاحية نسخة المصدر عن ملف Docker التنفيذي يعالج باستثناء تنسيقي محدد في الإعدادات. تصحيحات الأنواع والتنسيق محفوظة، والأدوات الحمراء لم تُرفع إلى نجاح.')
assert doc.read_bytes()==raw;doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'));c('git','diff','--check')
paths=['tests/unit/service/test_brain_context_startup_recovery.py','tests/safebox/attestd/test_server_output.py','tests/unit/brain/test_record_v2.py','tests/safebox/attestd/test_backend_profile_held.py'];subprocess.run(['git','add','docs/HANDOFF.md',*paths],cwd=W,check=True);subprocess.run(['git','commit','-m','test: retain exact current source typing and format repairs'],cwd=W,check=True);subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
head=c('git','rev-parse','HEAD');assert c('git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
p=W/'pyproject.toml';old=p.read_bytes();(E/'before/pyproject.toml').write_bytes(old);s=old.decode('utf-8');needle='[tool.ruff.lint.per-file-ignores]\n';assert s.count(needle)==1
addition=('# IMAGE source is copied 0644 as a library and 0755 as the ForceCommand launcher.\n'
          '# Governed test snapshots normalize source modes to 0644; Docker verifies final modes.\n'
          '"deploy/router/supervisor_image.py" = ["EXE001"]\n')
s=s.replace(needle,needle+addition);assert p.read_bytes()==old;p.write_bytes(s.encode('utf-8'))
py=str(R/'.venv/Scripts/python.exe');targets=['deploy/router/supervisor_image.py',*paths]
for name,argv in [('ruff-cfg',[py,'-I','-B','-m','ruff','check',*targets]),('format-cfg',[py,'-I','-B','-m','ruff','format','--check',*targets]),('mypy-cfg',[py,'-I','-B','-m','mypy','--follow-imports=silent','--cache-dir',str(E/'mypy-cache'),*targets])]:
 r=subprocess.run(argv,cwd=W,encoding='utf-8',text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE);(E/(name+'.stdout')).write_text(r.stdout,encoding='utf-8');(E/(name+'.stderr')).write_text(r.stderr,encoding='utf-8');print(name,r.returncode,r.stdout[-1800:],flush=True);r.check_returncode()
(E/'CONFIG_SCOPE.json').write_text(json.dumps({'claim':head,'config_before':hashlib.sha256(old).hexdigest(),'config_after':sha(p),'image_source_byteexact':sha(W/'deploy/router/supervisor_image.py'),'exception':'EXE001 only at dual-use IMAGE source; no blanket or unused-noqa ignore','host_checks':'Ruff/format/mypy5GREEN','linux_tools_pending':True},indent=2)+'\n',encoding='utf-8')
print('NARROW_TOOLS_SOURCE_READY',flush=True)
