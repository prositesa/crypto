from pathlib import Path
import hashlib
import json
import datetime
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
checks = [('current-coherent-6a24/affected-A/ROOT_ACTUAL_RESULT.json', '13fc59740eb0aab7083b11ce4f91d11485273b336b7049972062b3cca3df437f'), ('current-coherent-6a24/affected-B/ROOT_ACTUAL_RESULT.json', 'd899353c030a5da69d978a5f6ff3fec8195b17de04fdda99fa226ed8364f2041')]
reports = []
for name, expected in checks:
    raw = (B / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    reports.append(json.loads(raw))
assert all(report['outcomes'] == {'failed': 3, 'passed': 7386, 'skipped': 1} and report['source_all2512_RAW_before_after_exact'] for report in reports)
assert [row['id'] for row in reports[0]['failures']] == [row['id'] for row in reports[1]['failures']]
source = json.loads((B / 'current-coherent-6a24/postserve-repair/r2/SOURCE_COMMITTED.json').read_bytes())
assert source['head'] == 'c4cfe1240b2c5b312c74fb33971c76d1290e5776' and source['static3'] == 'GREEN'
assert source['new_native_AST'] == '700b9c375d8e4dd44edf2c94af8ba8420cdeb8e082c7d9992caf84af1f75b2be'
raw_fields = (Q / 'UID_QUALITY_FIELDS_FROZEN.json').read_bytes()
assert hashlib.sha256(raw_fields).hexdigest() == 'c660be685d709ed5a7c3f3817f72c3c2aeed5bf3cb0a31c606151648d34a8679'
fields = json.loads(raw_fields)
assert fields['head'] == '517176914e170f23cebc50b986411b40bc36ed96' and fields['all22_UNRUN']
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT/RECON: Bothcurrent63affectedlegs actualCOMPLETE EACH7386PASS3FAIL1approvedSI5skip/CLEAN/all2512RAWheld, SAME3IDs, A13fc5974/Bd899353c, all8artifactseacharchived. NO wholeGREEN/oldREDpromotion. Rootpersonalrepair SAMEPR166c4cfe1240b2c5b312c74fb33971c76d1290e5776 CLEAN/PUSHED SourceSTATIC3GREEN, proofce6951f4; exactstopped9pins aftercurrentSI8storesclose+U8stop→O6, strictexactnames/nooptionalwidening, standaloneTYPEliteralAssign/inferredMypy, strictdefinitions-onlyoracle unchanged. Originalsourcefirsttypecommentdecl failedconfiguredlegacy-type-comment beforecommit/gate; rawR1/workflowpreserved, R2plainliteralqualified/no waiver. NativeAST700b9c37 changesONLY_table2DATALiterals/other26+135assertsheld/controlfunctionsASTexact/prodSBX+kernel8aaheld. Root NOWcurrentDEFAULT3da9 PG OWNDETACHEDrun-p6-postserve-c4-pg, actualfailed/changed+affectedcontrols onlyafterqualification/no7386replay; no newimagebuilduntilactualcurrentinputproof. QUALITYfields517176914e170f23cebc50b986411b40bc36ed96 CLEAN/PUSHED/c660be68 exactonefieldswitness+2newcontrols/old20payloadsand24funcsheld/static2GREEN, all22UNRUN. Root NOWcurrentDEFAULTPG OWNDETACHEDrun-quality-fields-517-pg/public2563+metadata2564/protectedphysicalUNQUALIFIED, no oldprotectedread/hash. Recon SAMEintegratedSourcebatch reviewresumeONLYactualfieldsdelta/2controls+retainedwholepacket tocloseQUALITY-COPY-HELPER-01 orprecisefinding, no newfullreview/test/import/native. Earlierd90PG0/OPEN1/source kept, no actual20/22pass or TCP/performanceclaim. E11S9 acceptedONEfixedzeroargRecoveryEOFStoredeclaration analogousexistingFlatSource atALREADY-ownedpaper.py; originalmodule/issuer/ctor/MRO/slots/hash/helperCode beforefields/callback, noresolver or genericauthority, qualifyimportorder/noStoreupwardimport; firstcallerService/effectclosure/midnightstillHOLD. Full5/6OPEN/noClaudeinboxpoll/no useract/productionchanges.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
states = {
    'P6 SI9 authenticated initialization and recovery': 'Original6a24 currentA/B EACH7386P3F1approvedskip/CLEAN A13fc/Bd899/SAME3IDs retainedRED. Rootrepairc4cfe124 SOURCESTATIC3GREEN/ce6951f4/newNativeAST700b9c37 only2DATALiterals/other26+135assertsheld. CurrentdefaultPG ownrun-p6-postserve-c4-pg released; actualfailed+changed/affectedcontrols/inputacceptance/newimage/R8/KIT/nativeRootroles/release/full6OPEN. No7386replay/wholepromotion.',
    'P5 PRICE native target integration': 'Qualityfields517/c660 SourceSTATIC2GREEN exactONEfieldswitness+2newcontrols; old20/24functionsheld/all22UNRUN. RootcurrentDEFAULTPG ownrun-quality-fields-517-pg andReconSAMEbatch findingclosure review released; public2563+metadata2564/protectedphysicalUNQUALIFIED. d90PG0/OPEN1 preserved. Actual22/failedPAPERcase/financial/default/full5OPEN, no TCP/performanceclaim.'
}
for title, state in states.items():
    prefix = '| ' + title + ' |'
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / Recon Source finding / E11 recovery / win-naji | {state} |\n'
prefix = '- فحص تجميع الخزنة الأول اكتمل:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- اكتمل جزآ فحص تجميع الخزنة:٧٬٣٨٦ نجاحًا و٣ إخفاقات وحالة تخطٍ معتمدة في كل جزء، والإخفاقات نفسها. تصحيحها مكتوب واجتاز فحوص الملفات الثلاثة؛ التحقق التنفيذي من التصحيح والبناء والتشغيل والنشر والقبول ما زالت باقية.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify exact repaired sources after preserving both coherent gate results'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('FIXED_P6_AND_QUALITY_SOURCE_QUALIFICATION_RELEASED')
