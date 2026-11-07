from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1'
head = '83c584362103b039bf35335179c21974da0147ab'
paths = ['src/trader/risk/native_paper.py', 'src/trader/sys/service/paper_runtime.py', 'src/trader/store/repos/paper.py', 'src/trader/store/repos/paper_risk.py', 'src/trader/risk/inputs.py', 'src/trader/risk/memory_store.py']
pins = {path: hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + path], cwd=R)).hexdigest() for path in paths}
report = {
    'reviewer': 'Root01a187fc', 'source': head, 'source_sha256': pins,
    'disposition': 'ONGOING_INTEGRATED_SOURCE_REVIEW_OPEN2_BEFORE_NATIVE',
    'findings': [
        {'id': 'NP-PHYSICAL-01', 'finding': 'Actual FULL may commit before caller observation is canceled/expired/config-or-clock invalidated. Current memory finalization is only after caller await/current checks; runtime retirement only reaps/withdraws. Actual committed finance can remain uninstalled while original work/Task remains retained.',
         'required': 'Original Store-issued immutable per-work receipt immediately after transaction exit, before fallible replay. Physically account committed financial state/digest independently of observer success; preserve restrictive current clock/market siblings and deny caller/account/entry separately. Retire only accounted physically completed work; unknown debt remains held.'},
        {'id': 'NP-ISSUED-WORK-02', 'finding': 'NativePaperWork constructor validates issuance seal but does not retain/check it; current check does not authenticate actual owner-issued work registry or immutable captured fields. Exact-class shell/current Task/live metadata is not original issuance. Mutable physical_result pointer plus arbitrary bound publisher method shape is insufficient physical proof.',
         'required': 'Stored seal plus owner registry pins exact issued Work→immutable capture/Task/root/config/clock/expected/unit/once-armed horizon; actual backend registry authenticates successful FULL receipt/result/digest before finalizer. Unissued/altered/fabricated-result cases refuse before native effect or finance installation.'},
    ],
    'owner': 'UID same149 native owner/runtime/backend lease; both findings acknowledged, fix in progress',
    'native': 'All47 source controls UNRUN, no native RED/passed replay. Additional causal FULL→cancel/expiry and unissued work controls required before current-source gate acceptance.',
    'remaining': 'S9, actual configuration/fee ownership, prepared-entry/lifecycle/default composition and full integrated source/native/whole acceptance remain OPEN.',
}
(Q / 'ROOT_NATIVE_OWNER_INTEGRATED_REVIEW_OPEN2.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
status = ('Current83c584362103b039bf35335179c21974da0147ab source adds actual original-paper.db sealed backend, one retained runtime, Source2 awaited collection and native root; new47 UNRUN, seven-file statics/import32 reported GREEN. Root ONE ongoing integrated source review OPEN2 before native: NP-PHYSICAL-01 genuine FULL finance must finalize despite observer cancel/expiry/revocation, preserving restrictive clock/market siblings; NP-ISSUED-WORK-02 actual owner-issued immutable work+backend-registered physical receipt required, not exact-class shell/mutable result pointer. UID confirmed and fixes within same lease, no old47 freeze/dispatch or native RED claimed. Actual47/native/ARM/current whole/full batch review/default/S9/config/fee/prepared/lifecycle/MAIN/phase acceptance OPEN. Root Source2 ABI98ea approved with original registered500ms source horizon/no renewal and oldV1 sync exact; no new Sys/Store Risk import or second Writer. RuntimeInputs separate aggregate b626 clean, UID releases precise NativeMarketPlans.inputs/origin-retention nodes only for E11 pre-dispatch feasibility; same projection/staged/factory nodes unchanged.')
found = [i for i, x in enumerate(lines) if x.startswith('| P5 native PAPER issuer producer |')]
assert len(found) == 1
lines[found[0]] = '| P5 native PAPER issuer producer | UID author / Root integrated review / win-naji; SAME149 | ' + status + ' |'
i = next(i for i, x in enumerate(lines) if x.startswith('- **ROOT genuine PAPER payload/async seam CURRENT:**'))
lines.insert(i + 1, '- **ROOT native PAPER owner review CURRENT:** ' + status)
summary = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(summary + 2, '- مالك PAPER الفعلي وصل إلى مصدر٤٧ ضابطًا؛ المراجعة قبل تشغيله كشفت فصلًا ناقصًا بين الحفظ الفعلي وإلغاء المنتظر، وتوثيق إصدار العمل نفسه. UID يصلحهما الآن قبل الفحص؛ المصدر العام والتهيئة والحفظ لا تعني جاهزية التشغيل الكامل.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: retain native PAPER owner findings before first dispatch'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
