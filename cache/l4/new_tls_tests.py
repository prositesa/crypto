# --- TLS policy ------------------------------------------------------------------------------


def roots(context: ssl.SSLContext) -> set[bytes]:
    """The DER of every CA certificate a context trusts."""
    return {bytes(cert) for cert in context.get_ca_certs(binary_form=True)}


def der_of(ca: tuple[object, object, Path]) -> bytes:
    """The DER of the CA certificate that ``make_ca`` wrote."""
    return ssl.PEM_cert_to_DER_cert(ca[2].read_text(encoding="utf-8"))


HANDSHAKE_ROUNDS = 10


def handshake(client: ssl.SSLContext, server: ssl.SSLContext) -> None:
    """A TLS handshake for 127.0.0.1 over memory BIOs; raises what the client raises (a
    certificate the client does not trust is ``ssl.SSLCertVerificationError``)."""
    client_bio_in, client_bio_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    server_bio_in, server_bio_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    client_obj = client.wrap_bio(client_bio_in, client_bio_out, server_hostname="127.0.0.1")
    server_obj = server.wrap_bio(server_bio_in, server_bio_out, server_side=True)
    done = {"client": False, "server": False}
    for _ in range(HANDSHAKE_ROUNDS):
        for name, obj, bio_in, peer_out in (
            ("client", client_obj, client_bio_in, server_bio_out),
            ("server", server_obj, server_bio_in, client_bio_out),
        ):
            if done[name]:
                continue
            pending = peer_out.read()
            if pending:
                bio_in.write(pending)
            try:
                obj.do_handshake()
                done[name] = True
            except ssl.SSLWantReadError:
                continue
        if all(done.values()):
            return
    raise AssertionError("the handshake did not finish")


def test_the_context_verifies_certificates_and_names_and_needs_tls_1_2() -> None:
    context = build_tls_context(None)
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert context.verify_flags & ssl.VERIFY_X509_STRICT


# Trust on Linux (user decision of 2026-10-15): the Debian CA bundle, one file, nothing else.


def test_the_default_context_trusts_exactly_the_debian_ca_bundle() -> None:
    assert Path("/etc/ssl/certs/ca-certificates.crt") == SYSTEM_CA_BUNDLE
    bundle = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    bundle.load_verify_locations(cafile=str(SYSTEM_CA_BUNDLE))
    ours = roots(build_tls_context(None))
    assert len(ours) > 10
    assert ours == roots(bundle)


def test_a_missing_ca_bundle_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RequestRefusedError, match="system CA bundle cannot be loaded"):
        build_tls_context(None, ca_bundle=tmp_path / "absent.crt")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param("empty", "system CA bundle cannot be loaded", id="empty-file"),
        pytest.param("junk", "system CA bundle cannot be loaded", id="not-pem"),
        pytest.param("leaf", "system CA bundle holds no CA certificate", id="no-ca-certificate"),
    ],
)
def test_a_ca_bundle_that_holds_no_ca_certificate_is_refused(
    tmp_path: Path, content: str, message: str
) -> None:
    bundle = tmp_path / "bundle.crt"
    if content == "leaf":  # a certificate, but a server's, not a CA's: nothing could verify
        material = make_server_certificate(
            tmp_path, "leaf", make_ca(tmp_path, "leaf"), loopback_names()
        )
        bundle.write_bytes(material.cert_file.read_bytes())
    else:
        bundle.write_text("" if content == "empty" else "not a certificate", encoding="utf-8")
    with pytest.raises(RequestRefusedError, match=message):
        build_tls_context(None, ca_bundle=bundle)


def test_a_valid_ca_bundle_is_trusted_and_nothing_else_is(tmp_path: Path) -> None:
    ca = make_ca(tmp_path, "bundle")
    trusted = make_server_certificate(tmp_path, "bundle", ca, loopback_names())
    stranger = make_server_certificate(
        tmp_path, "stranger", make_ca(tmp_path, "stranger"), loopback_names()
    )
    context = build_tls_context(None, ca_bundle=ca[2])
    assert roots(context) == {der_of(ca)}
    handshake(context, trusted.server_context())
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(context, stranger.server_context())


@pytest.mark.parametrize("variable", ["SSL_CERT_FILE", "SSL_CERT_DIR"])
def test_ssl_cert_file_and_ssl_cert_dir_pointed_at_a_bogus_ca_add_no_trust(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, variable: str
) -> None:
    bogus = make_ca(tmp_path, "bogus")
    server = make_server_certificate(tmp_path, "bogus", bogus, loopback_names()).server_context()
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
        monkeypatch.delenv(name, raising=False)
    value = bogus[2] if variable == "SSL_CERT_FILE" else hashed_ca_directory(tmp_path / "d", bogus)
    monkeypatch.setenv(variable, str(value))
    # The variable works: OpenSSL's default paths (what load_default_certs and
    # create_default_context use) trust the bogus CA through it ...
    defaults = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    defaults.set_default_verify_paths()
    handshake(defaults, server)
    # ... and the product's context does not.
    ours = build_tls_context(None)
    assert der_of(bogus) not in roots(ours)
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(ours, server)


def test_openssl_default_paths_and_the_stdlib_default_context_are_never_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("the trust must come from one file, never from the default paths")

    monkeypatch.setattr(ssl, "create_default_context", forbidden)
    monkeypatch.setattr(ssl.SSLContext, "load_default_certs", forbidden)
    monkeypatch.setattr(ssl.SSLContext, "set_default_verify_paths", forbidden)
    _, _, ca_file = make_ca(tmp_path, "spy")
    assert len(build_tls_context(None).get_ca_certs()) > 1
    assert len(build_tls_context(ca_file).get_ca_certs()) == 1


def test_the_policy_is_asserted_not_inherited_from_the_library_defaults(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A library whose new contexts were lax would still give a verifying, host-checking TLS 1.2+
    context with the strict X.509 checks: ``build_tls_context`` sets each part itself."""
    real_context = ssl.SSLContext

    def lax_context(protocol: int) -> ssl.SSLContext:
        context = real_context(protocol)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
        context.verify_flags = ssl.VERIFY_DEFAULT
        return context

    # The ssl module as tls.py sees it, except that a new context starts out lax (replacing
    # ssl.SSLContext itself would break the property setters of the class).
    monkeypatch.setattr(tls, "ssl", SimpleNamespace(**{**vars(ssl), "SSLContext": lax_context}))
    _, _, ca_file = make_ca(tmp_path, "lax")
    for anchor in (ca_file, None):
        context = build_tls_context(anchor)
        assert context.verify_mode is ssl.CERT_REQUIRED
        assert context.check_hostname is True
        assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
        assert context.verify_flags & ssl.VERIFY_X509_STRICT


def test_tls_session_secrets_are_never_written_to_a_key_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "keys.log"))
    assert build_tls_context(None).keylog_filename is None
    _, _, ca_file = make_ca(tmp_path, "keylog")
    assert build_tls_context(ca_file).keylog_filename is None


def test_a_trust_anchor_file_replaces_the_system_store(tmp_path: Path) -> None:
    _, _, ca_file = make_ca(tmp_path, "unit")
    context = build_tls_context(ca_file)
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert len(context.get_ca_certs()) == 1


def test_a_missing_or_empty_trust_anchor_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RequestRefusedError, match="trust anchor"):
        build_tls_context(tmp_path / "absent.pem")
    empty = tmp_path / "empty.pem"
    empty.write_bytes(b"")
    with pytest.raises(RequestRefusedError, match="trust anchor"):
        build_tls_context(empty)
    junk = tmp_path / "junk.pem"
    junk.write_text("not a certificate", encoding="utf-8")
    with pytest.raises(RequestRefusedError, match="trust anchor"):
        build_tls_context(junk)


def test_a_trust_anchor_file_without_a_ca_certificate_is_refused(tmp_path: Path) -> None:
    material = make_server_certificate(tmp_path, "pin", make_ca(tmp_path, "pin"), loopback_names())
    with pytest.raises(RequestRefusedError, match="trust anchor file holds no CA certificate"):
        build_tls_context(material.cert_file)


def test_the_helper_certificates_really_chain_to_their_authority(tmp_path: Path) -> None:
    """Guards the contract suite: its 'good' certificate verifies, so its failures mean it."""
    ca = make_ca(tmp_path, "chain")
    material = make_server_certificate(tmp_path, "chain", ca, loopback_names())
    handshake(build_tls_context(material.ca_file), material.server_context())
