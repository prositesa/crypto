from pathlib import Path
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/p5-native-order-machine'
helper = runpy.run_path(str(ROOT / '.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
text = (
    'Reviewed HYG2 parent is integrated at ordinary merge2b4735be8. Exact repaired App and all parent/E2 test nodes are proven; separate E8 eight and HYG2 six pass and source reviews remain reusable. '
    'Fresh full2147 Git source is pinned by ZIPec2dd3d8/manifest aef7e936 for first five-case native peer. '
    'Driver V2 stopped at its host import preflight before module execution or any container/native case. It incorrectly checked a dormant container-only import as host code. '
    'Original V2 failure is preserved in native-peer-driver-v2/HOST_PREFLIGHT_RED.json. V3 keeps the exact captured compile boundary and enforces stdlib-only imports at actual host execution; source, inner purpose, five cases, budget and cleanup remain unchanged. '
    'V3 independent delta review is pending before execution. Original architecture1399PASS3FAIL remains preserved; no whole gate, production factory or phase acceptance. '
    'Evidence: source-ready-v2/hyg2-parent-integration and native-peer-driver-v2/v3.'
)
replacements = [
    ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / win-naji; PR134 DRAFT):** '+text),
    ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / win-naji; PR134 DRAFT | Parent integrated, E8 eight and HYG2 six pass. Peer V2 host preflight stopped before any native case; V3 import-boundary correction awaits delta review. Original failure preserved, whole acceptance open. |'),
]
out={}
for label,work in [('branch',WORK),('main',ROOT)]:
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,encoding='utf-8').strip()
    out[label]=helper['update'](work,head,'docs: preserve peer host preflight stop before native execution',replacements,
        '- ROOT الفحص توقف في التحضير قبل تشغيل أي حالة بسبب تحقق زائد في أداة التشغيل. حُفظ السبب وصُحح التحقق؛ المراجعة الأخيرة تسبق تشغيل الحالات الخمس. إصلاحات المنتج السابقة محفوظة.',cleanup_root_summaries=True)
(ROOT/'.cache/continuation-20261024/PEER_HOST_PREFLIGHT_RECORD_20261106.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
