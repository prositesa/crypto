from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
checks = [('ROOT_EXEC4_E277_ARM_R2_ACTUAL_RESULT.json', 'd4a66bce568cf3f33e9967318332c72d11cef741ec9b686c43c754e2f1e9d349'), ('integration-s2s3/S2S3_INTEGRATION_PACKET.json', 'b3f0be7ed76740b6ccc6fd3fef1887f7d1e129117a61a5a6132403b049d6d196')]
records = []
for name, sha in checks:
    raw = (B / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha
    records.append(json.loads(raw))
arm, merge = records
assert arm['outcomes'] == {'passed': 4} and arm['exit'] == 0
assert arm['physical2508_raw_before_after_exact']
assert merge['head'] == '5a256d33fa8370c49cb7f17be2ee7f3ec82ce051' and merge['actual_conflicts'] == 0
assert merge['all_other_blobs_modes_and_raw_source_test_config_bytes_exact_claim']
agents = R / 'AGENTS.md'
raw = agents.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '  files exist before parsing them, and never infer a native run or cleanup receipt.\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n- Full physical identity uses one Git tree/index table and direct raw-file hashing, not one\n  Git subprocess per file. Confirm the Git object format first; for SHA1 blobs compare the\n  raw blob-header SHA1 and SHA256 without filters or line-ending normalization. Reject\n  unsupported modes/unreadable paths instead of adopting them. Preserve interrupted proof\n  evidence; never interrupt a test or gate to speed up its separate identity recorder.\n', 1)
assert agents.read_bytes() == raw
agents.write_text(text, encoding='utf-8', newline='\n')
ledger = R / 'docs/spec/mistakes-ledger.md'
raw = ledger.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
text += '\n## Full-tree proof launched one Git subprocess per file (2026-11-10)\n\nDuring S2/S3 integration, the first read-only source proof used a slow per-file Git CLI loop. Root required one tree/index table plus raw Git-blob SHA1/SHA256 instead. E11 preserved the partial preparation, verified and interrupted ONLY its own exact Python proof PID262416 (no tests/gates/source/index changed), then completed all2507 raw identities with the fast algorithm. The original method remains interrupted/nonGREEN, not silently replaced. S2/S3 incoming4 blobs and all2502 other source/test/config files matched, with only the result HANDOFF exception; the ordinary merge is5a256d33, packetb3f0be7e. The durable identity rule now requires a single Git table and raw-byte hashing, object-format/mode qualification and no newline normalization or borrowed process interruption.\n'
assert ledger.read_bytes() == raw
ledger.write_text(text, encoding='utf-8', newline='\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
entry = f'ANSWER {stamp} TO E11/UID/RECON: ACTUAL firstrealARMexecE277 FOURPASS/CLEAN/completeTRUE/removedTRUE/aarch64Py3148/12.97spytest, d4a66bce/full2508RAWbeforeafterexact; FDscalarNOT_EXPOSED/UNMEASURED, notx86substitution. Old-rPUSAGEd17a/858fixtureRED76c retained; x864PASS/sourceIR021c65072 retained, nowholeREDupgrade. .3ordinaryreleased. PR166S2S3 ONLY ordinarymerge5a256d33fa8370c49cb7f17be2ee7f3ec82ce051 clean/pushed/GHverified, parents1251claim+3814; actual0conflicts/4incomingblobs exactIR911bb01a/all2502othersourceheld+HFexception, packetb3f0be7e. Source-only RECORD/enforcedEMPTY/noS1/nativegrant; no freshgate/MAINmerge/operatorclaim. Slowownproofinterrupted/nonGREEN preservedthenfast2507rawproof completed, samestepRootglobalrule+ledger. Root independentlyactualmain vsd518 product/scripts/tests/deploy/locks/depsdiffEMPTY; wholetrackedchangesONLY9docs, qualifiedcurrentinputs (stillactualdoc-amendmentreview beforefinalgates). NextSAMEPR166 ordinaryRouteBe277+SI8doccarrier04698 withhealth9bc conflictresolution, preservestages/allrules/userdecisions; thenlatestmain9docintegration/currentofficialPG/affectedarchitecture/fullrequiredgates/integratedreview/newimage/R8/KIT/nativeRootroles/release. RecoPAGE WIP/proofpending, noPrimaryreplay. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = text.splitlines(keepends=True)
states = {
    'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners': 'Correctede277 X864PASS/eecfcf5f +FIRSTARM4PASS/CLEAN/complete/removedd4a66bce, sourceIR021c65072. NativeFDscalarUNMEASURED/notx86copy; source858RED/USAGEd17a/oldwhole7136P14Fretained. CurrentcoherentPR166source/gates/newimage/R8/KIT/actualRootroles/lifecycle/release/full6 OPEN.',
    'P6 SI9 authenticated initialization and recovery': 'PR166S2only ordinarymerge5a256d33 CLEAN/PUSHED/GHverified, source4exact/2502othersheld/0conflicts/b3f0be7e, record-onlynotnativeenforced. RootnextexactRouteBe277 +SI804698 ordinaryintegration/healthresolution/currentmaindocs/sourcefreeze/inputchecks/currentgates/newimage/R8/KIT/Rootinit/restart/retire/release/full6 OPEN.',
    'P6 precondition census S2/S3 inherited source review': '3814IR911bb01a CLOSED0_RECORD_ONLY reused; ordinaryPR166integration5a256d33 preservesall4sourceblobs/allothers+HFexception b3f0be7e. Original2278P1approvedskip eachretained/no replay. EnforcedEMPTY/noS1/FD3/nativewire; Root currentcoherentinputchecks/fullgates/finalacceptance OPEN.'
}
for title, state in states.items():
    prefix = '| ' + title + ' |'
    hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(hits) == 1
    rows[hits[0]] = f'| {title} | Root01a187fc / UID source-tests / E11 integration / win-naji | {state} |\n'
prefix = '- فحص الخزنة الموسع سجل'
hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
assert len(hits) == 1
rows[hits[0]] = '- فحص الخزنة الموسع سجل٧٬١٣٦ نجاحًا و١٤ إخفاقًا وحالة تخطٍ معتمدة في كل جزء، ثم نجحت الحالات الـ١٤ المصححة وحدها. ونجحت الحالات الأربع لإصلاح العملية النظيفة محليًا وعلى معمارية الراوتر مع اكتمال التنظيف. دخل مصدر S2/S3 في PR166 دون تعارض أو فقد ملفات؛ تجميع البقية والفحوص الشاملة وصورة التشغيل الجديدة والنشر والقبول باقيان.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Record native exec acceptance scope and reviewed S2 source integration'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ARM4_S2_DELIVERIES_AND_IDENTITY_RULE_RECORDED')
