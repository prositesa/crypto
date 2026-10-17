from pathlib import Path

path = Path("tests/unit/transport/test_surface.py")
text = path.read_text(encoding="utf-8")

old = 'FORBIDDEN_METHODS = re.compile(r"\b(POST|PUT|DELETE|PATCH)\b")\n'
assert old in text, "pattern"
new = (
    'FORBIDDEN_METHODS = re.compile(r"\b(POST|PUT|DELETE|PATCH)\b")\n'
    "# The same four verbs in ANY case, as a method call (``client.post(url)``, ``conn.put(...)``,\n"
    "# ``await session.delete(x)``) or as a quoted word (``VERB = 'post'``, ``b'Delete'``). The upper\n"
    "# case pattern above reads prose too; these two read code shapes, so a lower case write verb in\n"
    "# any file of the package fails (review of 2026-10-10: ``client.post('x')`` in the one httpx2\n"
    "# file, ``conn.put`` and ``conn.delete`` in two others, and ``VERB = 'post'`` in a new one all\n"
    "# passed). There is no legitimate ``.put(`` or Queue use in this package.\n"
    'FORBIDDEN_VERB_CALLS = re.compile(r"\.\s*(post|put|patch|delete)\s*\(", re.IGNORECASE)\n'
    "FORBIDDEN_VERB_STRINGS = re.compile(r\"\"\"[\"'](post|put|patch|delete)[\"']\"\"\", re.IGNORECASE)\n"
)
text = text.replace(old, new)

old_test = '''    text = path.read_text(encoding="utf-8")
    hits = FORBIDDEN_METHODS.findall(text) + FORBIDDEN_WORDS.findall(text)
    assert hits == [], f"{path.name} names {hits}"
'''
assert old_test in text, "test"
new_test = '''    text = path.read_text(encoding="utf-8")
    hits = forbidden_hits(text)
    assert hits == [], f"{path.name} names {hits}"
'''
text = text.replace(old_test, new_test)

anchor = "def imported_modules(path: Path) -> set[str]:"
helper = '''def forbidden_hits(text: str) -> list[str]:
    """Every state-changing method, write verb, endpoint or retry that ``text`` names."""
    return [
        match.group(0)
        for pattern in (
            FORBIDDEN_METHODS,
            FORBIDDEN_VERB_CALLS,
            FORBIDDEN_VERB_STRINGS,
            FORBIDDEN_WORDS,
        )
        for match in pattern.finditer(text)
    ]


'''
text = text.replace(anchor, helper + anchor, 1)

anchor2 = "@pytest.mark.parametrize(\"path\", SOURCES, ids=lambda p: p.name)\ndef test_only_the_documented_libraries_are_imported"
assert anchor2 in text, "anchor2"
tests = r'''# Each of these is a write that a reviewer planted in a copy of the package, in a file where it
# did NOT fail before the case-insensitive patterns existed (T24, T26, X09, X10).
PLANTED_WRITES = [
    ("a post on the httpx2 client", "async def f(client):\n    await client.post('x')\n"),
    ("a put on a connection", "conn.put(body)\n"),
    ("a delete on a connection", "conn.delete(path)\n"),
    ("a patch on a session", "session.patch(url)\n"),
    ("a space before the call", "client . delete (url)\n"),
    ("a call on the next line", "client.\\n    post(url)\n"),
    ("a lower case verb as text", "VERB = 'post'\n"),
    ("a mixed case verb as text", 'VERB = "Delete"\n'),
    ("a bytes verb", "VERB = b'PUT'\n"),
    ("an upper case call", "client.POST(url)\n"),
    ("an upper case word", "METHOD = POST\n"),
    ("a bare verb member", "method = HttpMethod.PATCH\n"),
    ("an endpoint", "PATH = '/fapi/v1/batchOrders'\n"),
    ("a retry loop", "retries = 3\n"),
]
# What the package legitimately contains: prose and names that only look like a verb.
HARMLESS_TEXT = [
    ("a word of prose", "# we put the value back; after the post-mortem nothing is deleted\n"),
    ("a method that only starts like a verb", "queue.put_nowait(x)\nitem.postfix(y)\n"),
    ("names that contain a verb", "deleted = 1\noutput = 2\nposted_at = 3\nrepatch = 4\n"),
    ("a quoted word that is longer", "A = 'posting'\nB = 'deleted'\nC = 'put_nowait'\n"),
    ("a read", "client.get(url)\nconn.request('GET', url)\nsession.head(url)\n"),
]


@pytest.mark.parametrize("source", [case[1] for case in PLANTED_WRITES], ids=[c[0] for c in PLANTED_WRITES])
def test_a_planted_write_is_found(source: str) -> None:
    assert forbidden_hits(source), source


@pytest.mark.parametrize("source", [case[1] for case in HARMLESS_TEXT], ids=[c[0] for c in HARMLESS_TEXT])
def test_prose_and_look_alikes_are_not_a_write(source: str) -> None:
    assert forbidden_hits(source) == [], source


'''
text = text.replace(anchor2, tests + anchor2, 1)
path.write_text(text, encoding="utf-8")
print("ok")
