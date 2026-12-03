"""Canonical LE2 numeric-parameter direction; no adaptation authority."""

from enum import StrEnum


class Direction(StrEnum):
    TIGHTEN = "TIGHTEN"
    LOOSEN = "LOOSEN"
    NEUTRAL = "NEUTRAL"
    MIXED = "MIXED"
