"""Closed React bundle catalog from the frozen P17 production manifest.

The release/image owner installs the exact dist payload under this package's
static/portal directory. No repository fallback, arbitrary file root, network
fetch or Node runtime is used. Original assets._load owns all anchored reads,
identity rechecks and descriptor retirement; selection retains immutable bytes.
The HTTP owner admits requests and applies the original response policy.
"""

from __future__ import annotations

from typing import Final

from trader_dash.assets import PortalAsset, PortalAssetsHeldError, _load, _Spec
from trader_domain.portal_security import ResponseKind

BUNDLE_MANIFEST_SHA256: Final = "56460b7c05e8de680e403bc380a0b77574bce9696b20552da17131bc5a408b67"
BUNDLE_MANIFEST_BYTES: Final = 32551
_PACKAGED_PARTS: Final = ("static", "portal")

# Generated from frontend/portal/dist/assets.manifest.json at the pin above.
# The unhashed document/notices retain the original SHELL no-store policy.
_SPECS: Final = (
    _Spec(
        (
            "assets",
            "chunk-CILUXAR6.js",
        ),
        "/portal/assets/chunk-CILUXAR6.js",
        "19ae72aa33d8ced5f3a3d369a2dc4245b10e23eb5c2c1a9e7c9c917de86e4ea3",
        196414,
        "text/javascript; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "assets",
            "chunk-IB3OMPMT.js",
        ),
        "/portal/assets/chunk-IB3OMPMT.js",
        "11247d28c5c2fb3d976002c2b55fecb6ba19fd88153e11d2c7af5832fd6ff331",
        577,
        "text/javascript; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "assets",
            "portal-2EQEIWEK.css",
        ),
        "/portal/assets/portal-2EQEIWEK.css",
        "570b77a79a06b217fb54ef89f96f3d91ea27ec2f9ec4d0b7c4ea1f7285aa5eb9",
        15736,
        "text/css; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "assets",
            "portal-SAWJ66NT.js",
        ),
        "/portal/assets/portal-SAWJ66NT.js",
        "5f1d1d50bd0c477d9e6e7252579fd44b8346b946c944f249472d126f5cf0a7fb",
        308522,
        "text/javascript; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "fonts",
            (
                "ibm-plex-sans-arabic-400-6f611412270a132bbac838da9259d4c68569b4175f3"
                "b3b8fa3fa36a30b56dab9.ttf"
            ),
        ),
        (
            "/portal/fonts/ibm-plex-sans-arabic-400-6f611412270a132bbac838da9259d"
            "4c68569b4175f3b3b8fa3fa36a30b56dab9.ttf"
        ),
        "6f611412270a132bbac838da9259d4c68569b4175f3b3b8fa3fa36a30b56dab9",
        235924,
        "font/ttf",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "fonts",
            (
                "ibm-plex-sans-arabic-500-b8363ab9f733dfa4f8e96b8b2102c24b5cf4110fb96"
                "d1d3d9a9412f6fb49cf74.ttf"
            ),
        ),
        (
            "/portal/fonts/ibm-plex-sans-arabic-500-b8363ab9f733dfa4f8e96b8b2102c"
            "24b5cf4110fb96d1d3d9a9412f6fb49cf74.ttf"
        ),
        "b8363ab9f733dfa4f8e96b8b2102c24b5cf4110fb96d1d3d9a9412f6fb49cf74",
        242100,
        "font/ttf",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "fonts",
            (
                "ibm-plex-sans-arabic-600-597bd5502e5997be4414e4c9c88834b30ff3784250c"
                "84f20bce2b20e53ebd467.ttf"
            ),
        ),
        (
            "/portal/fonts/ibm-plex-sans-arabic-600-597bd5502e5997be4414e4c9c8883"
            "4b30ff3784250c84f20bce2b20e53ebd467.ttf"
        ),
        "597bd5502e5997be4414e4c9c88834b30ff3784250c84f20bce2b20e53ebd467",
        244616,
        "font/ttf",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "fonts",
            (
                "ibm-plex-sans-arabic-700-691e0c891a38637ae6bbdb69700f8042cb0724a137b"
                "ee615068ffdb92244f61f.ttf"
            ),
        ),
        (
            "/portal/fonts/ibm-plex-sans-arabic-700-691e0c891a38637ae6bbdb69700f8"
            "042cb0724a137bee615068ffdb92244f61f.ttf"
        ),
        "691e0c891a38637ae6bbdb69700f8042cb0724a137bee615068ffdb92244f61f",
        246992,
        "font/ttf",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        (
            "fonts",
            (
                "noto-naskh-arabic-400-700-67b5a525a661b607971fbd3f96a81b89d3a768e745"
                "34fca84f18ac97e6fab72f.ttf"
            ),
        ),
        (
            "/portal/fonts/noto-naskh-arabic-400-700-67b5a525a661b607971fbd3f96a8"
            "1b89d3a768e74534fca84f18ac97e6fab72f.ttf"
        ),
        "67b5a525a661b607971fbd3f96a81b89d3a768e74534fca84f18ac97e6fab72f",
        307592,
        "font/ttf",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        ("index.html",),
        "/portal/",
        "517c11dd0abc680a637c0b42c620b540e6befda9e36d9f652ffd5230fd5e5701",
        687,
        "text/html; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "csstype.txt",
        ),
        "/portal/licenses/csstype.txt",
        "11d55bd4541c75ee7879547ac49089c489163dae49551389713c3d026cab383e",
        1062,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "esbuild.txt",
        ),
        "/portal/licenses/esbuild.txt",
        "b40ec5baec7bb34fa5b1c09521fa3cd52d5fad7adafed74932a2010d3612a681",
        1069,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "fancy-canvas.txt",
        ),
        "/portal/licenses/fancy-canvas.txt",
        "52d2ba0c8f8f4532bd524358d679693ff3dd9e40c56fe0c0c63061ed0733aa18",
        1060,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "ibm-plex-sans-arabic.OFL.txt",
        ),
        "/portal/licenses/ibm-plex-sans-arabic.OFL.txt",
        "7e6b2818edbd8f6a01ae80641cc8f16a51080d08fb4e532be3a0b6f74adb07da",
        4456,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "lightweight-charts.NOTICE",
        ),
        "/portal/licenses/lightweight-charts.NOTICE",
        "f76c6afab94884448f0426e30d6e9d555ca7247894cd3484e477d2f87513036e",
        101,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "lightweight-charts.txt",
        ),
        "/portal/licenses/lightweight-charts.txt",
        "70c9d5382506dd184465425c08a99ad9bd6d9ac1313c252968ba0b585e5ef823",
        11347,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "noto-naskh-arabic.OFL.txt",
        ),
        "/portal/licenses/noto-naskh-arabic.OFL.txt",
        "a7a5a25eb188bf1cd96982030d53e23c33485c69b1044a562254226857ee13af",
        4382,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "react-dom.txt",
        ),
        "/portal/licenses/react-dom.txt",
        "da6d3703ed11cbe42bd212c725957c98da23cbff1998c05fa4b3d976d1a58e93",
        1088,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "react.txt",
        ),
        "/portal/licenses/react.txt",
        "da6d3703ed11cbe42bd212c725957c98da23cbff1998c05fa4b3d976d1a58e93",
        1088,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "scheduler.txt",
        ),
        "/portal/licenses/scheduler.txt",
        "da6d3703ed11cbe42bd212c725957c98da23cbff1998c05fa4b3d976d1a58e93",
        1088,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "tslib.txt",
        ),
        "/portal/licenses/tslib.txt",
        "210b19e543130388c68654b7497e967119ce17145f66ab7d85688fbd70f08751",
        655,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "types-react-dom.txt",
        ),
        "/portal/licenses/types-react-dom.txt",
        "c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383",
        1141,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "types-react.txt",
        ),
        "/portal/licenses/types-react.txt",
        "c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383",
        1141,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "typescript.NOTICE",
        ),
        "/portal/licenses/typescript.NOTICE",
        "f5c708b59114507b8b27b48181b6883d106bbca0c1634bbee45b5e344237b66b",
        48860,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        (
            "licenses",
            "typescript.txt",
        ),
        "/portal/licenses/typescript.txt",
        "a7d00bfd54525bc694b6e32f64c7ebcf5e6b7ae3657be5cc12767bce74654a47",
        9197,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        ("THIRD-PARTY-NOTICES.txt",),
        "/portal/THIRD-PARTY-NOTICES.txt",
        "5b04f6d7e5659afbe08984358897dfd59d6e3407218dc5f90ebad715183153ec",
        2685,
        "text/plain; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        ("assets.manifest.json",),
        "/portal/assets.manifest.json",
        "56460b7c05e8de680e403bc380a0b77574bce9696b20552da17131bc5a408b67",
        32551,
        "application/json",
        ResponseKind.SHELL,
    ),
)
PORTAL_ROUTES: Final = frozenset(spec.route for spec in _SPECS)


class PortalBundle:
    """Verify this installed release once, then select its closed immutable bytes."""

    __slots__ = ("_entries",)

    def __init__(self) -> None:
        try:
            self._entries = _load(_SPECS, packaged_parts=_PACKAGED_PARTS)
        except OSError as primary:
            raise PortalAssetsHeldError from primary

    def select(self, path: str) -> PortalAsset | None:
        if type(path) is not str:
            raise PortalAssetsHeldError
        return next((asset for asset in self._entries if asset.path == path), None)
