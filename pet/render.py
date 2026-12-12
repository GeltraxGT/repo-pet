"""Render Pip as a standalone animated SVG from a state dict.

``render_svg(state)`` takes the ``data/state.json`` document (schema in
CONTRACT.md) and returns a self-contained 480x360 SVG string: a mood
scene (bright day, overcast, or night), the pixel pet scaled with
crisp edges, SMIL bobbing / blinking / overlay-float animation, and an
info panel with name, stage, level, mood, a numeric health bar and XP
progress to the next stage.

No external resources, no randomness: the same state always renders
byte-identical output.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .sprites import MOODS, PALETTE, STAGES, sprite_layers

# XP thresholds from CONTRACT.md, needed to show progress *within* the
# current stage rather than from zero.
_STAGE_XP = {
    "egg": 0,
    "hatchling": 50,
    "juvenile": 250,
    "adult": 1000,
    "elder": 3000,
    "legendary": 8000,
}

# Face colour under the eye pixels, drawn beneath them so the blink
# animation reveals face, not sky.
_FACE = {
    "egg": "C",
    "hatchling": "L",
    "juvenile": "B",
    "adult": "B",
    "elder": "M",
    "legendary": "V",
}

# Scene per mood: (sky_top, sky_bottom, hill_back, hill_front)
_SCENES = {
    "thriving": ("#aee9f5", "#eafcf3", "#8fd694", "#5cb85c"),
    "content": ("#c4ecf7", "#f2fbff", "#9fd8a4", "#6abe6a"),
    "hungry": ("#cfd6dd", "#f3e9dc", "#a8b89a", "#7d9b6e"),
    "sleeping": ("#1d2a4a", "#3a4f82", "#2c4a3e", "#1f3a30"),
}

_MOOD_PILL = {
    "thriving": "#2a9d84",
    "content": "#3d8bc2",
    "hungry": "#d97b2f",
    "sleeping": "#5a6bb0",
}

# Bobbing per mood: (amplitude_px, duration_s).  Sleeping Pip breathes
# slowly; thriving Pip bounces.
_BOB = {
    "thriving": (8, "1.6s"),
    "content": (5, "2.4s"),
    "hungry": (3, "2.0s"),
    "sleeping": (2, "4.0s"),
}

_PIXEL = 9          # sprite pixel size; 25x24 sprite -> 225x216
_PET_X = 32
_PET_Y = 72

_INK = "#24313a"
_MUTED = "#5a6b76"
_FONT = "Verdana, Geneva, 'DejaVu Sans', sans-serif"


def _esc(text):
    return escape(str(text), {'"': "&quot;"})


def _clamp(value, low, high):
    return max(low, min(high, value))


def _runs(row):
    """Yield (start_x, length, char) runs of non-transparent pixels."""
    x = 0
    while x < len(row):
        ch = row[x]
        if ch == ".":
            x += 1
            continue
        start = x
        while x < len(row) and row[x] == ch:
            x += 1
        yield start, x - start, ch


def _rect(x, y, w, h, fill):
    return (
        '<rect x="%d" y="%d" width="%d" height="%d" fill="%s"/>'
        % (x, y, w, h, fill)
    )


def _sprite_svg(stage, mood):
    """Pixel rects for the pet, with blinkable eyes and floating overlay."""
    base, overlay = sprite_layers(stage, mood)

    # Eye cells (plus their sparkle) blink; everything else is static.
    eye_cells = set()
    for y, row in enumerate(base):
        for x, ch in enumerate(row):
            if ch == "E":
                eye_cells.add((x, y))
    blink_cells = set(eye_cells)
    for x, y in eye_cells:
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= ny < len(base) and 0 <= nx < len(base[ny]):
                if base[ny][nx] == "W":
                    blink_cells.add((nx, ny))

    # Static layer: horizontal runs merged into single rects, except
    # runs touching blink cells, which are split per cell so the eye
    # cells can carry a face-coloured underlay.
    parts = []
    face_fill = PALETTE[_FACE[stage]]
    for y, row in enumerate(base):
        for start, length, ch in _runs(row):
            run_cells = [(start + i) for i in range(length)]
            if not any((cx, y) in blink_cells for cx in run_cells):
                parts.append(_rect(start * _PIXEL, y * _PIXEL,
                                   length * _PIXEL, _PIXEL, PALETTE[ch]))
            else:
                for cx in run_cells:
                    fill = face_fill if (cx, y) in blink_cells else PALETTE[ch]
                    parts.append(_rect(cx * _PIXEL, y * _PIXEL, _PIXEL,
                                       _PIXEL, fill))

    if mood == "content" and blink_cells:
        eyes = "".join(
            _rect(x * _PIXEL, y * _PIXEL, _PIXEL, _PIXEL,
                  PALETTE[base[y][x]])
            for x, y in sorted(blink_cells, key=lambda c: (c[1], c[0]))
        )
        parts.append(
            '<g>%s'
            '<animate attributeName="opacity" values="1;1;0;1;1" '
            'keyTimes="0;0.92;0.95;0.98;1" dur="4.2s" '
            'repeatCount="indefinite"/></g>' % eyes
        )
    else:
        # Non-content eyes are already part of the static layer via the
        # face-fill underlay above; paint the eye pixels themselves.
        for x, y in sorted(blink_cells, key=lambda c: (c[1], c[0])):
            parts.append(_rect(x * _PIXEL, y * _PIXEL, _PIXEL, _PIXEL,
                               PALETTE[base[y][x]]))

    overlay_rects = []
    for y, row in enumerate(overlay):
        for start, length, ch in _runs(row):
            overlay_rects.append(
                _rect(start * _PIXEL, y * _PIXEL, length * _PIXEL, _PIXEL,
                      PALETTE[ch])
            )
    if overlay_rects:
        if mood == "hungry":
            # The sweat drop slides down and fades, on a loop.
            anim = (
                '<animateTransform attributeName="transform" '
                'type="translate" values="0 0;0 5;0 0" dur="1.8s" '
                'repeatCount="indefinite"/>'
                '<animate attributeName="opacity" values="1;0.35;1" '
                'dur="1.8s" repeatCount="indefinite"/>'
            )
        else:
            anim = (
                '<animateTransform attributeName="transform" '
                'type="translate" values="0 0;0 -5;0 0" dur="3s" '
                'repeatCount="indefinite"/>'
            )
        parts.append("<g>%s%s</g>" % ("".join(overlay_rects), anim))

    amplitude, duration = _BOB[mood]
    return (
        '<g transform="translate(%d %d)" shape-rendering="crispEdges">'
        "<g>%s"
        '<animateTransform attributeName="transform" type="translate" '
        'values="0 0;0 -%d;0 0" dur="%s" repeatCount="indefinite"/>'
        "</g></g>"
        % (_PET_X, _PET_Y, "".join(parts), amplitude, duration)
    )


def _scene_svg(mood):
    sky_top, sky_bottom, hill_back, hill_front = _SCENES[mood]
    parts = [
        "<defs>"
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="%s"/>'
        '<stop offset="1" stop-color="%s"/>'
        "</linearGradient></defs>" % (sky_top, sky_bottom),
        '<rect x="0" y="0" width="480" height="360" fill="url(#sky)"/>',
    ]
    if mood == "sleeping":
        # Deterministic star field + crescent moon.
        stars = [(28, 34), (74, 18), (128, 44), (188, 24), (232, 58),
                 (52, 84), (158, 76), (262, 30), (18, 140), (246, 112)]
        for x, y in stars:
            parts.append(
                '<path d="M%d %d h3 M%d %d v3" stroke="#ffe9a8" '
                'stroke-width="1.6"/>' % (x, y + 1, x + 1, y)
            )
        parts.append(
            '<path d="M238 22 a20 20 0 1 0 14 34 a16 16 0 1 1 -14 -34z" '
            'fill="#ffe9a8"/>'
        )
    else:
        if mood != "hungry":
            parts.append(
                '<circle cx="250" cy="42" r="20" fill="#ffd94d"/>'
                '<circle cx="250" cy="42" r="27" fill="#ffd94d" '
                'opacity="0.3"/>'
            )
        if mood == "thriving":
            for r, colour in ((86, "#ff8a8a"), (76, "#ffca4f"),
                              (66, "#7fd67f")):
                parts.append(
                    '<path d="M%d 150 a%d %d 0 0 1 %d 0" fill="none" '
                    'stroke="%s" stroke-width="7" opacity="0.55"/>'
                    % (140 - r, r, r, 2 * r, colour)
                )
        cloud_fill = "#e8edf1" if mood == "hungry" else "#ffffff"
        parts.append(
            '<g fill="%s" opacity="0.92">'
            '<ellipse cx="70" cy="44" rx="34" ry="13"/>'
            '<ellipse cx="96" cy="36" rx="24" ry="11"/>'
            '<ellipse cx="196" cy="92" rx="26" ry="10"/>'
            '<animateTransform attributeName="transform" '
            'type="translate" values="-5 0;5 0;-5 0" dur="11s" '
            'repeatCount="indefinite"/></g>' % cloud_fill
        )
    parts.append(
        '<ellipse cx="90" cy="392" rx="270" ry="96" fill="%s"/>' % hill_back
    )
    parts.append(
        '<ellipse cx="390" cy="404" rx="280" ry="104" fill="%s"/>'
        % hill_front
    )
    # Shadow the pet stands on.
    parts.append(
        '<ellipse cx="144" cy="292" rx="86" ry="13" fill="#000000" '
        'opacity="0.16"/>'
    )
    if mood in ("thriving", "content"):
        for x, y, colour in ((36, 322, "#ff8fab"), (66, 338, "#ffd94d"),
                             (228, 330, "#ff8fab"), (252, 314, "#ffffff"),
                             (110, 344, "#ffffff")):
            parts.append(
                '<circle cx="%d" cy="%d" r="3.4" fill="%s"/>' % (x, y, colour)
            )
    return "".join(parts)


def _bar(x, y, width, fraction, fill):
    fraction = _clamp(fraction, 0.0, 1.0)
    filled = int(round(width * fraction))
    return (
        '<rect x="%d" y="%d" width="%d" height="14" rx="7" '
        'fill="#e3eaee"/>'
        '<rect x="%d" y="%d" width="%d" height="14" rx="7" fill="%s"/>'
        % (x, y, width, x, y, filled, fill)
    )


def _panel_svg(state, pet):
    name = pet.get("name") or "Pip"
    stage = pet["stage"]
    level = int(pet.get("level") or 1)
    mood = pet["mood"]
    health = _clamp(int(round(float(pet.get("health") or 0))), 0, 100)
    xp = int(pet.get("xp") or 0)
    xp_next = pet.get("xp_next_stage")

    if health >= 80:
        health_fill = "#2a9d84"
    elif health >= 50:
        health_fill = "#e8a13d"
    else:
        health_fill = "#e05252"

    if xp_next is None:
        xp_fraction = 1.0
        xp_label = "%s XP" % format(xp, ",")
        xp_sub = "final stage reached"
    else:
        floor = _STAGE_XP.get(stage, 0)
        span = max(1, int(xp_next) - floor)
        xp_fraction = (xp - floor) / span
        stage_index = pet.get("stage_index")
        if stage_index is None and stage in STAGES:
            stage_index = STAGES.index(stage)
        next_name = (
            STAGES[stage_index + 1]
            if stage_index is not None and stage_index + 1 < len(STAGES)
            else "next stage"
        )
        xp_label = "%s / %s XP" % (
            format(xp, ","),
            format(int(xp_next), ","),
        )
        xp_sub = "next stage: %s" % next_name

    username = state.get("username")
    fed_by = "Fed by @%s" % username if username else "Fed by real"

    x = 298
    parts = [
        '<rect x="282" y="28" width="172" height="304" rx="16" '
        'fill="#ffffff" opacity="0.92"/>',
        '<rect x="282" y="28" width="172" height="304" rx="16" '
        'fill="none" stroke="#24313a" stroke-opacity="0.14"/>',
        '<text x="%d" y="72" font-family="%s" font-size="30" '
        'font-weight="bold" fill="%s">%s</text>'
        % (x, _FONT, _INK, _esc(name)),
        '<text x="%d" y="96" font-family="%s" font-size="14" '
        'fill="%s">%s · level %d</text>'
        % (x, _FONT, _MUTED, _esc(stage), level),
        # Mood pill: colour plus the word itself, never colour alone.
        '<rect x="%d" y="110" width="118" height="26" rx="13" '
        'fill="%s"/>' % (x, _MOOD_PILL[mood]),
        '<circle cx="%d" cy="123" r="4.5" fill="#ffffff"/>' % (x + 16),
        '<text x="%d" y="128" font-family="%s" font-size="14" '
        'font-weight="bold" fill="#ffffff">%s</text>'
        % (x + 28, _FONT, _esc(mood)),
        '<text x="%d" y="164" font-family="%s" font-size="13" '
        'fill="%s">Health</text>' % (x, _FONT, _MUTED),
        '<text x="%d" y="164" text-anchor="end" font-family="%s" '
        'font-size="13" font-weight="bold" fill="%s">%d/100</text>'
        % (x + 140, _FONT, _INK, health),
        _bar(x, 172, 140, health / 100.0, health_fill),
        '<text x="%d" y="214" font-family="%s" font-size="13" '
        'fill="%s">Experience</text>' % (x, _FONT, _MUTED),
        _bar(x, 222, 140, xp_fraction, "#8f7bf3"),
        '<text x="%d" y="250" font-family="%s" font-size="12" '
        'fill="%s">%s</text>' % (x, _FONT, _INK, _esc(xp_label)),
        '<text x="%d" y="266" font-family="%s" font-size="12" '
        'fill="%s">%s</text>' % (x, _FONT, _MUTED, _esc(xp_sub)),
        '<text x="%d" y="292" font-family="%s" font-size="11.5" '
        'fill="%s">%s</text>' % (x, _FONT, _MUTED, _esc(fed_by)),
        '<text x="%d" y="308" font-family="%s" font-size="11.5" '
        'fill="%s">real GitHub activity.</text>' % (x, _FONT, _MUTED),
        '<text x="%d" y="324" font-family="%s" font-size="11.5" '
        'fill="%s">Commits are food.</text>' % (x, _FONT, _MUTED),
    ]
    return "".join(parts)


def render_svg(state):
    """Return the standalone animated SVG for ``state`` as a string.

    ``state`` is the parsed ``data/state.json`` document.  Raises
    ``ValueError`` for an unknown stage or mood (via the sprite
    lookup) and ``KeyError`` if ``pet.stage``/``pet.mood`` are absent.
    """
    pet = state["pet"]
    stage = pet["stage"]
    mood = pet["mood"]
    if stage not in STAGES:
        raise ValueError(
            "unknown stage %r (expected one of %s)"
            % (stage, ", ".join(STAGES))
        )
    if mood not in MOODS:
        raise ValueError(
            "unknown mood %r (expected one of %s)" % (mood, ", ".join(MOODS))
        )
    name = pet.get("name") or "Pip"
    level = int(pet.get("level") or 1)
    health = _clamp(int(round(float(pet.get("health") or 0))), 0, 100)

    title = "%s the commit sprite" % name
    desc = (
        "%s is a %s (level %d), feeling %s, with %d out of 100 health. "
        "Pip is fed by real GitHub activity: commits are food, merged "
        "pull requests are treats, closed issues are play."
        % (name, stage, level, mood, health)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" '
        'height="360" viewBox="0 0 480 360" role="img" '
        'aria-labelledby="pet-title pet-desc">'
        '<title id="pet-title">%s</title>'
        '<desc id="pet-desc">%s</desc>'
        "%s%s%s</svg>\n"
        % (
            _esc(title),
            _esc(desc),
            _scene_svg(mood),
            _sprite_svg(stage, mood),
            _panel_svg(state, pet),
        )
    )
