"""Tests for pet.sprites and pet.render (Slice B)."""

import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from pet.render import render_svg
from pet.sprites import (
    HEIGHT,
    MOODS,
    PALETTE,
    STAGES,
    WIDTH,
    sprite_for,
    sprite_layers,
)

SVG_NS = "{http://www.w3.org/2000/svg}"


def make_state(**pet_overrides):
    pet = {
        "name": "Pip",
        "stage": "adult",
        "stage_index": 3,
        "level": 12,
        "xp": 1240,
        "xp_next_stage": 3000,
        "health": 82,
        "mood": "thriving",
    }
    pet.update(pet_overrides)
    return {
        "schema_version": 1,
        "generated_at": "2026-12-12T00:00:00Z",
        "username": "GeltraxGT",
        "source": "github-graphql+public-events",
        "pet": pet,
        "feeding_log": [],
    }


class SpriteShapeTests(unittest.TestCase):
    def test_palette_is_hex_and_dot_is_transparent(self):
        self.assertNotIn(".", PALETTE)
        for char, colour in PALETTE.items():
            self.assertEqual(len(char), 1)
            self.assertRegex(colour, r"^#[0-9a-f]{6}$")

    def test_every_stage_and_mood_has_uniform_shape(self):
        for stage in STAGES:
            for mood in MOODS:
                with self.subTest(stage=stage, mood=mood):
                    rows = sprite_for(stage, mood)
                    self.assertEqual(len(rows), HEIGHT)
                    for row in rows:
                        self.assertEqual(len(row), WIDTH)
                        for char in row:
                            self.assertTrue(
                                char == "." or char in PALETTE,
                                "unknown pixel %r" % char,
                            )

    def test_stages_look_different(self):
        sprites = {stage: sprite_for(stage, "content") for stage in STAGES}
        self.assertEqual(len(set(map(tuple, sprites.values()))), len(STAGES))

    def test_moods_look_different_within_a_stage(self):
        for stage in STAGES:
            with self.subTest(stage=stage):
                sprites = [tuple(sprite_for(stage, mood)) for mood in MOODS]
                self.assertEqual(len(set(sprites)), len(MOODS))

    def test_mood_overlay_symbols(self):
        for stage in STAGES:
            with self.subTest(stage=stage):
                _, thriving = sprite_layers(stage, "thriving")
                _, content = sprite_layers(stage, "content")
                _, hungry = sprite_layers(stage, "hungry")
                _, sleeping = sprite_layers(stage, "sleeping")
                self.assertIn("R", "".join(thriving))   # heart
                self.assertIn("Y", "".join(thriving))   # sparkles
                self.assertEqual(set("".join(content)), {"."})
                self.assertIn("S", "".join(hungry))     # sweat drop
                self.assertIn("Z", "".join(sleeping))   # Zzz

    def test_layers_merge_to_sprite_for(self):
        for stage in STAGES:
            for mood in MOODS:
                base, overlay = sprite_layers(stage, mood)
                merged = [
                    "".join(
                        over if over != "." else under
                        for under, over in zip(base_row, overlay_row)
                    )
                    for base_row, overlay_row in zip(base, overlay)
                ]
                self.assertEqual(merged, sprite_for(stage, mood))

    def test_unknown_stage_or_mood_raises(self):
        with self.assertRaises(ValueError):
            sprite_for("dragon", "content")
        with self.assertRaises(ValueError):
            sprite_for("adult", "furious")


class RenderTests(unittest.TestCase):
    def test_all_stage_mood_combinations_render_valid_xml(self):
        for stage in STAGES:
            for mood in MOODS:
                with self.subTest(stage=stage, mood=mood):
                    svg = render_svg(make_state(stage=stage, mood=mood))
                    root = ET.fromstring(svg)
                    self.assertEqual(root.tag, SVG_NS + "svg")
                    self.assertEqual(root.get("width"), "480")
                    self.assertEqual(root.get("height"), "360")
                    self.assertIn(stage, svg)
                    self.assertIn(mood, svg)

    def test_title_desc_and_panel_contents(self):
        svg = render_svg(make_state())
        root = ET.fromstring(svg)
        title = root.find(SVG_NS + "title")
        desc = root.find(SVG_NS + "desc")
        self.assertIsNotNone(title)
        self.assertIsNotNone(desc)
        self.assertIn("Pip", title.text)
        self.assertIn("adult", desc.text)
        self.assertIn("thriving", desc.text)
        self.assertIn("82/100", svg)          # numeric health label
        self.assertIn("level 12", svg)
        self.assertIn("1,240 / 3,000 XP", svg)
        self.assertIn("next stage: elder", svg)
        self.assertIn("@GeltraxGT", svg)

    def test_final_stage_xp_label(self):
        svg = render_svg(
            make_state(stage="legendary", stage_index=5, xp=9100,
                       xp_next_stage=None)
        )
        self.assertIn("9,100 XP", svg)
        self.assertIn("final stage reached", svg)

    def test_health_is_clamped(self):
        self.assertIn("100/100", render_svg(make_state(health=250)))
        self.assertIn("0/100", render_svg(make_state(health=-5)))

    def test_deterministic_output(self):
        state = make_state()
        self.assertEqual(render_svg(state), render_svg(state))
        self.assertNotEqual(
            render_svg(state), render_svg(make_state(mood="sleeping"))
        )

    def test_text_is_escaped(self):
        svg = render_svg(
            make_state(name='Pip <script>alert(1)</script> & "Co"')
        )
        ET.fromstring(svg)  # still valid XML
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)
        self.assertIn("&amp;", svg)

    def test_no_external_resources(self):
        svg = render_svg(make_state())
        # The SVG namespace URI is the only URL allowed.
        without_ns = svg.replace("http://www.w3.org/2000/svg", "")
        self.assertNotIn("http://", without_ns)
        self.assertNotIn("https://", without_ns)
        self.assertNotIn("<image", svg)
        self.assertNotIn("href", svg)
        self.assertNotIn("@import", svg)

    def test_smil_animation_and_blink(self):
        content = render_svg(make_state(mood="content"))
        self.assertIn("animateTransform", content)   # bobbing
        self.assertIn("keyTimes", content)           # blink
        sleeping = render_svg(make_state(mood="sleeping"))
        self.assertIn("animateTransform", sleeping)  # breathing + Zzz
        self.assertNotIn("keyTimes", sleeping)       # eyes already shut

    def test_crisp_pixel_edges(self):
        self.assertIn('shape-rendering="crispEdges"', render_svg(make_state()))

    def test_unknown_stage_or_mood_raises(self):
        with self.assertRaises(ValueError):
            render_svg(make_state(stage="dragon"))
        with self.assertRaises(ValueError):
            render_svg(make_state(mood="furious"))


if __name__ == "__main__":
    unittest.main()
