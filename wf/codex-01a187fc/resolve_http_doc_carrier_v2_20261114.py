"""Keep refreshed canonical HANDOFF and truthful owned HTTP status in its doc merge."""
from pathlib import Path
import json
import runpy

R = Path('C:/Users/NSDAA/CRYPTO')
H = runpy.run_path(str(R / '_wf/codex-01a187fc/resolve_doc_carrier_194_195_20261114.py'), run_name='workflow_helpers')
E, PF, SHA, put, git = (H[k] for k in ('E', 'PF', 'SHA', 'put', 'git'))
W = H['HTTP']
BEFORE = PF['http_before']
C = json.loads((E / 'PORTAL_COMMITTED_RESULT.json').read_bytes())
replace_line = H['replace_line']


def leaf_sections(text):
    answer = {}
    active = None
    for line in text.splitlines():
        if line.startswith('### '):
            assert line not in answer
            active = line
            answer[active] = []
        elif active is not None:
            answer[active].append(line)
    return {k: '\n'.join(v).strip() for k, v in answer.items()}


try:
    assert git('http-resolve-v2-head', 'rev-parse', 'HEAD', root=W).decode().strip() == BEFORE['head']
    assert git('http-resolve-v2-merge-head', 'rev-parse', 'MERGE_HEAD', root=W).decode().strip() == C['head']
    unmerged = git('http-resolve-v2-unmerged', 'ls-files', '-u', '-z', root=W)
    assert {r.split(b'\t', 1)[1].decode() for r in unmerged.split(b'\0') if r} == {'docs/HANDOFF.md'}
    named, effective = H['check_pins'](W, BEFORE)
    lesson_records = {}
    for name in ['AGENTS.md', 'docs/spec/mistakes-ledger.md']:
        actual = (W / name).read_text(encoding='utf-8')
        carrier = git('http-resolve-v2-carrier-' + name.replace('/', '_'), 'show', C['head'] + ':' + name, root=W).decode('utf-8')
        original = (E / 'BEFORE/http' / name).read_text(encoding='utf-8')
        if name == 'AGENTS.md':
            assert actual == carrier, name
        else:
            title = '### 2026-11-14 Codex / Phase6: own the complete HTTP lifetime and safe refusal operands'
            assert original.count(title) == 1 and actual.count(title) == 1 and title not in carrier
            entry = original.split(title, 1)[1].split('\n### ', 1)[0].strip()
            exact_entry = title + '\n\n' + entry + '\n\n'
            assert actual.count(exact_entry) == 1
            assert actual.replace(exact_entry, '') == carrier, name
        assert all(line in actual for line in carrier.splitlines() if line.strip()), name
        assert all(line in actual for line in original.splitlines() if line.strip()), name
        lesson_records[name] = {'unchanged_from_refreshed194': actual == carrier, 'additional_http_entry_only': name.endswith('mistakes-ledger.md'), 'all_refreshed194_and_prior_http_nonempty_lines_retained': True, 'sha256': SHA(actual.encode())}
    # Verify common ledger entry headings were not resolved by silently choosing one body.
    left = leaf_sections((E / 'CONFLICTS/portal/2/docs/spec/mistakes-ledger.md').read_text(encoding='utf-8'))
    right = leaf_sections((E / 'CONFLICTS/portal/3/docs/spec/mistakes-ledger.md').read_text(encoding='utf-8'))
    divergent = [k for k in left.keys() & right.keys() if left[k] != right[k]]
    actual_ledger = (W / 'docs/spec/mistakes-ledger.md').read_text(encoding='utf-8')
    for title in divergent:
        for side in (left[title], right[title]):
            assert all(line in actual_ledger for line in side.splitlines() if line.strip()), title
    hf = git('http-resolve-v2-carrier-handoff', 'show', C['head'] + ':docs/HANDOFF.md', root=W).decode('utf-8')
    original_hf = hf
    now = ('ANSWER 2026-11-14 TO ROOT / CODEX-P5: PORTALHTTPRUNTIME CURRENT DOC-CARRIER JOIN; Root01a1d35d-6f16 / delegated p6_gate_orchestrator / win-naji, Draft195. '
           'Ordinary --no-ff refreshed194 H9644535485156289659339690692b708b5426e0d/T85f4d3e80d1ff817be0e43524cb7037a1c961a70 (Mainb2af docs joined) into prior195 eedd226091e307f01ac47713afe1e9f21b06a004; docs only. '
           'IdentityDelta .cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-doc-carrier-194-195-v1/HTTP_DOC_IDENTITY_BEFORE_COMMIT.json; '
           'complete non-document names/modes/OIDs fixed, all50 named source/input pins including source7 fixed, effective6 and master/readme2b73/precedence/dev-error/plan bytes fixed. '
           'Latest canonical P5/VERSION records retained, both lesson sets and the explicit 0e5f declaring-source global-closure workflow follow-up retained; no product grant or general reseal authority. '
           'TWO original actual diagnostic receipts remain ONLY on0e5f8f011fe9b928d407eece3c63c8229194c742/T162ea0da5a208a85695d59c3875e4d3de800d389/all2542 exact: '
           'firsthealthy1 PASS/CLEANcf1ff and first uncollected73 PASS/CLEANb01591951e9ed6417ad09424f00fa9321c154e9ddd90f47925d37500a64c47c6 (HTTP51+arch22/38.93s/no skips or deselection). '
           'No fresh aggregate74 receipt or invented positive IDs. Original firsthealthyRED865ace retained. Source7CPadd177/review910254 and originalPG66GREEN9a802 remain at their original recorded source, not retagged to this document carrier. '
           'AdaptedROLE DATA only: no pristine production closure/native UID1001/1002/1003 credit. Separate Portal originalNORMAL64 A/B each12536PASS/CLEAN remain on0ab only, joint4040fa84. '
           'NEXT Root reviews actual observed count/tree/docIdentityDelta and prepared finiteNORMAL66 guard before any actual exact-head PG/NORMAL66 release; no gate launched during joins. '
           'Source7HOLD/PR195OPEN/DRAFT/noautoMerge; native cohort/defaultIMAGE/TLS/provision/redaction/SSE/Arabicassets/early consumers/VERSION/authoritative gates/integrated acceptance/verifiedmerge/release/deploy/full6 OPEN. '
           'VERSION29 separate Draft196 ACTIVE/sourceWIP/staticRED/IRopen; no installedreader8 credit. RealaccountsBLOCKEDP7P8. OriginalsyncLOCK_HELD/no break/cache-memory mirrorUNCONFIRMED. '
           'Exclusive PortalW+HTTPW Git/index/HF doc-only lease retained until both merge results push/remote verification and explicit clean release; no source/main/PRmerge/router/LIVE/paid/native/test action.')
    hf, now_line = replace_line(hf, lambda line: ': PORTALHTTPRUNTIME POINTER ' in line, now)
    row = ('| P6 actual browser HTTP pairing and private read | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator docs-only / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | '
           'Ordinary refreshed194964453→195 documentation join after Mainb2af; allnonDoc/source50 inclsource7/effective6 fixed. '
           'Originalhealthy1cf1ff+uncollected73b015 PASS/CLEAN remain on0e5f/2542, no fresh74/receipt retag. AdaptedROLE DATA only/no native or pristineclosure credit. '
           'NEXT Root actualcount/docIdentityDelta/preparedNORMAL66 review before any newPG/run; source7HOLD/native/default/VERSION/gates/merge/release/full6 OPEN. |')
    hf, row_line = replace_line(hf, lambda line: line.startswith('| P6 actual browser HTTP pairing and private read |'), row)
    old_next = 'NEXT ordinary updated194→195 doc join, then Root reviews actual counts/identity and any exact-head PG/NORMAL66 release.'
    new_next = 'Ordinary updated194→195 documentation join is recorded in the same current carrier; NEXT Root reviews actual counts/identity and any exact-head PG/NORMAL66 release.'
    assert hf.count(old_next) == 1
    hf = hf.replace(old_next, new_next)
    old_row_next = 'NEXT updated194→195 join then Root counts/input/PG disposition;'
    assert hf.count(old_row_next) == 1
    hf = hf.replace(old_row_next, 'Updated194→195 doc join recorded; NEXT Root counts/input/PG disposition;')
    arabic = ('- نجح فحص ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء على المصدر0ab. ونجحHTTP عبر إيصالين منفصلين: حالة سليمة ثم٧٣ حالة على0e5f؛ لا إيصال كلي جديد ولا تشغيلNORMAL66 بعد. '
              'رُبطت وثائقMain الحديثة إلى١٩٤ ثم إلى١٩٥ بدمجين عاديين، مع ثبات ملفات المنتج والمدخلات وحفظ دروس الطرفين. التالي مراجعةRoot للهوية والأعداد الفعلية قبل أي فحص جديد، دون إعادة ما نجح. '
              'VERSION٢٩ نشط فيDraft196، مصدره غير مكتمل وفحصه الثابت أحمر ومراجعته مفتوحة؛ القبول الأصلي وبقية متطلبات٦ باقية.')
    hf, summary_line = replace_line(hf, lambda line: line.startswith('- نجح فحص ربط البوابة في الجزأينA وB'), arabic)
    assert len(original_hf.splitlines()) == len(hf.splitlines())
    assert sum(a != b for a, b in zip(original_hf.splitlines(), hf.splitlines())) == 5
    assert not any(marker in hf for marker in ['<<<<<<<', '=======', '>>>>>>>'])
    # No potential validation refusal remains before this only tracked write.
    (W / 'docs/HANDOFF.md').write_bytes(hf.encode('utf-8'))
    assert H['check_pins'](W, BEFORE) == (named, effective)
    put(E / 'HTTP_RESOLUTION.json', {'status': 'DOC_ONLY_RESOLVED_PENDING_STAGE_IDENTITY_COMMIT',
         'parents': [BEFORE['head'], C['head']], 'latest_canonical_main_p5_version_retained': True,
         'all_prior_lesson_lines_retained': lesson_records, 'same_leaf_heading_divergence_in_portal_ledger_union': divergent,
         'common_leaf_heading_count': len(left.keys() & right.keys()),
         'handoff_only_owned_now_row_summary_updates': [now_line, row_line, summary_line],
         'portal_now_row_refreshed_for_completed_join_in_http_carrier': True,
         'source50': named, 'source7': PF['source7_before'], 'effective6': effective,
         'handoff_sha256': SHA((W / 'docs/HANDOFF.md').read_bytes()), 'tests_or_gates_run': False})
    print(json.dumps({'status': 'HTTP_DOCS_RESOLVED_PENDING_COMMIT', 'resolution_sha256': SHA((E / 'HTTP_RESOLUTION.json').read_bytes()), 'source_pin_count': len(named)}))
except BaseException as exc:
    put(E / 'HTTP_RESOLUTION_V2_FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'dependent_actions_stopped': True})
    raise
