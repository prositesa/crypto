from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
assert sha(B/'implementation/uid/v3/STATUS_NOSTART_PREFLIGHT_P6.json')=='7924549b0d6405612b82659e1003ce3362d07b5a3e087910a79d436957069131'
sources={'src/trader_safebox/attestd/helper_client.py':B/'implementation/uid/v3/files/src/trader_safebox/attestd/helper_client.py',
         'tests/safebox/attestd/test_helper_client.py':ROOT/'.claude/worktrees/p6-attestd-runkinds/tests/safebox/attestd/test_helper_client.py'}
assert all(p.is_file() for p in sources.values())
proof={'status':'PRECLAIM_CACHE_ONLY_SINGLE_GOAL; no code/native yet',
       'owner':'Root01a187fc/p6 child author/win-naji; UIDV3 author stopped/frozen preserved',
       'finding':'Claude integrated PR48 confirmed[3], no duplicate Claude repair: helper_client stays Root owned',
       'source_pins':{n:sha(p) for n,p in sources.items()},
       'effective':'Brain c588/SI7298/precedenceebf512 AM6 local STATUS/root transport; no source-scope expansion/new runtime authority',
       'contract':'Only genuine typed local revalidation refusal at authenticated Root PRE-request boundary can avoid adding global transport HELD. Preserve exact original error; never clear an existing HELD. _abandon_start may reuse only exact owned pending typed no-start proof; generic error/auth/protocol/partial-or-started-send/FD/UNKNOWN/cancellation-cleanup debt remain HELD. No timeout/UID/peer/proc/purpose/positivePID guard weakened.',
       'ownership':'Existing helper_client path transferred within Root team from stopped UID author to p6 for a SEPARATE exact cache delta; immutable UIDV3 files never edited. Whole existing test_helper_client is one additional exact leased path. Root candidate map becomes44 only when this separate proposed delta is integrated, not a retroactive43 hash claim.',
       'checks':'Actual old APIs causal/safety controls first; real AF_UNIX with any connect/auth DATA facade labelled non-authoritative. Existing real wrongUID/no-request-byte case retained; actual native Root-auth proof remains separate. Source/ZIP/prepost/currentarchitecture/gates/independent batch review required.',
       'delivery':'One concrete reviewable helper-prestart goal, preserved pending parent PR48; no auto merge/main/sourceadoption or change to other Root/Claude leases.'}
out=B/'ROOT_HELPER_NOSTART_CLAIM_20261105.json';assert not out.exists()
out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert not checked('git','status','--porcelain')
path=ROOT/'docs/HANDOFF.md';old=path.read_bytes();lines=old.decode('utf-8').splitlines();head=checked('git','rev-parse','HEAD')
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'
i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
new=('- **P6 helper known-no-start repair CLAIM (Root01a187fc / p6 child author / win-naji):** BEFORE code Root claims ONLY src/trader_safebox/attestd/helper_client.py from exact frozen UIDV3 e8aa42ae plus WHOLE existing tests/safebox/attestd/test_helper_client.py; findings33[3]/preflight7924549b. '
 'UIDV3 immutable12filepacket stays untouched/authorstopped; p6 writes separate cache delta only. This addsone exactWHOLEtest path beyond virtual43, prospective44 whenintegrated, notnewcapability. '
 'Narrow actualtyped local revalidate refusal before sock_sendall on actualauthenticatedRoot may avoid adding globalHELD; keep originalerror object, no clearheld/genericexception-or-nosendguess. '
 'Owned pending same-noStart may settle abandon; auth/protocol/post-partialsend/FD/unknown/repeatedcancel cleanup remainHELD. No peerUID/positivePID/proc/timeout/purpose/guard relaxation. '
 'OldAPI causalbarriers/actualsocket and negativepartialsend/control needed; any auth/connect DATA seam explicitnotnativeproof. ExistingnativewrongUID/nobytes preserved. '
 'No SourceRoot/Claude releasedfile overlap; helper_client remainsRoot. One concretehelpergoal/pendingPR48parent, separateproposal/sourceidentity/nativecurrentarchitecture/gates/oneintegratedreview/verifiedmerge beforeacceptance. ROOT_HELPER_NOSTART_CLAIM_20261105.json. Next p6 author/freeze then Root actualcausal/remedy, no selfclosure.')
assert not any(x.startswith('- **P6 helper known-no-start repair CLAIM') for x in lines)
lines.insert(i+1,new)
i=next(i for i,x in enumerate(lines) if x.startswith('| P6 genuine HUMAN LOGOUT/REMOVE producer |'))
lines.insert(i+1,'| P6 helper known-no-start repair | Root01a187fc / p6 child / win-naji | Exact helper_client e8aa frozenUIDV3 +WHOLEtest_helper_client; localpre-send typedrefusal/ownedpending only, no clearheld/auth/protocol/partialsend/cleanup relaxation. Separatecachedelta, prospective44 path union; source/native/gates/review/merge OPEN. Root claim7924/ROOT_HELPER_NOSTART_CLAIM. |')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT بدأ إصلاح ملاحظة مؤكدة متبقية: رفض STATUS المحلي قبل أي إرسال لا ينبغي أن يعطّل قناة Root لكل المزوّدين. النطاق محجوز لكاتب واحد، والتشدد يبقى للإرسال الجزئي أو المصادقة أو التنظيف غير المؤكد؛ لا إعادة لشغل كلاودي.','']
assert checked('git','rev-parse','HEAD')==head and path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert checked('git','diff','--name-only')=='docs/HANDOFF.md'
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md'),('git','commit','-m','docs: claim exact helper pre-request refusal repair without overlapping Claude'),('git','push','origin','main')]:subprocess.run(args,cwd=ROOT,check=True)
actual=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/main').split()[0]==actual
print(json.dumps({'head':actual,'source_changes':False,'claim_pushed_verified':True}),flush=True)
