FILE = 'tests/architecture/rules/scope.py'
TESTS = ['tests/unit/boundary/test_scope_rule.py']
MUTANTS = [('S30 literal detail bytes decode', 'value.decode("latin-1")\n    return not', 'value.decode("ascii", "ignore")\n    return not'), ('S33 kebab', 'spaced = name.replace("-", "_")', 'spaced = name')]
