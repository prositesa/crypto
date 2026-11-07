from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
name = 'src/trader/store/repos/execution.py'
body = (W / name).read_text(encoding='utf-8')
old = '''        # Source captures the original Clock once for the whole FULL batch.
        # A second SystemClock sample cannot equal that earlier capture exactly.
        if projection.ts_utc_ns > now(self.owner.clock):
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_FUTURE_CLOCK_REFUSED")'''
new = '''        # Preserve the exact corrected UTC cut authenticated by the actual Source.
        # Raw host UTC is a different epoch; this row primitive checks SQL Count only.
        if type(projection.ts_utc_ns) is not int or not 0 <= projection.ts_utc_ns <= (1 << 63) - 1:
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_CLOCK_COUNT_REFUSED")'''
assert body.count(old) == 1
after = body.replace(old, new)
def methods(source):
    parsed = ast.parse(source)
    result = {}
    for node in parsed.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[node.name + '.' + item.name] = ast.dump(item, include_attributes=False)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[node.name] = ast.dump(node, include_attributes=False)
    return result
before_nodes, after_nodes = methods(body), methods(after)
changed = [name for name in before_nodes if before_nodes[name] != after_nodes[name]]
assert changed == ['IntentRepository.position_absence_pending']
proposal = {
    'status': 'PROPOSAL_ONLY/NOT_SOURCE_AUTHORIZED/UNRUN',
    'owner_requested': '/root/recon_takeover',
    'source_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip(),
    'file': name, 'source_sha256': hashlib.sha256((W / name).read_bytes()).hexdigest(),
    'changed_original_nodes': changed, 'remove': old, 'replace': new,
    'cause': 'same measured source frontier as Root corrected reported-position mapper9689/lesson35: actual captured corrected UTC can exceed raw Store clock while remaining the valid original Source cut',
    'count_semantics': 'Exact built-in int, no bool/subclass/coercion, inclusive 0..2**63-1, same SQL Count bound as PositionRow. No new now/offset conversion, no accepting caller read/pass/clock DTO as authority.',
    'preserved': ['PositionAbsenceProof.body exact as_of equality and all closed hash/shape/identity fields', 'actual original same Writer/FULL/owner checks', 'physical before row and before audit sequence CAS', 'original two adjacent audit effects and proof hash', 'native full-pass paired marker and ownership replay', 'financial before/after and actual Source/controller/clock-epoch/deadline custody'],
    'test_scope_requested': 'new whole tests/unit/execution/test_position_absence_cut.py only; existing test_ownership_supplier.py AST exact',
    'new_nodes_proposed': 6,
    'cases': ['positive corrected offset, retained captured cut >raw host', 'negative corrected offset retained exact', 'strict bool bypass refusal before effects', 'negative bypass refusal before effects', 'overflow bypass refusal before effects', 'inclusive SQL Count max accepted under actual FULL row primitive'],
    'test_limit': 'Real SQL/history DATA does not mint Source pass authority; full actual Source absence publication remains separately OPEN. Before/after causal native proof after explicit Root exclusive release only, never claim a runtime fix from proposal/statics.',
    'gate_rule': 'Exact-clean pregate plus printed all-owner affected receipt before merge-supporting/full gate; default d860 pregate currently RED outside query-owned files and retained',
}
(Q / 'POSITION_ABSENCE_CUT_PROPOSAL.json').write_text(json.dumps(proposal, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(Q / 'POSITION_ABSENCE_CUT_PROPOSAL.json'), 'changed_nodes': changed, 'new_nodes_proposed': 6, 'source_mutations': 0}))
