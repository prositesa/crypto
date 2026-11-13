"""Cache source assembly; preserves original V1/pure-V2 functions verbatim."""
from pathlib import Path
import ast
import hashlib
import json

E = Path(__file__).parent
name = 'src/trader/store/repos/paper_risk.py'
original = (E / 'original' / name).read_text(encoding='utf-8')
tree = ast.parse(original)
kind = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'PaperRiskRepository')
method = next(node for node in kind.body if isinstance(node, ast.FunctionDef) and node.name == '_primary_effect_completions')
lines = original.splitlines(keepends=True)
assert method.end_lineno is not None
changed = ''.join(lines[:method.lineno - 1]) + (E / 'risk_completion_reader.py').read_text(encoding='utf-8') + ''.join(lines[method.end_lineno:])
marker = 'type _PrimaryEffectReplayEntry = tuple['
assert changed.count(marker) == 1
fragment = (E / 'risk_version_reader.py').read_text(encoding='utf-8')
fragment = fragment[fragment.index('type _PrimaryEffectCompletionValue'):]
changed = changed.replace(marker, fragment + '\n\n' + marker)
marker = 'class PaperRiskRepository:\n'
assert changed.count(marker) == 1
changed = changed.replace(marker, (E / 'risk_query_access.py').read_text(encoding='utf-8') + '\n\n' + marker)
marker = '    def system_origin_pending(\n'
assert changed.count(marker) == 1
changed = changed.replace(marker, (E / 'risk_query_methods.py').read_text(encoding='utf-8') + '\n' + marker)
old = 'int, PaperPrimaryEffectDebt, tuple[OutboxEvent, PaperPrimaryEffectCompletion] | None'
assert changed.count(old) == 1
changed = changed.replace(old, 'int, PaperPrimaryEffectDebt, tuple[OutboxEvent, _PrimaryEffectCompletionValue] | None')
old = 'elif event.kind == PAPER_PRIMARY_EFFECT_COMPLETION_KIND:\n            entry = self._effect_completion_entry(writer, event)'
assert changed.count(old) == 1
changed = changed.replace(old, 'elif event.kind in {PAPER_PRIMARY_EFFECT_COMPLETION_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND}:\n            entry = self._effect_completion_entry(writer, event)')
old = '''        completed = check_primary_effect_completion(
            actual,
            origin,
            anchor,
            AuditLog(writer, self.owner.clock).payload(actual.audit_sequence),
            head_sequence=head.sequence,
        )
        expected = primary_effect_debt(
            origin.event_id, PaperRiskEvent.from_bytes(canonical_bytes(origin.payload))
        )'''
assert changed.count(old) == 1
new = '''        expected = primary_effect_debt(
            origin.event_id, PaperRiskEvent.from_bytes(canonical_bytes(origin.payload))
        )
        if expected is None:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORPHANED")
        queries = (
            self._completion_queries(writer, expected.dispatch_key, head)
            if actual.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND else ()
        )
        completed = _check_primary_effect_completion_version(
            actual, origin, anchor,
            AuditLog(writer, self.owner.clock).payload(actual.audit_sequence),
            queries=queries, head_sequence=head.sequence,
        )'''
changed = changed.replace(old, new)
old = 'if expected is None or prior is None or prior[0] != origin.sequence or prior[1] != expected:'
assert changed.count(old) == 1
changed = changed.replace(old, 'if prior is None or prior[0] != origin.sequence or prior[1] != expected:', 1)
# Only COMPLETE's enumerator uses the active original producer overlay. The
# historical replay entry continues using its actual replay-installed risk head.
class_tree = ast.parse(changed)
class_node = next(node for node in class_tree.body if isinstance(node, ast.ClassDef) and node.name == 'PaperRiskRepository')
pending_node = next(node for node in class_node.body if isinstance(node, ast.FunctionDef) and node.name == 'primary_effects_pending')
assert pending_node.end_lineno is not None
rows = changed.splitlines(keepends=True)
pending_text = ''.join(rows[pending_node.lineno - 1:pending_node.end_lineno])
old_head = '        head = self._event(writer, current.event_id)\n'
assert pending_text.count(old_head) == 1
pending_text = pending_text.replace(old_head, '        head = self._completion_head(writer, current)\n')
changed = ''.join(rows[:pending_node.lineno - 1]) + pending_text + ''.join(rows[pending_node.end_lineno:])
after = ast.parse(changed)
old_nodes = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_nodes = {node.name: node for node in after.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
for label, node in old_nodes.items():
    if label != 'PaperRiskRepository':
        assert ast.dump(node) == ast.dump(new_nodes[label]), label
target = E / 'candidate' / name
target.write_text(changed, encoding='utf-8', newline='\n')
(E / 'READER_ASSEMBLY_WIP.json').write_text(json.dumps({'scope': 'CACHE_WIP readers/index/versioning only; pending source-private completion supplier/append not yet assembled, NOT STATIC OR RUNTIME QUALIFIED', 'candidate_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'old_top_level_functions_classes_except_repo_AST_exact': len(old_nodes)-1, 'changed_old_repo_methods': ['_primary_effect_completions', '_effect_completion_entry', '_finish_effect_event'], 'runtime': 'UNRUN-PENDING-LINUX', 'physical_changes': False}, indent=2) + '\n', encoding='utf-8')
print('CACHE WIP reader/index source assembled; pending full adapter remains unqualified')
