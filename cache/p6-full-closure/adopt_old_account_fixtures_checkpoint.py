from pathlib import Path
import hashlib
import json
import re
import subprocess
import tomllib

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure"
ready=base/"account-custody-v1/old-input-fixture-repair/READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="8f13cd6691639b65586b56738a3b10517e36a6a6b6e66692b0095d25b9f527a1"
packet=json.loads(ready.read_text(encoding="utf-8"))
pins=packet["files"]
assert len(pins)==2 and packet["optional_new_helper"]=="not created"
for name,pin in (pins|packet["held_inputs"]).items():
    assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==pin,name
result=json.loads((base/"account-custody-v1/core-context-crash/native-atomic-e282/P6-IR14-ATOMIC-NEW-AFFECTED-e282-result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"]==0 and not result["after"] and result["log_sha256"]=="a126f9c385a99b394056bdc331abfbe482303ab37e94701dc05e962e7fc0e4fd"
mf=repo/"src/trader_safebox/data/MANIFEST.toml"
original_mf=mf.read_bytes()
text=original_mf.decode("utf-8")
before=tomllib.loads(text)
for name,pin in pins.items():
    pattern=re.compile(r'(\[\[file\]\]\npath = "'+re.escape(name)+r'"\nkind = "FILE"\nsha256 = ")[0-9a-f]{64}(")')
    assert len(list(pattern.finditer(text)))==1
    text=pattern.sub(lambda m:m[1]+pin+m[2],text)
after=tomllib.loads(text)
old={row["path"]:row for row in before["file"]}
new={row["path"]:row for row in after["file"]}
assert old.keys()==new.keys()
for name,row in old.items():
    if name not in pins:
        assert new[name]==row,name
assert {k:v for k,v in before.items() if k!="file"}=={k:v for k,v in after.items() if k!="file"}
for row in after["file"]:
    assert hashlib.sha256((repo/row["path"]).read_bytes()).hexdigest()==row["sha256"],row["path"]
assert mf.read_bytes()==original_mf
mf.write_text(text,encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" IR14actualrepaire282/2015/ZIPcc6c15a7 B16PASSa126f9c3=new4+affected12, allsourceZIPimageheld; original86fREDheld/SAMEreviewdelta pending/IR15stillOPEN. Oldaccounttestfixtures2 SOURCE/staticREADY8f13cd66 adopted165f38d9+fd8a00a4, source5+allotherheldinputs byteexact; MFONLY2existingFILEhashrows refreshed/no kinds/locks/invariants. Firstfailed2+previouslyuncollectedaffected25nativeUNRUN. ActualARMfailed29at28f/2015/ZIP4a2f6d82 CLIstrictGREENB29/raw35dc8ddc/cleanuptrue, outerreceiptUNQUALONLYofficialsummary.headunknown(linked.gitfileunsupportedgit_head); separateexternalexactsourceidentity/packbridge underindependentreview, no native29replay/no rawresultrewrite. Actualx86RootCLOCK3e282 firstpositivepeerHELD+negativeexit/wrongUIDPASS rawb55768bd/sourceZIPimageheld/childcleanuptrue/defaultcaps unchanged; entirefamilyRED/qualifiedfalse/nativeRootpeer+targetP0remainOPEN, exactcauseunproven. Sync46944completeexit0 main18b: up4042/down0/conflicts0/wip10/backup204/routerreachable drift5; refused18443deletions respected/nooverride/deploy."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR14 Core context crash publication |"))
lines[i]="| P6 IR14 Core context crash publication | ROOT01a187fc / win-naji | ACTUALe282/2015/ZIPcc6c15a7 B16PASSa126f9c3(new4+affected12)/allsourceZIPimageheld. Production07b8e023 realLinuxrenameNOREPLACE, hook1872only syscall/fence retarget; oldaliases/corrupt/wrongsession nowrequalified andheld, positiveactualSIGKILL->singlelink->newownerexactretire/newjournaledpublish works. Original83f B1FAIL3PASS86fcausalREDpreserved. SAMEreviewdelta pending; separateIR15actualstartupcallerOPEN/whole6OPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 affected old account fixture qualification |"))
lines[i]="| P6 affected old account fixture qualification | ROOT01a187fc / signedworker / win-naji | SOURCE2/staticGREEN READY8f13cd66 tests165f38d9+fd8a00a4/no newhelper, genuinefinalraw6hash+syntheticv2context/prospectiveHOME/shimargs/private12fields; originalpipes/PTY/terminalv1/paramrows/semanticassertheld. RuntimeMissingProducersdeny-onlymethods. MFONLY2existingFILEhashrows updated/allotherrows+kinds/locks/invariants held. Original25attempt84c08 incomplete/ownstop143/noacceptedcounts andbounded2FAIL7355 preserved. NEXTfailed2+uncollectedaffected25nativefirst; no productionv1fallback. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[i]+=" Actual28f/2015/ZIP4a2f6d82 officialCLIstrictGREEN29/raw35dc8ddc/cleanuptrue aftershortfixtures; outerUNQUALsoleheadunknownmetadata, exactexternalidentity+expectedpackbridgeunderreview/no rawrewriteor29replay. Wholefirst395P29F2aa61retainedRED."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native peer CLOCK and Frozen boundary |"))
lines[i]+=" Actualx86Root3first e282 rawb55768bd peerpositiveHELD, exit+wrongUID2negativePASS/defaultcapsunchanged/allchildcleanup/sourceZIPheld; overallRED/notnativeRootpeer/P0acceptance."
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]="- 2026-10-30 (ROOT الحالي): نجحت إعادة٢٩حالة الراوتر وحدها وإصلاح الانقطاع في١٦حالة، مع حفظ النتائج الأصلية. بقي توثيق بصمة نسخة الراوتر خارج قارئ Git الذي لا يدعم نسخة العمل المرتبطة. فحصRootعلىاللابتوب رفض قياس المزود بالصلاحيات الحالية، ولم نخفّف الحماية. شواهد سياق الحساب القديمة مصححة وجاهزة لفحصها؛ استعادة التصاريح بعد الانهيار والقبول الكامل والنشر باقية."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",*pins,"src/trader_safebox/data/MANIFEST.toml","docs/HANDOFF.md"],["git","commit","-m","test(p6): align affected account fixtures with the private context ABI"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
