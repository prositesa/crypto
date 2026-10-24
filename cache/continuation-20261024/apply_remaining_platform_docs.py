from pathlib import Path
import ast
import hashlib
import json
import subprocess
import tomllib

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024'
out = base/'linux-runtime-reconciliation/platform-docs-applied-v2'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=t, text=True, encoding='utf-8').strip()
peer = base/'linux-runtime-reconciliation/reference-candidate-v4/mv14-source-review.json'
assert sha(peer) == '971fd1c9d041ca555835259430852c7d892f871303aab1249a71325c34795096'
references = base/'linux-runtime-reconciliation/reference-candidate-v4/source-ready.json'
assert sha(references) == '05018c31824e71fcb1637f032d67f3b6e093ba07c782021ef04dde298420ca74'
records = json.loads(references.read_text(encoding='utf-8'))['records']
secondary = base/'windows-runtime-doc-audit/secondary-reconciliation-proposal/v3/source-ready.json'
assert sha(secondary) == 'faad866a03f90430737c802c1f2464ca5187140003cb12c1d09da38b623f3a12'
secondary_data = json.loads(secondary.read_text(encoding='utf-8'))
for pins in secondary_data['source_pins']:
    name = pins['path']
    records.append({'path': name, 'before_sha256': pins['original_sha256'], 'after_sha256': pins['candidate_sha256'], 'candidate_path': str(secondary.parent/'candidate'/name)})
meta = base/'linux-runtime-reconciliation/metadata-candidate'
mp = json.loads((meta/'proposal.json').read_text())
records.append({**mp, 'candidate_path': str(meta/'candidate/pyproject.toml')})
assert len(records) == 18
assert len({r['path'] for r in records}) == 18
assert not git(tree, 'status', '--porcelain')
for rec in records:
    target = tree/rec['path']
    candidate = Path(rec['candidate_path'])
    assert sha(target) == rec['before_sha256'], rec['path']
    assert sha(candidate) == rec['after_sha256'], rec['path']
    preserved = out/'originals'/rec['path']
    preserved.parent.mkdir(parents=True, exist_ok=True)
    preserved.write_bytes(target.read_bytes())
for rec in records:
    target = tree/rec['path']
    assert sha(target) == rec['before_sha256']
    target.write_bytes(Path(rec['candidate_path']).read_bytes())
now = '''## Now (single current state; 2026-10-25; owners remain on the work board)

- **Current user priority: correct Windows information and its actual runtime dependency.**
  All product runtime belongs on Linux in the CCR2116 containers. The laptop is for development,
  builds, Linux tests, sync and browser access. No deployment or full-runtime completion is claimed.
- **Platform documentation corrected and independently reviewed on codex/linux-runtime-reconciliation.**
  Master/ARCH source73832bcc is retained; another16 platform documents and pyproject/contract
  display guidance are applied in this commit. ROOT14final05018c31 / peer971fd1c9 and MV3v3faad866a
  bind exact source bytes. Research/old answers are locally historical, not current Linux evidence.
  The pyproject parsed structure is identical except one name and three guidance strings; its
  fixture AST differs only by that same name. No runtime source, dependency or rule was changed.
  Original bytes remain in Git and shared cache. NEXT publication/merge is still pending.
- **Actual Windows dependency remains OPEN:** source audit a4761f4a found ctl/entry.py and
  vault/__main__.py importing/constructing WindowsVault/Win32. Corrected prose does not fix code.
  Q-SI3-1/A3 authorizes the CORE Linux vault/current KeyManager until SI9, plus separate SI3
  code sharing format/KAT DATA only; no shim, cross-import or locked-INVARIANT exception.
  KR4 exact12 candidate35623568 is frozen, Ruff/format GREEN; actual-worktree mypy/native0.
  Handoff_audit owns exact4 transaction/error/IO/state files, candidate under review, not accepted.
  Source claims released by canonical sync88210 EXIT0 atb4e88a1a/up7/conflicts0. Existing reader/
  private-atomic kernels are reused; public5s flock/CRUD/init/rotation/prev+10backups/restore
  need their actual owner evidence. ROOT owns CLI/process_guard/integration planning; exact source
  claims must precede that implementation. Historical SI3 candidate1429 is not CORE acceptance.
- **Phase4 is CLOSED/published/merged PR9 bcdf167c2.** Retain accepted native pair,40x10k,H4,
  qualified ARM and literal exit API. Actual publicCHECK remains REJECTED; noLIVE authority.
- **PR10/PR14 remain RED.** PR10 sourceb3dd/1291pins/raw02377b77 has6newStageA findings;
  diagnostic5c918 selected6PASS/rawda5b9e7a did not reproduce them or prove a fix. PR14 source1b1/
  1283pins/raw4b1b5beb has2newuniqueR12 failures; observerproposaleb93 remains cache-only/native0.
  Original whole gates are terminal; do not restart or repeat passed evidence without new cause.
- **P5/P6 saved while platform correction takes priority.** PR13 server component65LinuxPASS
  (53new12affected)/1360pins/raw7d379cc0/peer39d5c4c8 retained; IMAGE/SF1/charter/authorityledger/
  toolobserver/contextadapter/fullPhase6 OPEN. PR15 models qualified148union (143retained+5fixed)/
  1292pins,IDs94,write426+2OP4x10k retained. UserEvent2frozen9c0276d9/staticGREEN/peer58054ea2,
  133expected/native0; STREAM78c4b21f/VenueEvents97534bb0 proposals unapplied; fullPhase5 OPEN.
- **Handoff discipline:** PR16 merged0d8f68d6. Each meaningful repair/result/review/merge updates
  this single current Now, the summary and its row in the same commit with evidence/owner/NEXT.
  Original CRYPTO owns cache/sync and existing Claude memory; no provider-specific memory.
  Accounts/subscriptions are deferred until the end. Refused7697 cache deletions stay preserved.
- **NEXT:** publish and merge the reviewed docs/metadata correction, then update the canonical
  checkout/shared memory. Review/apply the sealed Linux vault components and continue real CLI
  integration with focused meaningful Linux/ARM checks; no full-migration claim before acceptance.

'''
summary = '''## ملخص للمستخدم (Arabic summary for the user)

- التشغيل المعتمد كله على Linux في حاويات الراوتر؛ اللابتوب للتطوير والفحوص والمزامنة والتصفح فقط.
- صُححت المواصفة والمعمارية ومراجع التشغيل والأمان والنشر، مع مراجعة مستقلة وحفظ الأصول؛ النشر والدمج التاليان لم يُنفذا بعد.
- اعتماد CLI الفعلي على WindowsVault ما زال إصلاحًا تقنيًا مفتوحًا. مكونات خزنة Linux محفوظة قيد الدمج والفحص؛ لا ادعاء باكتمال التشغيل أو النشر.
- الرابعة مكتملة وPR9 مدموج. عمل الخامسة والسادسة وأدلته محفوظة؛ PR10 وPR14 ما زالا RED، دون إعادة الفحوص الناجحة.

'''
row_states = {
 'Linux platform reference reconciliation': 'CLOSED bounded documentation correction in this commit: ROOT14final05018c31/independentpeer971fd1c9. Exact13docs plus one matching contract display literal; current Windows/noVPS/laptop/provider-kill statements corrected, original research/answers locally historical. No runtime code or financial/authentication policy changes. Publication pending.',
 'Linux runtime import-contract guidance': 'CLOSED bounded metadata correction: pyproject4a8dfab9; parsed TOML identical except1name+3guidance strings; fixture AST identical except matching name. No module lists, settings, dependencies, grants or bans changed. Independentpeer971fd1c9; publication pending.',
 'Linux runtime secondary documentation': 'CLOSED bounded docs: SECURITYf3a899a5/DEPLOYMENTb387bc20/GLOSSARYf23e33fd from MVv3faad866a, ROOT reviewed corrections. Original DP header17lines and protectedGLfinancial/code/ID/tool sections exact; current Linux/A3/IPC/recovery target, retired Windows recipes historical. Backend/deployment OPEN; publication pending.',
 'Linux-only runtime reconciliation (Windows remnants)': 'Documentation corrected and independently reviewed on codex/linux-runtime-reconciliation; publication pending. Actual ctl/entry.py+vault/__main__.py WindowsVault dependency OPEN. A3 authorizes CORE Linux vault untilSI9/sharedKAT/noCrossImport. ROOT coordinates exact source claims, focused native evidence and honest final closure.',
 'Linux L6 CORE format/key reuse (A3)': 'FROZEN exact12 candidate35623568;94mappedsource nodes and399assertions preserved, Ruff/format GREEN. ActualWT mypy/native0; no old1429 replay or fullL6 claim. ROOT applies reviewed pins with frozen errors dependency after docs publication. Released sync88210EXIT0; ownerkr4_review.',
 'Linux L6 public transaction owner (A3)': 'ACTIVE exact4 filevault.py/errors.py/test_file_vault_io.py/test_vault_states.py, b609e238 design/cached implementation under review. Claim released sync88210EXIT0. Reuse held authenticated reader/private atomic kernels; approved real5s Clock+25ms waits, authenticated generation restore, truthful postcommit states. FullCRUD/init/rotation/prev+10backup/restore/native acceptance remains OPEN.',
}
updates = []
for number, t in enumerate((tree, root)):
    hand = t/'docs/HANDOFF.md'
    raw = hand.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    a = text.index('## ملخص للمستخدم')
    b = text.index('## Now (', a)
    text = text[:a]+summary+text[b:]
    a = text.index('## Now (')
    b = text.index('## Work board (', a)
    text = text[:a]+now+text[b:]
    lines = text.splitlines()
    for task, state in row_states.items():
        matches = [i for i, line in enumerate(lines) if line.startswith('| '+task+' |')]
        assert len(matches) == 1, task
        i = matches[0]
        parts = lines[i].split('|')
        parts[3] = ' '+state+' '
        lines[i] = '|'.join(parts)
    text = '\n'.join(lines)+'\n'
    assert hand.read_bytes() == raw
    hand.write_text(text, encoding='utf-8', newline='\n')
    paths = [*[r['path'] for r in records], 'docs/HANDOFF.md'] if t == tree else ['docs/HANDOFF.md']
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: reconcile remaining Windows runtime references with Linux router target'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
result = {'updates': updates, 'applied_paths': records, 'independent_peer_sha256': sha(peer), 'secondary_v3_sha256': sha(secondary), 'root_reference_final_sha256': sha(references), 'meaningful_native_tests_or_replays': 0, 'runtime_migration': 'OPEN', 'publication': 'PENDING_PR'}
(out/'receipt.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8', newline='\n')
print(json.dumps({'updates': updates, 'paths_applied': len(records), 'peer': sha(peer), 'native_tests': 0, 'publication': 'PENDING_PR'}), flush=True)
