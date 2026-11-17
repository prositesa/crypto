def pair_identity():
    assert sha(T.read_bytes()) == TSHA
    assert sha(H.read_bytes()) == HSHA


def root_git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env)


def metadata_rows(raw):
    assert raw.endswith(b'\0') and b'\0\0' not in raw
    rows, folded = {}, set()
    for record in raw[:-1].split(b'\0'):
        meta, name_raw = record.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        name = name_raw.decode('utf-8')
        parts = name.split('/')
        assert mode in ('100644', '100755') and kind == 'blob'
        assert re.fullmatch('[0-9a-f]{40}', oid)
        assert name and all(part not in ('', '.', '..') for part in parts)
        assert not any(c in name for c in ('\\', ':', '\r', '\n'))
        assert name not in rows and name.casefold() not in folded
        rows[name] = {'mode': mode, 'git_blob': oid}
        folded.add(name.casefold())
    return rows


def precontent_metadata():
    # Metadata only: no cat-file/show/archive/status/checkout/source stat here.
    assert root_git('rev-parse', HEAD + '^{tree}').decode().strip() == TREE
    target_raw = root_git('ls-tree', '-r', '-z', HEAD)
    target = metadata_rows(target_raw)
    assert len(target) == expected_count
    default_ref = root_git('rev-parse', 'origin/main').decode().strip()
    base = root_git('merge-base', 'origin/main', HEAD).decode().strip()
    base_raw = root_git('ls-tree', '-r', '-z', base)
    base_rows = metadata_rows(base_raw)
    history = root_git('log', '--raw', '--no-abbrev', '--format=', base + '..' + HEAD)
    refused = []
    for source, rows in [('target', target), ('default_merge_base', base_rows)]:
        for name, item in rows.items():
            if name.rsplit('/', 1)[-1].casefold() == 'bootstrap.toml' or item['git_blob'] == OID:
                refused.append({'source': source, 'name': name, 'git_blob': item['git_blob']})
    # Default step 5b requests prior OIDs, including removed/replaced aliases.
    for line in history.decode('utf-8').splitlines():
        if not line.startswith(':'):
            continue
        meta, separator, name = line.partition('\t')
        fields = meta.split()
        assert separator and len(fields) >= 5
        assert all(re.fullmatch('[0-9a-f]{40}', value) for value in fields[2:4])
        if OID in fields[2:4] or any(piece.rsplit('/', 1)[-1].casefold() == 'bootstrap.toml' for piece in name.split('\t')):
            refused.append({'source': 'default_history_metadata', 'metadata_row': line})
    return {'head': HEAD, 'tree': TREE, 'count': expected_count, 'default_origin_main': default_ref, 'default_merge_base': base, 'target_metadata_sha256': sha(target_raw), 'base_metadata_sha256': sha(base_raw), 'history_metadata_sha256': sha(history), 'refused': refused, 'no_protected_content_access': True}


pair_identity()
assert not N.exists() and not F.exists()
metadata = precontent_metadata()
if metadata['refused']:
    refusal = PREPARATION / 'PRELAUNCH_METADATA_REFUSAL.json'
    with refusal.open('x', encoding='utf-8') as stream:
        json.dump({'status': 'REFUSED_BEFORE_MATERIALIZATION_OR_PG', 'metadata': metadata}, stream, indent=2)
        stream.write('\n')
    raise SystemExit('Refused: default source/history includes a denied name or OID; no worktree or PG launched')
N.mkdir()
(N / 'PRECONTENT_METADATA.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
