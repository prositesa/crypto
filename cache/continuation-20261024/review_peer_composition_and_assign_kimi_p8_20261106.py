from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/peer-loop-composition-v1'
K = ROOT / '.cache/phase8-kimi-assignment-20261106'
K.mkdir(exist_ok=True)

def checked(*args):
    return subprocess.check_output(args, cwd=ROOT, encoding='utf-8').strip()

def blob(head, path):
    return subprocess.check_output(['git', 'show', head + ':' + path], cwd=ROOT)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def dump(x):
    return ast.dump(x, include_attributes=False)

def emit(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

test = 'tests/unit/adapters/test_gate_face_send_window.py'
old = ast.parse(blob('c942a6bbcdee5e11a83fc4a178d4e5a74a1b0981', test).decode('utf-8'))
source = '33440ede9025ba202fe2daf1275fb0afc4fcbfa1'
new = ast.parse(blob(source, test).decode('utf-8'))
find = lambda tree, name: next(x for x in tree.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name)
of, nf = find(old, '_root_native_gate_data_case'), find(new, '_root_native_gate_data_case')
ot, nt = next(x for x in of.body if isinstance(x, ast.Try)), next(x for x in nf.body if isinstance(x, ast.Try))
owned = next(x for x in ast.walk(ot) if isinstance(x, ast.With) and isinstance(x.items[0].context_expr, ast.Call) and isinstance(x.items[0].context_expr.func, ast.Name) and x.items[0].context_expr.func.id == 'native_machine_risk')
assert [dump(x) for x in owned.body] == [dump(x) for x in nt.body[3:]]
assert [dump(x) for x in ot.finalbody] == [dump(x) for x in nt.finalbody]
oa = [dump(x) for x in sorted((x for x in ast.walk(old) if isinstance(x, ast.Assert)), key=lambda x: (x.lineno, x.col_offset))]
na = [dump(x) for x in sorted((x for x in ast.walk(new) if isinstance(x, ast.Assert)), key=lambda x: (x.lineno, x.col_offset))]
assert len(oa) == 135 and len(na) == 136 and na[:135] == oa
for node in old.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in {'_root_native_gate_data_case', '_root_native_gate_data_cases'}:
        assert dump(node) == dump(find(new, node.name))
assert not checked('git', 'diff', '--name-only', 'c942a6bbc', source, '--', 'src', 'deploy')
ready = json.loads((Q / 'SOURCE_READY.json').read_text(encoding='utf-8'))
assert sha((Q / 'SOURCE_READY.json').read_bytes()) == 'a930562a3563a76f685fdacb9920072d6ef2c203c8e4f60ddb90e30a9eef5c29'
v5 = Q.parent / 'fixture-correction-v2-read-bounds/native-peer-driver-v5-functional'
v6, v7 = Q / 'native-peer-driver-v6-composition', Q / 'native-peer-driver-v7-composition'
body = (v5 / 'run_peer_checked.py').read_text(encoding='utf-8')
for a, b in ready['only_rebinds'].items():
    assert a in body
    body = body.replace(a, b)
assert dump(ast.parse(body)) == dump(ast.parse((v6 / 'run_peer_checked.py').read_text(encoding='utf-8')))
driver_ready = json.loads((v7 / 'DRIVER_READY.json').read_text(encoding='utf-8'))
assert sha((v7 / 'DRIVER_READY.json').read_bytes()) == '667bcdcb6f75c12824140854fafa374d6694a8fc87157373b80fdb0b0548e16a'
body = (v6 / 'run_peer_checked.py').read_bytes()
for a, b in driver_ready['outer_only_delta'].items():
    assert a.encode() in body
    body = body.replace(a.encode(), b.encode())
assert body == (v7 / 'run_peer_checked.py').read_bytes()
inner = (v6 / 'peer_inner.py').read_bytes()
assert inner.replace(b'579fb38f09533db17274f8f9ae87e6c7610a0407daf7daf75f05103014ff6bf2', b'6966a6dfa6fe4da4fd0050e5e94d4d4962b67a23b817bac9a69cf7950b408648') == (v7 / 'peer_inner.py').read_bytes()
assert sha((v7 / 'peer_inner.py').read_bytes()) == driver_ready['inner_sha256']
assert sha((v7 / 'run_peer_checked.py').read_bytes()) == driver_ready['outer_sha256']
report = {
    'status': 'CLOSED_NO_BLOCKING_SOURCE_OR_DRIVER_DELTA_FINDINGS',
    'reviewer': 'Root01a187fc independent of P6 author', 'source': source,
    'source_scope': 'Only whole peer fixture: actual synchronous native_machine_risk owns the original per-case directory and genuine clock probe before one asyncio.run over unchanged scenario; same HandoffRig remains alive through async peer/socket cleanup before synchronous close.',
    'proof': 'Original135 asserts exact and ordered, one new Path guard; entire native scenario body and outer finally AST exact; other top-level helpers and ordinary tests exact; product unchanged.',
    'driver': str(v7 / 'run_peer_checked.py'), 'driver_sha256': driver_ready['outer_sha256'], 'inner_sha256': driver_ready['inner_sha256'],
    'driver_proof': 'v5 to v6 seven source/path/test binding literals only. Root found v6 inner source pin still579f before any execution; v6 preserved. v7 inner only source test pin, outer only sibling path and INNER_PIN, exact inverse bytes.',
    'native_release': 'Run previously unexecuted five cases on exact3344/full2149/ZIP769e85dd using v7 only; preserve original c942 setupRED4774cb28. No genuine Guard/Core1001/Clock/default factory/phase acceptance follows.',
    'merge_ack': False,
}
emit(Q / 'INDEPENDENT_COMPOSITION_DRIVER_REVIEW_ROOT.json', report)

assert checked('git', 'branch', '--show-current') == 'main'
assert not checked('git', 'status', '--porcelain')
head = checked('git', 'rev-parse', 'HEAD')
hp, dp = ROOT / 'docs/HANDOFF.md', ROOT / 'docs/spec/readme-answers.md'
original, decisions = hp.read_text(encoding='utf-8'), dp.read_text(encoding='utf-8')
lines = original.splitlines()
replacements = {
    '- **Phase 8 continuation CURRENT': '- **Phase 8 continuation CURRENT (Kimi Code, existing CRYPTO session / win-naji; Root releases ownership): ASSIGNED, DELIVERY ACK PENDING.** User2026-11-06 explicitly asked Kimi to take independent work from phases7-9 to finish sooner. Root assigns Phase8 Gemini continuation, preserving existing DraftPR53/codex/p8-gemini-provider at e337e85d5 and all existing source/evidence. This is an explicit parallel-work exception to the old defer-until6then7 source-work rule; full phase acceptance still follows actual dependencies and gates. Already completed921 gate remains A41100/B41100 with source/archive/image held, plus retainedB53/ARM51/review921; do not replay unchanged checks. First concrete goal: reconcile PR53 actual acceptance report/body with retained terminal evidence and current dependencies, then claim one genuinely missing Gemini-only runtime/input component from the effective P8 plan. Preserve one goal per PR; new capability goes in its own narrow claimed follow-up, not silently into the artifact qualifier. Root and Claude keep5/6, all shared runner/supervisor/Root/vault and Bybit leases. No edits to scripts/linux_gate.py or another owner\'s P6 inputs; request exact handoff through this board if a shared dependency needs changing. Canonical coordination/cache/shared memory remain C:/Users/NSDAA/CRYPTO; existing task worktree is temporary, not a second project or memory. Root will deliver the concrete assignment to the existing Kimi app/session and verify acknowledgment/tool progress before calling it active. Assignment packet: .cache/phase8-kimi-assignment-20261106/ASSIGNMENT.md.',
    '| Phase 8 Gemini provider continuation |': '| Phase 8 Gemini provider continuation | Kimi Code / existing CRYPTO session / win-naji; Root releases PR53/source e337e85d5 | ASSIGNED pending actual delivery/ACK under new user7-9 parallel instruction. Preserve41100 each, B53/ARM51/review evidence; no duplicate GREEN. Reconcile boundedPR53 and claim missing Gemini-only follow-up; no shared5/6 file edits or full-phase/deploy claim. |',
    '- **P5 native E2 persisted order machine CURRENT': '- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / win-naji; PR134 DRAFT):** Original native peer attempt c942 remains setupRED4774cb28 with zero qualified cases and source/image/cleanup held. Source33440ede9 now moves the same real synchronous fixture/probe before the one async scenario, preserving all135 original assertions, actual scenario body and outer cleanup. Root independent composition review is CLOSED with no blockers. Root also found an unexecuted v6 driver inner source-pin mismatch; historical v6 is preserved and v7 corrects only the literal pin and its exact outer digest/path. Fixed driver beef8a44 / inner78695695 is released for the previously unexecuted FIRST5 on full2149/ZIP769e85dd. Evidence: peer-loop-composition-v1/INDEPENDENT_COMPOSITION_DRIVER_REVIEW_ROOT.json. No product/read/horizon change or skip. Earlier functional wait correction, E8 eight/HYG2 six and pending-timeout static disposition remain retained. Full production inputs/default factory/Clock/SYSTEMALGO/registry, whole gates, verified main merge/deployment/full5/6 remain open.',
    '| P5 native E2 persisted order machine |': '| P5 native E2 persisted order machine | Root01a187fc / P6 successor / win-naji; PR134 DRAFT | Source3344 composition + v7 driver independent review CLOSED0; previously unexecuted native5 released. Original setupRED preserved; product/asserts and read500 fixed. Default factory/full acceptance remain open. |',
    '- **P6 SI9 authenticated initialization and recovery CURRENT': '- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID independent reviewer / win-naji; PR142 DRAFT):** Frozen source33e1f672/full2387/ZIPf7d2833e is delivered but independent batch review remains OPEN. UID report9f5cdf47 confirms production stale numeric Runtime PID authority after genuine waitpid followed by caught fallible cleanup, two manual Root fixture frontiers (watchdog input and backup directory inventory) and eight retained old IMAGE fixture API prerequisites. E11 owns coherent repairs under existing file leases, retaining all old source/failed or UNRUN evidence; do not execute this known-held source. Original216 named test/helper nodes and original vault crypto/flock/native process primitives were independently proven exact. New48/affectedIMAGE9/three manual Root seams remain UNRUN; earlier queue cancellation and raw index uncertainty stay explicit. Root fixed-purpose driver source is under review, not approved. Actual /data1000:1000 mode750 with /data/state absent remains a planned L9 Root-owned layout deployment prerequisite; never auto-adopt/chown production data. Full Root1001 lifecycle/import/init/pins/state/slot/startup/current gates/verified merge/deployment/phase acceptance remain open.',
    '| P6 SI9 authenticated initialization and recovery |': '| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | Frozen33e1 source review OPEN: genuine reaped Runtime PID authority finding plus manual2/oldIMAGE8 fixture frontiers. Coherent repair owned E11; new48/old9/Root3 UNRUN. Production layout and full SI9/phase acceptance open. |',
}
for prefix, value in replacements.items():
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1, (prefix, hits)
    lines[hits[0]] = value
start = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith('## '))
lines[start+1:end] = [x for x in lines[start+1:end] if not x.startswith('- ROOT ')]
lines.insert(start + 2, '- ROOT خصّصت لكيمي المرحلة٨ بالتوازي بأمر المستخدم، والتسليم إلى جلسته قيد التنفيذ. أصلحنا تجهيز فحص الأوامر وأُغلقت مراجعته؛ إصلاحات الخزنة مستمرة مع الحفاظ على نتائج الإخفاق. المرحلتان٥ و٦ لم تُغلقا بعد.')
title = '## 2026-11-06 — Kimi takes independent work from phases 7–9 in parallel'
assert title not in decisions
decisions_after = decisions.rstrip() + '\n\n' + title + '\n\nThe user said: «خل كيمي يستلم شي من ٧-٩ عشان نقفل بدري». Kimi Code may resume a concrete independent task from phases 7–9 while Root Codex and Claude continue full closure of phases 5 and 6. Root assigns the preserved Phase8 Gemini continuation and PR53 first. This supersedes the old source-work pause for this claimed parallel assignment only; it does not waive actual dependencies, phase acceptance order, gates, integrated review, verified merges or required deployment. Preserve Kimi\'s old17–20 work and all passed evidence. Claim disjoint files before editing, reuse existing branches/PRs and shared memory, and do not touch another active session\'s files or repeat GREEN checks. No LIVE, paid requests, sign-in/credentials, RouterOS act or new schedule is authorized.\n'
assignment = '''تكليف المستخدم الحالي لكيمي: استلم عملًا مستقلًا من المراحل٧–٩ لتسريع الإنجاز. Root خصص لك المرحلة٨، تكامل Gemini، ورفع تأجيل العمل البرمجي لهذا النطاق فقط. كوديكس وكلاودي مستمران في٥ و٦.

ابدأ من C:/Users/NSDAA/CRYPTO: اقرأ AGENTS والذاكرة الموجودة وHANDOFF الحالي والخطة الفعلية للثامنة وتعديلاتها. احفظ عملك السابق١٧–٢٠ دون إعادته، ثم انتقل لنطاقك الجديد. حدّث Claim المرحلة٨ باسم جلستك واسم الآلة، وأكّد اسم أول إجراء فعلي.

المصدر المحفوظ: Draft PR53، codex/p8-gemini-provider، head e337e85d5c54ca1f9d9400accc3248916392bce6. النسخة المؤقتة المسجلة موجودة C:/Users/NSDAA/.codex/worktrees/p8-gemini/CRYPTO؛ التنسيق والكاش والذاكرة تظل ملك الأصل CRYPTO. لا تنشئ ذاكرة موفر أو مشروعًا أصليًا آخر، ولا تغيّر فرع main أثناء عمل الآخرين.

أول هدف محدد: تابع هدف PR53 (فحص أرشيف agy الرسمي دون تشغيل)؛ تقريره وbody فيه نص RUNNING تاريخي، بينما HANDOFF والأدلة يسجلان اكتمال gate921: A41100/B41100 مع المصدر/الأرشيف/الصورة ثابتة. احتفظ أيضًا B53/ARM51 والمراجعة921. صحّح الحالة، أهل مدخلاته الحالية فقط بعد تغير الاعتماد؛ لا تكرر الفحوص الخضراء بلا سبب. ملفات هذا الهدف الخاصة هي scripts/qualify_agy_artifact.py وtests/unit/scaffold/test_qualify_agy_artifact.py وdocs/evidence/phase-8/report.md، مع تحديث HANDOFF فقط بعد إعادة قراءته.

ثم اختر أول مكون Gemini حقيقي ناقص من الخطة الفعلية ولا يملكه أحد، واحجز ملفاته قبل تعديلها في follow-up ضيق لهدف واحد. لا توسع PR الأرشيف بصمت إلى هدف تشغيل جديد. إن احتجت عقد P6 حقيقيًا غير متاح، سجل الاعتماد وصاحبه ونفذ الجزء المستقل الآخر من نطاقك، دون DTO صلاحية أو مصنع غير مستخدم أو ادعاء قبول مرحلة.

حدود الفصل: لا تعديل scripts/linux_gate.py أو supervisor/Root/vault/runner/Bybit أو ملفات٥/٦ المحجوزة. Claude يدير دفعات الدمج وإصلاح H1–H5، Root يدير engine/SI9/P6؛ لا تسحب ملفاتهم. استهلك العقود الموثقة واقترح طلب ملف دقيق في HANDOFF إذا لزم. تبقى الأقفال الرسمية وست خانات Docker مشتركة؛ لا تزاحم التشغيل الجاري أو الراوتر المحجوز لكوديكس بعد train5. لا إيقاف لابتوب أو راوتر أو LIVE/مدفوع/دخول حسابات أو أسرار أو جدول جديد.

نفذ واستمر دون سؤال تسليم روتيني. المطلوب تأكيد استلام وتحديد أول عمل/فرع/ملفات، ثم تقدم فعلي موثق؛ إن بقي حد الرصيد سجل الخطأ الحالي والوقت واحفظ الحالة بلا شراء أو تغيير حساب.
'''
ap = K / 'ASSIGNMENT.md'
assert not ap.exists()
ap.write_text(assignment, encoding='utf-8')
assert hp.read_text(encoding='utf-8') == original and dp.read_text(encoding='utf-8') == decisions and checked('git', 'rev-parse', 'HEAD') == head
hp.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
dp.write_bytes(decisions_after.encode('utf-8'))
assert set(checked('git', 'diff', '--name-only').splitlines()) == {'docs/HANDOFF.md', 'docs/spec/readme-answers.md'}
checked('git', 'diff', '--check')
subprocess.run(['git', 'add', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md'], cwd=ROOT, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: assign Kimi preserved Gemini continuation and release peer fixture remedy'], cwd=ROOT, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=ROOT, check=True)
main = checked('git', 'rev-parse', 'HEAD')
assert checked('git', 'ls-remote', 'origin', 'refs/heads/main').split()[0] == main
emit(K / 'ASSIGNMENT_RECORD.json', {'main': main, 'state': 'ASSIGNED_DELIVERY_ACK_PENDING', 'assignment_sha256': sha(ap.read_bytes()), 'kimi_app': 'com.kimi.code.desktop', 'existing_window': 20580812, 'pr53_head': 'e337e85d5c54ca1f9d9400accc3248916392bce6', 'source_started': False})
print(json.dumps({'main': main, 'peer_review': report['status'], 'kimi': 'ASSIGNED_DELIVERY_PENDING'}, indent=2))
