"""A font of the block characters alone, U+2580 to U+259F but the three shades, each as big as a
terminal's cell: a text font's own don't fill it, and what is built of them has lines through it.
See D_block_font."""

import struct
from collections.abc import Iterable
from dataclasses import dataclass

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFontDatabase

UNITS = 64
"""Of the font's, in a pixel."""

UNDERLINE = 4
"""How far below the baseline the underline is, as a part of the font's size, 1/4: qtermwidget draws
that of a web address where its first font has it, this one, and Horda a path's (R_qtermwidget).
At 8 to 16 points it is clear of the letters and within the cell."""

_Box = tuple[int, int, int, int]
"""Left, top, right and bottom, in eighths of the cell, from its top left corner."""

_UPPER_LEFT, _UPPER_RIGHT = (0, 0, 4, 4), (4, 0, 8, 4)
_LOWER_LEFT, _LOWER_RIGHT = (0, 4, 4, 8), (4, 4, 8, 8)
_UPPER, _LOWER, _LEFT, _RIGHT = (0, 0, 8, 4), (0, 4, 8, 8), (0, 0, 4, 8), (4, 0, 8, 8)

BLOCKS: dict[int, tuple[_Box, ...]] = {
    0x2580: (_UPPER,),
    **{0x2580 + eighths: ((0, 8 - eighths, 8, 8),) for eighths in range(1, 9)},
    **{0x2590 - eighths: ((0, 0, eighths, 8),) for eighths in range(7, 0, -1)},
    0x2590: (_RIGHT,),
    0x2594: ((0, 0, 8, 1),),
    0x2595: ((7, 0, 8, 8),),
    0x2596: (_LOWER_LEFT,),
    0x2597: (_LOWER_RIGHT,),
    0x2598: (_UPPER_LEFT,),
    0x2599: (_LEFT, _LOWER),
    0x259A: (_UPPER_LEFT, _LOWER_RIGHT),
    0x259B: (_LEFT, _UPPER),
    0x259C: (_UPPER, _RIGHT),
    0x259D: (_UPPER_RIGHT,),
    0x259E: (_UPPER_RIGHT, _LOWER_LEFT),
    0x259F: (_RIGHT, _LOWER),
}
"""What each character fills, in the order of their numbers."""


@dataclass(frozen=True)
class Cell:
    """A terminal's cell, in pixels, for a text font of `size`: the text's baseline is `ascent`
    below its top, and the text font moves on by `advance`, before any letter spacing."""

    width: int
    height: int
    ascent: int
    size: int
    advance: float
    overlap: float
    """How far a block goes past each edge of the cell that it touches: where the display's pixels
    don't end with the cell, and where they are smoothed, an edge is soft, and the next block's has
    to cover it."""


_families: dict[Cell, str | None] = {}


def family(cell: Cell) -> str | None:
    """The family of the font for this cell, made at the first call; None if Qt doesn't take it."""
    if cell not in _families:
        name = f"Horda Blocks {len(_families) + 1}"
        faces = [
            QFontDatabase.addApplicationFontFromData(QByteArray(_font(name, cell, bold)))
            for bold in (False, True)
        ]
        _families[cell] = None if -1 in faces else name
    return _families[cell]


def _font(name: str, cell: Cell, bold: bool) -> bytes:
    """A TrueType font. Bold has the same blocks: Qt takes the weight of the letters too, which come
    from the text font after it, from the face that it finds here."""
    glyphs = [b"", *(_glyph(boxes, cell) for boxes in BLOCKS.values())]
    offsets = [0]
    for glyph in glyphs:
        offsets.append(offsets[-1] + len(glyph))
    count, em = len(glyphs), cell.size * UNITS
    advance, over = round(cell.advance * UNITS), round(cell.overlap * UNITS)
    ascent, descent = cell.ascent * UNITS, (cell.height - cell.ascent) * UNITS
    right, top, bottom = cell.width * UNITS + over, ascent + over, -descent - over
    style = "Bold" if bold else "Regular"
    first, last = min(BLOCKS), max(BLOCKS)
    return _tables(
        {
            b"OS/2": struct.pack(
                ">HhHHH10hh10B4I4s3H3h2H2I2h3H",
                *(4, advance, 700 if bold else 400, 5, 0),
                *(em // 2, em // 2, 0, em // 8, em // 2, em // 2, 0, em // 2, em // 20, em // 4),
                *(0, 2, 0, 5, 9, 0, 0, 0, 0, 0, 0),
                *(1, 1 << 12, 0, 0, b"HRDA"),  # Latin and the block elements
                *(0x20 if bold else 0x40, first, last),
                *(ascent, -descent, 0, top, -bottom, 1, 0, em // 2, em // 2, 0, 32, 1),
            ),
            b"cmap": _cmap(),
            b"glyf": b"".join(glyphs),
            b"head": struct.pack(
                ">4I2H2Q4h2H3h",
                *(0x10000, 0x10000, 0, 0x5F0F3CF5, 3, em, 0, 0),
                *(-over, bottom, right, top, int(bold), 6, 2, 1, 0),
            ),
            b"hhea": struct.pack(
                ">I3hH11hH",
                *(0x10000, ascent, -descent, 0, advance, -over, advance - right, right),
                *(1, 0, 0, 0, 0, 0, 0, 0, count),
            ),
            b"hmtx": struct.pack(">Hh", advance, 0)
            + b"".join(struct.pack(">Hh", advance, *_left(glyph)) for glyph in glyphs[1:]),
            b"loca": struct.pack(f">{count + 1}I", *offsets),
            b"maxp": struct.pack(">I14H", 0x10000, count, 8, 2, 0, 0, 1, *[0] * 8),
            b"name": _names({1: name, 2: style, 4: f"{name} {style}", 6: f"{name}-{style}"}),
            b"post": struct.pack(">2I2h5I", 0x30000, 0, -em // UNDERLINE, em // 20, 1, 0, 0, 0, 0),
        }
    )


def _glyph(boxes: Iterable[_Box], cell: Cell) -> bytes:
    """The boxes as a glyph's contours, each clockwise, so that where two overlap is filled too."""
    points: list[tuple[int, int]] = []
    for left, top, right, bottom in boxes:
        x0 = left * cell.width / 8 - (cell.overlap if left == 0 else 0)
        x1 = right * cell.width / 8 + (cell.overlap if right == 8 else 0)
        y0 = cell.ascent - bottom * cell.height / 8 - (cell.overlap if bottom == 8 else 0)
        y1 = cell.ascent - top * cell.height / 8 + (cell.overlap if top == 0 else 0)
        x0, x1, y0, y1 = (round(at * UNITS) for at in (x0, x1, y0, y1))
        points += [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
    xs, ys = zip(*points, strict=True)
    ends = range(3, len(points), 4)
    data = struct.pack(">5h", len(ends), min(xs), min(ys), max(xs), max(ys))
    data += struct.pack(f">{len(ends)}HH", *ends, 0)
    data += b"\1" * len(points)  # each on its contour
    for places in (xs, ys):
        moves = (to - at for at, to in zip((0, *places), places, strict=False))
        data += struct.pack(f">{len(points)}h", *moves)
    return _padded(data)


def _left(glyph: bytes) -> tuple[int]:
    """The glyph's left edge."""
    (left,) = struct.unpack_from(">h", glyph, 2)
    return (left,)


def _cmap() -> bytes:
    """Which glyph each character has, in runs of characters that follow each other."""
    runs: list[list[int]] = []
    for glyph, char in enumerate(BLOCKS, start=1):
        if runs and runs[-1][1] == char - 1:
            runs[-1][1] = char
        else:
            runs.append([char, char, glyph - char & 0xFFFF])
    runs.append([0xFFFF, 0xFFFF, 1])
    starts, ends, deltas = zip(*runs, strict=True)
    count = len(runs)
    power = 1 << count.bit_length() - 1
    runs_of = f"{count}H"
    data = struct.pack(
        f">4H{runs_of}H{runs_of}{runs_of}{runs_of}",
        *(2 * count, 2 * power, count.bit_length() - 1, 2 * (count - power)),
        *(*ends, 0, *starts, *deltas, *[0] * count),
    )
    return struct.pack(">4HI3H", 0, 1, 3, 1, 12, 4, len(data) + 6, 0) + data


def _names(names: dict[int, str]) -> bytes:
    records = texts = b""
    for number, name in names.items():
        text = name.encode("utf-16-be")
        records += struct.pack(">6H", 3, 1, 0x409, number, len(text), len(texts))
        texts += text
    return struct.pack(">3H", 0, len(names), 6 + len(records)) + records + texts


def _tables(tables: dict[bytes, bytes]) -> bytes:
    count = len(tables)
    power = 1 << count.bit_length() - 1
    index = struct.pack(
        ">I4H", 0x10000, count, 16 * power, count.bit_length() - 1, 16 * (count - power)
    )
    at, body = len(index) + 16 * count, b""
    for tag, table in tables.items():
        padded = _padded(table)
        checksum = sum(struct.unpack(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF
        index += struct.pack(">4s3I", tag, checksum, at + len(body), len(table))
        body += padded
    return index + body


def _padded(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % 4)
