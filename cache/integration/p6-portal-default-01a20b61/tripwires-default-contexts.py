def _assert_portal_trade_exchange(tree: ast.Module, client: ast.ClassDef) -> None:
    """The fifth socket call serves only bounded, correlated public display families."""
    exchange = _portal_core_function(client, "_trade_exchange")
    _portal_core_statements(
        exchange.body,
        "_require(condition=not self._closed and not self._busy and "
        "self._cleanup is None and os.geteuid() == _PORTAL_UID)",
    )
    _portal_core_statements(exchange.body, "endpoint = _Endpoint(self._path)")
    deadline = _portal_core_calls(exchange, "asyncio.timeout(_TIMEOUT_S)")[0]
    scopes = [
        node for node in ast.walk(exchange)
        if isinstance(node, ast.AsyncWith) and len(node.items) == 1
        and node.items[0].context_expr is deadline
    ]
    assert len(scopes) == 1
    body = scopes[0].body
    critical = (
        "endpoint.open()",
        "reader, writer = await asyncio.open_unix_connection(self._path)",
        "original = _peer(writer, endpoint)",
        "writer.write(frame)",
        "await writer.drain()",
        "header = await reader.readexactly(FRAME_HEADER_BYTES)",
        "body = await reader.readexactly(frame_length(header))",
        "_require(condition=await reader.read(1) == b'')",
    )
    positions = [_portal_core_statements(body, statement)[0].lineno for statement in critical]
    assert positions == sorted(positions)
    checks = _portal_core_statements(
        body, "_require(condition=_peer(writer, endpoint) == original)", 2
    )
    assert positions[4] < checks[0].lineno < positions[5]
    assert positions[-1] < checks[1].lineno
    outer = next(node for node in exchange.body if isinstance(node, ast.Try))
    _portal_core_statements(outer.orelse, "await self._finish(writer, endpoint)")
    _portal_core_statements(outer.orelse, "return header + body")
    failure = outer.handlers[0]
    assert isinstance(failure.type, ast.Name) and failure.type.id == "BaseException"
    _portal_core_calls(failure, "self._finish(writer, endpoint)")
    _portal_core_statements(outer.finalbody, "self._busy, self._operation = False, None")
    universe = _portal_core_function(client, "trade_universe")
    detail = _portal_core_function(client, "trade_detail")
    for method in (universe, detail):
        _portal_core_calls(method, "os.urandom(16).hex()")
        _portal_core_calls(method, "self._trade_exchange(frame)")
    _portal_core_calls(
        universe,
        "hw.trade_universe_request(request_id, after=after, revision=revision, limit=limit)",
    )
    _portal_core_calls(
        universe,
        "hw.trade_universe_state(await self._trade_exchange(frame), request_id, "
        "after=after, revision=revision, limit=limit)",
    )
    _portal_core_calls(detail, "hw.trade_detail_request(request_id, symbol)")
    _portal_core_calls(
        detail, "hw.trade_detail_state(await self._trade_exchange(frame), request_id, symbol)"
    )


def _assert_portal_listener_context(source: str) -> None:
    tree = ast.parse(source)
    tls = _portal_core_function(tree, "_tls_context")
    _portal_core_calls(tls, "ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)")
    _portal_core_statements(tls.body, "context.minimum_version = ssl.TLSVersion.TLSv1_2")
    _portal_core_statements(tls.body, "context.options |= ssl.OP_NO_COMPRESSION")
    _portal_core_calls(tls, "_protected_file(directory / 'cert.pem', private=True)")
    _portal_core_calls(tls, "_protected_file(directory / 'key.pem', private=True)")
    scope = next(node for node in tls.body if isinstance(node, ast.With))
    _portal_core_calls(
        scope, "context.load_cert_chain(f'/proc/self/fd/{certificate}', f'/proc/self/fd/{key}')"
    )
    build = _portal_core_function(tree, "build_server")
    _portal_core_statements(build.body, "context = _tls_context(settings.tls_directory)")
    configs = _portal_core_calls(
        build,
        "uvicorn.Config(application, host=settings.host, port=settings.port, loop='asyncio', "
        "http='h11', ws='none', lifespan='on', interface='asgi3', workers=1, "
        "proxy_headers=False, forwarded_allow_ips='', access_log=False, log_config=None, "
        "log_level='critical', server_header=False, date_header=False, limit_concurrency=16, "
        "timeout_keep_alive=5, timeout_graceful_shutdown=20, "
        "h11_max_incomplete_event_size=8192, ssl_context_factory=selected_context)",
    )
    assert len(configs) == 1
    selected = next(
        node for node in build.body if isinstance(node, ast.FunctionDef)
        and node.name == "selected_context"
    )
    _portal_core_statements(selected.body, "return context")
    _portal_core_calls(build, "config.load()")
    _portal_core_calls(build, "uvicorn.Server(config)")
    main = _portal_core_function(tree, "main")
    role = _portal_core_calls(
        main, "_require(condition=sys.platform == 'linux' and "
        "os.getresuid() == (_PORTAL_UID,) * 3 and os.getresgid() == (_PORTAL_UID,) * 3)",
    )[0]
    settings = _portal_core_calls(main, "read_settings(options.bootstrap)")[0]
    app = _portal_core_calls(main, "create_app(settings.core_path, settings.request_policy())")[0]
    run = _portal_core_calls(main, "build_server(settings, application).run()")[0]
    assert role.lineno < settings.lineno < app.lineno < run.lineno
    imports = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "starlette.types"
    ]
    assert len(imports) == 1 and [alias.name for alias in imports[0].names] == ["ASGIApp"]
    annotations = next(
        node for node in tree.body if isinstance(node, ast.If)
        and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING"
    )
    assert imports[0] in annotations.body


def _assert_portal_http_market_stream(source: str) -> None:
    tree = ast.parse(source)
    relay = _portal_core_class(tree, "HTTPMarketStream")
    check = _portal_core_function(relay, "_check")
    _portal_core_calls(check, "self._current()")
    _portal_core_calls(check, "self._security.paired_stream(self._facts, self._cookie)")
    deliver = _portal_core_function(relay, "_deliver")
    _portal_core_calls(deliver, "self._check()", 2)
    guard = next(node for node in deliver.body if isinstance(node, ast.With))
    _portal_core_calls(guard, "self._security.paired_stream(self._facts, self._cookie)")
    _portal_core_statements(guard.body, "await send(message)")
    watch = _portal_core_function(relay, "_watch")
    _portal_core_calls(watch, "self._check()")
    _portal_core_calls(watch, "asyncio.sleep(_RECHECK_S)")
    wait = _portal_core_function(relay, "_wait")
    _portal_core_calls(
        wait, "asyncio.wait((operation, disconnect, watcher), return_when=asyncio.FIRST_COMPLETED)"
    )
    _portal_core_calls(wait, "self._check()", 2)
    query = _portal_core_function(tree, "stream_query")
    _portal_core_calls(query, "wire.market_channel_request(symbols, '0' * 32)")
    ctor = _portal_core_function(relay, "__init__")
    _portal_core_statements(
        ctor.body, "self._client = PortalCoreClient(client._path) if details else client"
    )
    native = _portal_core_function(relay, "_relay")
    _portal_core_calls(native, "self._client.subscribe(symbols, details=self._details)")
    finish = _portal_core_function(relay, "_finish")
    _portal_core_calls(finish, "task.cancel()")
    _portal_core_statements(
        finish.body, "results = await asyncio.gather(*tasks, return_exceptions=True)"
    )
    _portal_core_statements(
        finish.body, "close_results = await asyncio.gather(*closers, return_exceptions=True)"
    )
    _portal_core_calls(finish, "self._client.close()")
    _portal_core_calls(finish, "self._channel.close()")
    _portal_core_statements(finish.body, "self._retired = True")


def test_default_https_and_market_relay_grants_keep_actual_network_boundaries() -> None:
    for path, grants, context in (
        ("trader_dash/server.py", PORTAL_LISTENER_GRANTS, _assert_portal_listener_context),
        ("trader_dash/http_market_stream.py", PORTAL_MARKET_HTTP_GRANTS,
         _assert_portal_http_market_stream),
    ):
        source = (SRC_ROOT / path).read_text(encoding="utf-8")
        context(source)
        context(ast.unparse(ast.parse(source)))
        findings = [
            item for item in scan_scope_law(ast.parse(source), "src/" + path)
            if item.rule == "SCOPE-NET"
        ]
        assert len(findings) == len(grants)
        assert apply_grants(findings, grants) == []
        assert all(sum(row is grant for grant in ALL_GRANTS) == 1 for row in grants)
        assert new_restricted_grants(BEFORE_EARLY_PORTAL_GRANTS, grants) == []


@pytest.mark.parametrize("fault", ["client-tls", "old-tls", "proxy", "access-log", "path-key"])
def test_listener_grant_refuses_same_raw_boundary_corruptions(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/server.py").read_text(encoding="utf-8")
    _assert_portal_listener_context(source)
    replacements = {
        "client-tls": ("ssl.PROTOCOL_TLS_SERVER", "ssl.PROTOCOL_TLS_CLIENT"),
        "old-tls": ("ssl.TLSVersion.TLSv1_2", "ssl.TLSVersion.TLSv1"),
        "proxy": ("proxy_headers=False", "proxy_headers=True"),
        "access-log": ("access_log=False", "access_log=True"),
        "path-key": ('f"/proc/self/fd/{key}"', '"/data/portal/tls/key.pem"'),
    }
    before, after = replacements[fault]
    changed = source.replace(before, after, 1)
    assert changed != source
    assert [(row.rule, row.detail) for row in scan_scope_law(
        ast.parse(changed), "src/trader_dash/server.py"
    )] == [(row.rule, row.detail) for row in scan_scope_law(
        ast.parse(source), "src/trader_dash/server.py"
    )]
    with pytest.raises((AssertionError, StopIteration)):
        _assert_portal_listener_context(changed)


@pytest.mark.parametrize("fault", ["post-send", "idle", "query-cap", "join"])
def test_market_relay_grant_refuses_same_raw_lifetime_corruptions(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/http_market_stream.py").read_text(encoding="utf-8")
    _assert_portal_http_market_stream(source)
    tree = ast.parse(source)
    relay = _portal_core_class(tree, "HTTPMarketStream")
    if fault == "post-send":
        _portal_core_function(relay, "_deliver").body[-1] = ast.Pass()
    elif fault == "idle":
        loop = _portal_core_function(relay, "_watch").body[0]
        assert isinstance(loop, ast.While)
        loop.body[0] = ast.Pass()
    elif fault == "query-cap":
        query = _portal_core_function(tree, "stream_query")
        query.body[-2] = ast.Pass()
    else:
        finish = _portal_core_function(relay, "_finish")
        join = next(node for node in finish.body if isinstance(node, ast.Assign)
                    and isinstance(node.value, ast.Await))
        assert isinstance(join.value, ast.Await)
        join.value = join.value.value
    changed = ast.unparse(ast.fix_missing_locations(tree))
    assert [(row.rule, row.detail) for row in scan_scope_law(
        ast.parse(changed), "src/trader_dash/http_market_stream.py"
    )] == [(row.rule, row.detail) for row in scan_scope_law(
        ast.parse(source), "src/trader_dash/http_market_stream.py"
    )]
    with pytest.raises((AssertionError, StopIteration)):
        _assert_portal_http_market_stream(changed)
