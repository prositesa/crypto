"""Refuse the known diagnostic census mistake before spending native runtime."""
import ast
import re


def validate_source(path: str, raw: bytes) -> None:
    if not path.replace('\\', '/').startswith('tests/support/'):
        return
    text = raw.decode('utf-8')
    if 'monitoring' not in text:
        return
    for node in ast.walk(ast.parse(text)):
        message = None
        if isinstance(node, ast.Assert):
            message = node.msg
        elif (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
              and isinstance(node.exc.func, ast.Name)
              and node.exc.func.id == 'AssertionError' and node.exc.args):
            message = node.exc.args[0]
        if not isinstance(message, ast.Constant) or not isinstance(message.value, str):
            continue
        value = message.value.casefold()
        if 'calibrat' in value and re.search(r'\bone\s+call\b', value):
            raise RuntimeError(
                'Diagnostic single-call census refused before native dispatch: ' + path
                + '. Record bounded occurrences/overflow; do not reject a valid restart.'
            )
