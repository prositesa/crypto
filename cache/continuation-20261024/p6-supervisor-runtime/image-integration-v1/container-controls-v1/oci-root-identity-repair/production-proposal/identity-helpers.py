
OCI_INDEX: Final = "application/vnd.oci.image.index.v1+json"
OCI_MANIFEST: Final = "application/vnd.oci.image.manifest.v1+json"
OCI_CONFIG: Final = "application/vnd.oci.image.config.v1+json"
OCI_EMPTY: Final = "application/vnd.oci.empty.v1+json"
OCI_ATTESTATION: Final = "application/vnd.docker.attestation.manifest.v1+json"
OCI_LAYERS: Final = frozenset({"application/vnd.oci.image.layer.v1.tar", "application/vnd.oci.image.layer.v1.tar+gzip"})


def _archive_names(archive: tarfile.TarFile) -> set[str]:
    names: set[str] = set()
    for entry in archive.getmembers():
        name = entry.name
        if (
            not name or name.startswith("/") or "\\" in name
            or any(part in {"", ".", ".."} for part in name.split("/"))
            or not (entry.isdir() or entry.isfile())
        ):
            raise ControlError("IMAGE_ARCHIVE_UNQUALIFIED")
        if entry.isfile():
            if name in names:
                raise ControlError("IMAGE_ARCHIVE_DUPLICATE")
            names.add(name)
    return names


@dataclass
class _ArchiveGraph:
    archive: tarfile.TarFile
    needles: tuple[bytes, ...]
    deadline: threading.Event
    seen: set[str] = field(default_factory=set)
    clean: bool = True

    def read(self, name: str) -> bytes:
        try:
            entry = self.archive.getmember(name)
            if not entry.isfile() or entry.size > MAX_REPLY:
                raise ControlError("IMAGE_METADATA_UNQUALIFIED")
            stream = self.archive.extractfile(entry)
            if stream is None:
                raise ControlError("IMAGE_METADATA_UNQUALIFIED")
            data = stream.read(MAX_REPLY + 1)
        except KeyError:
            raise ControlError("IMAGE_METADATA_UNQUALIFIED") from None
        if len(data) != entry.size or self.deadline.is_set():
            raise ControlError("SCAN_LIMIT")
        self.seen.add(name)
        self.clean = self.clean and not contains(data, self.needles)
        return data

    def document(self, name: str) -> object:
        value = strict_json(self.read(name))
        # Scan decoded JSON as well as archive bytes; JSON escapes are no exemption.
        self.clean = self.clean and not contains(
            json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), self.needles
        )
        return value

    def bind(self, descriptor: object, media: frozenset[str], *, metadata: bool = True) -> str:
        core = _descriptor(descriptor, media)
        identity = core["digest"]
        assert isinstance(identity, str)
        name = "blobs/sha256/" + identity.removeprefix("sha256:")
        try:
            entry = self.archive.getmember(name)
        except KeyError:
            raise ControlError("IMAGE_DESCRIPTOR_BINDING") from None
        if not entry.isfile() or entry.size != core["size"] or entry.size > (MAX_REPLY if metadata else MAX_SCAN):
            raise ControlError("IMAGE_DESCRIPTOR_BINDING")
        stream = self.archive.extractfile(entry)
        if stream is None:
            raise ControlError("IMAGE_DESCRIPTOR_BINDING")
        actual, clean = _layer_digest(stream, self.needles, self.deadline)
        if actual != identity.removeprefix("sha256:"):
            raise ControlError("IMAGE_DESCRIPTOR_BINDING")
        self.clean = self.clean and clean
        self.seen.add(name)
        assert isinstance(descriptor, dict)
        if "data" in descriptor:
            _inline_descriptor(descriptor["data"], self.read(name))
        return name


def _inline_descriptor(value: object, expected: bytes) -> None:
    if type(value) is not str or len(value) > MAX_REPLY:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    try:
        actual = base64.b64decode(value, validate=True)
    except ValueError:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING") from None
    if actual != expected:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")


def _descriptor(value: object, media: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or not {"mediaType", "digest", "size"} <= set(value):
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    if set(value) - {"mediaType", "digest", "size", "platform", "annotations", "data"}:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    identity, size = value["digest"], value["size"]
    if type(identity) is not str or IMAGE.fullmatch(identity) is None or type(size) is not int or size <= 0 or size > MAX_SCAN:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    if type(value["mediaType"]) is not str or value["mediaType"] not in media:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if "annotations" in value:
        _annotations(value["annotations"])
    return {name: value[name] for name in ("mediaType", "digest", "size")}


def _annotations(value: object) -> dict[str, str]:
    if type(value) is not dict or any(type(k) is not str or type(v) is not str for k, v in value.items()):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    return cast("dict[str, str]", value)


def _oci_document(value: object, media: str, allowed: set[str]) -> dict[str, object]:
    if type(value) is not dict or type(value.get("schemaVersion")) is not int or value.get("schemaVersion") != 2 or value.get("mediaType") != media:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if set(value) - allowed:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if "annotations" in value:
        _annotations(value["annotations"])
    return cast("dict[str, object]", value)


def _platform(value: object, architecture: str, operating_system: str) -> bool:
    return (
        type(value) is dict and set(value) <= {"architecture", "os", "variant"}
        and value.get("architecture") == architecture and value.get("os") == operating_system
        and ("variant" not in value or architecture == "arm64" and value["variant"] == "v8")
    )


def _runtime_and_attestations(document: dict[str, object]) -> tuple[dict[str, object], list[dict[str, object]]]:
    entries = document.get("manifests")
    if type(entries) is not list or not entries:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    runtime: list[dict[str, object]] = []
    attestations: list[dict[str, object]] = []
    for entry in entries:
        _descriptor(entry, frozenset({OCI_MANIFEST}))
        assert isinstance(entry, dict)
        if _platform(entry.get("platform"), "arm64", "linux"):
            runtime.append(entry)
        elif _platform(entry.get("platform"), "unknown", "unknown"):
            attestations.append(entry)
        else:
            raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if len(runtime) != 1:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if len({d["digest"] for d in entries}) != len(entries):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    return runtime[0], attestations


def _attestation(graph: _ArchiveGraph, descriptor: dict[str, object], runtime: dict[str, object]) -> None:
    annotations = descriptor.get("annotations")
    if type(annotations) is not dict or annotations.get("vnd.docker.reference.type") != "attestation-manifest" or annotations.get("vnd.docker.reference.digest") != runtime["digest"]:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    document = _oci_document(graph.document(graph.bind(descriptor, frozenset({OCI_MANIFEST}))), OCI_MANIFEST,
        {"schemaVersion", "mediaType", "artifactType", "config", "layers", "subject", "annotations"})
    if document.get("artifactType") != OCI_ATTESTATION or _descriptor(document.get("subject"), frozenset({OCI_MANIFEST})) != _descriptor(runtime, frozenset({OCI_MANIFEST})):
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    empty = graph.bind(document.get("config"), frozenset({OCI_EMPTY}))
    if graph.read(empty) != b"{}":
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    layers = document.get("layers")
    if type(layers) is not list or not layers:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    for layer in layers:
        statement = graph.document(graph.bind(layer, frozenset({"application/vnd.in-toto+json"})))
        _statement(statement, layer, runtime)


def _statement(statement: object, descriptor: object, runtime: dict[str, object]) -> None:
    if type(statement) is not dict or set(statement) != {"_type", "predicateType", "subject", "predicate"}:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if statement["_type"] != "https://in-toto.io/Statement/v1" or statement["predicateType"] != "https://slsa.dev/provenance/v1" or type(statement["predicate"]) is not dict:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if type(descriptor) is not dict or type(descriptor.get("annotations")) is not dict or descriptor["annotations"].get("in-toto.io/predicate-type") != statement["predicateType"]:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    subjects = statement["subject"]
    if type(subjects) is not list or len(subjects) != 1 or type(subjects[0]) is not dict:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    subject = subjects[0]
    if set(subject) != {"name", "digest"} or type(subject["name"]) is not str or subject["digest"] != {"sha256": str(runtime["digest"]).removeprefix("sha256:")}:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")


def _oci_root(graph: _ArchiveGraph, image: str) -> tuple[dict[str, object], dict[str, object]]:
    index = _oci_document(graph.document("index.json"), OCI_INDEX, {"schemaVersion", "mediaType", "manifests", "annotations"})
    entries = index.get("manifests")
    if type(entries) is not list or len(entries) != 1:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    descriptor = _descriptor(entries[0], frozenset({OCI_INDEX, OCI_MANIFEST}))
    if descriptor["digest"] != image:
        raise ControlError("IMAGE_CONFIG_BINDING")
    name = graph.bind(entries[0], frozenset({OCI_INDEX, OCI_MANIFEST}))
    if descriptor["mediaType"] == OCI_MANIFEST:
        return descriptor, _oci_document(graph.document(name), OCI_MANIFEST, {"schemaVersion", "mediaType", "config", "layers", "annotations"})
    root = _oci_document(graph.document(name), OCI_INDEX, {"schemaVersion", "mediaType", "manifests", "annotations"})
    runtime, attestations = _runtime_and_attestations(root)
    runtime_document = _oci_document(graph.document(graph.bind(runtime, frozenset({OCI_MANIFEST}))), OCI_MANIFEST, {"schemaVersion", "mediaType", "config", "layers", "annotations"})
    for attestation in attestations:
        _attestation(graph, attestation, runtime)
    return descriptor, runtime_document


def _image_configuration(configuration: object, layers: list[object]) -> list[str]:
    rootfs = configuration.get("rootfs") if type(configuration) is dict else None
    if type(rootfs) is not dict or rootfs.get("type") != "layers":
        raise ControlError("IMAGE_ROOTFS_SHAPE")
    diff_ids = rootfs.get("diff_ids")
    if type(diff_ids) is not list or len(diff_ids) != len(layers) or any(type(value) is not str or IMAGE.fullmatch(value) is None for value in diff_ids):
        raise ControlError("IMAGE_LAYER_BINDING")
    return cast("list[str]", diff_ids)


def _inspection_binding(inspection: object, image: str, descriptor: dict[str, object] | None, diff_ids: list[str]) -> None:
    if inspection is None:
        return
    if type(inspection) is not dict or inspection.get("Id") != image or inspection.get("Architecture") != "arm64" or inspection.get("Os") != "linux":
        raise ControlError("IMAGE_PLATFORM")
    if inspection.get("RootFS") != {"Type": "layers", "Layers": diff_ids}:
        raise ControlError("IMAGE_LAYER_BINDING")
    observed = inspection.get("Descriptor")
    if descriptor is not None:
        if _descriptor(observed, frozenset({OCI_INDEX, OCI_MANIFEST})) != descriptor:
            raise ControlError("IMAGE_CONFIG_BINDING")
    elif observed is not None:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")


def _oci_layers(graph: _ArchiveGraph, runtime: dict[str, object], config: str, layers: list[object]) -> bytes:
    config_name = graph.bind(runtime.get("config"), frozenset({OCI_CONFIG}))
    if config_name != config:
        raise ControlError("IMAGE_CONFIG_BINDING")
    configuration = graph.document(config_name)
    if type(configuration) is not dict or configuration.get("architecture") != "arm64" or configuration.get("os") != "linux":
        raise ControlError("IMAGE_PLATFORM")
    descriptors = runtime.get("layers")
    if type(descriptors) is not list or len(descriptors) != len(layers):
        raise ControlError("IMAGE_LAYER_BINDING")
    bound = [graph.bind(d, OCI_LAYERS, metadata=False) for d in descriptors]
    if bound != layers:
        raise ControlError("IMAGE_LAYER_BINDING")
    return graph.read(config)


def _docker_manifest(value: object) -> tuple[str, list[object]]:
    if type(value) is not list or len(value) != 1 or type(value[0]) is not dict:
        raise ControlError("IMAGE_MANIFEST_SHAPE")
    row = value[0]
    if set(row) - {"Config", "Layers", "RepoTags"}:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    config, layers = row.get("Config"), row.get("Layers")
    if type(config) is not str or type(layers) is not list or not layers or any(type(name) is not str for name in layers):
        raise ControlError("IMAGE_MANIFEST_SHAPE")
    tags = row.get("RepoTags")
    if tags is not None and (type(tags) is not list or any(type(tag) is not str for tag in tags)):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    return config, cast("list[object]", layers)
