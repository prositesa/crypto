"""Closed diagnostic helpers. No exception text/locals or source mutation."""
from __future__ import annotations
import stat
from pathlib import Path
from typing import cast
DIAG_PATHS = ('/usr/local/lib', '/run', '/usr/local/lib/trader-vps', '/run/brain')
DIAG_CLASSES = {'AssertionError', 'RuntimeError', 'ValueError', 'TypeError', 'AttributeError', 'OSError', 'FileNotFoundError', 'PermissionError', 'ChildProcessError', 'ProcessLookupError', 'SupervisorError', 'HeldError', 'HelperError', 'ClockProbeHeldError', 'AccountHeldError'}
DIAG_CODES: set[str] = {'ACTUAL_HELPER_READY_TIMEOUT', 'ACTUAL_PEER_EXEC_POLICY_DIFFERS', 'PUBLIC_PEER_DIFFERS', 'PROCESS_PATH_CHANGED', 'ACTUAL_STOPPED_WORKER_LINEAGE_DIFFERS', 'FIXTURE_HELPER_LOG_BOUND', 'FIXTURE_HELPER_EVENT_LIMIT', 'ADVISORY_PEER_ACK_DIFFERS_FROM_NATIVE', 'FIXTURE_HELPER_PATH_CHANGED', 'FIXTURE_MEMBER_REAP_TIMEOUT', 'PRIVATE_FIXTURE_PACKET_REFUSED', 'STAGE_FILE_READ_INCOMPLETE', 'FIXED_LOADER_MISSING', 'ACTUAL_CLOCK_ENGINE_HELD', 'AUDIT_HANDLES_MISSING', 'FIXTURE_CALLS_DIRECTORY_CHANGED', 'FROZEN_KERNEL_CHANGED', 'ACTUAL_PUBLIC_CLOCK_SCHEMA', 'INDEPENDENT_NATIVE_PEER_CREDENTIALS_DIFFER', 'AUDIT_OBSERVER_NOT_TERMINAL', 'PRODUCT_REAP_NOT_ZERO', 'PRIVATE_FIXTURE_PACKET_LIMIT', 'STAGE_DIRECTORY_REMOVAL_UNCONFIRMED', 'FIXTURE_LOG_CUSTODY_CHANGED', 'PROCESS_START_CHANGED', 'PUBLIC_PEER_START_DIFFERS', 'ORIGINAL_PEER_NOT_OWNED_ALIVE', 'ORIGINAL_PEER_DIED_AT_CAUSAL_RESULT', 'UNACKNOWLEDGED_PEER_REAP', 'STAGED_FILE_NATIVE_CUSTODY_REFUSED', 'ACTUAL_SUPERVISOR_GROUP_REAP_TIMEOUT', 'LIVE_ADOPTED_ROOT_WORKER_WITH_RELEASED_GENERATION', 'ACTUAL_WORKER_STOP_TIMEOUT', 'BYTECODE_MUST_BE_DISABLED', 'FIXTURE_PEER_REAP_IDENTITY', 'PEER_NATIVE_IDENTITY_REQUIRED', 'ACTUAL_GROUP_NOT_BOUND', 'ACTUAL_STAGE_CUSTODY_RECEIPT_INCOMPLETE', 'STAGE_FD_NOT_CLOSED', 'ACTUAL_CLIENT_PROOF_MISSING', 'PEER_COMMAND_REFUSED', 'STAGED_ACTUAL_HASH_DIFFERS', 'FROZEN_IMAGE_SOURCE_CHANGED', 'STAGE_FD_CLOSURE_UNKNOWN', 'PROCESS_FD_CHANGED', 'FIXTURE_LOG_SCHEMA', 'ACTUAL_OBSERVER_TERMINAL_AUDIT_MISSING', 'FIXTURE_DIRECTORY_CUSTODY', 'NATIVE_LINUX_REQUIRED', 'AUDIT_EOF_NOT_READY', 'STAGE_DIRECTORY_CHANGED', 'STAGE_FILE_READ_CHANGED', 'FIXTURE_ADOPTED_WORKER_REAP_TIMEOUT', 'AUDIT_CREDENTIAL_FRAMING_CHANGED', 'STAGE_HASH_INPUT_STAMP_CHANGED', 'PEER_EXIT_COMMAND_REFUSED', 'STAGE_POSTUNLINK_IDENTITY_CHANGED', 'STAGE_FILE_SIZE_REFUSED', 'STAGE_POSTUNLINK_READ_REFUSED', 'ACTUAL_PUBLIC_BYTES_MISSING', 'NATIVE_FIXTURE_DEADLINE', 'STAGE_PREUNLINK_CHANGED', 'PIDFD_GENERATION_CHANGED', 'AUDIT_PRODUCT_DID_NOT_REAP', 'AUDIT_NATIVE_BIRTH_MISSING', 'AUDIT_UNKNOWN_WAIT_ERROR', 'AUDIT_EXTRA_RECORD_NOT_EOF', 'ACTUAL_HELPER_EXITED_BEFORE_READY', 'TRACE_SOURCE_CHANGED', 'PRIVATE_FIXTURE_PACKET_SCHEMA', 'ORIGINAL_PEER_DIED_BEFORE_PRODUCT_RESULT', 'ACTUAL_WORKER_FENCE_TIMEOUT', 'REAL_HELPER_BIRTH_MISSING', 'PRIVATE_FIXTURE_PACKET_SHORT', 'NATIVE_FIXTURE_TIMEOUT', 'ACTUAL_ROOT_REQUIRED', 'STAGED_DIRECTORY_NATIVE_CUSTODY_REFUSED'}
DIAG_FRAMES: dict[str, list[tuple[str, int, int]]] = {'/work/tests/unit/deploy/test_brain_clock_daemon_relay.py': [('_require', 76, 78), ('_now', 81, 82), ('_wait', 85, 88), ('_emit', 91, 93), ('_sources', 96, 108), ('_root', 111, 114), ('_load', 117, 125), ('_dispose_rights', 128, 135), ('_worker_fence', 308, 334), ('_helper_entry', 337, 347), ('_send', 350, 353), ('_receive', 356, 365), ('_peer_entry', 368, 413), ('_credentials', 483, 510), ('_full_stamp', 513, 524), ('_absent', 527, 532), ('_closed_descriptor', 535, 542), ('_held_hash', 545, 551), ('_native_clock_daemon_relay_control', 1038, 1076), ('_native_worker_birth_gap_control', 1079, 1130), ('closed', 154, 155), ('descriptors', 156, 157), ('poll', 158, 158), ('abort', 159, 159), ('__init__', 165, 170), ('closed', 172, 174), ('descriptors', 176, 178), ('_close_duplicates', 180, 186), ('abort', 188, 192), ('_eof', 194, 206), ('poll', 208, 264), ('__init__', 275, 281), ('begin_clock_observation', 283, 289), ('resolve', 291, 292), ('verify_tree', 294, 295), ('render', 297, 298), ('prepare_account', 300, 301), ('__call__', 305, 305), ('fence', 327, 332), ('__init__', 417, 418), ('wall_ns', 420, 421), ('mono_ns', 423, 424), ('capture', 435, 453), ('check', 455, 469), ('alive', 471, 472), ('kill', 474, 476), ('close', 478, 480), ('capture', 561, 581), ('close', 583, 585), ('remove', 587, 619), ('capture', 628, 645), ('close', 647, 649), ('before', 651, 657), ('removed', 659, 675), ('remove', 677, 680), ('__init__', 684, 705), ('_directory', 707, 719), ('_file', 721, 733), ('start', 735, 804), ('peer_start', 806, 835), ('read_logs', 837, 858), ('begin_helper_death', 860, 879), ('reap_helper', 881, 889), ('_close_processes', 891, 908), ('_close_peer', 910, 927), ('_close_handles', 929, 944), ('_remove_runtime', 946, 972), ('_remove_owned', 974, 989), ('close', 991, 1035)], '/work/deploy/router/supervisor.py': [('core_service', 314, 331), ('_json_object', 552, 558), ('_object', 561, 568), ('heartbeat_fresh', 571, 580), ('_child_exec', 740, 770), ('_owned_pidfd', 773, 778), ('_proc_group_read', 788, 887), ('_proc_decode_record', 890, 905), ('_proc_group_record', 908, 909), ('_proc_identity', 921, 923), ('_proc_native_fs', 926, 934), ('_proc_open_beneath', 937, 958), ('_proc_parent', 961, 972), ('_proc_namespace', 975, 986), ('_proc_mount_id', 989, 1000), ('_proc_mount_path', 1003, 1011), ('_proc_mount_options', 1014, 1043), ('_proc_complete_mount', 1046, 1091), ('_proc_not_owned', 1094, 1104), ('_proc_fixed_limit', 1107, 1127), ('_native_children', 1267, 1278), ('_require_helper_waiter', 1389, 1391), ('_record_helper_birth', 1394, 1396), ('_rollback_spawn', 1399, 1409), ('_fork_exec', 1412, 1466), ('_signal_group', 1469, 1471), ('harden_root', 1474, 1481), ('_descendants', 1484, 1502), ('_signal_descendants', 1505, 1516), ('peer_allowed', 1519, 1524), ('_helper_file_identity', 1527, 1538), ('_helper_endpoint', 1541, 1569), ('_helper_match', 1572, 1576), ('_helper_live', 1579, 1584), ('_close_child_channels', 1637, 1642), ('_brain_ssh_shape', 1645, 1654), ('_brain_helper_shape', 1657, 1676), ('_brain_attestd_shape', 1679, 1702), ('_brain_listener_shape', 1705, 1731), ('_brain_runner_shape', 1734, 1768), ('_brain_role_shape', 1771, 1786), ('take_root_key', 2858, 2861), ('wall_ns', 149, 149), ('mono_ns', 150, 150), ('wall_ns', 156, 158), ('mono_ns', 160, 162), ('exited', 182, 197), ('ready', 212, 236), ('__post_init__', 250, 274), ('environment', 276, 283), ('command', 285, 311), ('__init__', 337, 342), ('take_fifo', 344, 361), ('pipe', 363, 381), ('patterns', 383, 412), ('byte_patterns', 414, 425), ('close', 427, 430), ('__repr__', 432, 433), ('__init__', 439, 452), ('check', 454, 464), ('target', 466, 480), ('read', 482, 510), ('write', 512, 546), ('close', 548, 549), ('__init__', 586, 596), ('clean', 598, 603), ('mask_chunk', 605, 617), ('_rotate', 619, 629), ('emit', 631, 667), ('close', 669, 671), ('__post_init__', 699, 714), ('start', 724, 726), ('accept', 728, 735), ('check', 737, 737), ('__init__', 1133, 1151), ('close', 1153, 1156), ('_root', 1158, 1165), ('_read', 1167, 1208), ('_self', 1210, 1217), ('check', 1219, 1228), ('children', 1230, 1264), ('birth', 1293, 1298), ('bind', 1300, 1308), ('observe_terminal', 1310, 1330), ('kill', 1332, 1343), ('capture', 1345, 1368), ('consumed', 1370, 1378), ('close', 1380, 1386), ('poll', 1596, 1627), ('close', 1629, 1634), ('__init__', 1821, 1909), ('_start_helper', 1911, 1924), ('start', 1926, 1961), ('_helper_consumers', 1963, 1966), ('_generation', 1968, 1981), ('_installation_retry', 1983, 1987), ('_installation_invalidate', 1989, 1996), ('_installation_cancel', 1998, 2018), ('_installation_capture', 2020, 2044), ('_installation_begin', 2046, 2077), ('_installation_check', 2079, 2089), ('_installation_finish', 2091, 2135), ('_installation_drain', 2137, 2153), ('_installation_poll', 2155, 2177), ('_installation_due', 2179, 2198), ('_installation_tick', 2200, 2227), ('_require_installation', 2229, 2250), ('_helper_deadline', 2252, 2255), ('_invalidate_helper', 2257, 2273), ('_helper_tick', 2275, 2301), ('_helper_allows', 2303, 2341), ('_require_helper_generation', 2343, 2345), ('_start_tick', 2347, 2363), ('listen', 2365, 2392), ('status', 2394, 2408), ('_terminate', 2410, 2414), ('request_restart', 2416, 2426), ('stop', 2428, 2438), ('_stop_tick', 2440, 2455), ('_consume_child', 2457, 2482), ('_reap_known_children', 2484, 2501), ('_reap_helper_group', 2503, 2538), ('_reap', 2540, 2568), ('_exited', 2570, 2588), ('_close_log', 2590, 2596), ('_feed_log', 2598, 2614), ('_drain', 2616, 2626), ('_control_request', 2628, 2654), ('_watchdog', 2656, 2670), ('tick', 2672, 2699), ('_owns_helper_group', 2701, 2702), ('_abort_helper_group', 2704, 2725), ('_abort', 2727, 2758), ('_state_owner', 2760, 2771), ('_require_directory_custody', 2773, 2778), ('serve', 2780, 2822), ('_close_finished_resources', 2824, 2827), ('_on_signal', 2829, 2831), ('close', 2833, 2855)]}

def diagnostic_paths() -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for name in DIAG_PATHS:
        path = Path(name)
        try:
            info = path.lstat()
        except FileNotFoundError:
            row: dict[str, object] = {'path': name, 'state': 'ABSENT', 'stamp': None}
        except OSError:
            row = {'path': name, 'state': 'UNKNOWN', 'stamp': None}
        else:
            stamp = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
            row = {'path': name, 'state': 'DIRECTORY' if stat.S_ISDIR(info.st_mode) else 'OTHER', 'stamp': stamp}
        result.append(row)
    return result

def diagnostic_chain(error: BaseException) -> dict[str, object]:
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    relation = 'RAISED'
    current: BaseException | None = error
    while current is not None and len(chain) < 4 and (id(current) not in seen):
        seen.add(id(current))
        name = type(current).__name__
        reason = 'UNKNOWN'
        if isinstance(current, AssertionError) and len(current.args) == 1:
            value = current.args[0]
            if type(value) is str and value in DIAG_CODES:
                reason = value
        frames: list[dict[str, object]] = []
        omitted = 0
        scanned = 0
        traceback = current.__traceback__
        while traceback is not None and scanned < 64:
            code = traceback.tb_frame.f_code
            filename, function, line = (code.co_filename, code.co_name, traceback.tb_lineno)
            allowed = any((function == known and first <= line <= last for known, first, last in DIAG_FRAMES.get(filename, [])))
            if allowed and len(frames) < 8:
                frames.append({'path': filename, 'function': function, 'line': line})
            else:
                omitted += 1
            traceback = traceback.tb_next
            scanned += 1
        chain.append({'relation': relation, 'class': name if name in DIAG_CLASSES else 'UNKNOWN', 'reason_code': reason, 'frames': frames, 'omitted_frames': omitted, 'frames_truncated': traceback is not None})
        if current.__cause__ is not None:
            relation, current = ('CAUSE', current.__cause__)
        else:
            relation, current = ('CONTEXT', current.__context__)
    return {'chain': chain, 'chain_truncated': current is not None}

def diagnostic_judge(value: object) -> bool:
    """Pure DATA validation; never upgrades native RED or failed cleanup."""
    try:
        if type(value) is not dict:
            return False
        row = cast('dict[str, object]', value)
        if set(row) != {'status', 'function', 'failure', 'paths_before', 'paths_after', 'source_unchanged', 'diagnostic_only', 'qualified'}:
            return False
        if row['status'] != 'CLOCK_EARLY_FAILURE_DIAGNOSTIC' or row['function'] != '_native_clock_daemon_relay_control':
            return False
        if row['source_unchanged'] is not True or row['diagnostic_only'] is not True or row['qualified'] is not False:
            return False
        for key in ('paths_before', 'paths_after'):
            paths = row[key]
            if type(paths) is not list or len(paths) != len(DIAG_PATHS):
                return False
            for path, expected in zip(cast('list[dict[str, object]]', paths), DIAG_PATHS, strict=True):
                if type(path) is not dict or set(path) != {'path', 'state', 'stamp'} or path['path'] != expected:
                    return False
                if path['state'] not in {'ABSENT', 'DIRECTORY', 'OTHER', 'UNKNOWN'}:
                    return False
                if path['state'] in {'ABSENT', 'UNKNOWN'}:
                    if path['stamp'] is not None:
                        return False
                else:
                    stamp = path['stamp']
                    if type(stamp) is not list or len(stamp) != 9 or any((type(n) is not int for n in stamp)):
                        return False
                    if path['state'] == 'DIRECTORY' and (not stat.S_ISDIR(stamp[2])):
                        return False
        failure = row['failure']
        if type(failure) is not dict or set(failure) != {'chain', 'chain_truncated'}:
            return False
        if type(failure['chain_truncated']) is not bool or type(failure['chain']) is not list or (not 1 <= len(failure['chain']) <= 4):
            return False
        for index, entry in enumerate(failure['chain']):
            if type(entry) is not dict or set(entry) != {'relation', 'class', 'reason_code', 'frames', 'omitted_frames', 'frames_truncated'}:
                return False
            if entry['relation'] not in ({'RAISED'} if index == 0 else {'CAUSE', 'CONTEXT'}):
                return False
            if entry['class'] not in DIAG_CLASSES | {'UNKNOWN'} or entry['reason_code'] not in DIAG_CODES | {'UNKNOWN'}:
                return False
            if type(entry['omitted_frames']) is not int or entry['omitted_frames'] < 0 or type(entry['frames_truncated']) is not bool:
                return False
            if type(entry['frames']) is not list or len(entry['frames']) > 8:
                return False
            for frame in entry['frames']:
                if type(frame) is not dict or set(frame) != {'path', 'function', 'line'} or type(frame['line']) is not int:
                    return False
                if not any((frame['function'] == name and first <= frame['line'] <= last for name, first, last in DIAG_FRAMES.get(frame['path'], []))):
                    return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
