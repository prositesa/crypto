"""CACHE-only ordinary document conflict union; no product imports or tests."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher, unified_diff
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

REPO = Path(r'C:/Users/NSDAA/CRYPTO')
BASE = REPO / '.cache/integration/p6-p5-final-integration-01a20b61/v1'
OUT = BASE.parent / 'doc-resolution-v1'
ROOT_HEAD = 'dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2'
P5_HEAD = 'a8363197b0413a85308f29fd3a2d3c550752affa'
UNION_PATHS = ('docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md')
REPORT_PATH = 'docs/evidence/phase-5/report.md'
PATHS = (*UNION_PATHS, REPORT_PATH)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blob_oid(data: bytes) -> str:
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')


def save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def show(object_spec: str, private: bool = False) -> bytes:
    env = os.environ.copy()
    if private:
        env['GIT_OBJECT_DIRECTORY'] = str(BASE / 'objects')
        env['GIT_ALTERNATE_OBJECT_DIRECTORIES'] = str(REPO / '.git/objects')
    proc = subprocess.run(['git', '-C', str(REPO), 'show', object_spec], env=env, capture_output=True, check=False)
    if proc.returncode:
        raise RuntimeError({'git_show': object_spec, 'exit': proc.returncode, 'stderr': proc.stderr.decode('utf-8', 'replace')})
    return proc.stdout


def subsequence_positions(needle: list[bytes], haystack: list[bytes]) -> list[int]:
    positions: list[int] = []
    start = 0
    for item in needle:
        while start < len(haystack) and haystack[start] != item:
            start += 1
        if start == len(haystack):
            raise AssertionError('side conflict sequence not retained in union')
        positions.append(start)
        start += 1
    return positions


def unite(root: list[bytes], p5: list[bytes]) -> tuple[list[bytes], list[dict[str, object]]]:
    result: list[bytes] = []
    alignment: list[dict[str, object]] = []
    for tag, r0, r1, p0, p1 in SequenceMatcher(None, root, p5, autojunk=False).get_opcodes():
        before = len(result)
        if tag == 'equal':
            result.extend(root[r0:r1])
        else:
            result.extend(root[r0:r1])
            result.extend(p5[p0:p1])
        alignment.append({'operation': tag, 'root_lines': [r0, r1], 'p5_lines': [p0, p1], 'union_lines': [before, len(result)]})
    # Exact shared lines are emitted once per matched run; no new nonblank
    # exact-line duplicate may be manufactured within a conflict hunk.
    rc, pc, uc = Counter(root), Counter(p5), Counter(result)
    assert all(count <= max(rc[line], pc[line]) for line, count in uc.items() if line.strip())
    return result, alignment


def union_raw(raw: bytes) -> tuple[bytes, dict[str, object]]:
    lines = raw.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    result: list[bytes] = []
    segments: list[dict[str, object]] = []
    conflicts: list[dict[str, object]] = []
    i = 0
    output_bytes = 0
    while i < len(lines):
        start = i
        if not lines[i].startswith(b'<<<<<<< '):
            while i < len(lines) and not lines[i].startswith(b'<<<<<<< '):
                assert lines[i].rstrip(b'\r\n') != b'======='
                assert not lines[i].startswith((b'>>>>>>> ', b'||||||| '))
                i += 1
            chunk = b''.join(lines[start:i])
            result.extend(lines[start:i])
            segments.append({'raw_lines_0based_halfopen': [start, i], 'raw_bytes_halfopen': [offsets[start], offsets[i]], 'candidate_bytes_halfopen': [output_bytes, output_bytes + len(chunk)], 'sha256': sha(chunk), 'bytes': len(chunk), 'byte_exact_retained': True})
            output_bytes += len(chunk)
            continue
        assert not any(line.startswith(b'<<<<<<< ') for line in lines[i + 1:i + 2])
        sep = next(j for j in range(i + 1, len(lines)) if lines[j].rstrip(b'\r\n') == b'=======')
        end = next(j for j in range(sep + 1, len(lines)) if lines[j].startswith(b'>>>>>>> '))
        root = lines[i + 1:sep]
        p5 = lines[sep + 1:end]
        assert not any(line.startswith((b'<<<<<<< ', b'>>>>>>> ', b'||||||| ')) for line in (*root, *p5))
        merged, alignment = unite(root, p5)
        chunk = b''.join(merged)
        root_pos = subsequence_positions(root, merged)
        p5_pos = subsequence_positions(p5, merged)
        source_lines = set(root) | set(p5)
        assert all(line in source_lines for line in merged)
        conflicts.append({'index': len(conflicts) + 1, 'raw_lines_0based_halfopen': [i, end + 1], 'raw_markers': [lines[i].decode('utf-8').rstrip(), lines[sep].decode('utf-8').rstrip(), lines[end].decode('utf-8').rstrip()], 'root': {'lines': len(root), 'bytes': len(b''.join(root)), 'sha256': sha(b''.join(root)), 'positions_in_union_0based': root_pos, 'ordered_subsequence_retained': True}, 'p5': {'lines': len(p5), 'bytes': len(b''.join(p5)), 'sha256': sha(b''.join(p5)), 'positions_in_union_0based': p5_pos, 'ordered_subsequence_retained': True}, 'candidate_bytes_halfopen': [output_bytes, output_bytes + len(chunk)], 'candidate_lines': len(merged), 'candidate_bytes': len(chunk), 'candidate_sha256': sha(chunk), 'alignment': alignment, 'new_nonblank_exact_line_duplicates': [], 'all_lines_from_side_chunks': True})
        result.extend(merged)
        output_bytes += len(chunk)
        i = end + 1
    candidate = b''.join(result)
    for segment in segments:
        a, z = segment['raw_bytes_halfopen']
        c, d = segment['candidate_bytes_halfopen']
        assert raw[a:z] == candidate[c:d]
    for conflict in conflicts:
        c, d = conflict['candidate_bytes_halfopen']
        assert sha(candidate[c:d]) == conflict['candidate_sha256']
    assert not any(line.startswith((b'<<<<<<< ', b'>>>>>>> ', b'||||||| ')) or line.rstrip(b'\r\n') == b'=======' for line in candidate.splitlines(keepends=True))
    return candidate, {'method': 'ordinary raw conflict-hunk union; exact equal line runs emitted once; unmatched Root run then P5 run; nonconflicting raw bytes unchanged', 'nonconflicting_segments': segments, 'conflicts': conflicts, 'nonconflicting_raw_segments_all_byte_exact': True, 'every_root_and_p5_conflict_line_retained_in_side_order': True, 'authored_document_lines': 0, 'remaining_conflict_markers': 0}


def line_diff(before: bytes, after: bytes, before_label: str, after_label: str) -> bytes:
    return ''.join(unified_diff(before.decode('utf-8').splitlines(keepends=True), after.decode('utf-8').splitlines(keepends=True), fromfile=before_label, tofile=after_label)).encode('utf-8')


def nonblank_duplicates(data: bytes) -> dict[bytes, int]:
    return {line: count for line, count in Counter(data.splitlines(keepends=True)).items() if line.strip() and count > 1}


def main() -> None:
    assert OUT.resolve().parent == BASE.resolve().parent
    assert not (OUT / 'MANIFEST.json').exists(), 'immutable published packet exists; do not overwrite'
    initial_raw = (BASE / 'INITIAL-MERGE.json').read_bytes()
    initial = json.loads(initial_raw)
    assert initial['root_head'] == ROOT_HEAD and initial['p5_head'] == P5_HEAD
    assert len(initial['merge_bases']) == 2
    save(OUT / 'inputs/INITIAL-MERGE.json', initial_raw)
    input_meta: dict[str, dict[str, object]] = {}
    docs: dict[str, dict[str, object]] = {}
    all_diffs = {side: [] for side in ('ROOT', 'P5', 'STAGE1', 'RAW-MERGE')}
    for rel in PATHS:
        raw_inputs: dict[str, bytes] = {}
        input_meta[rel] = {}
        for side, stage, head in (('root', '2', ROOT_HEAD), ('p5', '3', P5_HEAD), ('stage1', '1', None), ('raw-merge', None, None)):
            data = (BASE / side / rel).read_bytes()
            data.decode('utf-8', errors='strict')
            assert not data.startswith(b'\xef\xbb\xbf')
            if stage is not None:
                assert blob_oid(data) == initial['conflict_stages'][rel][stage]['oid']
            if head is not None:
                assert show(f'{head}:{rel}') == data
            elif side == 'raw-merge':
                assert show(f"{initial['tentative_tree']}:{rel}", private=True) == data
            save(OUT / 'inputs' / side / rel, data)
            raw_inputs[side] = data
            input_meta[rel][side] = {'bytes': len(data), 'sha256': sha(data), 'git_blob_oid': blob_oid(data), 'immutable_head': head, 'stage': stage, 'cache_bytes_verified_against_immutable_Git': head is not None or side == 'raw-merge'}
        if rel in UNION_PATHS:
            candidate, proof = union_raw(raw_inputs['raw-merge'])
            head_lines = set(raw_inputs['root'].splitlines(keepends=True)) | set(raw_inputs['p5'].splitlines(keepends=True))
            assert all(line in head_lines for line in candidate.splitlines(keepends=True))
            proof['all_candidate_lines_present_verbatim_in_immutable_Root_or_P5'] = True
            # Existing repeated historical lines are described, never removed from
            # nonconflicting raw bytes or normalized into a new acceptance claim.
            duplicates = nonblank_duplicates(candidate)
            root_counts = Counter(raw_inputs['root'].splitlines(keepends=True))
            p5_counts = Counter(raw_inputs['p5'].splitlines(keepends=True))
            raw_counts = Counter(raw_inputs['raw-merge'].splitlines(keepends=True))
            duplicate_rows = []
            for line, count in duplicates.items():
                duplicate_rows.append({'line_sha256': sha(line), 'preview': line.decode('utf-8').strip()[:140], 'candidate_count': count, 'root_count': root_counts[line], 'p5_count': p5_counts[line], 'raw_merge_count': raw_counts[line], 'historical_union_occurrences_not_newly_authored': True})
            proof['repeated_nonblank_source_lines'] = duplicate_rows
            proof['distinct_same_key_status_history_preserved_not_normalized'] = rel == 'docs/HANDOFF.md'
        else:
            candidate = raw_inputs['p5']
            proof = {'method': 'exact current P5 immutable report chosen as authoritative for phase5, per parent instruction', 'candidate_byte_equal_exact_current_P5': True, 'all_Root_and_stage_history_retained_in_packet_and_reachable_Git': True, 'nonconflicting_raw_segment_union_requirement': 'not applicable to report: explicit whole-report P5 authority choice', 'authored_document_lines': 0, 'remaining_conflict_markers': 0, 'runtime_or_qualification_acceptance_added': False}
        save(OUT / 'source' / rel, candidate)
        for side_label, side_key in (('ROOT', 'root'), ('P5', 'p5'), ('STAGE1', 'stage1'), ('RAW-MERGE', 'raw-merge')):
            diff = line_diff(raw_inputs[side_key], candidate, f'{side_label}/{rel}', f'candidate/{rel}')
            save(OUT / 'diffs' / side_label / (rel + '.diff'), diff)
            all_diffs[side_label].append(diff)
        docs[rel] = {'bytes': len(candidate), 'sha256': sha(candidate), 'git_blob_oid': blob_oid(candidate), 'lines': len(candidate.splitlines()), 'proof': proof}
    for side, diff_parts in all_diffs.items():
        save(OUT / f'FROM-{side}.diff', b''.join(diff_parts))
    write_json(OUT / 'INPUTS.json', {'root_head': ROOT_HEAD, 'p5_head': P5_HEAD, 'ordinary_merge_bases': initial['merge_bases'], 'virtual_base_policy': initial['virtual_base_policy'], 'tentative_tree': initial['tentative_tree'], 'documents': input_meta})
    source_guard = {'format': 'p6.p5.docs4.conflict-resolution.v1', 'recorded_utc': datetime.now(timezone.utc).isoformat(), 'status': 'CACHE_IMPLEMENTATION_COMPLETE_UNADOPTED', 'root_head': ROOT_HEAD, 'p5_head': P5_HEAD, 'scope': list(PATHS), 'no_actual_WT_source_ref_index_or_docs_writes': True, 'only_own_cache_writes': str(OUT), 'source_module_guard_or_owner11_proposals_edited': False, 'new_authored_acceptance_or_result_lines': 0, 'product_tests_runtime_native_or_source0': False, 'parent_will_author_current_claim_result_after_actual_merge': True, 'documents': docs, 'boundary': 'Historical statements retain their original source/head/scope. Union is conflict implementation only, not approval or qualification. Existing corrupted text and distinct same-key histories are preserved byte-for-byte rather than silently normalized.'}
    write_json(OUT / 'SOURCE-GUARD.json', source_guard)
    summary = {'status': source_guard['status'], 'path': str(OUT), 'candidates': {p: {'sha256': d['sha256'], 'bytes': d['bytes'], 'lines': d['lines']} for p, d in docs.items()}, 'conflict_counts': {p: len(d['proof'].get('conflicts', [])) for p, d in docs.items()}, 'source_guard_sha256': sha((OUT / 'SOURCE-GUARD.json').read_bytes())}
    write_json(OUT / 'DRAFT-DELIVERY.json', summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
