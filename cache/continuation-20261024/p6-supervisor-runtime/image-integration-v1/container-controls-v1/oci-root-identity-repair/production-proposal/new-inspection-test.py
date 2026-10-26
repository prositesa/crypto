

@pytest.mark.parametrize("mutation", ["none", "descriptor_size", "descriptor_digest", "rootfs", "platform"])
def test_actual_image_measurement_binds_inspected_root_descriptor_and_rootfs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    archive = tmp_path / "fixture.tar"
    image, observed = oci_archive_fixture(archive)
    if mutation == "descriptor_size":
        observed["Descriptor"]["size"] += 1
    elif mutation == "descriptor_digest":
        observed["Descriptor"]["digest"] = "sha256:" + "8" * 64
    elif mutation == "rootfs":
        observed["RootFS"]["Layers"] = ["sha256:" + "9" * 64]
    elif mutation == "platform":
        observed["Architecture"] = "amd64"
    monkeypatch.setattr(checks, "SOURCE_FILES", ())

    class ImageDocker(FakeDocker):
        def call(
            self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
        ) -> bytes:
            del payload, timeout
            self.calls.append(words)
            if words == ("image", "inspect", image):
                return json.dumps([observed]).encode()
            assert words[:3] == ("image", "save", "--output")
            assert words[-1] == image
            Path(words[3]).write_bytes(archive.read_bytes())
            return b""

    docker = ImageDocker({})
    session = checks.RunState(
        docker=docker, image=image, resources=[], run_id=RUN, source_hash=SOURCE,
        prefix="cc-fixture-" + RUN, keys=KEYS, needles=checks.variants(KEYS),
        source_pins={}, artifacts=(),
    )
    cases: dict[str, checks.Case] = {}
    try:
        if mutation == "none":
            checks._measure_image(session, cases)
            assert cases["C3_IMAGE"].outcome is checks.Outcome.PASS
        else:
            with pytest.raises(checks.ControlError):
                checks._measure_image(session, cases)
            assert "C3_IMAGE" not in cases
        assert session.resources == []
        assert all(words[:1] == ("image",) for words in docker.calls)
    finally:
        docker.timer.cancel()
