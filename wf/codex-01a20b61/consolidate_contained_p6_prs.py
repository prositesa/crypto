"""Close only exact ancestor PR heads, retaining all branches and successor links."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p6-pr-consolidation-01a20b61/current-5cdea2'
HEAD = '5cdea2aeada31db43c075ac6bb3cbe732872edf9'
SUCCESSOR = 'https://github.com/prositesa/crypto/pull/217'


def run(argv):
    return subprocess.run(argv, check=True, capture_output=True).stdout


def view(number):
    return json.loads(run(['gh', 'pr', 'view', str(number), '--repo', 'prositesa/crypto',
                           '--json', 'number,state,headRefOid,headRefName,body,url']))


def process(pin):
    folder = A / f'PR-{pin["number"]}'
    folder.mkdir(exist_ok=False)
    result = {'number': pin['number'], 'expected_head': pin['headRefOid'],
              'successor': SUCCESSOR, 'branches_deleted': False, 'merge_performed': False}
    try:
        before = view(pin['number'])
        (folder / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n')
        if before['state'] != 'OPEN' or before['headRefOid'] != pin['headRefOid']:
            result['status'] = 'SKIPPED_CHANGED_OR_CLOSED'
            return result
        assert before['headRefName'].startswith('codex/p6-') and before['number'] != 217
        run(['git', '-C', str(C), 'merge-base', '--is-ancestor', before['headRefOid'], HEAD])
        footer = (f'\n\nSuperseded by [{"#217"}]({SUCCESSOR}). The complete PR head '
                  f'`{before["headRefOid"]}` is an ancestor of the preserved coherent candidate '
                  f'`{HEAD}`. Its commits and branch remain retained. This closes the superseded '
                  'review lane; whole Phase 6 tests, native acceptance and release/deployment '
                  'remain open in #217. No merge to main or acceptance is implied.\n')
        body_file = folder / 'SUCCESSOR-BODY.md'
        body_file.write_text((before['body'] or '').rstrip() + footer, encoding='utf-8')
        run(['gh', 'pr', 'edit', str(pin['number']), '--repo', 'prositesa/crypto',
             '--body-file', str(body_file)])
        recheck = view(pin['number'])
        (folder / 'PRE-CLOSE.json').write_text(json.dumps(recheck, indent=2) + '\n')
        if recheck['state'] != 'OPEN' or recheck['headRefOid'] != pin['headRefOid']:
            result['status'] = 'SUCCESSOR_LINKED_CLOSE_SKIPPED_CHANGED_HEAD'
            return result
        assert SUCCESSOR in recheck['body']
        run(['gh', 'pr', 'close', str(pin['number']), '--repo', 'prositesa/crypto'])
        after = view(pin['number'])
        (folder / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n')
        if after['headRefOid'] != pin['headRefOid']:
            run(['gh', 'pr', 'reopen', str(pin['number']), '--repo', 'prositesa/crypto'])
            result['status'] = 'REOPENED_CONCURRENT_HEAD_MOVEMENT'
            return result
        assert after['state'] == 'CLOSED' and SUCCESSOR in after['body']
        result['status'] = 'CLOSED_EXACT_ANCESTOR_WITH_SUCCESSOR'
        return result
    except Exception as error:
        result.update(status='ERROR_PRESERVED', error=f'{type(error).__name__}: {error}')
        return result
    finally:
        (folder / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n')


def main():
    inventory = json.loads((A / 'ANCESTRY.json').read_bytes())
    assert inventory['source_head'] == HEAD and inventory['successor'] == SUCCESSOR
    successor = view(217)
    assert successor['state'] == 'OPEN' and successor['headRefOid'] == HEAD
    pins = [row for row in inventory['rows'] if row['whole_head_contained']]
    results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for task in as_completed([pool.submit(process, row) for row in pins]):
            result = task.result()
            results.append(result)
            print(json.dumps({'number': result['number'], 'status': result['status']}), flush=True)
    report = {'successor_head': HEAD, 'results': sorted(results, key=lambda row: row['number']),
              'unproven_left_open': [row['number'] for row in inventory['rows'] if not row['whole_head_contained']],
              'no_branch_deletion_merge_or_phase_acceptance': True}
    raw = (json.dumps(report, indent=2, sort_keys=True) + '\n').encode()
    (A / 'RESULT.json').write_bytes(raw)
    print(json.dumps({'closed': sum(r['status'] == 'CLOSED_EXACT_ANCESTOR_WITH_SUCCESSOR' for r in results),
                      'result_sha256': hashlib.sha256(raw).hexdigest()}), flush=True)


if __name__ == '__main__':
    main()
