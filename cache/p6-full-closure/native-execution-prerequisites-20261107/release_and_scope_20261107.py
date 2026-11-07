"""Checked, compare-before-write coordination; never invokes a router command."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-installed-metadata-20261107'
CALLER = Q / 'installed-metadata-9c901-v1/run_installed_once.py'

def run(*args):
    return subprocess.check_output(args, cwd=ROOT, encoding='utf-8').strip()

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

assert run('git', 'status', '--porcelain') == ''
assert digest(CALLER) == 'aa327f17bb886ca7bee4ba8139566ed113d59e34da3524c3fec9a3aed1fed283'
assert digest(CALLER.parent / 'READONLY_PREFLIGHT_V3.json') == '76857df5b94f6634bffd8a65d0dafc7257d9f808bab0d875acac4d0eead89729'
m = runpy.run_path(str(CALLER), run_name='root_readonly_release_review')
source = m['source_state']()
packet = m['packet_state']()
ordinary = m['ordinary_prerequisite']()
review = m['source_review_prerequisite']()
command = m['parser_proof']()
assert not (CALLER.parent / 'ATTEMPT_STARTED.json').exists()
assert not (ROOT / '.cache/linux-gate' / m['LABEL']).exists()
record = {
    'status': 'ROOT_RELEASE_ONE_FIXED_COMPONENT_INVOCATION',
    'source_head': source['head'], 'source_files': source['files'],
    'caller_sha256': digest(CALLER),
    'caller_v3_readonly_frontier_proof_sha256': digest(CALLER.parent / 'READONLY_PREFLIGHT_V3.json'),
    'packet_sha256': packet['metadata_sha256'],
    'ordinary': ordinary, 'source_review': review, 'command': command,
    'scope': 'Exactly one original official closed installed-metadata native ARM component',
    'preserve_unknown_namespaces': True, 'retry_authorized': False,
    'native_started_by_this_record': False, 'phase_accepted': False,
}
release = Q / 'ROOT_FIXED_CALLER_V3_RELEASE.json'
assert not release.exists()
release.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')

path = ROOT / 'docs/HANDOFF.md'
before = path.read_bytes()
text = before.decode('utf-8')
new_metadata = ('Source9c901713 and the exact eight-payload/168-input packet dbd14580 are frozen. '
    'Root independently reviewed the final fixed caller aa327f17 and its actual postguard failure-frontier proof76857df5; '
    'all original source/archive/ordinary20/review/packet preconditions were requalified read-only. '
    'ONE official sbox-installed-metadata ARM invocation is RELEASED to E11, label P6-INSTALLED-METADATA-9C901-ARM; '
    'target has not yet started at this record. Four-file source review1aee4c2e is CLOSED0 and ordinary20 remains bounded GREEN, without replay. '
    'The fixture precreates the runtime directory; no product mkdir/final image/key/init/slot/phase acceptance. '
    'No independently measured child UID receipt is claimed. Original maintenance18 is separately GREEN and retired; '
    'three earlier unknown namespaces stay untouched. Evidence .cache/p6-full-closure/native-installed-metadata-20261107/ROOT_FIXED_CALLER_V3_RELEASE.json. '
    'Next: E11 runs exactly once, preserves actual native/source/packet afterguards and physical retirement, then integrates the component.')
lines = text.splitlines(keepends=True)
count = 0
for i, line in enumerate(lines):
    if line.startswith('- **P6 native ARM installed role control CURRENT '):
        lines[i] = '- **P6 native ARM installed role control CURRENT (E11 author / Root reviewer / win-naji; PR140):** ' + new_metadata + '\n'
        count += 1
    elif line.startswith('| P6 native ARM installed role control |'):
        lines[i] = '| P6 native ARM installed role control | E11 author / Root reviewer / win-naji; PR140 | ' + new_metadata + ' |\n'
        count += 1
assert count == 2
text = ''.join(lines)
claim = ('CLAIM BEFORE SOURCE, P6 owns src/trader/recon/repairs.py plus WHOLE tests/unit/recon/test_recon_fakebinance.py, '
    'in the existing PR134 continuation. Extend the SAME concrete RepairExecutor with a finite immutable full-VenueScope routing map '
    'to actual already-registered Engine/ProtectionDesk children. Keep one actual Recon/native source/account/job per book+venue, '
    'bind all scopes privately before source start, preserve original global protect-first/reductions/cancels ordering and all legacy paths. '
    'Unknown/unregistered scope remains HELD; never restart/release another scope obligation. No fake wrapper, duplicate per-segment source, '
    'late map mutation, empty flat-state evidence, original timestamp rebasing or new authority. '
    'Root reviewed original concrete repairs class and SCOPED_DESK_LIFECYCLE_PREFLIGHT.json f24fe6cb. '
    'P6 must record the branch claim before these two edits, retain current21 actual RED7P14F, integrate exact fixture repairs d6e07ebc7 and edbad2cc, '
    'and rerun only failed14 after qualified source/fixture review; no7 replay. '
    'Review/full current native acceptance and actual default startup remain OPEN.')
claude = ('TO CLAUDE85437152: your Store runtime and virtual_account/admin_composition ownership stays active; Root/UID do not bypass it. '
    'Please deliver the real existing-owner startup core Writer loan and config generation API already requested in '
    'CLAUDE_STARTUP_STORE_API_REQUEST.json and CLAUDE_CONFIG_GENERATION_API_REQUEST.json under '
    '.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/. '
    'Also claim/deliver the public same-owned paper.db Writer/repository startup lifetime hook (no private _paper/second Writer/lock-held wait); '
    'native_paper pass-through on original build_risk_engine preserving retained virtual owner behavior; '
    'and actual typed AdminServerFactory control owner input for desk/resumer/limits/recon/run_id. '
    'Current constructor accepts ONLY store: no control kwargs API is delivered, and consumers must not invent one. '
    'Agree exact signatures with UID before source; original core_writer500, LIVE authority and E17 limits-only scope remain. '
    'These are concrete shared-file producer requests, not confirmation that Claude has acknowledged or completed them. '
    'Root remains responsible for acceptance and the exact eight-head merge ACK after train5R3 actual GREEN plus native source/pack bridge.')
sync = ('The completed sync attempt91927 exited0 but is PARTIAL: 57032 uploads, 52460 skipped, 0 conflicts, '
    '18444 local deletions refused, router drift5; no allow-deletions used. Code commits are pushed independently. '
    'Do not claim full cache/memory/router mirroring. Existing source recovery and filtered/deferred cache debt remain explicit.')
now = '\n'.join([
    '- **ROOT to Claude85437152 required producer handback CURRENT:** ' + claude,
    '- **P5 scoped Recon repair ownership CURRENT:** ' + claim,
    '- **Shared sync actual terminal CURRENT:** ' + sync,
]) + '\n'
anchor = '## Now (current entries only)\n\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + now, 1)
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(table) == 1
text = text.replace(table, table + '| P5 scoped Recon repair ownership | P6 author / Root review / win-naji | ' + claim + ' |\n', 1)
old_summary = '- ROOT تخطيط الأوامر اجتاز65 اختبارًا ومراجعته مغلقة.'
summary_line = next(x for x in text.splitlines() if x.startswith(old_summary))
text = text.replace(summary_line, '- ROOT ثبّت قرار التحقق من العقود الفعلية قبل التنفيذ. تخطيط الأوامر65 ناجح؛ إثبات الصلاحيات اجتاز20 ومراجعته مغلقة وأُطلق تشغيل واحد له على الراوتر. ربط التشغيل الأخير7 ناجح و14 فشل بسبب تهيئة الاختبار؛ الإصلاحات محفوظة، والإعادة للحالات الفاشلة فقط. ٥ و٦ مفتوحتان والمزامنة الأخيرة جزئية.', 1)
assert path.read_bytes() == before, 'shared HANDOFF changed; do not overwrite another assistant'
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: release fixed metadata proof and scoped repair ownership'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
head=run('git','rev-parse','HEAD')
assert run('git','ls-remote','origin','refs/heads/main').split()[0] == head
print(json.dumps({'head':head,'release_sha256':digest(release),'native_started':False}))
