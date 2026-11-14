"""Resolve only Root-released doc carrier conflicts, retaining both lesson sets."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-doc-carrier-194-195-v1'
PF = json.loads((E / 'PREFLIGHT.json').read_bytes())
MAIN = PF['selected_main']
PROTECTED = 'deploy/router/bootstrap.toml'
DOCS = {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-5/report.md'}
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_MERGE_AUTOEDIT='no')
PORTAL = R / '.claude/worktrees/p6-portal-core-ipc'
HTTP = R / '.claude/worktrees/p6-portal-http-runtime'
LESSON = ('- Fixture DATA replacements must be checked against their actual declaring-source globals before the first healthy run. '
          'ASGI controls that intentionally change known ROLE_DATA use a finite companion derived from the original with every other binding fixed; '
          'this supplies no pristine production-closure or native-role credit. Actual UID1001/1002/1003 still require a separate positive cohort. '
          'This is the 2026-11-14 workflow follow-up to the 0e5f fixture repair, not a claim that its commit already contained this lesson or a general resealing permission.')
LEDGER_FOLLOWUP = ('### 2026-11-14 follow-up: declaring-source globals in adapted role fixtures\n\n'
                    'The HTTP role-data fixture repair on0e5f retained actual diagnostics healthy1 cf1ff and remaining73 b015 as separate receipts; '
                    'it did not record its new global-closure defect class in AGENTS in the same repair commit. '
                    'This documentation-only follow-up adds the missing finite fixture lesson in section4: compare every replaced DATA binding with its declaring-source globals before first healthy execution, '
                    'derive only the bounded ASGI companion from the original with all other bindings fixed, and retain separate native UID1001/1002/1003 positive-cohort debt. '
                    'Existing lesson47 remains intact. No product source, permission, API, closure credit, test replay, gate waiver or general resealing permission is added. '
                    'Original whole/healthy failures and the actual1+73 receipts keep their original source identities.\n')


def put(path, value):
    assert not path.exists(), path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))


def run(label, args, root, allowed=(0,)):
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        p = subprocess.Popen(args, cwd=root, env=ENV, stdout=out, stderr=err)
        put(E / (label + '.PROCESS.json'), {'command': args, 'cwd': str(root), 'pid': p.pid, 'workflow_pid': os.getpid()})
        code = p.wait()
    raw = (E / (label + '.stdout.log')).read_bytes()
    put(E / (label + '.RESULT.json'), {'exit': code, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA((E / (label + '.stderr.log')).read_bytes())})
    assert code in allowed, (label, code)
    return raw


def git(label, *args, root, allowed=(0,)):
    return run(label, ['git', '-c', 'core.fsmonitor=false', *args], root, allowed)


def document(name):
    return name.startswith('docs/') or name.endswith(('.md', '.rst'))


def tree(raw):
    answer = {}
    for row in raw.split(b'\0'):
        if row:
            meta, name = row.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split()
            answer[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return answer


def union_conflicts(label, name, root):
    raw = (root / name).read_bytes()
    text = raw.decode('utf-8')
    records = []
    pattern = re.compile(r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n', re.M | re.S)

    def resolve(match):
        ours, theirs = match.group(1), match.group(2)
        assert '<<<<<<<' not in ours + theirs and '>>>>>>>' not in ours + theirs
        records.append({'ours_sha256': SHA(ours.encode()), 'theirs_sha256': SHA(theirs.encode()),
                        'resolution': 'latest Main/carrier text followed by distinct retained task lessons; neither side discarded'})
        return theirs.rstrip('\n') + '\n\n' + ours.rstrip('\n') + '\n'

    result = pattern.sub(resolve, text)
    assert records and not any(marker in result for marker in ['<<<<<<<', '=======', '>>>>>>>'])
    # Every original nonempty lesson line on both sides must survive literally.
    for stage in (2, 3):
        original = (E / 'CONFLICTS' / label / str(stage) / name).read_text(encoding='utf-8')
        assert all(line in result for line in original.splitlines() if line.strip()), (label, name, stage)
    return result, records


def replace_line(text, predicate, value):
    lines = text.splitlines()
    hits = [i for i, line in enumerate(lines) if predicate(line)]
    assert len(hits) == 1, hits
    lines[hits[0]] = value
    return '\n'.join(lines) + '\n', hits[0] + 1


def check_pins(root, before):
    assert PROTECTED not in before['named_pins']
    got = {name: SHA((root / name).read_bytes()) for name in before['named_pins']}
    assert got == before['named_pins']
    effective = {name: SHA(((R if name.startswith('.cache/') else root) / name).read_bytes()) for name in before['effective6']}
    assert effective == before['effective6']
    return got, effective


def resolve_portal():
    label, root, before = 'portal', PORTAL, PF['portal_before']
    assert git('portal-resolve-head', 'rev-parse', 'HEAD', root=root).decode().strip() == before['head']
    assert git('portal-resolve-merge-head', 'rev-parse', 'MERGE_HEAD', root=root).decode().strip() == MAIN
    unmerged = git('portal-resolve-unmerged', 'ls-files', '-u', '-z', root=root)
    assert {r.split(b'\t', 1)[1].decode() for r in unmerged.split(b'\0') if r} == {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
    named, effective = check_pins(root, before)
    agents, agent_resolutions = union_conflicts(label, 'AGENTS.md', root)
    ledger, ledger_resolutions = union_conflicts(label, 'docs/spec/mistakes-ledger.md', root)
    # Read the actual list, not just the memory note, before adding a distinct defect class.
    assert 'declaring-source globals' not in agents and 'known ROLE_DATA' not in agents
    anchor = '## 5. Before you stop (or when a usage limit is near)'
    assert agents.count(anchor) == 1
    agents = agents.replace(anchor, LESSON + '\n\n' + anchor)
    assert LEDGER_FOLLOWUP.splitlines()[0] not in ledger
    ledger = ledger.rstrip('\n') + '\n\n' + LEDGER_FOLLOWUP
    hf = (E / 'BEFORE/main/docs/HANDOFF.md').read_text(encoding='utf-8')
    original_hf = hf
    now = ('ANSWER 2026-11-14 TO ROOT / CODEX-P5: PORTALCOREIPC CURRENT DOC-CARRIER JOIN; Root01a1d35d-6f16 / delegated p6_gate_orchestrator / win-naji, Draft194. '
           'Ordinary --no-ff Main b2af3ff87de14566a87128d914b9a77aefd6b35a joined into prior194 head94e6bcb54421a9e720f9e3d3863fec1cd3ecb44e, docs only. '
           'IdentityDelta evidence .cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-doc-carrier-194-195-v1/PORTAL_DOC_IDENTITY_BEFORE_COMMIT.json; '
           'PREFLIGHT1b336593. Complete non-document names/modes/OIDs fixed, all45 named source/input pins and effective6 fixed; master/readme2b73/precedence/dev-error and plan bytes unchanged. '
           'Latest Main HANDOFF/P5/VERSION current records retained; both distinct AGENTS/ledger lesson sets retained, with explicit follow-up for declaring-source ROLE_DATA fixture closure (no product/native authority). '
           'BOTH original NORMAL64 legs remain actual12536PASS/CLEAN each ONLY on0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120/Td38274903e44b1be4c5f08519b595139ab7d41e0/all2539 exact: '
           'A6b5b311a, B0aa7052b, joint metadata4040fa84, original receipt heads unchanged. No test replay, new PG or acceptance transfer to the document carrier. '
           'Original NORMAL54ce905 RED23/11764 and bounded failed23 PASS2049 remain separate; source9HOLD/review634590+08c157+fixture4f3c6 reused on exact inputs. '
           'NEXT ordinary updated194→195 doc join, then Root reviews actual counts/identity and any exact-head PG/NORMAL66 release. '
           'PR194OPEN/DRAFT/noautoMerge; no PR/main merge/source/native/router/LIVE/paid/deploy. Native UID/cohort/default/TLS/SSE/other early consumers/VERSION/history/full gates/finaltrain/integrated acceptance/verifiedmerge/release/deploy/full6 OPEN. '
           'RealaccountsBLOCKEDP7P8. OriginalsyncLOCK_HELD/no break/cache-memory mirrorUNCONFIRMED. Exclusive PortalW+HTTPW Git/index/HF doc-only lease retained until explicit clean release.')
    hf, now_line = replace_line(hf, lambda line: ': PORTALCOREIPC POINTER;' in line, now)
    row = ('| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator docs-only / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | '
           'Ordinary Mainb2af→194 doc carrier, nonDoc blobs/source45/effective6 fixed; both AGENTS/ledger lesson sets preserved. BOTH NORMAL64 A/B each12536PASS/CLEAN remain on0ab/2539 only, receipts6b5b/0aa705. '
           'No PG/test replay or receipt retag. NEXT updated194→195 join then Root counts/input/PG disposition; source9HOLD, native/default/VERSION/finaltrain/merge/release/full6 OPEN. |')
    hf, row_line = replace_line(hf, lambda line: line.startswith('| P6 private portal Core IPC consumer |'), row)
    arabic = ('- نجح فحص ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء على المصدر0ab. ونجحHTTP عبر إيصالين منفصلين: حالة سليمة ثم٧٣ حالة على0e5f؛ لا إيصال كلي جديد ولا تشغيلNORMAL66 بعد. '
              'رُبطت وثائقMain الحديثة إلى فرع البوابة فقط مع ثبات المصدر والمدخلات وحفظ دروس الطرفين؛ يليها ربطHTTP والتحقق من الهوية دون إعادة ما نجح. '
              'VERSION٢٩ نشط فيDraft196، مصدره غير مكتمل وفحصه الثابت أحمر ومراجعته مفتوحة؛ القبول الأصلي وبقية متطلبات٦ باقية.')
    hf, summary_line = replace_line(hf, lambda line: line.startswith('- نجح فحص ربط البوابة في الجزأينA وB'), arabic)
    assert sum(a != b for a, b in zip(original_hf.splitlines(), hf.splitlines())) == 3
    assert len(original_hf.splitlines()) == len(hf.splitlines())
    outputs = {'AGENTS.md': agents, 'docs/spec/mistakes-ledger.md': ledger, 'docs/HANDOFF.md': hf}
    # All potentially refusing checks precede tracked writes.
    for name, text in outputs.items():
        assert not any(marker in text for marker in ['<<<<<<<', '=======', '>>>>>>>']), name
        (root / name).write_bytes(text.encode('utf-8'))
    assert check_pins(root, before) == (named, effective)
    put(E / 'PORTAL_RESOLUTION.json', {'status': 'DOC_ONLY_RESOLVED_PENDING_STAGE_IDENTITY_COMMIT',
         'main': MAIN, 'parent_before': before['head'], 'agents_conflicts': agent_resolutions,
         'ledger_conflicts': ledger_resolutions, 'all_original_nonempty_lesson_lines_retained': True,
         'same_heading_divergence': 'Conflict chunks are disjoint appended lessons; no common title with divergent body was overwritten. Original stages retained.',
         'lesson_followup': LESSON, 'lesson_existing_related': 'AGENTS section4 lesson47 DATA/native boundary retained; declaring-source global closure was absent',
         'handoff_latest_main_retained_except_owned_now_row_summary_lines': [now_line, row_line, summary_line],
         'tracked_outputs_sha256': {name: SHA((root / name).read_bytes()) for name in outputs},
         'source_named_pins': named, 'effective6': effective,
         'protected_access': 'Git metadata only; no protected bytes/stat/hash', 'tests_or_gates_run': False})
    print(json.dumps({'status': 'PORTAL_DOCS_RESOLVED_PENDING_COMMIT', 'resolution_sha256': SHA((E / 'PORTAL_RESOLUTION.json').read_bytes()), 'lesson_added_as_followup': True}))


if __name__ == '__main__':
    assert sys.argv[1:] == ['portal'], 'Only the explicit released portal resolution is implemented in this invocation.'
    try:
        resolve_portal()
    except BaseException as exc:
        put(E / 'PORTAL_RESOLUTION_FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'dependent_actions_stopped': True})
        raise
