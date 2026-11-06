from pathlib import Path
import hashlib
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert api['checked'](W,'git','rev-parse','HEAD')=='f32470978c839e2dc3ec0c548294e58fe0cbd9ea'
assert not api['checked'](W,'git','status','--porcelain')
paths=['src/trader/sys/service/server.py','tests/unit/service/test_server.py']
assert all((W/n).is_file() for n in paths)
claim={'status':'EFFECTIVE31_PATH_LEASE_ADDENDUM_TO_V4_29',
 'owner':'E11 Core consumer / Root01a187fc / win-naji','existing_branch':'claude/p6-attestd-runkinds',
 'current_source':'f32470978c839e2dc3ec0c548294e58fe0cbd9ea',
 'parent_lease_sha256':'742596bd3b83af12170a860e6c8e9aa2327e6674a6890acda02028d417fad5b0',
 'contract_V4':'c4f81dc36ea88f4ddff9e4722c10c45cb38a38ae297c74a7a742704c612b3e7f',
 'new_E11_paths':{n:sha(W/n) for n in paths},
 'reason':'Actual Core server._application STATUS_REPORT exacttype dispatch requires explicit AccountOperationLookupReportV1 consumer and whole server test, not an unused runtime API.',
 'effective_counts':{'E11':12,'UID':12,'p6Root':3,'Rootserialized':4,'total':31},
 'clarifications':[
  'Core owner uses actual BrainSettings.frame_timeout_ms + same runtime Clock captured once in provider metadata row. No default, HUMAN/model/effect budget borrowing; no physical RUN task/debt replacement.',
  'UID owner receives REQUIRED keyword-only expected_profile/expected_account from nativeauthenticated server; actual same ProfileTable object/native identity constraints checked before Root IO/latehistory append. No optional/DTO bypass.',
  'UID metadata clock RPC may reuse existing authenticated nativeClock primitives with supplied original lookup deadline; no call to normal measure that renews deadline/mutates cache/HELD. Compare nativepeer/birth/Clock/rollback/lifecycle before-after.',
  'Terminal digest is SHA256 canonical original Root wire JSON bytes WITHOUT stored newline, matching existing HelperClient raw terminal result construction. Verify persisted terminal bytes exactly canonical JSON plus required newline before deriving unchanged original wire bytes. Root initialclaim digest remains SHA256 actual original persisted claim bytes INCLUDING newline as existing producer/terminal requires.',
  'Root read-only factory unwraps existing actual leased policy; never calls resolve_account_operation to create provider UID grants. Existing native Root peer/processbirth/Clock and fresh actual protected IO budget remain required; original effect expiry is historical DATA only.',
  'All new source remains cache-only until Root adoption; E11server consumer/tests must be real public dispatch coverage. No new files/branches or Claude10path edits. Source frozen V4 wire formats unchanged.'
 ],'phase_closed':False}
path=P/'ROOT_LOOKUP_CORE_SERVER_LEASE_ADDENDUM.json';assert not path.exists()
path.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();replacements=[]
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
 line=next(x for x in lines if x.startswith(prefix)).replace('exclusive29pathlease','effective31pathlease').replace('Metadata29cacheauthors','Metadata31cacheauthors').replace('E11Core10/UID12/p6Root3/Rootserialized4','E11Core12/UID12/p6Root3/Rootserialized4')
 line+=(' BEFOREedits Rootadds exactCore server.py+WHOLEunit/service/test_server.py toE11 lease (effective31), actual_application STATUS_REPORT dispatch+meaningfulconsumercoverage. '
 'ROOT_LOOKUP_CORE_SERVER_LEASE_ADDENDUM.json pins/new31counts/actualCoreframebudget/nativeexpectedprofile-required/canonicalwireterminalSHA-vs-storednewline conventions; sourceauthors waitpushproof, nativecurrentbranch frozenf324 remainsheld.')
 replacements.append((prefix,line))
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: claim actual Core lookup report consumer before implementation',replacements,
 '- ROOT ربط الاسترجاع يشمل الآن مستقبِل التقرير الفعلي في Core واختباره، وأصبحت الملكية31 ملفًا بلا تداخل. الميزانيات من المنتجين الحاليين، ونتيجة القراءة لا تفك التعليق أو تعيد التنفيذ. لا قبول أو نشر نهائي بعد.',cleanup_root_summaries=True)
proof={'main_claim_head':head,'claim_sha256':sha(path),'effective31_paths':'E11additional2cacheauthoring authorized','phase_closed':False}
(P/'ROOT_LOOKUP31_CLAIM_PUSH_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
