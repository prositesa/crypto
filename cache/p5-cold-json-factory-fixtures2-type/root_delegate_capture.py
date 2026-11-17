def _delegate_safe_component(name):
    return bool(name) and name not in ('.', '..') and not any(c in name for c in ('/', '\\', ':', '\x00'))

def _delegate_source_name(name):
    return name.endswith(('.py', '.pyi')) or name == 'py.typed'

def _delegate_native_entry(path):
    info = path.lstat()
    assert not stat.S_ISLNK(info.st_mode), 'delegate symlink refused'
    assert not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, 'delegate reparse point refused'
    return info

def capture_root_delegate():
    source_root = R / 'src'
    assert stat.S_ISDIR(_delegate_native_entry(R).st_mode)
    assert stat.S_ISDIR(_delegate_native_entry(source_root).st_mode)
    files = {}
    pending = [(source_root, ())]
    while pending:
        directory, parts = pending.pop()
        with os.scandir(directory) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            assert _delegate_safe_component(name), 'unsupported delegate component'
            path = directory / name
            info = _delegate_native_entry(path)
            if stat.S_ISDIR(info.st_mode):
                if name != '__pycache__':
                    pending.append((path, (*parts, name)))
                continue
            if not _delegate_source_name(name):
                continue
            assert stat.S_ISREG(info.st_mode), 'nonregular delegate source refused'
            relative = '/'.join((*parts, name))
            raw = path.read_bytes()
            files[relative] = {'sha256': digest(raw), 'bytes': len(raw)}
    assert files, 'empty canonical src delegate refused'
    site = R / '.venv' / 'Lib' / 'site-packages'
    assert stat.S_ISDIR(_delegate_native_entry(site).st_mode)
    with os.scandir(site) as entries:
        pth_names = sorted(entry.name for entry in entries if entry.name.endswith('.pth'))
    editable_names = [name for name in pth_names if name.startswith('__editable__.')]
    assert editable_names == ['__editable__.trader_desktop-0.0.0.dev0.pth'], 'editable delegation changed'
    pointers = {}
    for name in editable_names:
        assert _delegate_safe_component(name)
        path = site / name
        assert stat.S_ISREG(_delegate_native_entry(path).st_mode)
        raw = path.read_bytes()
        lines = [line.strip() for line in raw.decode('utf-8').splitlines() if line.strip() and not line.lstrip().startswith('#')]
        assert len(lines) == 1, 'multiple/empty editable pointers refused'
        pointer = lines[0]
        assert not pointer.startswith(('import ', 'import\t')), 'executable editable pointer refused'
        assert pointer.replace('\\', '/').casefold() == str(source_root).replace('\\', '/').casefold(), 'foreign editable pointer refused'
        pointers[name] = {'sha256': digest(raw), 'bytes': len(raw), 'pointer': pointer, 'qualified_source_root': str(source_root)}
    return {'root': str(source_root), 'files': dict(sorted(files.items())), 'site_pth_names': pth_names, 'editable_pointers': pointers, 'scope': 'canonical R/src .py/.pyi/py.typed plus project editable .pth; no symlink/reparse following, no other configuration bodies'}
