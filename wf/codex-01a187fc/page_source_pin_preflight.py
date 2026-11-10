"""Read/compile frozen PAGE source pins before a native job, without importing product code."""
from pathlib import Path
import ast
from types import CodeType


def validate_page_pins(frozen: Path) -> dict[str, object]:
    relative = 'tests/unit/service/test_native_paper_order_records.py'
    tree = ast.parse((frozen / relative).read_text(encoding='utf-8'))
    imports = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            for alias in node.names:
                imports[alias.asname or alias.name] = (node.module, alias.name)
    kinds = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == '_OriginalHttpObservation']
    assert len(kinds) == 1
    methods = [node for node in kinds[0].body if isinstance(node, ast.FunctionDef) and node.name == 'page_configuration']
    assert len(methods) == 1
    assignments = [node for node in methods[0].body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'specs' for target in node.targets)]
    assert len(assignments) == 1 and isinstance(assignments[0].value, ast.Tuple)
    specs = []
    for item in assignments[0].value.elts:
        assert isinstance(item, ast.Tuple) and len(item.elts) == 5
        kind, name, line, label, _mask = item.elts
        assert isinstance(kind, ast.Name)
        assert isinstance(name, ast.Constant) and type(name.value) is str
        assert isinstance(line, ast.Constant) and type(line.value) is int
        assert isinstance(label, ast.Constant) and type(label.value) is str
        specs.append((kind.id, name.value, line.value, label.value))
    assert len(specs) == 6 and len({item[3] for item in specs}) == 6
    producers = [node for node in methods[0].body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'producer' for target in node.targets)]
    assert len(producers) == 1
    producer = producers[0].value
    assert isinstance(producer, ast.Subscript) and isinstance(producer.slice, ast.Constant)
    assert isinstance(producer.value, ast.Call) and producer.value.args and isinstance(producer.value.args[0], ast.Name)
    producer_lines = [node.comparators[0].value for node in ast.walk(methods[0]) if isinstance(node, ast.Compare) and isinstance(node.left, ast.Attribute) and node.left.attr == 'co_firstlineno' and isinstance(node.left.value, ast.Attribute) and isinstance(node.left.value.value, ast.Name) and node.left.value.value.id == 'producer' and len(node.comparators) == 1 and isinstance(node.comparators[0], ast.Constant)]
    assert len(producer_lines) == 1 and type(producer_lines[0]) is int
    specs.append((producer.value.args[0].id, producer.slice.value, producer_lines[0], 'PAGE_PRODUCER'))
    checked = []
    compiled = {}
    for kind, name, expected, label in specs:
        module, original_kind = imports[kind]
        assert module.startswith(('trader.', 'trader_domain.'))
        source_relative = 'src/' + module.replace('.', '/') + '.py'
        if source_relative not in compiled:
            module_code = compile((frozen / source_relative).read_text(encoding='utf-8'), source_relative, 'exec', dont_inherit=True, optimize=0)
            stack = [module_code]
            codes = {}
            while stack:
                code = stack.pop()
                codes.setdefault(code.co_qualname, []).append(code)
                stack.extend(value for value in code.co_consts if isinstance(value, CodeType))
            compiled[source_relative] = codes
        qualified = original_kind + '.' + name
        matches = compiled[source_relative].get(qualified, [])
        assert len(matches) == 1, (source_relative, qualified)
        actual = matches[0].co_firstlineno
        if actual != expected:
            raise ValueError(f'PAGE_SOURCE_PIN_MISMATCH {label} {source_relative}:{qualified} expected={expected} actual={actual}')
        checked.append({'label': label, 'path': source_relative, 'qualname': qualified, 'line': actual})
    return {'mode': 'FROZEN_COMPILE_ONLY_NO_PRODUCT_IMPORT_NO_RUNTIME_GRANT', 'checked': checked}


if __name__ == '__main__':
    import json
    import sys
    try:
        print(json.dumps(validate_page_pins(Path(sys.argv[1])), indent=2))
    except (AssertionError, ValueError) as error:
        print(str(error))
        raise SystemExit(2) from error
