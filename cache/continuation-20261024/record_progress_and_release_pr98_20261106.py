from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure'
init = BASE / 'p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106'
extension = {
    'status': 'EXACT_DEPENDENCY_RESOLUTION_EXTENSION_BEFORE_SOURCE_WORK',
    'owner': 'Root01a187fc / E11 author / win-naji',
    'branch': 'codex/p6-private-vault-migration-source',
    'current_main': 'a63b0cdc596115163349d8c1e342dd933936d635',
    'extra_conflict_resolution_paths_only': [
        'src/trader_safebox/data/MANIFEST.toml', 'src/trader_safebox/gate/web.py',
        'tests/architecture/rules/scope_sb.py', 'tests/architecture/test_tripwires.py',
        'tests/unit/boundary/test_scope_kr_rule.py'],
    'required': 'Preserve all stages. Reuse audited RoleARM five-path union proof as evidence, not a stale whole-file replacement. Qualify actual current source. Preserve both Web behavior and exact ordered grant/oracle union. Manifest changes only actual FILE hash rows; PINNED/kinds/bounds stay fixed. Include auto-merged pyproject/SB server/sbx/fixture inputs in current-input qualification. Stop for any further semantic conflict outside the claim.',
    'existing_12_path_claim_unchanged': True,
    'native_or_phase_acceptance': False,
}
(init / 'ROOT_PRIVATE_SOURCE_DEPENDENCY_EXTENSION.json').write_text(json.dumps(extension, indent=2)+'\n', encoding='utf-8')
arm = (
    'Source5754390af, terminal docs4bc2a9df4: first selected ordinary controls pass130 on x86, with no skip and source/archive/image identity and owned-container cleanup held. '
    'Raw log ab25a299; qualification is official-arm-proposal-v1/source-v1/ordinary-first-8efa/QUALIFICATION.json. '
    'UID integrated review found helper execution could read stale pyc or reopened path bytes despite before/after hashes. P6 author is released on the same four files for exact captured-bytes execution and meaningful negative controls. '
    'Original130 is preserved and is not ARM acceptance. UID keeps the same integrated batch review. Root fresh artifact producer, native ARM, full IMAGE/init/slot/phase acceptance remain open.'
)
e2 = (
    'PR134 now includes reviewed HYG2 parent at ordinary merge2b4735be8. Parent App code is exact8158665df; whole test_app preserves the repaired-parent and all E2-only nodes. '
    'Only HANDOFF and test_app conflicted; all stages and exact union/static proof are retained in source-ready-v2/hyg2-parent-integration. '
    'Original1399PASS3FAIL remains preserved. Failed E8 two plus new six pass8; parent App five plus HYG one pass6, with both source reviews closed. '
    'A separate pristine full2147 source is frozen for first five-case native peer validation. Driver source rebinding and captured-byte host execution need independent delta review before execution. '
    'Actual production factory, current whole gates, deployment and full Phase5/6 acceptance remain open.'
)
private = (
    'E11 is actively implementing the claimed twelve-path private source/Root lifecycle producer on codex/p6-private-vault-migration-source, based on reviewed PR135 docs2650c4837. '
    'Read-only current-main merge preflight found exactly five product/test conflicts. Root now extends the lease only for those five dependency resolutions; exact paths and invariants are in ROOT_PRIVATE_SOURCE_DEPENDENCY_EXTENSION.json. '
    'Preserve both changes and qualify auto-merged package/config inputs; reuse RoleARM union evidence only where actual source matches. '
    'V1 still needs genuine borrower quiescence, durable hold and authenticated identical private ciphertext preparation before stopping VPS. '
    'Actual import/init/pins/state_id/slot/normal startup, full gates and deployment remain open.'
)
release = (
    'TO CLAUDE85437152: Root releases PR98 conflict resolution to your claude/* follow-up branch now. Preserve exact PR98 head0fa1a03760 and PR95 headf858211e1c, and resolve their configuration key additions as a proven union, with all old keys, defaults, glossary facts, property/registry assertions and gate timeout behavior retained. '
    'Do not push codex branches. This is a resolution-source lease, not MERGE ACK. Freeze the actual resolved head, perform meaningful affected checks and integrated delta review, then include it in a later exact-source gated carrier. '
    'Root will provide per-contained-PR ACK only after current full gates and integrated review close. Train5 and train6 may continue under your existing ownership.'
)
helper = runpy.run_path(str(ROOT / '.cache/continuation-20261024/record_terminal_20261105.py'), run_name='helper')
head = subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, encoding='utf-8').strip()
out = helper['update'](ROOT, head, 'docs: record ordinary role pass and release exact integration conflicts', [
    ('- **P6 native ARM installed role control CURRENT', '- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 author / UID integrated reviewer / win-naji):** '+arm),
    ('| P6 native ARM installed role control |', '| P6 native ARM installed role control | Root01a187fc / P6 author / UID reviewer / win-naji | Ordinary130 pass, identity and cleanup held. Captured-exec review finding is under narrow source repair. Fresh packet and native ARM remain held. |'),
    ('- **P5 native E2 persisted order machine CURRENT', '- **P5 native E2 persisted order machine CURRENT (Root01a187fc / win-naji; PR134 DRAFT):** '+e2),
    ('| P5 native E2 persisted order machine |', '| P5 native E2 persisted order machine | Root01a187fc / win-naji; PR134 DRAFT | Reviewed parent integrated at2b4735be8; exact source and test union proven. Separate8 and6 remedies pass. Pristine-source peer5 driver delta review is next. Whole/factory acceptance open. |'),
    ('- **P6 SI9 authenticated initialization and recovery CURRENT', '- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 private transition author / win-naji):** '+private),
    ('| P6 SI9 authenticated initialization and recovery |', '| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / win-naji | Active private source producer; exact five-path dependency resolution extension granted before edits. Original twelve-path lifecycle/crypto contract retained. Native import/init/slot/whole acceptance open. |'),
    ('- **P5 AM5 actual gate timeout producer CURRENT', '- **P5 AM5 actual gate timeout producer CURRENT (Root01a187fc / Claude85437152 resolution owner / win-naji; PR98 DRAFT):** '+release+' Original whole-gate RED and focused source evidence remain retained; DB repair stays with Claude.'),
    ('| 98 |', '| 98 | 0fa1a03760 | Source delivered; Claude owns PR95 configuration conflict resolution on claude/* follow-up. No merge ACK yet. |'),
], '- ROOT نجحت حالات فحص تشغيل الخزنة الـ١٣٠، ودمج إصلاح ربط الأوامر محفوظ. إصلاح ملاحظة أداة الفحص جارٍ، وتجهيز مصدر النقل بدأ. كلاودي يتولى تعارض الإعدادات وتجميع الدمجات؛ القبول الكامل لم ينتهِ.', cleanup_root_summaries=True)
(ROOT / '.cache/continuation-20261024/PROGRESS_RELEASE_RECORD_20261106.json').write_text(json.dumps({'main':out,'release_pr98':release,'private_extension':extension}, indent=2)+'\n', encoding='utf-8')
