import sys, textwrap
for path in sys.argv[1:]:
    lines = open(path, encoding='utf-8').read().split('\n')
    out = []
    i = 0
    changed = False
    while i < len(lines):
        if lines[i].strip() == '':
            out.append(lines[i]); i += 1; continue
        j = i
        while j < len(lines) and lines[j].strip() != '':
            j += 1
        para = lines[i:j]
        if any(len(l) > 100 for l in para) and not any(l.lstrip().startswith(('def ', 'return', 'f"', '"', 'class ', 'assert')) and not l.lstrip().startswith('"""') for l in para):
            first = para[0]
            first_indent = first[:len(first) - len(first.lstrip())]
            rest_indent = first_indent
            if len(para) > 1:
                second = para[1]
                rest_indent = second[:len(second) - len(second.lstrip())]
            text = ' '.join(l.strip() for l in para)
            wrapped = textwrap.wrap(text, width=100, initial_indent=first_indent, subsequent_indent=rest_indent, break_long_words=False, break_on_hyphens=False)
            out.extend(wrapped); changed = True
        else:
            out.extend(para)
        i = j
    if changed:
        open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
        print('reflowed', path)
