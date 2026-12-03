"""ENC rules require explicit portable encoding and a statically strict ASCII error policy."""

import pytest

from tests.architecture.rules.encoding import open_call_count, scan_encodings
from tests.architecture.rules.sources import parse_source, rules_of, scan_text

PATH = "from pathlib import Path\n"

VIOLATING: list[tuple[str, str, str]] = [
    (
        "ASCII expanded lossy errors",
        PATH + "options = {'errors': 'ignore'}\nPath('f').read_text(encoding='ascii', **options)\n",
        "ENC-3",
    ),
    (
        "ASCII expanded positional errors",
        "options = ['ignore']\nopen('f', 'r', -1, 'ascii', *options)\n",
        "ENC-3",
    ),
    (
        "ASCII unresolved errors policy",
        PATH + "def f(options):\n    return Path('f').read_text(encoding='ascii', **options)\n",
        "ENC-3",
    ),
    ("ASCII ignore", PATH + "Path('f').read_text(encoding='ascii', errors='ignore')\n", "ENC-3"),
    ("ASCII replace positional", PATH + "Path('f').write_text('x', 'ascii', 'replace')\n", "ENC-3"),
    ("open default mode", "open('f')\n", "ENC-1"),
    ("open read mode", "open('f', 'r')\n", "ENC-1"),
    ("open write keyword mode", "open('f', mode='w')\n", "ENC-1"),
    ("open encoding None", "open('f', encoding=None)\n", "ENC-1"),
    ("open positional None encoding", "open('f', 'r', -1, None)\n", "ENC-1"),
    ("open dynamic mode", "def f(m):\n    open('f', m)\n", "ENC-2"),
    ("open cp1256", "open('f', 'r', encoding='cp1256')\n", "ENC-3"),
    ("open latin-1", "open('f', encoding='latin-1')\n", "ENC-3"),
    ("io.open", "import io\nio.open('f')\n", "ENC-1"),
    ("read_text", PATH + "Path('f').read_text()\n", "ENC-1"),
    ("read_text on a variable", "def f(p):\n    return p.read_text()\n", "ENC-1"),
    ("write_text", PATH + "Path('f').write_text('x')\n", "ENC-1"),
    (
        "write_text keyword errors only",
        PATH + "Path('f').write_text('x', errors='strict')\n",
        "ENC-1",
    ),
    ("Path.open default", PATH + "Path('f').open()\n", "ENC-1"),
    ("Path.open mode", PATH + "Path('f').open('w')\n", "ENC-1"),
    ("slash path open", PATH + "(Path('d') / 'f').open('r')\n", "ENC-1"),
    ("variable path open with a literal mode", "def f(p):\n    p.open('w')\n", "ENC-1"),
    ("codecs.open", "import codecs\ncodecs.open('f', 'r')\n", "ENC-1"),
    ("gzip text", "import gzip\ngzip.open('f', 'rt')\n", "ENC-1"),
    ("temporary file text", "import tempfile\ntempfile.NamedTemporaryFile('w')\n", "ENC-1"),
    ("fdopen", "import os\nos.fdopen(3)\n", "ENC-1"),
    ("TextIOWrapper", "import io\nio.TextIOWrapper(buffer)\n", "ENC-1"),
    ("FileHandler", "import logging\nlogging.FileHandler('x.log')\n", "ENC-1"),
    (
        "RotatingFileHandler",
        "from logging.handlers import RotatingFileHandler\nRotatingFileHandler('x.log')\n",
        "ENC-1",
    ),
    ("subprocess text", "import subprocess\nsubprocess.run(['x'], text=True)\n", "ENC-4"),
    (
        "subprocess universal_newlines",
        "import subprocess\nsubprocess.check_output(['x'], universal_newlines=True)\n",
        "ENC-4",
    ),
    ("subprocess getoutput", "import subprocess\nsubprocess.getoutput('x')\n", "ENC-4"),
    ("imported run", "from subprocess import run\nrun(['x'], text=True)\n", "ENC-4"),
]

CLEAN: list[tuple[str, str]] = [
    (
        "explicit ASCII OS contract",
        PATH + "Path('/proc/self/status').read_text(encoding='ascii')\n",
    ),
    (
        "strict ASCII protocol fixture",
        PATH + "Path('f').write_text('123', encoding='ascii', errors='strict')\n",
    ),
    ("positional strict ASCII", PATH + "Path('f').read_text('ascii', 'strict')\n"),
    ("utf-8", "open('f', encoding='utf-8')\n"),
    ("write utf-8", "open('f', 'w', encoding='utf-8')\n"),
    ("positional utf-8", "open('f', 'r', -1, 'utf-8')\n"),
    ("upper-case UTF-8", "open('f', encoding='UTF-8')\n"),
    ("utf-8-sig", "open('f', encoding='utf-8-sig')\n"),
    ("encoding constant", "ENCODING = 'utf-8'\nopen('f', encoding=ENCODING)\n"),
    ("binary read", "open('f', 'rb')\n"),
    ("binary write keyword", "open('f', mode='wb')\n"),
    ("read_text positional", PATH + "Path('f').read_text('utf-8')\n"),
    ("read_text utf-8", PATH + "Path('f').read_text(encoding='utf-8')\n"),
    ("write_text utf-8", PATH + "Path('f').write_text('x', encoding='utf-8')\n"),
    ("write_text positional utf-8", PATH + "Path('f').write_text('x', 'utf-8')\n"),
    ("read_bytes", PATH + "Path('f').read_bytes()\n"),
    ("Path.open binary", PATH + "Path('f').open('rb')\n"),
    ("Path.open utf-8", PATH + "Path('f').open('w', encoding='utf-8')\n"),
    ("a constructor called open", "def f(settings):\n    return ReaderConnection.open(settings)\n"),
    ("an archive member", "def f(zf, name):\n    return zf.open(name)\n"),
    ("a member with a literal name", "def f(zf):\n    return zf.open('a.txt')\n"),
    ("webbrowser", "import webbrowser\nwebbrowser.open('x')\n"),
    ("os.open descriptor", "import os\nos.open('f', os.O_RDONLY)\n"),
    ("gzip binary", "import gzip\ngzip.open('f', 'rb')\n"),
    ("gzip default", "import gzip\ngzip.open('f')\n"),
    ("gzip text utf-8", "import gzip\ngzip.open('f', 'rt', encoding='utf-8')\n"),
    ("temporary file binary", "import tempfile\ntempfile.NamedTemporaryFile()\n"),
    (
        "temporary file text utf-8",
        "import tempfile\ntempfile.NamedTemporaryFile('w', encoding='utf-8')\n",
    ),
    (
        "subprocess with encoding",
        "import subprocess\nsubprocess.run(['x'], text=True, encoding='utf-8')\n",
    ),
    ("subprocess bytes", "import subprocess\nsubprocess.run(['x'], capture_output=True)\n"),
    ("FileHandler utf-8", "import logging\nlogging.FileHandler('x.log', encoding='utf-8')\n"),
    ("FileHandler positional", "import logging\nlogging.FileHandler('x.log', 'a', 'utf-8')\n"),
    ("TextIOWrapper utf-8", "import io\nio.TextIOWrapper(buffer, encoding='utf-8')\n"),
    ("fdopen binary", "import os\nos.fdopen(3, 'wb')\n"),
    ("a string mentioning open", "x = \"open('f')\"\n"),
]


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rule: str) -> None:
    assert rules_of(scan_text(scan_encodings, source)) == {rule}


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_encodings, source) == []


def test_open_call_count_counts_only_file_opens() -> None:
    source = "open('a')\nPath('b').read_text()\nReaderConnection.open(s)\nprint(1)\n"
    assert open_call_count(parse_source(source, "snippet.py")) == 2


def test_a_finding_carries_the_line_and_the_label() -> None:
    findings = scan_text(scan_encodings, "x = 1\n\nopen('f')\n", "tests/mod.py")
    assert [(f.path, f.line, f.rule) for f in findings] == [("tests/mod.py", 3, "ENC-1")]
