"""Run only after both terminal actual211 audits close; update SAME existing docs/memory."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root).decode().strip()=='d992815e0e42584877b8340641d2de131c0c9d38'
proofs={}
for name in ['actual211-root-completed-audit-v18.json','actual211-independent-completed-audit-v18.json']:
    f=here/name
    row=json.loads(f.read_text())
    assert row['actual211_pass'] and not row['whole_gate_or_full_R11_acceptance']
    proofs[f]=sha(f)
security=root/'.cache/si-design/linux-vault-key-20261021'
for rel,digest in {
 'entry-payload-v1/root-review-01a16039.json':'6249f127419f3ac03e12c5c74d9265ba6e03751ec85a60cdffe6ad3a4b3852a1',
 'index-codec-v1/root-review-01a16039.json':'9e8699f05b7f4c0968a31cb9d19f755bb43f1e5bb380659a763315407a2ec720',
 'index-codec-v1/index-codec-peer-review-worker-01a16039.json':'4864945e801c05be17875edec25129a1fb07be5796caad46c9594d5eff2a5c81',
 'composition-root-scope-01a16039.json':'523b043d9ea54696222ccdfb119733dc3d06478483b6b98295152d7eafda1310',
}.items():
    f=security/rel
    assert sha(f)==digest
    proofs[f]=digest
freeze=json.loads((here/'actual211-before-v18.json').read_text())
assert all(sha(root/p)==v for p,v in freeze['pins'].items())
assert all(sha(Path(p))==v for p,v in freeze['shared_memory_pins'].items())
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
hf,index,note,answers=root/'docs/HANDOFF.md',memory/'MEMORY.md',memory/'project_ai-trader-desktop.md',root/'docs/spec/readme-answers.md'
old={p:p.read_bytes() for p in (hf,index,note,answers)}
stamp=datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
root_focus=json.loads((here/'actual211-root-completed-audit-v18.json').read_text())
checkpoint=f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039; continuing all available parallel
  work until usage exhaustion, not paused. This supersedes earlier guardv2/cache-only
  and next-provider-diagnostic statuses below. EXACT7 actual guard18 ADOPTED under
  published4146 claim: paper_guard/memory_store/ctl virtual_account +riskpolicy/fee/
  StageA fixtures +NEW native_guard_policy test. Bundle4542605c; adoption3da46e9b.
  Actual statics Ruffcheck/format/strictmypy3all0 receipt38ae770f, then normal CLI
  R11-GUARD-BINDING-ACTUAL211/run0001 GREEN211,0skip/deselect/errors. Runtime
  {root_focus['seconds']}s, maxRSS{root_focus['max_rss_kib']}KiB. Root{proofs[here/'actual211-root-completed-audit-v18.json'][:8]}
  +independent{proofs[here/'actual211-independent-completed-audit-v18.json'][:8]} CLOSED BEFORE these edits,
  all969 source/SAME2/snapshot970/hashonly ignored app setting exact. Other962
  original files unchanged through actual audit; no config contents read/mirrored.
  Guard semantics: original prepare-private cutset, original owner once-cell and
  one-time metadata binder. Actual installed sameowner/root/config/receipt/initial
  financial anchor required, including true ceiling/facts/origin. Initial validator
  unchanged; False/ENDED alone cannot authorize. First financial commit closes
  source; original duplicates/reductions/rejected audit remain source-free. No
  nonflat renewal/DTOauthority/reseed/clock weakening. Callback traversal/descriptor
  gaps fixed before finalcutset; original29functions preserved under exactAST proof.
  All old testassertions retained. Cache sourcev14/17 unique211 =52priorPASS +159
  repairedPASS disjoint; actual211 above is a fresh final18 normal installed run.
  Preserve v14 RED52PASS+1FAIL/123notrun: second anchor-test approval hit real
  POSITION_CONFLICT from its first reservation. Repair only that test via genuine
  reducing audit before second real approved candidate. v17union audit ea4de7c5,
  peer0650cc17. Originalsource causal1 expected functional DIDNOTRAISE InvalidCommit
  proves original gap; audit6bcb3b4e. No import/collection error counted as kill.
  Final5CRLF Ruffformat RED59844c48 preserved. v18 ONLY5CRLFtoLF normalization,
  fullASTincludinglocations+compiledcodebytes proof4dc5c5a0, finalRuff10all0
  71faa72b; cache pytest remains14/17, not invented18. Actual18 fresh211 above.
  Configured6 prior wholeGREEN24109/EACH A/B at a864 remains accepted, no rerun.
  NEXT commit actual7+thisHF/answers, ordinarysync, verify cleanpublishedHEAD;
  fresh969/SAME2/snapshot970 freeze then ONE authoritative normal whole gate
  R11-GUARD-BINDING. EXPECTED24165/EACH A/B (24109+56), NOT observed yet.
  Preserve original5failed3collect115skip/leg+6mypy, ledger0e2b8548/baseline41f3dfa9.
  No guardcomponent acceptance until whole terminal+root/independent raw audits.
  Whole helper first replacement-count metadata assertion stopped before outputs;
  preserved initial script, fixed expected2occurrences only, no test/source change.
  FullR11/complete69/effective18P/engine evaluate-recheck/nativeUTC quality/nonflat/
  durable orders/protection/economic evidence remain INCOMPLETE. Read-only updated
  boundary7662b420 identifies frozenraw quality+hysteresis before trueM0/U/M1 as
  next producer; worker scope proposal only, no actual claim or compiler shortcut.
  SECURITY ENTRY primitive cache82 accepted root6249f127 packet11a08393/source1e4c:
  82/EACH A/B x64+ARM/statics3;10functional mutants ran preceding test80 with same
  finalsource, newownlocals2 cases separatelyfresh82. All32/base30rawexact/456pins.
  Original held K_entry/keyid/AAD+releasedborrow/privateplaintextsnapshot before
  nonce, finallywipe; namespace/name/keyid bound, caller owns Secret. Literal35B
  golden independentHMAC/AAD uses SAMEAES backend. No immutable erasure/isolation.
  INDEX codec packet041aac7a/source24c47ac3/test34a1dd2f independently CLEAR root
  9e8699f0+peer4864945e. Fresh171/EACH A/B x64+ARM/statics3;baseline13+13functional
  mutants1FAILeach/0errors. All34/base32rawexact/317evidence+8externalpins verified;
  own-frame/hooks privacy, strict canonicalJSON/URLunpaddedbase64/nativeu64/context,
  depth3/512records and1048496-byte exact preallocation budget checked. Updated<
  created allowed, no clock. Structuralcipherdata !=authentication. Prior static
  RED snapshots retained, no old suites rerun. These are root-selected defaults,
  not new useranswers or actualSI3 adoption. Agent implements composition-v1 only
  under523b043d: four bytes-only file/record wrappers, base34exact+2newfiles,
  parser/key/auth precedence, explicitnamespace/timestamps, capture before nonce.
  Composition review/runtime pending. No fileIO/clock/runtime/actualgrants/MANIFEST.
  SI3 waitsP4-V/placement+grant reconciliation; atomicwriter/flock/generation/
  rotation/rootintake/Linuxruntime/mandatorymail/outsideheartbeat remain INCOMPLETE.
  PROVIDER v6 finalJOB_FAILED/version15.005s/zerooutput/reaped/source6c8320e1,
  result01858dfd/root9879766c+peer93423ef9 unchanged. SSH returned, no causal link
  proven; D four sampled instants only. Enum-only vendor rerun declined after
  bounded proposalb77e4c1f/rootdisposition: low information gain, expensive repeated
  extraction. No newcandidate/manifest/deploy/retry/tuning/account/model/LIVE.
  Installation remains incomplete; reconsider only concrete decision-sensitive
  changedcondition. No new router work in this checkpoint.
  Publication prior terminal+opaque selected410/422 rawexact at d992/statee95b;
  missing12 publicfixturecopies share2 hashes with already published exact
  recoveryrecipe0db94689/helperd30c2582/proofd5572e73; no filter bypass or fullcache
  completeness claim. Next ordinarysync publishes additive new cache proofs,
  then selected additive readback; do not repeat unchanged410 proof.

'''
text=old[hf].decode()
old_summary='''  ربط حارس المخاطر التالي داخل cache فقط، وأول حالتين PAPER/SIM ناجحتان؛ المصفوفة
  الكاملة والمراجعات تالية. أضيف ادعاء العمل الدقيق لسبعة ملفات قبل أي تعديل فعلي.'''
assert text.count(old_summary)==1
text=text.replace(old_summary,'''  اعتُمد تعديل حارس المخاطر فعليًا ونجحت211 حالة مركزة بعد المراجعتين؛
  الاعتماد النهائي لهذا الجزء ينتظر البوابة الشاملة. خزنة Linux تتقدم داخل cache:
 82 حالة لتشفير القيم و171 لترميز الفهرس على x64 وARM، وربطهما جارٍ.''',1)
marker=re.search(r'(?m)^## Now .*\n',text)
assert marker
text=text[:marker.end()]+checkpoint+text[marker.end():]
lines=text.splitlines(keepends=True)
for n,line in enumerate(lines):
    if line.startswith('| P4 chunk B (R8-R14'):
        cells=line.split('|')
        cells[3]=' ACTIVE SAME R11. Configured6 ACCEPTED wholeGREEN24109/leg a864. Claimed guard7 now actual18 adopted/adoption3da46e9b; statics3all0+actual211GREEN/root+peer CLOSED. NEXT source checkpoint/sync/fresh969+SAME2/970 freeze then one wholeR11-GUARD-BINDING expected24165/leg, not yet acceptance. Native quality time proposal only; fullR11/ENTRY/nonflat/durable/economic incomplete. '
        lines[n]='|'.join(cells)
    if line.startswith('| Official provider account/subscription login'):
        cells=line.split('|')
        cells[3]=' ACTIVE SAME. v6 finalJOB_FAILED/version15.005s/0output/reaped; source/result identity+root9879766c/peer93423ef9 exact, no install/causeUNKNOWN. Bounded diagnostic disposition declines low-value enum-only rerun; no new launch/deploy/tuning/account/model/LIVE. Reconsider on concrete changed condition. '
        lines[n]='|'.join(cells)
index_text=old[index].decode()
first=index_text.splitlines()[0]
index_text=index_text.replace(first,'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: configured whole24109 accepted; actualguard211GREEN/statics3, whole24165 expected pending; vault82+codec171 root/peer CLEAR cache, composition active; v6 FAILED/no retry/causeUNKNOWN (2026-10-22)',1)
note_text=old[note].decode()
ends=list(re.finditer(r'(?m)^---\r*$',note_text))
assert len(ends)>=2
at=ends[1].end()
note_text=note_text[:at]+'\n\nCURRENT '+stamp+' SAME win-naji/Codex01a16039.\n'+checkpoint.lstrip().removeprefix('- ')+note_text[at:]
answer_text=old[answers].decode()
assert 'المستخدم: «كمل كل شي تقدر بالتوازي الى ان ينتهي الرصيد».' in answer_text
answer_text+='\nFurther same-day emphasis: «احرق التوكينز حرق اشتغل بالتوازي عندك كثير مهام تقدر تسويها بالتوازي ماتاثر على بعض». Use all available independent work slots productively within these same scopes; dependency gates/source freezes remain ordered. No artificial token spending or change to product limits is required.\n'
updates={hf:''.join(lines).encode(),index:index_text.encode(),note:note_text.encode(),answers:answer_text.encode()}
assert all(p.read_bytes()==v for p,v in old.items())
backup=here/'actual211-checkpoint-preimages'
backup.mkdir(exist_ok=False)
for n,(p,data) in enumerate(old.items()):
    (backup/f'{n}-{p.name}').write_bytes(data)
for p,data in updates.items():
    p.write_bytes(data)
out=here/'actual211-checkpoint-root-v18.json'
assert not out.exists()
out.write_text(json.dumps({'stamp':stamp,'before':{str(p):hashlib.sha256(v).hexdigest() for p,v in old.items()},'after':{str(p):sha(p) for p in updates},'proofs':{str(p):v for p,v in proofs.items()},'same_existing_memory_in_place':True,'whole_acceptance':False},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'stamp':stamp}))
