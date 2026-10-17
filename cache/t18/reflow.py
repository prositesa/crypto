"""Scratch (T18): reflow over-long docstring paragraphs and comments of the new test files."""

import ast
import sys
import textwrap
from pathlib import Path

WIDTH = 100
TARGET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("tests/integration/marketdata")


def reflow_paragraph(lines: list[str], indent: str) -> list[str]:
    first = lines[0].lstrip()
    bullet = ""
    for marker in ("* ", "- "):
        if first.startswith(marker):
            bullet = marker
    text = " ".join(part.strip() for part in lines)
    if bullet:
        text = text[len(bullet) :]
    subsequent = indent + " " * len(bullet)
    return textwrap.wrap(
        text,
        width=WIDTH,
        initial_indent=indent + bullet,
        subsequent_indent=subsequent,
        break_long_words=False,
        break_on_hyphens=False,
    )


def reflow_docstring(raw_lines: list[str], indent: str) -> list[str]:
    out: list[str] = []
    paragraph: list[str] = []

    def flush() -> None:
        if not paragraph:
            return
        if any(len(line) > WIDTH for line in paragraph):
            out.extend(reflow_paragraph(paragraph, indent))
        else:
            out.extend(paragraph)
        paragraph.clear()

    for line in raw_lines:
        stripped = line.strip()
        if not stripped:
            flush()
            out.append(line)
        elif stripped.startswith(("* ", "- ")) and paragraph:
            flush()
            paragraph.append(line)
        elif stripped.startswith("|") or stripped.startswith("``") and stripped.endswith("::"):
            flush()
            out.append(line)
        else:
            paragraph.append(line)
    flush()
    return out


def process(path: Path) -> int:
    source = path.read_text(encoding="utf-8")
    lines = source.split("\n")
    tree = ast.parse(source)
    edits: list[tuple[int, int, list[str]]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        body = node.body
        if not (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)):
            continue
        doc = body[0]
        start, end = doc.lineno - 1, doc.end_lineno - 1  # type: ignore[operator]
        block = lines[start : end + 1]
        if not any(len(line) > WIDTH for line in block):
            continue
        indent = " " * doc.col_offset  # type: ignore[attr-defined]
        if len(block) == 1:
            continue  # a one-line docstring is shortened by hand
        first = block[0]
        quote = first.lstrip()[:3]
        head = first.lstrip()[3:]
        tail = block[-1].rstrip()
        closing = tail.endswith(quote)
        inner = [head] + block[1:-1]
        last_text = tail[: -len(quote)] if closing and tail.strip() != quote else ""
        if last_text.strip():
            inner.append(last_text)
        new_inner = reflow_docstring(inner, indent)
        rebuilt = [indent + quote + new_inner[0].lstrip()] + new_inner[1:]
        rebuilt.append(indent + quote)
        if tail.strip() != quote:
            pass
        edits.append((start, end, rebuilt))
    for start, end, rebuilt in sorted(edits, reverse=True):
        lines[start : end + 1] = rebuilt
    # comments
    out = []
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith("# ") and len(line) > WIDTH and not stripped.startswith("# ---"):
            indent = line[: len(line) - len(stripped)]
            wrapped = textwrap.wrap(
                stripped[2:],
                width=WIDTH - len(indent) - 2,
                break_long_words=False,
                break_on_hyphens=False,
            )
            out.extend(indent + "# " + piece for piece in wrapped)
        else:
            out.append(line)
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")
    return len(edits)


if __name__ == "__main__":
    for file in sorted(TARGET.glob("*.py")):
        changed = process(file)
        if changed:
            print(file.name, changed)
