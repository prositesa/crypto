"""Convert the OKX docs HTML (stdin) to plain text with heading markers (stdout file arg).

Reads stdin as UTF-8 HTML, writes text where h1/h2/h3/h4 become lines starting with
'#', '##', ... and table rows become ' | '-joined cells. Script/style are skipped.
"""
import sys
from html.parser import HTMLParser


class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0
        self.cell = None
        self.row = None
        self.head = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("h1", "h2", "h3", "h4"):
            self.head = tag
            self.out.append("\n" + "#" * int(tag[1]) + " ")
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag in ("p", "div", "li", "pre", "br"):
            if self.cell is None:
                self.out.append("\n")
        if tag == "li" and self.cell is None:
            self.out.append("- ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        elif tag in ("h1", "h2", "h3", "h4"):
            self.head = None
            self.out.append("\n")
        elif tag in ("td", "th"):
            if self.row is not None and self.cell is not None:
                self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr":
            if self.row is not None:
                self.out.append("\n" + " | ".join(self.row))
            self.row = None

    def handle_data(self, data):
        if self.skip:
            return
        if self.cell is not None:
            self.cell.append(data)
        else:
            self.out.append(data)


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    p = P()
    p.feed(raw)
    text = "".join(p.out)
    lines = [ln.rstrip() for ln in text.splitlines()]
    cleaned = []
    blank = 0
    for ln in lines:
        if not ln.strip():
            blank += 1
            if blank > 1:
                continue
        else:
            blank = 0
        cleaned.append(ln)
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write("\n".join(cleaned))
    print(len(raw), "html chars ->", sum(len(x) for x in cleaned), "text chars")


if __name__ == "__main__":
    main()
