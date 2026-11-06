from pathlib import Path
import hashlib
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
F=P/'implementation/e11/retained-lookup-v4/ADMIN_ENTRY_REPLY_FRONTIER_MAP.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(F)=='55258579429f2d1fc8884c9504c29f300e49a8d7361fbc6079694e3091f40659'
paths=['src/trader/agent/brain/accounts.py','tests/unit/brain/test_admin_accounts.py']
assert all((W/n).is_file() for n in paths)
claim={'status':'EFFECTIVE33_PATH_LEASE; E1114_UID12_ROOT3_SERIALIZED4',
 'owner':'E11 Core author / Root01a187fc / win-naji','source':'f32470978c839e2dc3ec0c548294e58fe0cbd9ea',
 'parent31_lease':'ce77a62f6516dac4e906fbfa742b4fb3d412217fef0cf26dbf0dae1acf223027',
 'new_two_paths':{n:sha(W/n) for n in paths},'frontier_report':sha(F),
 'contract':'c4f81dc36ea88f4ddff9e4722c10c45cb38a38ae297c74a7a742704c612b3e7f',
 'purpose':'Bound new actual HUMAN replay-to-LOOKUP-to-reply before all prefix decoding and fresh required AccountBook digest, not just the internal RPC.',
 'rules':['ONE actual Core BrainSettings frame deadline captured before SettingsFile.check, carried through prefix/retry semantic validation/schedule/reply AccountBook.of+constructor+digest. No renewal/default/HUMAN/model/effect budget borrowing.',
 'Optional abort-only callback flows through true record decode/link/duplicateREMOVE retry-completion checks. DefaultNone preserves old full algorithm/values/hash/validation; callbacks never grant/bypass/skip/cache/truncate/convert abort to None.',
 'Single tuplecopy/fileIO/canonicalencode/hash remain nonpreemptible before-after limitations; do not claim hard kernelIO/whole legacy Core closure.',
 'No new wire/schema/stage/authority; existing UNKNOWN+result returns retained metadata only, UNKNOWN+None may query, no physical-debt clear/automatic RUN/activation.',
 'Existing first12 snapshot8e05/c47a preserved historical; only complete-frontier V2 final readiness. No source branch/HANDOFF edits by authors/native runs.'],
 'phase_closed':False}
dest=P/'ROOT_LOOKUP_ACCOUNT_BOOK_BUDGET_LEASE.json';assert not dest.exists();dest.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
ls=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();replacements=[]
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
 line=next(x for x in ls if x.startswith(prefix)).replace('effective31pathlease','effective33pathlease').replace('Metadata31cacheauthors','Metadata33cacheauthors').replace('E11Core12/UID12/p6Root3/Rootserialized4','E11Core14/UID12/p6Root3/Rootserialized4')
 line+=(' BEFOREnewedits Rootadds accounts.py+WHOLEtest_admin_accounts toE11 (effective33) foractualAdmin entry→reply prefix/digest abort-only frontier. '
  'ROOT_LOOKUP_ACCOUNT_BOOK_BUDGET_LEASE.json/framebudget capturedBEFORESettingsFilecheck, sameclosurethroughallnativeprefix/REMOVE retrysemantics/freshdigest/reply; no partial/cache/default/hashchange, oldNonebehaviorheld. '
  'No hardkernelIO/tuplecopy/canonicalencode preemptionclaim; original12snapshot8e05 historicalnotadoptionready. UID12d2dd andRoot3ba7f frozen/sourceonly, nativeUNRUN.')
 replacements.append((prefix,line))
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: claim true account-book replay budget frontier before edits',replacements,
 '- ROOT حُجز استكمال حد المهلة عند قراءة تاريخ الحساب وحساب بصمته حتى يصل إلى رد الطلب الفعلي؛ لا اختصار للسجل أو تغيير لبصمته. حزمتا UID وRoot مجمّدتان بفحص ساكن ناجح، وإغلاق القبول والفحص الفعلي ما زال مفتوحًا.',cleanup_root_summaries=True)
proof={'main_claim_head':head,'claim_sha256':sha(dest),'E11_additional2':'cacheauthoring authorized afterpush','phase_closed':False}
(P/'ROOT_LOOKUP33_CLAIM_PUSH_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
