"""Coordination-only checkpoint; retained native source is untouched."""
import hashlib
import json
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).parent
COORD = C / '.claude/worktrees/p6-coordination-01a20b61'
LABEL = 'DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126'
HEAD = 'c6215877fa3c4d28f21400c34db16c9cf4cc7ef4'
backup = A / 'continuity-before-gate-read-start'
backup.mkdir()
paths = [C / '.cache/integration/p6-critical-executor-01a20b61/v1/CURRENT.json', C / '.cache/integration/p6-source7-current-union-01a20b61/v1/ROOT-CONTINUATION.json']
for index, path in enumerate(paths):
    raw = path.read_bytes()
    (backup / (str(index) + '-' + path.name)).write_bytes(raw)
    data = json.loads(raw)
    data['current_source'] = HEAD
    data['current_code'] = HEAD
    data['current_docs_head'] = HEAD
    data['state'] = 'C621_METADATA15_TERMINAL0_ARCHIVED_OWNED_CLEANUP_COMPLETE_ORIGINAL_GATE_READ57888_RUNNING'
    data['coordination_ownership'] = 'Executor owns coordinator/canonical packets and sole test operation. Gate/SI9 hunk WRITE remains temporary exclusive RootP5 contextual H3 until actual RETURN; no new Root6 source edits.'
    data['current_native'] = {'label': LABEL, 'exec_session': 57888, 'source': HEAD, 'case': 'sbox-installed-gate-read', 'stage_at_publication': 'LOCAL_PREPARATION_SUBJECT_NOT_YET_OBSERVED', 'current_metadata_record': '5949b776c961f625e22ed359d3b731579557a441871e4f3cd55ba72c3d21db7c', 'original_root_seconds': 180, 'phase_accepted': False}
    data['current_metadata15'] = {'label': 'DIAG-P6-SBOX-META-C621-TEST-20261126', 'receipt_exit': 0, 'identity': 'PROVEN_CLEAN_AND_UNCHANGED', 'archive_sha256': '004b85211ef58dddd09540ad57d0a732fd8d73a66814cb6724302d03c69590af', 'all_byte_verified_members': 18, 'inspection_sha256': '0557149b60de1391af4ea74a26615b29c1cfb6cc96f79a13f7a62cdc41598875', 'namespace_removed': True, 'official_owned_frozen_removed': True, 'whole_image_or_phase': False}
    data['current_critical_next'] = {'target_test': 'EXCLUSIVELY_RESERVED_ORIGINAL_GATE_READ57888', 'operator': '/root/p6_closure_executor_current', 'source': HEAD, 'next': 'Finish original gate-read receipt/archive/owned cleanup; then original adv12 without metadata15/bootstrap18 replay. Gate-read AppUID1010/1001 and KEY_MISSING measured only; no CP4/slot/image/phase promotion.', 'qualification': 'Source6 A1439 at b346; H3 product A947 oldA8 RED1438+2 with FD2PASS; final test-only e9f B1 GREEN173/PG0/A[] separately. c621 docs-only successor, no union qualification.', 'whole_phase': 'OPEN', 'producer_dependency': 'Protected NativePaper/PFS/receiver-observer existing HYG3 owner release remains pending; WIP4 bc01 not adopted, PPS2defs held by P5.'}
    data['next_step'] = data['current_critical_next']['next']
    data['target_still_held'] = True
    data['previous_front_snapshot'] = {'path': str(backup / (str(index) + '-' + path.name)), 'sha256': hashlib.sha256(raw).hexdigest()}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

handoff = COORD / 'docs/HANDOFF.md'
old = handoff.read_text(encoding='utf-8')
line = '- **P6 metadata15 actual CLOSED / next original gate-read START, 2026-11-26:** DIAG-P6-SBOX-META-C621-TEST-20261126/session85223 TERMINAL0/PROVEN_CLEAN_AND_UNCHANGED; archive004b85211ef58dddd09540ad57d0a732fd8d73a66814cb6724302d03c69590af independently verified18CRC/allbytes, inspection C:/Users/NSDAA/CRYPTO/.cache/integration/p6-current-installed-role-context-01a20b61/v1/cohort-c621/ACTUAL-C621-INSTALLED-METADATA-INSPECTION.json SHA0557149b60de1391af4ea74a26615b29c1cfb6cc96f79a13f7a62cdc41598875. Original namespace gone/official owned frozen removed; metadata component15 only, product runtime/init/slot/final image false. Next DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126/session57888 actually RUNNING in original local preparation on same clean c621/current metadata5949; subject not yet observed at publication. Original run_receipted/LoadOwner/test/Root180/judge gate_read=True, one distinct original case; no producer/build or18/15 replay. AppUID1010/1001, KEY_MISSING/purpose/revocation are measured only, no CP4/phase grant; adv12 follows with ROUTE_B_ONLY boundary. RootP5 adopted contextual H3 at ed3f26375e511db128bde33cee570ca68972bc9e and retains temporary exclusive Gate/SI9 until actual RETURN; no Root6 hunk/performance CODE. Explicit existing unchanged DATA helper transfer/reuse RELEASE: scripts/linux_trade_portal_data.py SHA bff2f9abf117887947d2156df6bf65debf0f7faa836a04b05de3623b407cf548, verified carrier by Parent8804; P5 CACHE contextual6 already complete, no extra dependency packet/test/review needed and no runtime authority from transfer. Protected HYG3/PPS ownership and whole P5/PAPER/default-image/QA/mutations/exits17/final review/merge/deploy remain OPEN.\n\n'
handoff.write_text(line + old, encoding='utf-8', newline='\n')
print('CONTINUITY_UPDATED_SOURCE_UNTOUCHED')
