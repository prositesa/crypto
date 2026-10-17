from pathlib import Path
p = Path("tests/architecture/test_venue_static.py")
t = p.read_text(encoding="utf-8")
old1 = """    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return [element.attr for element in node.elts if isinstance(element, ast.Attribute)
                and _is_member(element)]  # fmt: skip
    return []"""
new1 = """    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return [
            element.attr
            for element in node.elts
            if isinstance(element, ast.Attribute) and _is_member(element)
        ]
    return []"""
old2 = """    if isinstance(node, ast.alias):
        names.append(node.name)
    return names"""
new2 = """    return names"""
for old, new in ((old1, new1), (old2, new2)):
    assert t.count(old) == 1, old[:40]
    t = t.replace(old, new)
p.write_text(t, encoding="utf-8", newline="\n")
