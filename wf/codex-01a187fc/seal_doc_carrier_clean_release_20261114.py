"""Read-only final verification and ignored evidence for explicit Root lease handback."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-doc-carrier-194-195-v1'
PF = json.loads((E / 'PREFLIGHT.json').read_bytes())
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def put(path, value):
    assert not path.exists()
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


def git(label, root, *args):
    command = ['git', '-c', 'core.fsmonitor=false', *args]
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        proc = subprocess.Popen(command, cwd=root, env=ENV, stdout=out, stderr=err)
        put(E / (label + '.PROCESS.json'), {'command': command, 'cwd': str(root), 'pid': proc.pid})
        code = proc.wait()
    raw = (E / (label + '.stdout.log')).read_bytes()
    put(E / (label + '.RESULT.json'), {'exit': code, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA((E / (label + '.stderr.log')).read_bytes())})
    assert code == 0, label
    return raw


try:
    results = {}
    for label, dirname in [('portal', 'p6-portal-core-ipc'), ('http', 'p6-portal-http-runtime')]:
        root = R / '.claude/worktrees' / dirname
        record = json.loads((E / (label.upper() + '_COMMITTED_RESULT.json')).read_bytes())
        assert git(label + '-release-head', root, 'rev-parse', 'HEAD').decode().strip() == record['head']
        assert git(label + '-release-tree', root, 'rev-parse', 'HEAD^{tree}').decode().strip() == record['tree']
        assert not git(label + '-release-status', root, 'status', '--porcelain=v1', '-z')
        assert not git(label + '-release-index', root, 'diff', '--cached', '--name-only', '-z')
        pins = PF[label + '_before']['named_pins']
        assert 'deploy/router/bootstrap.toml' not in pins
        assert {name: SHA((root / name).read_bytes()) for name in pins} == pins
        proofpath = E / (label.upper() + '_DOC_IDENTITY_BEFORE_COMMIT.json')
        assert SHA(proofpath.read_bytes()) == record['identity_proof_sha256']
        lesson_lines = [i for i, line in enumerate((root / 'AGENTS.md').read_text(encoding='utf-8').splitlines(), 1)
                        if line.startswith('- Fixture DATA replacements must be checked against their actual declaring-source globals')]
        assert len(lesson_lines) == 1
        results[label] = {'head': record['head'], 'tree': record['tree'], 'count': record['count'], 'parents': record['parents'],
                          'identity_proof_sha256': record['identity_proof_sha256'], 'named_pin_count': len(pins),
                          'source_fixed': True, 'empty_index_and_clean_tree': True,
                          'remote_verified_by': label + '-final-remote-verify.RESULT.json', 'workflow_lesson_line': lesson_lines[0]}
    result = {'utc': datetime.now(timezone.utc).isoformat(), 'status': 'BOTH_ORDINARY_DOC_CARRIERS_PUSHED_REMOTE_VERIFIED_CLEAN_RELEASE_TO_ROOT',
              'selected_main': PF['selected_main'], 'selected_main_vs756_delta': 'HANDOFF only', 'results': results,
              'http_source7_before_after_fixed': PF['source7_before'], 'effective6_before_after_fixed': PF['http_before']['effective6'],
              'all_product_package_grant_config_and_authority_inputs_fixed': True,
              'only_document_delta_each_branch': ['AGENTS.md', 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md'],
              'lessons': 'All original nonempty rule/lesson lines retained; distinct HTTP lifetime entry retained; new global-role-closure fixture lesson is explicitly a current follow-up to0e5f, not retrospective same-commit credit.',
              'preserved_workflow_safe_refusal': 'HTTP_RESOLUTION_FAILURE.json, original workflow raw, finite corrected workflow55551365/proof323bd4dc; carried in same HTTP merge HANDOFF',
              'portal_receipts_unchanged': {'source_head': '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120', 'count': 2539,
                                           'A_ROOT': '6b5b311a5006e0f12791860a65ddf561fa1d05006a88cdbfa8798ac28f07b791',
                                           'B_ROOT': '0aa7052b12d192011c617fab5b4535a24a5021e8e4e7413bb33a43c2032c794f',
                                           'outcome_each': '12536PASS/CLEAN', 'receipt_retagged': False},
              'http_receipts_unchanged': {'source_head': '0e5f8f011fe9b928d407eece3c63c8229194c742', 'count': 2542,
                                         'healthy1': 'cf1ff', 'remaining73_ROOT': 'b01591951e9ed6417ad09424f00fa9321c154e9ddd90f47925d37500a64c47c6',
                                         'fresh_aggregate74_receipt': False, 'receipt_retagged': False},
              'runtime_tests_pg_normal66_native_main_pr_merge_automerge_deploy': 'NONE during doc joins',
              'normal66_preparation': {'workflow_sha256': '2c570697c8d0811ce0988aff22ccc95b76acc062a5236522c6378e48e13aa6c9',
                                       'expected_plain_array_len': 66, 'guard_changed_during_doc_join': False,
                                       'release': 'HOLD for Root review of final source/count/docIdentityDelta and actual exact-head PG binding; no overrides'},
              'protected_bootstrap': 'Git name/mode/kind/OID metadata only; never stat/read/hash',
              'phase6_native_default_cohort_version_finaltrain_review_merge_release_deploy': 'OPEN; realaccounts BLOCKEDP7P8',
              'lease': 'EXPLICIT CLEAN RELEASE: PortalW and HTTPW Git/index/HF return to Parent Root; source9/source7 HOLD; orchestrator will not edit or launch without a new release'}
    put(E / 'CLEAN_RELEASE.json', result)
    print(json.dumps({'status': result['status'], 'results': results, 'clean_release_sha256': SHA((E / 'CLEAN_RELEASE.json').read_bytes())}))
except BaseException as exc:
    put(E / 'CLEAN_RELEASE_FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'dependent_actions_stopped': True})
    raise
