"""Checkpoint verified terminal and corrected opaque foundation in existing memory."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo).decode().strip() == '4146ea450dd6f23a387f6a17d8532ff16ea3b417'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=repo)
proofs = {
    here/'router-v6-completed-sample-analysis-01a16039.json':'9879766c2695354ec258cbb52be3f2b97c26bcdeaa93227da4b3ba8c0e1fd5e6',
    here/'router-v6-terminal-peer-review-worker-01a16039.json':'93423ef9cc8ff434d38f25384c926f81d170dff219e2343b6b721f8a2aafdbbc',
    repo/'.cache/si-design/linux-vault-key-20261021/authenticated-payload-v1/nonce-callback-v2/root-review-01a16039.json':'2328941f7e2a2874941d5c1c13086e025ad81cf0be913dde3a8030bfed14c0cc',
}
assert all(sha(path) == digest for path,digest in proofs.items())
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
hf, index, note = repo/'docs/HANDOFF.md',memory/'MEMORY.md',memory/'project_ai-trader-desktop.md'
old = {path:path.read_bytes() for path in (hf,index,note)}
text = old[hf].decode()
start = text.index('  DeepSeek v6 نُقل عبر المزامن المعتاد')
end = text.index('\n\n- 2026-10-21، استكمال Codex',start)
text = text[:start] + '''  DeepSeek v6 انتهى على الراوتر بفشل فحص الإصدار عند15 ثانية، بلا مخرجات،
  وأُغلقت العملية. عاد SSH واستُعيدت النتيجة وطوبقت هويتها مستقلًا؛ السبب غير مثبت.
  لا تثبيت أو حساب أو استهلاك نموذج مُثبت. خزنة Linux: قارئ الترويسة واشتقاق
  المفاتيح وغلاف التشفير اجتازت فحوصها المركزة داخل cache فقط. صُحح تبديل المفتاح
  داخل callback، ونجحت73 حالة في كل A/B على x64 وARM مع9 ضوابط طفرة سببية.
  التخزين الذري والبريد والنبض الخارجي غير مكتملة.''' + text[end:]
checkpoint = '''
- 2026-10-22 02:15 Riyadh SAME win-naji/Codex01a16039; continuing in parallel,
  not paused. Prior published4146 checkpoint and configured-component whole GREEN
  24109/EACH A/B remain accepted without rerun; exact guard7 claim remains active.
  No actual guard adoption yet. Cachev2 positive2 only; source peer479eff67 was
  NON-CLEAR for three callback-before-identity paths (current binding.links proxy
  iteration, association/activation dereference, live class descriptor lookup).
  Early v4 still had owner-value validation after shell/root traversal. Agent
  refactors preserve these RED/nonclear epochs and all limits; latest matrix,
  statics, AST, source peer and normal installed runtime required before adoption.
  PROVIDER actual terminal NOW ESTABLISHED, replacing prior UNKNOWN: purepoll3
  at2026-10-21T23:03:51Z succeeded after poll1+2 SSHtimeouts. v6source6c8320e1,
  jobafae0fdc9dc141bfa5d435dc7fc0333f, JOB_FAILED/TimeoutExpired in vendor-version,
  drain15.005s/zero stdout+stderr, childreaped/return-9/cleanupnull; diagnosticnull/
  installnull/installedfalse. Identityfinal1 at23:04:23Z proves source95943/mode0644/
  UID1000; canonical result7635B/01858dfd/job422/worker193 exact, all3locksFREE,
  prefix+launcherABSENT, oldv1/v5 sources and all6records unchanged. No relaunch.
  Completed-sample root9879766c +independent93423ef9 close LOCAL full metadata/raw
  audit. Five owned anchored child samples at0/1/3/7/12s: leaderR,D,D,D,D, observed
  lowCPU; four observed of six reported threads after first, explicitpartialtrue.
  wchanOTHER intentionally has no recoverable raw name; syscallnumbers uninterpreted.
  Reaped children CPUdelta user0/sys.035636s; extraction-to-version phase delta
  442.389s includes verification/extraction, not an isolated throughput measurement.
  Linux proc docs define D as uninterruptible wait; four instants do not prove
  continuous waiting or identify resource/cause/connection to SSH. CauseUNKNOWN.
  https://www.kernel.org/doc/html/latest/filesystems/proc.html
  Post-failure read-only snapshot1 at23:06:43Z: kernel5.6.3/aarch64, known3paths
  ext4/same259:0/>739GBavailable. Current memory~12.48GB belowhigh12GiB/max14GiB,
  filecache~10.75GB, high23651 cumulative unchanged over1s, max/oom/kill0; pressure
  files unavailable, not zero pressure. These later aggregate counters cannot
  establish earlier causality. No limit/kernel/resource change, kill or livePIDscan.
  NEXT minimal cache-only diagnostic proposal may classify known benign wchan
  names under same caps if worthwhile; no next vendor run/deploy is authorized by
  evidence alone or prepared yet. Existing user scope allows ordinary reviewed
  diagnosis, but no infinite repeat or timeout/resource/confinement weakening.
  SECURITY corrected opaque CACHE foundation independently CLEAR2328941f:
  nonce-callback-v2 packet5b73876c/source32f1a87a/test5ac2a83d/errorsfc402d6d.
  Initial8d7 source reread Subkeys fields after external nonce_source, allowing a
  donated encrypt callable to receive plaintext. Final source holds validated
  immutable keyid/nativeAEAD BEFOREcallback and drops held refs in finally.
  Exactold8d7 fails the new causal donor.called==[] regression; remains preserved.
  Root verifies all30source pins/base27rawexact/completeolderrorsAST+2fixedclasses,
  old19testfunctions covering72cases ASTsame+1regression, moduleASTsame except
  reviewed seal body, all208evidence+14historypins. Fresh73/EACH A/B on x64+ARM,
  statics3all0, baseline6PASS+9functionalmutants1FAIL each/0errors/skips; raw source
  proofs checked, no unchanged oldfoundation rerun. Literal110B golden5c9b81dc
  independent HMAC/header construction uses SAME AESGCM backend, not independentAES.
  Root audit's first helper confused casecount72 with testfunctions19; stopped
  before output/adoption, preserved initial-count-stop script, corrected metadata
  assertions only. No candidate/raw/runtime alteration or rerun.
  Scope remains fullheaderAAD+opaque bytes/physical1MiB/nonce12, parserprecedence,
  KEY_MISSING/KEY_WRONG/FILE_CORRUPT/FORMAT_UNSUPPORTED. No JSON/index/entry schema,
  nonce uniqueness, immutable/library wipe guarantee, signingauthority, fileIO,
  atomicwriter/rotation/runtime/mail/actualgrants/MANIFEST/SI3complete acceptance.
  Existing TW2/Pydantic/JSON binary/order/oldfileformat-only crypto grants unresolved.
  Agent now prepares read-only next index/entry requirement map in cache; parent
  alone owns actual adoption. SAME HF/SAME2 updated in place, not second memory.
  NEXT commit this checkpoint, ordinarysync, selected new terminal+opaque proof
  byte readback; four filtered publicfixtures retain published exact recoveryrecipe.

'''
marker = re.search(r'(?m)^## Now .*\n',text)
assert marker
text = text[:marker.end()] + checkpoint + text[marker.end():]
lines = text.splitlines(keepends=True)
for number,line in enumerate(lines):
    if line.startswith('| Official provider account/subscription login'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME. Actual v6 JOB_FAILED/version15.005s/0output/reaped; root9879766c+peer93423ef9/identity exact, no install, cause UNKNOWN. No SSH-only attribution or relaunch; next bounded diagnostic proposal CACHE only. Old v1/v5 exact; no account/model/LIVE. '
        lines[number] = '|'.join(cells)
    if line.startswith('| P4 chunk B (R8-R14'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME R11. Configured6 ACCEPTED wholeGREEN24109/leg at a864; nextguard7 claimed4146 but CACHE only, v2 positive2/peer NON-CLEAR and refactors pending matrix/statics/source/runtime. No actual guard adoption. FullR11/ENTRY/nonflat/durable/economic incomplete. '
        lines[number] = '|'.join(cells)
new_index = old[index].decode()
first = new_index.splitlines()[0]
new_index = new_index.replace(first,'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: configured whole GREEN24109; guard7 claimed/cache pending; v6 actual FAILED/version15/cause UNKNOWN; opaque vault73 per arch/leg root CLEAR cache only (2026-10-22)',1)
new_note = old[note].decode()
ends = list(re.finditer(r'(?m)^---\r*$',new_note))
assert len(ends) >= 2
at = ends[1].end()
brief = '''

CURRENT 2026-10-22 02:15 SAME win-naji/Codex01a16039: continuing parallel work.
Configured component whole GREEN24109/leg accepted a864; no repeat. Next guard7
claim4146 active, CACHE ONLY. v2 peer479eff67 NON-CLEAR3callback gaps; earlyv4
owner-value validation still late. Refactor/matrix/statics/source/runtime pending,
no actual guard adoption. Keep old limits/anchors/RED evidence; fullR11 unfinished.
DeepSeek v6 actual FINAL FAILED now replaces UNKNOWN: jobafae0fdc9dc141bfa5d435dc7fc0333f,
source6c, vendor-version TimeoutExpired15.005s/zerooutput/childreaped/-9/cleanupnull,
installedfalse. Purepoll3+identity prove7635B/01858dfd/source+3records/oldv1v5exact/
3locksfree/prefixlauncherabsent. Root9879766c+peer93423ef9. No relaunch/account/model.
Five leader samples R,D,D,D,D; lowCPU,4of6threads observed/partial. WchanOTHER and
numeric syscall do not identify cause; D only means uninterruptible wait. Later
resources kernel5.6.3/aarch64/ext4/>739GBfree; memory~12.48GB/high12GiB/max14GiB,
filecache10.75GB/high23651stable1sec/oom0. Not causal during earlierfailure, no tuning.
Next minimal CACHE diagnostic proposal only, samecaps; no extra vendor launch yet.
Corrected opaque vault cache root2328941f CLEAR packet5b73876c/source32f1/test5ac2:
hold validated keyid/AEAD before external nonce callback; exactold8d7 causalFAIL
donor.called regression. Fresh73 EACH A/B x64+ARM,statics3/9functionalmutants;
all30/base27raw/olderrorsAST+2/old19testfunctions covering72cases unchanged,
208evidence+14history raw exact. Golden110B5c9b81dc independentHMAC/header/SAMEAES.
No fullJSON/index/entry/fileIO/atomicwrite/rotation/runtime/mail/actualgrants/SI3.
TW2/Pydantic/binaryJSON/order/fileformat-onlycrypto placement remain explicit debt.
Same Claude files in place. HF latest entry exact next step and evidence is current;
olderUNKNOWN/cache drafts historical. Commit/sync/selected newproof readback next.
'''
new_note = new_note[:at]+brief+new_note[at:]
updates = {hf:''.join(lines).encode(), index:new_index.encode(), note:new_note.encode()}
assert all(path.read_bytes() == old[path] for path in updates)
for path,data in updates.items():
    path.write_bytes(data)
out = here/'terminal-opaque-checkpoint-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'before':{str(p):hashlib.sha256(v).hexdigest() for p,v in old.items()},'after':{str(p):sha(p) for p in updates},'proofs':{str(p):v for p,v in proofs.items()},'same_existing_files_in_place':True},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out)}))
