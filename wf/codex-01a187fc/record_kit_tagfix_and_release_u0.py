from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
raw_fix = (B / 'ROOT_DOC_IMAGE_TAG_FIX.json').read_bytes()
assert hashlib.sha256(raw_fix).hexdigest() == '741e9583776cb43ae79980c564a2ddbb202422522d92fc6ba51164d10773068c'
fix = json.loads(raw_fix)
review_raw = (B / 'RECON_CURRENT_IMAGE_KIT_INTEGRATED_REVIEW.json').read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == '9e4778db976d6c947ca25fd3d4d385660e96dc711a13edc7403cc0863d3520cf'
assert json.loads(review_raw)['status'] == 'CLOSED0_SOURCE_ONLY_DRAFT_HOLD'
u0 = Path(fix['new_kit']) / 'U0-read-only.txt'
u0_raw = u0.read_bytes()
assert hashlib.sha256(u0_raw).hexdigest() == 'c84aa46a236d0759b4a1cba09cab50d37cd8843e51c55db3e5df09a8bf4ddb46'
assert fix['all14_RSC_raw_exact_old_current_draft'] and fix['stage1_only01_and_final_stage1_raw_binding']
release = {'status': 'ROOT_U0_READONLY_ONLY_RELEASED_ACTUAL_OUTPUT_PENDING', 'utc': datetime.datetime.now(datetime.UTC).isoformat(), 'user_file': str(u0), 'user_file_sha256': hashlib.sha256(u0_raw).hexdigest(), 'original_U0_bytes_exact_reviewed_kit': True, 'scope': 'ONLY U0 read-only RouterOS prints/inspect/expressions; user types each line in order, stops on error and returns original output. No scripts/transport/prepare/container changes.', 'source_control': '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea', 'built_image': 'c4cfe1240b2c5b312c74fb33971c76d1290e5776', 'image_sha256': '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c', 'current_tagfix_proof_sha256': hashlib.sha256(raw_fix).hexdigest(), 'source_review_sha256': hashlib.sha256(review_raw).hexdigest(), 'native335_result': '7ce76186face2fee3c5dda86965689a87faebb3d0cab3e3d2f6d9769d1371164', 'ordinary_native_queue_free_now': True, 'protected_role_window_open': False, 'stage1_final_ACK_created': False, 'actual_ACK_size': 'UNMEASURED_NO_ACK_CREATED', 'transport_or_RouterOS_effects_authorized': False, 'source_archive_is_detached_driver_authority': False, 'independent_P5_work_continues_while_input_pending': True}
path = B / 'ROOT_U0_ONLY_RELEASE.json'
assert not path.exists()
path.write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'narrowRootprosefinding DOC-IMAGE-TAG-01 OPEN, correct ONLYgovernedcacheprose/currentmanifest+ZIP hashes withall14RSCbytes+source1d+image9d92 held. No335replay/build/transport/ACK; actualU0/U1/VERIFY/modes/getters/log/carrier/Rootwindows remainHOLD.'
assert text.count(old) == 1
text = text.replace(old, 'Rootprosefinding DOC-IMAGE-TAG-01 FIXED/CLOSED741e9583: rendererderivesprosetagfromactualpinnedrecord.tag, onlyoutputpath+prosemetadata changed/all16functionsASTexact/all14RSCrawexact/other21filesheld; regeneratedDRAFTZIP15b107f7/stage1raw3f8e05ec/final049948fe/source1d+image9d92held. No335replay/build/transport/ACK. RootRELEASES ONLYactualU0readonly c84aa46a fromroot-kit-tagfix-1d1d08a8/U0-read-only.txt/ROOT_U0_ONLY_RELEASE.json; useroriginaloutputneeded forAPIs/getters/state/health/modes/log/carrierIDs beforefullyrenderedstage1. RoothasNOstage1/finalACK/actualACKsize/userRouterOSeffect/rolewindow. P5continueswhileinputpending; neverinfercapability/approvalfromelapsedtime.', 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P6 SI9 authenticated initialization and recovery |')]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc / user U0 data pending / win-naji | 1d actual335PASS x86+ARM7ce/CLEAN/removed/all2512RAWheld; imagec4/new9d92/S1actual23PASS. Source/KITreview9e closedDRAFT_HOLD; proseTagfix741e/all14RSCexact/newZIP15b107/stage1raw3f8e/final0499. ONLYU0readonlyc84 RELEASED/actualoutputPENDING; no ACK/transport/Rootroles/window. Fullstage1/finalrender/useracts/lifecycle/wholegates/merge/deploy/full6OPEN; P5parallelcontinues. |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- حزمة الخزنة الحالية اجتازت فحوص المحتويات والبصمات٢٣')]
assert len(hits) == 1
lines[hits[0]] = '- حزمة الخزنة اجتازت فحوصها٢٣، وربط أدواتها نجح في٣٣٥ اختبارًا على Linux التطوير و٣٣٥ على معمارية الراوتر، والمراجعة الفنية أقفلت. جُهزت خطوة قراءة معلومات RouterOS فقط؛ نحتاج ناتجها الأصلي قبل ربط الحقول والصلاحيات والتشغيل الفعلي. باقي المرحلة٦ والنشر والقبول مفتوحة، والعمل على٥ مستمر بالتوازي.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for filename, addition in [('AGENTS.md', '\n- Operator-kit prose image identity must derive from the pinned build record tag, not a copied prior tag. Before releasing a bundle, assert README tag equals both stage manifests and the actual record; a metadata-only correction reuses unchanged RSC/source tests but regenerates and binds manifest/ZIP hashes.\n'), ('docs/spec/mistakes-ledger.md', '\n### 2026-11-10 Root/UID/Recon: rendered kit prose retained an old image tag\n\nCurrent record/manifests correctly bound c4/9d92, but the reused renderer hardcoded old8e in the README Image binding. Root found it after source-only review9e; no operator ACK/transport occurred. Preserved originalZIP261e/draft. Root successor derives prose from pinned record.tag and checks README/stage1/final/record agreement before ZIP. Only metadata/output path changed; all14RSC raw bytes and16 renderer functions remain exact. NewZIP15b107/stage1raw3f8e/final0499/proof741e; no code/test/image/native replay or execution grant.\n')]:
    target = R / filename
    previous = target.read_text(encoding='utf-8')
    assert addition not in previous
    target.write_text(previous.rstrip() + '\n' + addition, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Bind current kit prose and release only read-only router inventory step'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
print('U0_ONLY_RELEASE_RECORDED', hashlib.sha256(path.read_bytes()).hexdigest())
