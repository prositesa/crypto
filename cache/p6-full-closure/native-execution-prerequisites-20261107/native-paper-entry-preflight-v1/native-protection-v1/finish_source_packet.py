"""Freeze static source delivery after successful checked preparation only."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, UTC
from pathlib import Path

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-protection')
E=Path(__file__).parent
BASE='04e44aca2cf5d8800bfcb067523dabd0cea14058'

def main() -> None:
    results={}
    for tool in ('ruff','mypy'):
        path=E/f'PREP_R11_{tool}.json'
        proof=json.loads(path.read_text(encoding='utf-8'))
        assert proof['exit']==0 and proof['unchanged'] is True, (tool, proof['exit'])
        for name, digest in proof['after'].items():
            assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest, name
        results[tool]={'receipt_sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'exit':0}
    subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(E/'source_proof.py')],cwd=W,check=True,capture_output=True)
    inverse=json.loads((E/'SOURCE_PROOF.json').read_text(encoding='utf-8'))
    now=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
    hf=W/'docs/HANDOFF.md'
    text=hf.read_text(encoding='utf-8')
    lines=text.splitlines()
    matching=[i for i,line in enumerate(lines) if line.startswith('ANSWER ') and 'Native PAPER protection implementation WIP by Codex /root/s9_completion' in line]
    assert len(matching)==1
    lines[matching[0]]=(
        f'ANSWER {now} TO ROOT/CLAUDE: Native PAPER protection SOURCE PACKET by Codex /root/s9_completion on codex/p5-native-paper-protection from immutable{BASE}; same claim/lease and canonical cache. Six new defining modules + narrow five-method venue routing +10 literal controls now have exact proposed-only SIX-file integration.patch for Claude-owned paper.py/native_paper.py/paper_risk.py/paper_financial_source.py/paper_runtime.py/paper_service.py. All6 physical shared files remain exact04e; complete original venue inverse AST exact, no original function moved/split/renamed. Strict Mypy14/Ruff14 GREEN on unchanged R11 inputs, SOURCE_PROOF current; NO product import/runtime/native/PG/gate executed. Actual first-fill debt/plan/Saved/boot horizon drives original Guard/Desk, distinct SYSTEM TX1/TX2/O2/outcome and genuine reducing algo/order/cancel through original retained economic/FULL path, durable complete Cover checkpoint chain/census. Fixed defining actor/Source/Store/producer/codec origins checked before callbacks; no entry authority/zero NAV/ACK donation. Ten UNRUN controls: original same-Writer census/no-write missing debt/transaction refusal/alias+Code donor/unissued checkpoint, four actual cold import orders. Proposed graph is statically complete, but AUTHOR BASE ALONE IS NOT INTEGRATED/RUNNABLE without shared patch; current packet is for ONE integrated source review, not ready to merge. Public protect_primary return is NOT effect ACK. Claude must dispatch only after PRIMARY locks/resources/reaper retire, then authenticate actual checkpoint/Saved closure before ACK. Default Service hook is after existing successful S9/config/market; pending-debt before-S9 bootstrap, actual filled-positive, partial fill/ADD, ongoing polling/retry/changed-boot escalation, nonflat/midnight/fullE12/full5/6 remain OPEN. Original preparation RED evidence retained; current source only. Evidence native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/CURRENT_SOURCE_PACKET.json; exact patch SHA256 '+inverse['integration_patch_sha256']+'. NEXT Root integrated source review; Claude ordinary integration of supplied hunks plus genuine filled producer/receiver; Root only current qualification/controls/native/gates. Protected NAME metadata-only007735c8.'
    )
    text='\n'.join(lines)+'\n'
    old='- حماية PAPER قيد التنفيذ على فرع مستقل: ستة ملفات مصدر جديدة محفوظة، لكن ربطها بالمصدر والسجل والفحوص الفعلية لم يكتمل؛ لا قبول للحماية أو المرحلة بعد.'
    new='- حزمة مصدر حماية PAPER جاهزة للمراجعة المتكاملة: ستة ملفات جديدة وربط الأوامر المقترح وفحص ساكن ناجح على١٤ ملفًا، مع١٠ ضوابط لم تُشغّل. تسليم تعديلاته الستة لكلاودي لا يعني دمجها؛ التعبئة المحمية الفعلية واستعادة الديون والنشر وقبول المرحلتين باقية.'
    assert text.count(old)==1
    text=text.replace(old,new)
    oldrow='| Native PAPER protection producer | Codex /root/s9_completion, laptop canonical coordination | CLAIMED source implementation on codex/p5-native-paper-protection from04e; fixed debt actor/journal/Source helpers + actual Desk/Guard; finite integration hunks to Claude, no leased-file edits | Root owns tests/gates; actual protection and emergency/nonflat recovery UNRUN/OPEN |'
    newrow='| Native PAPER protection producer | Codex /root/s9_completion, laptop canonical coordination | FROZEN source packet from04e:6new modules/5venue methods/10UNRUN controls; proposed-only6file patch, original files held; strict static14 GREEN and venue inverse exact | ONE integrated review + Claude exact integration/real filled receiver next; Root tests/gates. Before-S9 pending debt/partial/ADD/polling/emergency/nonflat acceptance/full5/6 OPEN |'
    assert text.count(oldrow)==1
    hf.write_text(text.replace(oldrow,newrow),encoding='utf-8',newline='\n')
    agents=W/'AGENTS.md'
    rule=('\nA protection adapter must implement the actual declared read protocol with typed forwarding '
          'to original Source-owned operations; do not cast a partial adapter into a complete protocol. '
          'Use the existing service input owner for wiring, never a guessed chain of incidental attributes. '
          'When a new defining module has a cold import cycle, defer only its zero-argument EOF declaration '
          'until original parent ports exist, pin its resolver closures at the original consumer, and add '
          'real separate-process cold-import order controls before qualification. Static-only approval '
          'never replaces those runtime controls.\n')
    current=agents.read_text(encoding='utf-8')
    assert rule not in current
    agents.write_text(current+rule,encoding='utf-8',newline='\n')
    ledger=W/'docs/spec/mistakes-ledger.md'
    current=ledger.read_text(encoding='utf-8')
    current+='''\n\n### P5-NATIVE-PROTECTION-PREPARATION-01 (2026-11-12)\n\nPreserved WIP48a and PREP_R1/R3/R4/R5/R7/R9/R10: guessed declaring imports/model members, incomplete future shared ABI, accidental transitive reexports, cold completion ordering, incomplete VenueReads hidden behind a cast, and one guessed market-owner chain were identified during source preparation. R5 type success was diagnostic on changing source, not frozen acceptance. Repairs use actual defining interfaces, original Service inputs.public_source, complete typed delegation to original queries, distinct fixed actor/Source/Store closure witnesses, and proposed-only six-file shadows from exact04e. No product import, native test or router action occurred. Type-narrowing identity checks were reordered without removing predicates; literal parameter list/import-alias spelling/format errors were fixed, not waived. New-module helpers alone were factored; no original product function move/rename/split. Three exact old-function complexity annotations retain the original guard branches plus the additive protection branch; they waive no product predicate or acceptance gate.\n\nCurrent proposed graph R11 has configured Ruff14 and strict Mypy14 GREEN with unchanged hashes; full original venue inverse AST exact and all six shared leased files physically held. Ten actual controls are authored but UNRUN, including four separate-process import orders. No real filled-positive fixture is fabricated: original available PRIMARY helper returns NEW with zero fills. Genuine Saved fill + PROTECT_FILL + receiver closure, pending-debt bootstrap before S9, partial/ADD and ongoing protection lifetime remain explicit integration/acceptance debt.\n'''
    ledger.write_text(current,encoding='utf-8',newline='\n')
    packet={'status':'FROZEN_SOURCE_PROPOSAL_REQUIRES_INTEGRATION_AND_RUNTIME', 'created_utc':now,
            'base':BASE,'branch':'codex/p5-native-paper-protection','source_commit':'TO_BE_RECORDED_AFTER_COMMIT',
            'checks':results,'source_proof_sha256':hashlib.sha256((E/'SOURCE_PROOF.json').read_bytes()).hexdigest(),
            'integration_patch_sha256':inverse['integration_patch_sha256'], 'integration_manifest':inverse['leased_physical_files'],
            'controls':inverse['literal_selectors'],'literal_cases':10,
            'remaining':['Integrated review','Claude shared-hunk integration','Actual Saved-filled PRIMARY producer/receiver positive','Before-S9 pending-debt bootstrap','Partial fill/ADD','Continuous polling/retry/changed-boot escalation','Nonflat/midnight acceptance','Root runtime/native/full gates'],
            'no_runtime_executed':True,'protected_metadata_only':inverse['protected_metadata_oid']}
    (E/'CURRENT_SOURCE_PACKET.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
    (E/'PR_BODY.txt').write_text('Native PAPER currently has no protection producer attached to its original native journal/economic Source. This draft supplies a separate durable-debt actor, original Guard/ProtectionDesk composition, actual reducing stop/emergency/cancel routing, and audited complete cover checkpoints. It preserves the original venue fallback/PRIMARY paths exactly.\n\nThe six shared-file integration hunks are proposed only in the existing native-protection-v1 cache packet and belong to Claude; the branch alone must not be merged or run without their integration. Base: '+BASE+'.\n\nValidation: proposed 14-file graph Ruff + strict Mypy green; exact venue inverse and unchanged six leased files. Ten new functional/cold-import controls are UNRUN. Real filled receiver closure, pending-debt startup before S9, partial/ADD, continuous protection lifecycle and native/full acceptance remain open. No LIVE/router action or manufactured ACK.\n',encoding='utf-8')
    print(json.dumps({'status':packet['status'],'patch_sha256':packet['integration_patch_sha256'],'literal_cases':10}))

if __name__=='__main__':
    main()
