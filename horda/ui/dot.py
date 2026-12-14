"""The coloured dot that says to which VM something belongs."""

import math
from collections.abc import Callable
from functools import cache

from gi.repository import Gdk, GLib

SIZE = 64
"""Pixels across. GTK shrinks it to the size of an icon, which is enough for a screen that has four
pixels for one."""
RADIUS = SIZE * 3 / 8
"""Not to the edge: an icon has a margin, and a dot as big as an icon looks bigger than one."""
NO_COLOUR = bytes.fromhex("8a8a8a")
"""A grey that shows on the light background and on the dark one."""


@cache
def dot(colour: str) -> Gdk.Texture:
    """A disc of `#rrggbb`. A GIcon too, so it can be a tab's icon."""
    return _draw(bytes.fromhex(colour.removeprefix("#")), lambda distance: RADIUS - distance)


@cache
def ring() -> Gdk.Texture:
    """Where a dot would be, for a VM without a colour."""
    width = SIZE / 12
    return _draw(NO_COLOUR, lambda distance: width / 2 - abs(RADIUS - width / 2 - distance))


def _draw(rgb: bytes, inside: Callable[[float], float]) -> Gdk.Texture:
    """`inside` says how far a pixel's middle is inside the shape, from its distance to the
    middle: a pixel half in it is half covered."""
    pixels = bytearray()
    for y in range(SIZE):
        for x in range(SIZE):
            distance = math.hypot(x + 0.5 - SIZE / 2, y + 0.5 - SIZE / 2)
            covered = min(max(inside(distance) + 0.5, 0.0), 1.0)
            pixels += rgb + bytes([round(covered * 255)])
    image = GLib.Bytes.new(bytes(pixels))
    return Gdk.MemoryTexture.new(SIZE, SIZE, Gdk.MemoryFormat.R8G8B8A8, image, SIZE * 4)
