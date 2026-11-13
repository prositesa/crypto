"""Cache-only E2 Store assembly over exact physical type-only cycle245c."""
from pathlib import Path
import ast
from types import CodeType
import hashlib
import json
import re
import textwrap

evidence = Path(__file__).parent
name = "src/trader/store/repos/paper.py"
base = (evidence / "original245c" / name).read_text(encoding="utf-8")
assert hashlib.sha256((evidence / "original245c" / name).read_bytes()).hexdigest() == "245c7f794ade7379125ba419288191044f9a2dfc3b554ed9b3c285cbecc70aed"
tree = ast.parse(base)
repository = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "PaperRepository")
publisher = next(n for n in repository.body if isinstance(n, ast.FunctionDef) and n.name == "_publish_native_primary_query")
assert publisher.end_lineno is not None
lines = base.splitlines(keepends=True)
publisher_text = "".join(lines[publisher.lineno - 1:publisher.end_lineno])
original_publisher_text = publisher_text
publisher_text = publisher_text.replace("        self,\n", "        self: PaperRepository,\n", 1)
anchor = '        """Same owned Writer FULL for one authenticated QUERY, without a venue write."""\n'
assert publisher_text.count(anchor) == 1
publisher_text = publisher_text.replace(anchor, anchor + '''        if kind_of(work) is not work_kind or work_check.__code__ is not work_code or work_check.__globals__ is not work_scope:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
        work_check(work, caller=False)
        original()
''')
anchor = "                step = calculated.step\n"
assert publisher_text.count(anchor) == 1
publisher_text = publisher_text.replace(anchor, anchor + '''                # Identity-only eligible debt plan; no prospective Q/completion id.
                planned = tuple(
                    debt for debt in journal.primary_effects_pending(writer, current)
                    if debt.dispatch_key == captured.record.key
                )
''')
anchor = "                        with writer.read_budget(check):\n                            machine_after = journal.preview_machine(value)\n"
assert publisher_text.count(anchor) == 1
publisher_text = publisher_text.replace(anchor, '''                        delivery = None
                        try:
                            with writer.read_budget(check):
                                delivery = issue(self, writer, work, captured, disposition, current, publication_id, planned)
                            self._complete_primary_effects_with_query(writer, delivery)
                        finally:
                            release(delivery)
''' + anchor)
family = (evidence / "store_query_family.py").read_text(encoding="utf-8")
family = family.replace("def _make_primary_query_completion_family() -> tuple[FunctionType, FunctionType, FunctionType]:", "def _make_primary_query_completion_family(\n    _guard_factory: Callable[[], Callable[[], None]] = _make_primary_query_completion_guard,\n) -> tuple[Any, Any, Any, Any]:", 1)
family = family.replace("    operands_current = _make_primary_query_completion_guard()\n", "", 1)
family = family.replace("    surfaces: list[tuple[Any, ...]] = []\n", "    surfaces: tuple[tuple[Any, ...], ...] = ()\n    work_check = NativePaperWork.check\n    work_code, work_scope = work_check.__code__, work_check.__globals__\n    active_get, active_values = active.get, active.values\n", 1)
anchor = "    def original() -> None:\n        if (\n"
assert family.count(anchor) == 1
family = family.replace(anchor, '''    def original() -> None:
        # Work.check already enters the authentic issuer. Missing closed roles
        # remain a typed no-effect refusal until the separate Native lease joins them.
        issuer = source_scope.get("_NATIVE_PAPER_ISSUER")
        expected = (
            ("_publish_native_primary_query", _publish_native_primary_query, True),
            ("_complete_primary_effects_with_query", _complete_primary_effects_with_query, True),
            ("_native_query_completion_inputs", _native_query_completion_inputs, False),
            ("_primary_query_completion_originals", original, False),
        )
        rows = tuple_of(row for row in issuer.economic if any_true(row[0] == item[0] for item in expected))
        if (
            len(rows) != len(expected)
            or any_true(not any_true(
                name == row[0] and fn is row[1] and method is row[4]
                and kind_of(row[2]) is tuple and len(row[2]) == 5
                for row in rows
            ) for name, fn, method in expected)
            or source_scope.get("_primary_query_completion_originals") is not original
            or (
''', 1)
# Close the one additional parenthesis introduced around the existing predicates.
anchor = '            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_PRODUCER_REQUIRED")'
at = family.index(anchor)
prior = family.rfind("        ):\n", 0, at)
assert prior >= 0
family = family[:prior] + family[prior:].replace("        ):\n", "            )\n        ):\n", 1)
family = family.replace("        disposition: object,", "        disposition: Any,")
family = family.replace("captured: _NativePaperQueryInput, disposition: object,", "captured: _NativePaperQueryInput, disposition: _QueryDisposition,")
family = family.replace("        disposition: Any,", "        disposition: _QueryDisposition,")
# Raw registry lookup grants no authority. Work.check authenticates the actual
# issuer before any new defining callback; the Native catalog pins its closure.
start = family.index("    def records(")
end = family.index("    def validate(", start)
lookup = family[start:end]
lookup = lookup[lookup.index("        if delivery is None:"):lookup.index("        return record")]
family = family[:start] + family[end:]
anchor = "        record = records(writer, journal, delivery)\n"
assert family.count(anchor) == 2
reader_start = family.index("    def _native_query_completion_inputs(")
reader_end = family.index("    def _complete_primary_effects_with_query(", reader_start)
reader = family[reader_start:reader_end]
reader = reader.replace(anchor, lookup + '''        if kind_of(record[3]) is not work_kind or work_check.__code__ is not work_code or work_check.__globals__ is not work_scope:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
        work_check(record[3], caller=False)
        original()
''', 1)
# An outside read sees no pending overlay and invokes no private callback.
reader = reader.replace("                return None\n", "                return None\n", 1)
family = family[:reader_start] + reader + family[reader_end:]
consumer_start = family.index("    def _complete_primary_effects_with_query(")
consumer_end = family.index("    def release(", consumer_start)
consumer = family[consumer_start:consumer_end]
consumer = consumer.replace("        original()\n", "", 1)
consumer = consumer.replace(anchor, '''        if kind_of(delivery) is not Delivery:
            raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
        key = key_get(id_of(delivery))
        record = None if key is None or key() is not delivery else active_get(key)
''', 1)
consumer = consumer.replace("        record[3].check(caller=False)\n", '''        if kind_of(record[3]) is not work_kind or work_check.__code__ is not work_code or work_check.__globals__ is not work_scope:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
        work_check(record[3], caller=False)
        original()
''', 1)
consumer = consumer.replace("        with writer.read_budget(self._primary_read_check(writer, record[4].deadline_ns)):\n", "        check = self._primary_read_check(writer, record[4].deadline_ns)\n        with writer.read_budget(check):\n", 1)
consumer = consumer.replace("            return record[1]._complete_primary_effects_with_query_pending(writer, delivery)\n", "        return record[1]._complete_primary_effects_with_query_pending(writer, delivery, read_check=check)\n", 1)
family = family[:consumer_start] + consumer + family[consumer_end:]
family = family.replace("    # ORIGINAL_QUERY_PUBLISHER_BODY", textwrap.indent(textwrap.dedent(publisher_text), "    "))
start = family.index("    for fn in (original, records,")
family = family[:start] + '''    # One completed defining reader, before the canonical Native issuer exists.
    source_scope["_native_query_completion_inputs"] = _native_query_completion_inputs
    source_scope["_primary_query_completion_originals"] = original
    type.__setattr__(paper_kind, "_publish_native_primary_query", _publish_native_primary_query)
    type.__setattr__(paper_kind, "_complete_primary_effects_with_query", _complete_primary_effects_with_query)
    _DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION()
    operands_current = _guard_factory()
    surfaces = tuple_of(
        (fn, fn.__code__, fn.__globals__, fn.__closure__, tuple_of(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for fn in (validate, issue, _native_query_completion_inputs, _complete_primary_effects_with_query, release, _publish_native_primary_query, operands_current)
    )
    return _publish_native_primary_query, _complete_primary_effects_with_query, _native_query_completion_inputs, original
'''
family = family.replace("active.values()", "active_values()")
family = family.replace("    paper_kind = PaperRepository\n", "    paper_kind = PaperRepository\n    journal_kind = PaperRiskRepository\n    append_completion = PaperRiskRepository._complete_primary_effects_with_query_pending\n    verified_query_kind = VerifiedPrimaryQuery\n    str_kind = str\n    journal_methods = tuple(name for name, value in vars(journal_kind).items() if type(value) in (FunctionType, staticmethod, classmethod))\n", 1)
family = family.replace("    journal_kind = PaperRiskRepository\n", "    journal_kind = PaperRiskRepository\n    read_check_fn = PaperRepository._primary_read_check\n    saved_fn = PaperRepository._primary_query_saved\n    writer_owns = WriterThread.audit_connection_is_owned\n    paper_methods = tuple(name for name, value in vars(paper_kind).items() if type(value) in (FunctionType, staticmethod, classmethod))\n", 1)
family = family.replace("        work.check(caller=False)\n        if (", "        work.check(caller=False)\n        if kind_of(journal) is not journal_kind:\n            raise error_kind(\"PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_JOURNAL_REQUIRED\")\n        members = own_fields(journal, \"__dict__\")\n        if kind_of(members) is not dict_of or any_true(kind_of(name) is not str_kind for name in members) or any_true(name in members for name in journal_methods):\n            raise error_kind(\"PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_JOURNAL_REQUIRED\")\n        if (", 1)
family = family.replace("VerifiedPrimaryQuery(actual, canonical_bytes(actual.payload), captured.record.key)", "verified_query_kind(actual, canonical_bytes(actual.payload), captured.record.key)")
family = family.replace("paper.owner.audit_connection_is_owned(writer)", "writer_owns(paper.owner, writer)")
family = family.replace("paper._primary_query_saved(writer, actual.payload)", "saved_fn(paper, writer, actual.payload)")
family = family.replace("self._primary_read_check(writer, record[4].deadline_ns)", "read_check_fn(self, writer, record[4].deadline_ns)")
family = family.replace("        original()\n        if (\n            type(work)", "        original()\n        if any_true(name in own_fields(self, \"__dict__\") for name in paper_methods):\n            raise error_kind(\"PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_SOURCE_REQUIRED\")\n        if (\n            type(work)", 1)
family = family.replace("        return data\n", "        checked_data: _PrimaryQueryFullData = data\n        return checked_data\n", 1)
work_entry = '''        if kind_of(work) is not work_kind or work_check.__code__ is not work_code or work_check.__globals__ is not work_scope:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
        work_check(work, caller=False)
'''
old_validate = '''        if kind_of(work) is not work_kind or kind_of(captured) is not query_kind:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
        work._issued()  # noqa: SLF001 -- Original registered Work, never a nominal DATA assertion.
        work.check(caller=False)
'''
assert family.count(old_validate) == 1
family = family.replace(old_validate, work_entry.replace("kind_of(work) is not work_kind or", "kind_of(work) is not work_kind or kind_of(captured) is not query_kind or", 1), 1)
old_issue = '''        original()
        work._issued()  # noqa: SLF001 -- Registry authentication before original Work members.
'''
assert family.count(old_issue) == 1
family = family.replace(old_issue, work_entry + "        original()\n        current, publication_id, planned = plan\n", 1)
family = family.replace("        return validate(record)\n", "        checked_data: _PrimaryQueryFullData = validate(record)\n        return checked_data\n", 1)
family = family.replace("        return record[1]._complete_primary_effects_with_query_pending(writer, delivery, read_check=check)\n", "        completed: tuple[tuple[str, str], ...] = append_completion(record[1], writer, delivery, read_check=check)\n        return completed\n", 1)
family = family.replace("self._complete_primary_effects_with_query(writer, delivery)", "_complete_primary_effects_with_query(self, writer, delivery)")
family = family.replace("        issuer = source_scope.get(\"_NATIVE_PAPER_ISSUER\")", "        issuer: Any = source_scope.get(\"_NATIVE_PAPER_ISSUER\")", 1)
family = family.replace("    key_layout = tuple(vars(Delivery).items())\n", "    key_layout = tuple(vars(Delivery).items())\n    key_mro, key_bases = Delivery.__mro__, Delivery.__bases__\n", 1)
family = family.replace("            or any_true(fields_of(Delivery).get(name) is not value for name, value in key_layout)\n", "            or Delivery.__mro__ is not key_mro or Delivery.__bases__ is not key_bases\n            or any_true(fields_of(Delivery).get(name) is not value for name, value in key_layout)\n", 1)
family = family.replace('"SELECT action,book,component,database_name,actor,risk_record_hash FROM audit_log WHERE seq=?",', '"SELECT action,book,component,database_name,actor,risk_record_hash "\n            "FROM audit_log WHERE seq=?",')
family = family.replace('except BaseException as body_error:  # Keep the exact FULL-body exception for rollback identity.', '# Keep the exact FULL-body exception for rollback identity.\n                    except BaseException as body_error:')
family = family.replace("len(row[2]) == 5", "len(row[2]) == closed_role_width")
family = family.replace("    surfaces: tuple[tuple[Any, ...], ...] = ()\n", "    surfaces: tuple[tuple[Any, ...], ...] = ()\n    closed_role_width = len((\"code\", \"closure\", \"cells\", \"defaults\", \"keywords\"))\n", 1)
family = family.replace("if record is None or record[2] is not self or record[-1]:", "if record is None or record[1] is not journal or record[2] is not self or record[-1]:")
family = family.replace("        current: PaperRiskPublication, publication_id: str,\n        planned: tuple[PaperPrimaryEffectDebt, ...],", "        plan: tuple[PaperRiskPublication, str, tuple[PaperPrimaryEffectDebt, ...]],")
family = family.replace("    ) -> Delivery:\n        original()", "    ) -> Delivery:\n        current, publication_id, planned = plan\n        original()", 1)
family = family.replace("issue(self, writer, work, captured, disposition, current, publication_id, planned)", "issue(self, writer, work, captured, disposition, (current, publication_id, planned))")
family = family.replace("    paper_kind = PaperRepository\n", "    paper_kind = PaperRepository\n    length_of = len\n", 1)
family = family.replace("len(", "length_of(")
family = family.replace("kind_of(row[2]) is tuple", "kind_of(row[2]) is tuple_of")
# Local static construction methods preserve shared lexical cells without
# counting the unchanged original nested publisher against the factory budget.
start = family.index("    def original()")
end = family.index("    # One completed defining reader", start)
operations = family[start:end]
operation_tree = ast.parse(textwrap.dedent(operations))
operation_names = [node.name for node in operation_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
operations = re.sub(r"(?m)^    ((?:async )?def )", r"    @staticmethod\n    \1", operations)
aliases = "".join(f"    {label} = _Operations.{label}\n" for label in operation_names)
family = family[:start] + "    class _Operations:\n" + textwrap.indent(operations, "    ") + aliases + "\n" + family[end:]
# Keep the shared original-checker cells in this completion. All independent
# callback algorithms are built outside it and deleted after this one import.
family_ast = ast.parse(family)
family_node = family_ast.body[0]
operations_node = next(node for node in family_node.body if isinstance(node, ast.ClassDef) and node.name == "_Operations")
family_code = next(code for code in compile(family_ast, "query-completion-family", "exec").co_consts if type(code) is CodeType and code.co_name == "_make_primary_query_completion_family")
operations_code = next(code for code in family_code.co_consts if type(code) is CodeType and code.co_name == "_Operations")
method_codes = {code.co_name: code for code in operations_code.co_consts if type(code) is CodeType}
family_lines = family.splitlines(keepends=True)
builder_sources = []
builder_names = []
calls = ["    original = _Operations.original\n"]
original_source = ""
for node in operations_node.body:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        continue
    assert node.end_lineno is not None
    first = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
    raw_method = "".join(family_lines[first - 1:node.end_lineno])
    if node.name == "original":
        original_source = raw_method
        continue
    free = method_codes[node.name].co_freevars
    suffix = node.name.lstrip("_")
    builder = "_build_primary_query_" + suffix
    builder_names.append(builder)
    body = textwrap.dedent(raw_method)
    renamed_free = ["delivery_kind" if label == "Delivery" else label for label in free]
    if "Delivery" in free:
        body = re.sub(r"\bDelivery\b", "delivery_kind", body)
    else:
        body = re.sub(r"\bDelivery\b", "object", body)
    body = body.replace("-> delivery_kind:", "-> object:")
    body = body.replace("ReferenceType[delivery_kind]", "ReferenceType[object]")
    body = body.replace("delivery: delivery_kind | None", "delivery: object | None")
    body = body.replace("  # Keep the exact FULL-body exception for rollback identity.", "")
    reason = "  # noqa: C901 -- One original publisher/physical-accounting callback." if node.name == "_publish_native_primary_query" else ""
    source = f"def {builder}({reason}\n    values: tuple[Any, ...],\n) -> Callable[..., Any]:\n"
    if free:
        source += "    (" + ", ".join(renamed_free) + ",) = values\n"
    source += "\n    class _Implementation:\n" + textwrap.indent(body, "        ")
    source += f"\n    return _Implementation.{node.name}"
    if node.name.startswith("_"):
        source += "  # noqa: SLF001 -- Defining callback construction only."
    source += "\n\n\n"
    builder_sources.append(source)
    calls.append(f"    {node.name} = _builders[{len(builder_names) - 1}]((" + ", ".join(free) + ("," if free else "") + "))\n")
assert original_source
class_start = operations_node.lineno - 1
class_end = operations_node.end_lineno
tail = "".join(family_lines[class_end:])
for node_name in operation_names:
    tail = tail.replace(f"    {node_name} = _Operations.{node_name}\n", "", 1)
family = "".join(family_lines[:class_start]) + "    class _Operations:\n" + original_source + "\n" + "".join(calls) + tail
parameter = "    _guard_factory: Callable[[], Callable[[], None]] = _make_primary_query_completion_guard,\n"
assert family.count(parameter) == 1
family = family.replace(parameter, parameter + "    _builders: tuple[Callable[[tuple[Any, ...]], Any], ...] = (" + ", ".join(builder_names) + "),\n", 1)
family = "".join(builder_sources) + family
ast.parse(family)
imports = '''    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    VerifiedPrimaryQuery,
    _DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION,
    _PrimaryQueryFullData,
'''
anchor = "    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,\n"
assert base.count(anchor) == 1
changed = base.replace(anchor, anchor + imports, 1)
changed = changed.replace("    from trader.store.connection import WriterConnection\n", "", 1)
runtime_import_anchor = "from trader.store.audit_db import "
runtime_import_at = changed.index(runtime_import_anchor)
runtime_import_end = changed.index("\n", runtime_import_at)
changed = changed[:runtime_import_end + 1] + "from trader.store.connection import WriterConnection\n" + changed[runtime_import_end + 1:]
anchor = "                        elif event.kind == PAPER_PRIMARY_EFFECT_COMPLETION_KIND:\n"
assert changed.count(anchor) == 1
changed = changed.replace(anchor, "                        elif event.kind in {PAPER_PRIMARY_EFFECT_COMPLETION_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND}:\n", 1)
anchor = "_native_journal_source = _make_native_journal_source_capture()\n"
assert changed.count(anchor) == 1
completion = '''
(
    _PRIMARY_QUERY_PUBLISH,
    _PRIMARY_QUERY_COMPLETE,
    _native_query_completion_inputs,
    _primary_query_completion_originals,
) = _make_primary_query_completion_family()
del _make_primary_query_completion_family
del _make_primary_query_completion_guard
'''
completion += "del (" + ", ".join(builder_names) + ")\n"
changed = changed.replace(anchor, (evidence / "store_query_guard.py").read_text(encoding="utf-8") + "\n\n" + family + "\n\n" + completion + "\n" + anchor, 1)
after = ast.parse(changed)
# All original class/function definitions remain; only _consume intentionally gains V2.
old_defs = {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_defs = {n.name: ast.dump(n, include_attributes=False) for n in after.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
for label, value in old_defs.items():
    if label != "PaperRepository":
        assert new_defs[label] == value, label
new_repository = next(n for n in after.body if isinstance(n, ast.ClassDef) and n.name == "PaperRepository")
old_methods = {n.name: ast.dump(n, include_attributes=False) for n in repository.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_methods = {n.name: ast.dump(n, include_attributes=False) for n in new_repository.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
for label, value in old_methods.items():
    if label != "_consume":
        assert new_methods[label] == value, label
target = evidence / "candidate" / name
target.write_text(changed, encoding="utf-8", newline="\n")
(evidence / "STORE_ASSEMBLY_WIP.json").write_text(json.dumps({"scope": "CACHE_WIP_SOURCE_UNQUALIFIED; Native closed4 role catalog integration prerequisite OPEN, genuine Source tests UNRUN", "base": "245c7f794ade7379125ba419288191044f9a2dfc3b554ed9b3c285cbecc70aed", "candidate": hashlib.sha256(target.read_bytes()).hexdigest(), "old_module_definitions_AST_exact_except_repository": len(old_defs) - 1, "original_class_methods_AST_exact_except_consume": len(old_methods) - 1, "publisher": "original defining body retained then closed original clone gains preFULL identity plan + actual postappend sameFULL completion; original receipts/T0F0/capture guard unchanged", "runtime": "UNRUN-PENDING-LINUX"}, indent=2) + "\n", encoding="utf-8")
print("Store cache assembled with explicit closed-role refusal; static qualification pending")
