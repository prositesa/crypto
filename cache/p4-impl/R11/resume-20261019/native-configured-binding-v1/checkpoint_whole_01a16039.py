"""Update the existing shared handoff/memory only after both full audits closed."""
import hashlib
import json
from pathlib import Path
import re

repo = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze = json.loads((here / 'whole-before-01a16039.json').read_text())
assert all(sha(repo / name) == digest for name, digest in freeze['pins'].items())
assert all(sha(Path(name)) == digest for name, digest in freeze['shared_memory_pins'].items())
audits = {
    'whole-root-audit-01a16039-v1.json': 'c2290d0e3d4222a9de6ebe004d7fcf5c3b1481e2d9a67710eb7fb3108e7271f2',
    'whole-independent-completed-audit-01a16039-v1.json': '373b157bb2908c6f5e2f54e48ac6b090208ddf377e4f958e9f6f6def7196718e',
}
assert all(sha(here / name) == digest for name, digest in audits.items())
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
hf, index, note = repo / 'docs/HANDOFF.md', memory / 'MEMORY.md', memory / 'project_ai-trader-desktop.md'
before_bytes = {p: p.read_bytes() for p in (hf, index, note)}
before = {str(p): sha(p) for p in before_bytes}
text = before_bytes[hf].decode()
start = text.index('  تحديث2026-10-22: بوابة الجدوى السابقة')
end = text.index('\n\n- 2026-10-21، استكمال Codex', start)
text = text[:start] + '''  تحديث2026-10-22: بوابة ربط إعدادات المخاطر GREEN24109 لكل تشغيل، والتدقيقان
  مغلقان مع ثبات968 ملفًا والذاكرة. اعتُمد هذا الجزء المحدد؛ بقية R11 غير مكتملة.
  ربط حارس المخاطر التالي داخل cache فقط، وأول حالتين PAPER/SIM ناجحتان؛ المصفوفة
  الكاملة والمراجعات تالية. أضيف ادعاء العمل الدقيق لسبعة ملفات قبل أي تعديل فعلي.
  DeepSeek v6 نُقل عبر المزامن المعتاد وقُبل بدء التشخيص، ثم تعذر اتصال SSH لاحقًا؛
  النتيجة الفعلية غير معروفة. لا تثبيت أو حساب أو استهلاك نموذج مُثبت.
  خزنة Linux: قارئ الترويسة واشتقاق المفاتيح اجتازا فحوصهما المركزة داخل cache؛
  غلاف التشفير التالي قيد التجهيز، والتخزين الذري والبريد والنبض الخارجي غير مكتملة.''' + text[end:]
marker = re.search(r'(?m)^## Now .*\n', text)
assert marker
checkpoint = '''
- 2026-10-22 02:00 Riyadh SAME win-naji/Codex01a16039: configured-risk custody
  component ACCEPTED at published a8646444535fcdfc25b311216bf69f262e2c1163 only.
  Normal authoritative R11-CONFIGURED-BINDING/run0001 GREEN; host2074.64s;
  A24109/2055.7s and B24109/2061.3s, each original5failed3collect115skip/0deselect;
  original6mypy diagnostics, other tools0, ledger/baseline unchanged. Root c2290d0e
  and independent373b157b verify all16 raw failure fingerprints/IDs, skip counts,
  exact968 tracked/SAME2 and snapshot969 before/after b240fa11, including HASHONLY
  existing ignored app-setting extra. Both audits CLOSED BEFORE these shared edits.
  Earlier actual148/root2d73+peer290f and cache148 evidence reused, no reruns/waivers.
  This accepts configured6 association only, not complete R11/ENTRY/evaluate/recheck/
  complete69/effective18P/nonflat renewal/durable orders/economic or Linux vault/mail.
  CLAIM SAME next exact7 BEFORE ACTUAL CODE: src/trader/risk/paper_guard.py,
  src/trader/risk/memory_store.py, src/trader/admin/ctl/virtual_account.py,
  tests/unit/ctl/test_native_risk_policy_binding.py,
  tests/unit/ctl/test_paper_fee_wiring.py, tests/unit/ctl/test_stage_a_wiring.py,
  NEW tests/unit/ctl/test_native_guard_policy_binding.py. Same root+r11 helper,
  no other session's work. Goal ties declared ceiling/guard/origin to actual original
  PaperGuardOwner installed source and initial financial anchor. Preserve initial
  validators/read/control/finalizer, first-financial-commit closure, duplicates and
  source-free reductions. Proposed private cutset, one owner-local once-cell and
  module-completion metadata binding are cache-only; declared __init__/prepare/layout/
  native inventory insertions require AST proofs. No new source store/public DTO,
  GR1/clock/profile renewal or generic False/ENDED permission. Preserve original tests.
  Guard cache v1 a7cd84aa had missing mapping-entry custody and remains unadopted;
  v2 bundle081991e7 fixes finite original proxy key/value/length identities. Genuine
  finalized PAPER+SIM positive2 PASS14.62s with normal installed imports/4GiB/networknone,
  host7f0c94ec/inner2f891e0e, source968/SAME2 stable. AST c565f9cc preserves29original
  functions under declared insertions, all old assertions and fixtures; no matrix,
  statics, actual adoption or whole guard acceptance yet. NEXT cache adversarial
  substitutions/donations/equally-mutated graph/real closure/CAS/duplicate/reduction
  matrix +statics+independent peer; only then exact adoption/actualfocus/newwhole.
  PROVIDER v6-v2 source6c8320e1 (95943B) local packetfbe679ac, root92163b46,
  peer9d3f4e5d: Linux46PASS; Windows3PASS43POSIXskip; actual sterile ARM missing/full
  CLI PASS with756B FAILED and5557B diagnostic-success receipts, installedfalse/
  installnull,5/2 bad-receipt status controls/no relaunch/restoreexact. c9 limited
  epoch d9daaa22 remains preserved; failed-status-reader schema gap fixed in6c,
  all timer/proc/runner functions exact and old36+3tests preserved. Harness epochs
  ed191(unit/Windows) vs9d5(actual/current) one missing-host-timeout75->200 expression
  only, addendum ba9be2a7; product900/90/version15/cleanup2/5/limits unchanged.
  Exact16 manifest34a62350 activated7dd4e7c6 after root5896ad14+peer7d8f272a+precopy
  c04f800a; previous15 entries/settings/source/jobs preserved. Manual normal deploy
  attempt1 exit1/80.077s because LOCAL live sync lock held; no lock break/retry/kill.
  Ordinary background watch262 reports v6 deployed after test/copy/start-after,
  then post-copy inventory SSH timeout. Preserved watch receipt8158948b. Pure status
  poll1 at22:57:15UTC exit255/10.033s/stdout0/stderr89hash01ce99e9 only: UNKNOWN,
  no raw stderr retained. Actual v6 runtime/terminal/cause NOT established; no
  installed success. Read helpers93ccd843/83c3b71a under remote5/transport35/output32KiB
  are READ ONLY; no starts, oldPID inspection or vendor/account calls. NEXT backoff
  pure status poll2, then terminalidentity if terminal/source6c/old v1+v5/locks/absence
  exact; analyze observed-thread-only samples honestly, no resource tuning/relaunch.
  SECURITY CACHE ONLY: header125 rootdb8b531e closed; subkeys packet887b03a1,
  sourcebf239907/test5d34e486, root e32d25c8 verifies28 source/base26 exact,39new
  A/B x64+ARM/statics3/7new functional mutants. Three HKDF-SHA256 saltNone literal
  domains32/32/16 independent HMAC/RFC oracle; caller master unchanged, owned mutable
  buffers wiped even foreign exceptions, opaque library copies NOT wipe-guaranteed.
  No old foundation test rerun/credit transfer. Separate subkeys placement/grant
  reconciliation remains before actual adoption. Next authenticated opaque payload
  scope0c414ee3 approved CACHE ONLY envelope.py+newtests+two own-error additions,
  full64-headerAAD/physical1MiB/nonce12. Parser first; finite native tuple of exact
  Subkeys, emptyKEY_MISSING/unmatchedKEY_WRONG/matchingbadAEAD FILE_CORRUPT. No cause
  inference from KEY_WRONG, no JSON/index/entry/filewriter/rotation/root runtime.
  Preserve TW2 exclusion of Pydantic and unresolved original JSON binary/order/
  timestamp/placement details, SI3afterP4-V/AR-SB-02 debt. Mandatory mail and external
  outage heartbeat remain incomplete, no delivery claimed.
  CONTINUITY third selected readback at maina864/stateffdfedec gives79/83 rawexact;
  sole4 public fixture files are filter-blocked but already exact recoverable from
  published recipe/helper/proof root18a440ae. v5 identity now mirrored exact. Extended
  selected checker prepared for new proofs; normal sync/readback follows this
  checkpoint. No entire-cache claim/filter override/transcript/config import.
  User's continue-all-in-parallel-until-quota instruction remains active; same
  original checkout/shared memory, no branch/worktree/provider memory/takeover install.

'''
text = text[:marker.end()] + checkpoint + text[marker.end():]
lines = text.splitlines(keepends=True)
for number, line in enumerate(lines):
    if line.startswith('| Official provider account/subscription login'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME. v6 source6c local46+actualCLI/root+peer CLEAR, additive16 normal watch262 deployed/start accepted; later SSH timeout/poll1 UNKNOWN. No installed/runtime success or cause claimed. Backoff pure status/identity next, old v1/v5 unchanged; no account/model/LIVE. Existing cache/manifest/docs owned. '
        lines[number] = '|'.join(cells)
    if line.startswith('| P4 chunk B (R8-R14'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME R11. Configured6 component ACCEPTED wholeGREEN24109/leg at a864/rootc229+peer373/source968/SAME2 exact. CLAIM nextguard7 paths asNow BEFOREactualcode; cachev2 positive2PASS/AST only, matrix/statics/peer pending. Initial anchor closure and old assertions retained; fullR11/ENTRY/nonflat/durability/economic incomplete. '
        lines[number] = '|'.join(cells)
new_index = before_bytes[index].decode()
first = new_index.splitlines()[0]
new_index = new_index.replace(first, '- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: configured component whole GREEN24109/root+peer; next guard7 claimed/cache2 positive; v6 watch262 deployed/status UNKNOWN SSH; vault header/subkeys cache (2026-10-22)', 1)
new_note = before_bytes[note].decode()
ends = list(re.finditer(r'(?m)^---\r*$', new_note))
assert len(ends) >= 2
at = ends[1].end()
current = '''

CURRENT 2026-10-22 02:00 SAME win-naji/Codex01a16039: configured6 component ACCEPTED
at a864 only, normal wholegate R11-CONFIGURED-BINDING GREEN24109 EACH A/B, original
5failed3collect115skip each/6mypy only. Root c2290d0e+independent373b157b closed allraw,
968/SAME2/snapshot969/hash-only ignoredextra BEFORE current HF/memory edits. No gate
waiver or repeat needed. FullR11/ENTRY/evaluate/recheck/nonflat/durability/economic debt.
Next exactguard7 CLAIM in HF beforeactualcode: paper_guard/memory_store/ctlvirtual,
existing native-risk-policy/fee/StageA tests +new native-guard-policy test. Cacheonly
v2081991e7 genuine finalized PAPER+SIM2PASS14.62s/ASTc565f9cc; matrix/statics/peer pending.
Keep initial validators/read/finalizer/financialanchorclosure; no generic ENDED authority,
new policy DTO/renewal. V1 missing proxy entries preserved;v2 retains original entries.
DeepSeek v6-v2 source6c8320e1 local46Linux/3Windows43skip+realCLI/root92163b46/
peer9d3f4e5d CLEAR diagnostic-only. Fixed persistedfailure schema; originalc9limited
kept. Manifest16 34a62350 activated7dd4e7c6 with old15/settings exact/root5896+peer7d8.
Normal watch262 test/copy/start says deployed; subsequent SSH timeout and purepoll1
exit255/10s => runtime/terminalUNKNOWN, not installed/cause. Manualattempt1 local
synclockbusy80s, no break/relaunch/kill. Next backoff purestatus then identity/source6c/
old v1/v5/hash/mode/locks/absence; samples observed-thread-only, no tuning/account/model.
Vault cache: header125 rootdb8b closed; subkeys887b/sourcebf23/test5d34/root e32d25
39new A/B x64+ARM,3statics/7functionalmutants,base26 exact. Mutable buffers wiped;
opaque AESGCM/library copies no wipe guarantee. New opaque authenticatedpayload scope
0c414ee3 approved CACHE envelope+tests+fixederrors only, fullheaderAAD/1MiB/nonce12.
No fullJSON/index/entry/filewriter/rotation/root/mail/heartbeat. TW2/Pydantic/placement/
JSON encoding/order policy gaps explicit before actual SI3 adoption; no grant waiver.
Publicationthird79/83 at a864/stateffdfedec, only4filtered publicfixtures exactrecoverable
via prior published recipe/root18a440ae. Extended normalselectedcheck follows sync;
never entirecache assertion. Same Claude files, old notes historical; latest HF wins.
User says continue all possible in parallel until quota; no new checkout/branch/memory.
'''
new_note = new_note[:at] + current + new_note[at:]
updates = {hf: ''.join(lines).encode(), index: new_index.encode(), note: new_note.encode()}
assert all(p.read_bytes() == before_bytes[p] for p in updates)
for path, data in updates.items():
    path.write_bytes(data)
target = here / 'checkpoint-whole-01a16039.json'
assert not target.exists()
target.write_text(json.dumps({'before': before, 'after': {str(p): sha(p) for p in updates},
    'both_whole_audits_closed_before_edits': audits, 'same_files_in_place': True,
    'next_guard7_claim_before_actual_code': True}, indent=2) + '\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target)}))
