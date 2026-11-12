"""Proposed variant-only oracle core, not a builder or acceptance receipt.

Inputs must come from original scan_image_archive + read_base after same-file
custody and fixed parent archive/manifest checks. These pure comparisons neither
parse archives nor establish that provenance. Original parent CMD oracle stays.
"""
from __future__ import annotations

from typing import cast

PARENT_MANIFEST = "sha256:64914377bd71727b8593c6aa3ee42f81e2477600fdae20064e45ef163e94fbd4"
PARENT_CONFIG = "sha256:8f5f7f7fc2aaea45ecad67b0c07cf071ea19d31a97b96cf80e17b548fe6ee521"
PARENT_TAR_SHA256 = "9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c"
PARENT_TAR_BYTES = 168741376
LAYER_COUNT = 31
RECIPE = b"FROM si9b-parent\nHEALTHCHECK NONE\n"
PARENT_HEALTHCHECK = {
    "Test": ["CMD", "/usr/local/bin/trader-vps-health"],
    "Interval": 10_000_000_000,
    "Timeout": 5_000_000_000,
    "Retries": 3,
}
NONE_HEALTHCHECK = {"Test": ["NONE"]}
HISTORY_CREATED_BY = (
    "HEALTHCHECK {Test:[NONE] Interval:0s Timeout:0s "
    "StartPeriod:0s StartInterval:0s Retries:0}"
)


class VariantError(ValueError):
    """The derivative has not preserved the qualified parent."""


def _object(value: object, code: str) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise VariantError(code)
    return cast("dict[str, object]", value)


def require_recipe(raw: bytes) -> None:
    if raw != RECIPE:
        raise VariantError("EXACT_TWO_LINE_RECIPE_REQUIRED")


def require_parent_for_metadata_build(parent: object) -> None:
    """Call after the fixed parent graph is verified and before any build invocation."""
    image = _object(parent, "PARENT_CONFIG_OBJECT_REQUIRED")
    runtime = _object(image.get("config"), "PARENT_RUNTIME_CONFIG_REQUIRED")
    if (image.get("os"), image.get("architecture")) != ("linux", "arm64"):
        raise VariantError("ORIGINAL_ARM64_PARENT_REQUIRED")
    if runtime.get("Healthcheck") != PARENT_HEALTHCHECK:
        raise VariantError("ORIGINAL_PARENT_CMD_HEALTHCHECK_REQUIRED")
    if runtime.get("OnBuild") not in (None, []):
        raise VariantError("INHERITED_BUILD_ACTION_REFUSED")


def require_variant_config(parent: object, child: object) -> None:
    """Compare already descriptor-verified configs without printing their fields."""
    require_parent_for_metadata_build(parent)
    before = _object(parent, "PARENT_CONFIG_OBJECT_REQUIRED")
    after = _object(child, "CHILD_CONFIG_OBJECT_REQUIRED")
    if (before.get("os"), before.get("architecture")) != ("linux", "arm64"):
        raise VariantError("ORIGINAL_ARM64_PARENT_REQUIRED")
    parent_config = _object(before.get("config"), "PARENT_RUNTIME_CONFIG_REQUIRED")
    child_config = _object(after.get("config"), "CHILD_RUNTIME_CONFIG_REQUIRED")
    if parent_config.get("Healthcheck") != PARENT_HEALTHCHECK:
        raise VariantError("ORIGINAL_PARENT_CMD_HEALTHCHECK_REQUIRED")
    if child_config.get("Healthcheck") != NONE_HEALTHCHECK:
        raise VariantError("DERIVATIVE_NONE_HEALTHCHECK_REQUIRED")
    if {k: v for k, v in parent_config.items() if k != "Healthcheck"} != {
        k: v for k, v in child_config.items() if k != "Healthcheck"
    }:
        raise VariantError("ORIGINAL_RUNTIME_CONFIG_DRIFT")
    parent_root = _object(before.get("rootfs"), "PARENT_ROOTFS_REQUIRED")
    child_root = _object(after.get("rootfs"), "CHILD_ROOTFS_REQUIRED")
    original_diff_ids = parent_root.get("diff_ids")
    if (
        parent_root != child_root
        or type(original_diff_ids) is not list
        or len(original_diff_ids) != LAYER_COUNT
    ):
        raise VariantError("ORIGINAL_ORDERED_31_DIFF_IDS_REQUIRED")
    if {k: v for k, v in before.items() if k not in {"config", "created", "history"}} != {
        k: v for k, v in after.items() if k not in {"config", "created", "history"}
    }:
        raise VariantError("UNEXPECTED_IMAGE_CONFIG_FIELD_DRIFT")
    old_history, new_history = before.get("history"), after.get("history")
    if (
        type(old_history) is not list
        or type(new_history) is not list
        or len(new_history) != len(old_history) + 1
        or new_history[:-1] != old_history
    ):
        raise VariantError("ORIGINAL_HISTORY_PREFIX_REQUIRED")
    tail = _object(new_history[-1], "DERIVATIVE_HISTORY_REQUIRED")
    if (
        tail.get("empty_layer") is not True
        or tail.get("created_by") != HISTORY_CREATED_BY
        or tail.get("comment") != "buildkit.dockerfile.v0"
        or set(tail) - {"created", "created_by", "comment", "empty_layer"}
    ):
        raise VariantError("ONE_METADATA_ONLY_HEALTHCHECK_HISTORY_REQUIRED")


def require_variant_layers(parent_manifest: object, child_manifest: object) -> None:
    """Additional strict equality; original readers still hash every compressed/decoded byte."""
    parent = _object(parent_manifest, "PARENT_MANIFEST_REQUIRED")
    child = _object(child_manifest, "CHILD_MANIFEST_REQUIRED")
    layers = parent.get("layers")
    if type(layers) is not list or len(layers) != LAYER_COUNT or child.get("layers") != layers:
        raise VariantError("ORIGINAL_ORDERED_COMPRESSED_LAYER_DESCRIPTORS_REQUIRED")
