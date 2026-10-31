"""Closed diagnostic helpers. No exception text/locals or source mutation."""
from __future__ import annotations
from types import FunctionType, TracebackType
import socket
import hashlib
import stat
from pathlib import Path
from typing import cast
DIAG_PATHS = ('/usr/local/lib', '/run', '/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls')
DIAG_CLASSES = {'AssertionError', 'RuntimeError', 'ValueError', 'TypeError', 'AttributeError', 'OSError', 'FileNotFoundError', 'PermissionError', 'ChildProcessError', 'ProcessLookupError', 'SupervisorError', 'HeldError', 'HelperError', 'ClockProbeHeldError', 'AccountHeldError'}
DIAG_CODES: set[str] = set()
DIAG_FRAMES: dict[str, list[tuple[str, int, int]]] = {}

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
_PACKET_SOURCE = '/work/tests/unit/deploy/test_brain_clock_daemon_relay.py'
_PACKET_SOURCE_SHA = 'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e'
_PACKET_CAP = 8192
_PACKET_FIELDS = {'ancillary_empty', 'payload_empty', 'payload_within_cap', 'flags_zero', 'flags_only_cmsg_cloexec', 'msg_trunc', 'msg_ctrunc', 'unknown_flag_bits'}

def packet_predicates(error: BaseException, namespace: dict[str, object]) -> dict[str, object]:
    """Read only raw/rights/flags from one source-pinned failing receive frame."""
    unavailable: dict[str, object] = {'state': 'UNAVAILABLE', 'predicates': None}
    try:
        target = namespace.get('_receive')
        if type(error) is not AssertionError or type(target) is not FunctionType:
            return unavailable
        receive = target
        code = receive.__code__
        if code.co_filename != _PACKET_SOURCE or code.co_firstlineno != 356 or type(namespace.get('_CAP')) is not int or (namespace['_CAP'] != _PACKET_CAP) or (hashlib.sha256(Path(_PACKET_SOURCE).read_bytes()).hexdigest() != _PACKET_SOURCE_SHA):
            return unavailable
        matching: TracebackType | None = None
        matches = 0
        scanned = 0
        traceback = error.__traceback__
        while traceback is not None and scanned < 64:
            if traceback.tb_frame.f_code is code:
                matches += 1
                if traceback.tb_lineno != 362:
                    return unavailable
                matching = traceback
            traceback = traceback.tb_next
            scanned += 1
        if traceback is not None or matches != 1 or matching is None:
            return unavailable
        local = matching.tb_frame.f_locals
        raw = local.get('raw')
        rights = local.get('rights')
        flags = local.get('flags')
        if type(raw) is not bytes or type(rights) is not list or type(flags) is not int:
            return unavailable
        raw_value = raw
        rights_value = cast('list[object]', rights)
        flags_value = flags
        if not 0 <= flags_value <= 4294967295:
            return unavailable
        cmsg = int(socket.MSG_CMSG_CLOEXEC)
        trunc = int(socket.MSG_TRUNC)
        ctrunc = int(socket.MSG_CTRUNC)
        return {'state': 'OBSERVED', 'predicates': {'ancillary_empty': not rights_value, 'payload_empty': not raw_value, 'payload_within_cap': len(raw_value) <= _PACKET_CAP, 'flags_zero': flags_value == 0, 'flags_only_cmsg_cloexec': flags_value == cmsg, 'msg_trunc': bool(flags_value & trunc), 'msg_ctrunc': bool(flags_value & ctrunc), 'unknown_flag_bits': bool(flags_value & ~(cmsg | trunc | ctrunc))}}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return unavailable

def packet_predicate_judge(value: object) -> bool:
    """Closed DATA schema only; no peer identity, success or native acceptance."""
    if type(value) is not dict:
        return False
    row = cast('dict[str, object]', value)
    if set(row) != {'state', 'predicates'}:
        return False
    if row['state'] == 'UNAVAILABLE':
        return row['predicates'] is None
    if row['state'] != 'OBSERVED' or type(row['predicates']) is not dict:
        return False
    predicates = cast('dict[str, object]', row['predicates'])
    return set(predicates) == _PACKET_FIELDS and all((type(value) is bool for value in predicates.values()))

def diagnostic_judge(value: object) -> bool:
    """Pure DATA validation; never upgrades native RED or failed cleanup."""
    try:
        if type(value) is not dict:
            return False
        row = cast('dict[str, object]', value)
        if set(row) != {'status', 'function', 'failure', 'paths_before', 'paths_after', 'source_unchanged', 'diagnostic_only', 'qualified', 'packet_predicates'}:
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
        if not packet_predicate_judge(row['packet_predicates']):
            return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
