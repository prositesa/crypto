from pathlib import Path
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=ROOT/'.cache/p6-full-closure/p0-native-router-kit-20261031';KIT=HERE/'hardware-kit';KIT.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
proof=json.loads((HERE/'windows-metadata-repair-v3/IMAGE-BUILD-RESULT.json').read_text(encoding='utf-8'));image=Path(proof['output']);assert image.is_file() and sha(image)==proof['output_sha256'] and image.stat().st_size==152995840
setup='''# P0 TEST ONLY. HUMAN execution. Upload the exact image to nvme1 first.
# No bridge attachment, firewall, scheduler, existing container or key mount.
:if ([:len [/container/find where name="p0a"]] != 0) do={ :error "P0_NAME_COLLISION_p0a" }
:if ([:len [/container/find where name="p0b"]] != 0) do={ :error "P0_NAME_COLLISION_p0b" }
:if ([:len [/interface/find where name="veth-p0a"]] != 0) do={ :error "P0_IFACE_COLLISION_a" }
:if ([:len [/interface/find where name="veth-p0b"]] != 0) do={ :error "P0_IFACE_COLLISION_b" }
:if ([:len [/container/mounts/find where list="p0-aab47684"]] != 0) do={ :error "P0_MOUNT_COLLISION" }
:if ([:len [/file/find where name="nvme1/test/p0"]] != 0) do={ :error "P0_ROOT_ALREADY_EXISTS_PRESERVE_IT" }
:if ([:len [/file/find where name="nvme1/test/data/p0"]] != 0) do={ :error "P0_DATA_ALREADY_EXISTS_PRESERVE_IT" }
:local tar [/file/find where name="nvme1/trader-p0-0.1.0-arm64.tar"]
:if ([:len $tar] != 1) do={ :error "P0_UPLOAD_EXACT_IMAGE_FIRST" }
:if ([/file/get $tar size] != 152995840) do={ :error "P0_IMAGE_SIZE_REFUSED" }
/file/add name="nvme1/test/p0" type=directory
/file/add name="nvme1/test/data/p0" type=directory
/interface/veth/add name=veth-p0a address=172.31.9.2/24 gateway=172.31.9.1 comment="trader:P0:aab47684:a"
/interface/veth/add name=veth-p0b address=172.31.9.3/24 gateway=172.31.9.1 comment="trader:P0:aab47684:b"
/container/mounts/add list=p0-aab47684 src=nvme1/test/data/p0 dst=/run/p0
/container/add file=nvme1/trader-p0-0.1.0-arm64.tar interface=veth-p0a root-dir=nvme1/test/p0/a layer-dir=nvme1/test/p0/layers mountlists=p0-aab47684 name=p0a hostname=p0a user="0:0" cmd=server logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=134217728 memory-max=268435456
/container/add file=nvme1/trader-p0-0.1.0-arm64.tar interface=veth-p0b root-dir=nvme1/test/p0/b layer-dir=nvme1/test/p0/layers mountlists=p0-aab47684 name=p0b hostname=p0b user="1000:1000" cmd=client logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=134217728 memory-max=268435456
:put "P0_CREATED_NOT_STARTED: wait until both imports show stopped, then follow RUNBOOK.txt"
'''
start='''# HUMAN: both image imports must have completed. Start server once.
:local a [/container/find where name="p0a"]
:if ([:len $a] != 1) do={ :error "P0_SERVER_NOT_UNIQUE" }
/container/start $a
# Read the actual P0-LISTEN line. Do not infer readiness from a delay.
/log/print where message~"P0-LISTEN"
'''
client='''# HUMAN ONLY AFTER actual current p0a P0-LISTEN with the exact run/source below.
# run aab47684f6504a208dbec37e8c95d52d; source327ad53d98a7ddb7bdb6f2288e4b1e78c9576f3323ec34fd12309cf8b8141dc1
# Server has one60s total deadline. Do not run a stale/retried session.
:local b [/container/find where name="p0b"]
:if ([:len $b] != 1) do={ :error "P0_CLIENT_NOT_UNIQUE" }
/container/start $b
'''
cleanup='''# HUMAN rollback after verifying p0a/p0b have stopped. Evidence/data/image retained.
# A running container is deliberately not force-stopped by this script.
:local a [/container/find where name="p0a"]
:if ([:len $a] > 1) do={ :error "P0_SERVER_NOT_UNIQUE" }
:if ([:len $a] = 1) do={
  :local root [/container/get $a root-dir]
  :if (($root != "nvme1/test/p0/a") && ($root != "/nvme1/test/p0/a")) do={ :error "P0_FOREIGN_ROOT_a" }
  /container/remove $a
}
:local b [/container/find where name="p0b"]
:if ([:len $b] > 1) do={ :error "P0_CLIENT_NOT_UNIQUE" }
:if ([:len $b] = 1) do={
  :local root [/container/get $b root-dir]
  :if (($root != "nvme1/test/p0/b") && ($root != "/nvme1/test/p0/b")) do={ :error "P0_FOREIGN_ROOT_b" }
  /container/remove $b
}
# Container removal may be asynchronous; this precondition refuses early interface removal.
:if (([:len [/container/find where name="p0a"]] != 0) || ([:len [/container/find where name="p0b"]] != 0)) do={ :error "P0_WAIT_FOR_OWN_CONTAINER_REMOVAL_THEN_REPEAT" }
:if ([:len [/container/find where mountlists~"p0-aab47684"]] != 0) do={ :error "P0_MOUNT_STILL_REFERENCED" }
:local va [/interface/veth/find where name="veth-p0a"]
:if ([:len $va] = 1) do={
  :if ([/interface/veth/get $va comment] != "trader:P0:aab47684:a") do={ :error "P0_FOREIGN_INTERFACE_a" }
  /interface/veth/remove $va
}
:local vb [/interface/veth/find where name="veth-p0b"]
:if ([:len $vb] = 1) do={
  :if ([/interface/veth/get $vb comment] != "trader:P0:aab47684:b") do={ :error "P0_FOREIGN_INTERFACE_b" }
  /interface/veth/remove $vb
}
:local m [/container/mounts/find where list="p0-aab47684"]
:if ([:len $m] > 1) do={ :error "P0_MOUNT_NOT_UNIQUE" }
:if ([:len $m] = 1) do={
  :if (([/container/mounts/get $m src] != "nvme1/test/data/p0") || ([/container/mounts/get $m dst] != "/run/p0")) do={ :error "P0_FOREIGN_MOUNT" }
  /container/mounts/remove $m
}
:put "P0_OWN_CONFIG_REMOVED: shared receipts, root/layer directories and uploaded image retained"
'''
files={'01-setup.rsc':setup,'02-start-server.rsc':start,'03-start-client.rsc':client,'04-rollback-stopped.rsc':cleanup}
for name,body in files.items():
    assert '\x00' not in body and '\r' not in body
    # Static lexical balance only; this is not an executed RouterOS syntax proof.
    stack=[];quoted=False;escaped=False
    for line in body.splitlines():
        if line.lstrip().startswith('#'):continue
        for char in line:
            if quoted:
                if escaped:escaped=False
                elif char=='\\':escaped=True
                elif char=='"':quoted=False
            elif char=='"':quoted=True
            elif char in '[({':stack.append(char)
            elif char in '])}':assert stack.pop()=='[({'['])}'.index(char)]
    assert not quoted and not stack,name
    (KIT/name).write_text(body,encoding='utf-8',newline='\n')
runbook='''P0 فقط: صورة وحاويتان معزولتان لقياس خرائط UID/GID وSO_PEERCRED وظهور PID على الراوتر.

الصورة الجاهزة على اللابتوب:
C:/Users/NSDAA/CRYPTO/.cache/router/trader-p0-0.1.0-arm64.tar
الحجم:152995840 بايت
SHA256:33cbd90cb3a9fff9dbb328fceb9833095d9463e2e3f9d854cf8a9581ee32bce2

هذه ملفات مراجعة، لم تُنفّذ على RouterOS. AGENTS.md: RouterOS changes (containers, network, start/stop) are always the user's act.

1) في WinBox ارفع الصورة إلى nvme1/trader-p0-0.1.0-arm64.tar، ثم نفّذ01-setup.rsc مرة واحدة. يتوقف قبل أي تعديل إن وُجد اسم/دليل سابق؛ احتفظ به وأبلغ ROOT عند التصادم.
2) انتظر انتهاء استخراج الصورتين وظهور الحاويتينp0a وp0b متوقفتين. نفّذ02-start-server.rsc.
3) تحقق من السطر الفعلي P0-LISTEN للحاويةp0a. يجب أن يحمل run_id=aab47684f6504a208dbec37e8c95d52d وsource_sha256=327ad53d98a7ddb7bdb6f2288e4b1e78c9576f3323ec34fd12309cf8b8141dc1. عند ظهوره شغّل03-start-client.rsc مباشرة خلال مهلة الخادم الإجمالية60ثانية؛ لا تستخدم الانتظار الزمني كإثبات جاهزية.
4) اكتب «تم». ROOT يجمع الإيصالات من trader-test الموجود عبر المشغّل الرسمي UID1000 فقط. لا تغيّر تشغيله أو تركيبه، ولا تدخل trader-vps لإجراء اختبارات.

إذا انتهت المهلة أو فشل البدء، احتفظ بالإيصالات واللوج وأبلغ ROOT. الجلسةone-shot؛ لا تحذف بياناتها أو تعِد تشغيلها لإخفاء الفشل. نجهّز تشغيلًا جديدًا عند الحاجة.

التراجع: بعد انتهاء الاختبار وتحققك من توقف الحاويتين فقط، استخدم04-rollback-stopped.rsc. إن كانتا تعملان، أوقفp0a وp0b بالاسم في WinBox أولًا وانتظر حالةstopped. الملف لا يزيل بيانات الإيصالات أو الصورة أو أدلة الجذر/الطبقات. لا ينفّذ حذفًا تكراريًا، ولا يمس شبكةbr-vps أو حاوياتك الحالية أو مفاتيحSSH.

هذه الخطوة لا تثبت إغلاقP0 أو المرحلة. نجاحخرائطUID منفصل عن ظهورPID؛ أيPIDغيرمرئي أو اختلاف خرائط يبقى نتيجة فعلية تحتاج قرار النقل المخطط، لا قبولًا مزعومًا.

مراجع الأوامر: RouterOS7.25 الرسمي:
https://manual.mikrotik.com/docs/7.25/cli-reference/container/
https://manual.mikrotik.com/docs/7.25/cli-reference/file/
https://manual.mikrotik.com/docs/7.25/cli-reference/interface/veth/
'''
(KIT/'RUNBOOK.txt').write_text(runbook,encoding='utf-8',newline='\n')
metadata=dict(format='p6.P0-human-reviewable-hardware-kit.v1',image=str(image),image_sha256=sha(image),image_bytes=image.stat().st_size,source_sha256=proof['build']['source_sha256'],run_id='aab47684f6504a208dbec37e8c95d52d',files={p.name:sha(p) for p in KIT.iterdir() if p.is_file()},review='RouterOS7.25 official field references +static lexical balance; actual RouterOS parse/import/run NOT performed',execution_authority='HUMAN-only under AGENTS; no RouterOS action/user-only waiver',objects={'containers':['p0a','p0b'],'interfaces':['veth-p0a','veth-p0b'],'mountlist':'p0-aab47684','shared_source':'nvme1/test/data/p0','shared_destination':'/run/p0','root_dirs':['nvme1/test/p0/a','nvme1/test/p0/b'],'layer_dir':'nvme1/test/p0/layers'},network='orphan veth172.31.9.2/.3, no bridge/firewall/route change; no SSH/key/env mounts',phase_closed=False)
(KIT/'KIT.json').write_text(json.dumps(metadata,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');print(json.dumps(dict(kit=str(KIT),image=str(image),image_sha256=sha(image),RouterOS_executed=False)),flush=True)
