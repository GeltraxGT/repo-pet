"""Original pixel art for Pip, the commit sprite.

Every stage is drawn by hand as a string pixel map on a shared 25x24
canvas (odd width, so Pip has a true centre column).  Each character is
a palette key; ``.`` is transparent and is deliberately absent from
:data:`PALETTE`.

The evolution, at a glance: a speckled egg with a sprout in a nest, a
hatchling still wearing its shell as a hat, a juvenile with pointy ears
and a leaf-tipped tail, an adult with gold horns and wings, a sage
elder with spectacles, a silver beard, a robe and a staff, and a
violet legendary with a crown, great feathered wings and a star tail.

Moods are applied in code, not baked into the maps:

* eyes and mouth are stamped per mood at per-stage anchors
  (thriving = happy ``^ ^`` eyes + open smile, content = round eyes +
  small smile, hungry = droopy eyelids + frown, sleeping = closed
  eyes + tiny ``o`` mouth);
* an overlay symbol is stamped in the corner the art keeps clear
  (heart + sparkles when thriving, a sweat drop when hungry, ``Zzz``
  when sleeping).

:func:`sprite_for` returns the merged rows.  :func:`sprite_layers`
returns ``(base_rows, overlay_rows)`` so the SVG renderer can animate
the overlay (and blink the ``E`` eye pixels) separately.
"""

from __future__ import annotations

STAGES = ("egg", "hatchling", "juvenile", "adult", "elder", "legendary")
MOODS = ("thriving", "content", "hungry", "sleeping")

WIDTH = 25
HEIGHT = 24

# char -> hex colour.  '.' (transparent) is intentionally missing.
PALETTE = {
    "K": "#24313a",  # outline
    "E": "#24313a",  # eye (same ink; separate key so render can blink it)
    "B": "#43c6a5",  # Pip teal
    "D": "#2a9d84",  # teal shade (wings, ears, tail)
    "L": "#a7ecd7",  # mint highlight / sprout leaf
    "M": "#7fb8a4",  # elder sage
    "C": "#fff1cf",  # cream (shell, belly)
    "P": "#ffa3b8",  # cheek blush / inner ear
    "W": "#ffffff",  # eye sparkle, fang
    "Y": "#ffca4f",  # gold (horns, crown, sparkles)
    "O": "#ff8a3d",  # amber feet
    "R": "#ff5c74",  # heart / gem red
    "H": "#e56b7f",  # tongue
    "S": "#57b6ff",  # sweat drop blue
    "Z": "#7d9bff",  # Zzz periwinkle
    "V": "#8f7bf3",  # legendary violet / elder robe
    "U": "#6a54c9",  # deep violet shade (legendary wings)
    "Q": "#c9bcff",  # pale lavender (feathers, belly, beard strands)
    "G": "#d7e0e8",  # elder silver (beard, brows)
    "N": "#a9714b",  # nest / staff brown
    "T": "#7c4f30",  # twig dark brown
}

# ---------------------------------------------------------------------------
# Base pixel maps (25 wide x 24 tall).  Faces are left blank where the
# mood stamps land; anchors are declared in _FACES below.
# ---------------------------------------------------------------------------

_EGG = [
    ".........................",
    "......LL.........LL......",
    ".....LDDL.......LDDL.....",
    "......LLDDD.D.DDDLL......",
    "........LLL.D.LLL........",
    "............D............",
    "..........KKKKK..........",
    "........KKCCCCCKK........",
    ".......KCCBBCCCCCK.......",
    "......KCCCCCCCCBBCK......",
    ".....KCCCCCCCCCCCCCK.....",
    ".....KCCCCCCCCCCCCCK.....",
    "....KCCCCCCCCCCCCCCCK....",
    "....KCPCCCCCCCCCCCPCK....",
    ".....KCCCCCCCCCCCCCK.....",
    ".....KCCBBCCCCCCCCCK.....",
    "......KCCCCCCCCBBCK......",
    ".......KCCCCCCCCCK.......",
    ".........KKCCCKK.........",
    "....KNNNTTTTNNNTTTNNK....",
    ".....NNTTTNNNTTTNNNT.....",
    ".......NNNTTTNNNTT.......",
    ".........NNNNNNN.........",
    ".........................",
]

_HATCHLING = [
    ".........................",
    ".........................",
    ".........KKKKKKK.........",
    ".......KKCCCCCCCKK.......",
    "......KCCCCCKCCCCCK......",
    "......KCCBBCKCCCCCK......",
    "......KCCCCCKCCCCCK......",
    "......KK..KK.KK..KK......",
    "........KLLLLLLLK........",
    "......KLLLLLLLLLLLK......",
    ".....KLLLLLLLLLLLLLK.....",
    ".....KLLLLLLLLLLLLLK.....",
    "...DDKLLLLLLLLLLLLLKDD...",
    "...DDKPLLLLLLLLLLLPKDD...",
    "....DKLLLLLLLLLLLLLKD....",
    ".....KLLLCCCCCCCLLLK.....",
    "......KLLCCCCCCCLLK......",
    "......KLLLCCCCCLLLK......",
    ".......KLLLLLLLLLK.......",
    ".........KKLLLKK.........",
    ".........OO...OO.........",
    "........OOOO.OOOO........",
    ".........................",
    ".........................",
]

_JUVENILE = [
    ".........................",
    ".........................",
    "......KK.........KK......",
    ".....KBBK.......KBBK.....",
    ".....KBPBK.....KBPBK.....",
    ".....KBBBK.YYY.KBBBK.....",
    "......KKBBBBBBBBBKK......",
    ".....KBBBBBBBBBBBBBK.....",
    ".....KBBBBBBBBBBBBBK.....",
    ".....KBBBBBBBBBBBBBK.....",
    ".....KBBBBBBBBBBBBBK.....",
    ".....KBBBBBBBBBBBBBK.....",
    "....DKPBBBBBBBBBBPKD.....",
    "......KBBBBBBBBBBBK......",
    ".......KBBBBBBBBBK.DD....",
    ".......KBBCCCCCBBK..DDL..",
    "......DKBCCCCCCCBKD.LDL..",
    ".......KBCCCCCCCBKDD.....",
    "........KBCCCCCBK........",
    "........KBBBBBBBK........",
    ".........KKBBBKK.........",
    ".........OO...OO.........",
    "........OOOO.OOOO........",
    ".........................",
]

_ADULT = [
    ".........................",
    "....YY.............YY....",
    "...KYYYK.........KYYYK...",
    "....KYYYK.......KYYYK....",
    ".....KYYYK.....KYYYK.....",
    "......KKKKKKKKKKKKK......",
    "......KBBBBBBBBBBBK......",
    "...DDKBBBBBBBBBBBBBKDD...",
    "..DLDKBBBBBBBBBBBBBKDLD..",
    ".DD.DKBBBBBBBBBBBBBKD.DD.",
    "..DDDKBBBBBBBBBBBBBKDDD..",
    "..DD.KBBBBBBBBBBBBBK.DD..",
    "...D.KPBBBBBBBBBBBPKD....",
    "......KBBBBBBBBBBBK......",
    ".......KBBBBBBBBBK.......",
    "......DKBBCYYYCBBKD......",
    "......DKBCCRRRCCBKD......",
    ".......KBBCCYCCBBK.......",
    "......DDKBCCCCCBK........",
    "....LLDKBBBBBBBK.........",
    ".....L...KKBBBKK.........",
    ".........OO...OO.........",
    "........OOOO.OOOO........",
    ".........................",
]

_ELDER = [
    ".........................",
    ".........................",
    ".........................",
    ".........................",
    "........KKMMMMMKK....YY..",
    "......KMMMMMMMMMMMK..YRY.",
    ".....KMMMMMMMMMMMMMK.YYY.",
    "...DDKMGGGGMMMGGGGMKD.N..",
    "...DDKMKKKKKMKKKKKMKD.N..",
    "...DDKMKMMMKMKMMMKMKD.N..",
    "...DDKMKMMMKKKMMMKMKD.N..",
    "...DDKMKMMMKMKMMMKMKD.N..",
    "....DKMKKKKKMKKKKKMKD.N..",
    "......KGGGGGGGGGGGK...N..",
    "......KGGQGGGGGQGGK...N..",
    ".......KGGGGGGGGGK....N..",
    ".....KVVVVGGGGGVVVVK..N..",
    ".....KVVVVVGGGVVVVVK..N..",
    ".....KYYYYYYYYYYYYYK..N..",
    ".....KVVVVVVVVVVVVVK..N..",
    "......KVVVVVVVVVVVK...N..",
    ".......KKVVVVVVVVVKK..N..",
    ".........OO...OO.....N...",
    "........OOOO.OOOO........",
]

_LEGENDARY = [
    ".........................",
    ".........Y.Y.Y.Y.........",
    ".........YYYYYYY.........",
    ".........YYRRRYY.........",
    ".........YYYYYYY.........",
    "..UU....KKKKKKKKK....UU..",
    ".UUUUUUKVVVVVVVVVKUUUUUU.",
    "KVVUUUUKVVVVVVVVVKUUUUVVK",
    "KQQVVUUKVVVVVVVVVKUUVVQQK",
    "KQQVVU.KVVVVVVVVVK.UVVQQK",
    "KQVVUU.KVVVVVVVVVK.UUVVQK",
    ".KUUUU.KVVVVVVVVVK.UUUUK.",
    "..KUUU.KPVVVVVVVPK.UUK...",
    "...UU..KVVVVVVVVVK..UU...",
    "........KVQQQQQVK........",
    ".......UKVQYYYQVKU.......",
    ".......UKVQYRYQVKU.......",
    "........KVQQYQQVK........",
    "........KVVVVVVVKUUU.....",
    ".........KKVVVKK....Y....",
    ".........OO...OO...YYY...",
    "........OOOO.OOOO...Y....",
    ".........................",
    ".........................",
]

_BASE = {
    "egg": _EGG,
    "hatchling": _HATCHLING,
    "juvenile": _JUVENILE,
    "adult": _ADULT,
    "elder": _ELDER,
    "legendary": _LEGENDARY,
}

# Face anchors per stage:
#   ((left_eye_x, right_eye_x, eye_y), mouth or None)
# Eye x is the left edge of the 2-wide content eye; 3-wide mood eyes
# are stamped one column further left so the visual centre holds.
# Mouth is (centre_x, y); the elder's mouth hides under the beard.
_FACES = {
    "egg": ((8, 15, 11), (12, 14)),
    "hatchling": ((8, 15, 11), (12, 13)),
    "juvenile": ((8, 15, 10), (12, 12)),
    "adult": ((8, 15, 10), (12, 12)),
    "elder": ((8, 15, 10), None),
    "legendary": ((9, 14, 10), (12, 12)),
}

# Sweat-drop anchor (top-left) per stage: beside the forehead.  The
# elder sweats on the side away from the staff.
_SWEAT = {
    "egg": (20, 7),
    "hatchling": (20, 8),
    "juvenile": (20, 6),
    "adult": (20, 6),
    "elder": (1, 5),
    "legendary": (18, 5),
}

# Eye stamps: (dx, [(dy, pattern), ...]) relative to the eye anchor.
_EYES = {
    # Round eyes with a sparkle (2 wide).
    "content": (0, [(-1, "WE"), (0, "EE"), (1, "EE")]),
    # Happy closed arcs: ^ ^  (3 wide)
    "thriving": (-1, [(-1, ".E."), (0, "E.E")]),
    # Droopy eyelid over a small pupil (3 wide).
    "hungry": (-1, [(-1, "EEE"), (0, ".E.")]),
    # Peacefully closed (3 wide).
    "sleeping": (-1, [(0, "EEE")]),
}

# Mouth stamps: [(dy, pattern), ...], pattern centred on the anchor x.
_MOUTHS = {
    "content": [(0, "K...K"), (1, ".KKK.")],
    "thriving": [(0, "KKKKK"), (1, "KHHHK"), (2, ".KKK.")],
    "hungry": [(0, ".KKK."), (1, "K...K")],
    "sleeping": [(0, ".K."), (1, "K.K"), (2, ".K.")],
}

# Overlay symbols.  The art keeps the top corners clear for these.
_HEART = [
    "RR.RR",
    "RWRRR",
    ".RRR.",
    "..R..",
]
_SPARKLE = [
    ".Y.",
    "YYY",
    ".Y.",
]
_SPARKLE_SMALL = [
    ".Y.",
    "Y.Y",
    ".Y.",
]
_SWEAT_DROP = [
    ".S.",
    "SSS",
    "SWS",
    ".S.",
]
# Small Z low-left, big Z top-right: drifting up and away.
_ZZZ = [
    "....ZZZZZ",
    ".......Z.",
    "......Z..",
    ".....Z...",
    "....ZZZZZ",
    ".........",
    "ZZZ......",
    ".Z.......",
    "ZZZ......",
]


def _blank():
    return [["."] * WIDTH for _ in range(HEIGHT)]


def _stamp(grid, pattern_rows, x, y):
    """Stamp pattern rows with top-left at (x, y); '.' is transparent."""
    for dy, row in enumerate(pattern_rows):
        for dx, ch in enumerate(row):
            if ch == ".":
                continue
            gx, gy = x + dx, y + dy
            if 0 <= gx < WIDTH and 0 <= gy < HEIGHT:
                grid[gy][gx] = ch


def _check(stage, mood):
    if stage not in _BASE:
        raise ValueError(
            "unknown stage %r (expected one of %s)" % (stage, ", ".join(STAGES))
        )
    if mood not in MOODS:
        raise ValueError(
            "unknown mood %r (expected one of %s)" % (mood, ", ".join(MOODS))
        )


def sprite_layers(stage, mood):
    """Return ``(base_rows, overlay_rows)`` for a stage/mood pair.

    Both are lists of :data:`HEIGHT` strings of length :data:`WIDTH`.
    The overlay holds only the mood symbol (heart/sparkles, sweat drop
    or Zzz) so a renderer can animate it independently; eyes and mouth
    are part of the base layer.
    """
    _check(stage, mood)
    grid = _blank()
    for y, row in enumerate(_BASE[stage]):
        for x, ch in enumerate(row[:WIDTH]):
            grid[y][x] = ch

    (left_x, right_x, eye_y), mouth = _FACES[stage]
    dx, eye_rows = _EYES[mood]
    for eye_x in (left_x, right_x):
        for dy, pattern in eye_rows:
            _stamp(grid, [pattern], eye_x + dx, eye_y + dy)
    if mouth is not None:
        mx, my = mouth
        for dy, pattern in _MOUTHS[mood]:
            _stamp(grid, [pattern], mx - len(pattern) // 2, my + dy)
    # Little fangs for the juvenile and adult, under the smile corners.
    if stage in ("juvenile", "adult") and mood in ("content", "thriving"):
        grid[13][10] = "W"
        grid[13][14] = "W"

    overlay = _blank()
    if mood == "thriving":
        _stamp(overlay, _HEART, 19, 0)
        _stamp(overlay, _SPARKLE, 1, 1)
        _stamp(overlay, _SPARKLE_SMALL, 2, 5)
    elif mood == "hungry":
        sx, sy = _SWEAT[stage]
        _stamp(overlay, _SWEAT_DROP, sx, sy)
    elif mood == "sleeping":
        _stamp(overlay, _ZZZ, 15, 0)

    return (
        ["".join(row) for row in grid],
        ["".join(row) for row in overlay],
    )


def sprite_for(stage, mood):
    """Merged pixel rows for ``stage`` + ``mood``.

    Returns a list of :data:`HEIGHT` strings, each :data:`WIDTH`
    characters long.  ``.`` is transparent; every other character is a
    key of :data:`PALETTE`.
    """
    base, overlay = sprite_layers(stage, mood)
    merged = []
    for base_row, overlay_row in zip(base, overlay):
        merged.append(
            "".join(
                over if over != "." else under
                for under, over in zip(base_row, overlay_row)
            )
        )
    return merged
