"""Animated hero background scenes for the home page.

The enabled scenes (plus the ``martillos`` flag for the falling hammers) are
stored as a comma-separated list in the ``extra`` column of the
``hero_animations`` content block, and the animation color as a hex value in
its ``title`` column. A missing row means "everything enabled, original gold";
no scenes means the hero falls back to the photo cards.

Each SVG partial prefixes its <defs> ids with ``hb<N>-`` (N = position in
HERO_SCENES), so every scene can be rendered on the same page.
"""

import re

from extensions import db
from models import ContentBlock

SETTINGS_KEY = "hero_animations"

HERO_SCENES = [
    {"key": "instalador", "label": "Roofer installing panels", "description": "A worker climbs the roof placing panel by panel."},
    {"key": "tejas", "label": "Clay tile roof", "description": "Tiles drop into place row by row."},
    {"key": "lamina", "label": "Standing seam metal sheets", "description": "Vertical metal sheets slide over the purlins."},
    {"key": "canaleta", "label": "Gutters in the rain", "description": "Gutters and downspouts carry the rainwater away."},
    {"key": "membrana", "label": "Waterproofing membrane", "description": "Membrane rolls unroll across the roof deck."},
]

SCENE_KEYS = [s["key"] for s in HERO_SCENES]
HAMMERS_KEY = "martillos"

DEFAULT_COLOR = "#e7aa35"
COLOR_PRESETS = [
    {"hex": DEFAULT_COLOR, "label": "Gold (original)"},
    {"hex": "#d9622b", "label": "Copper"},
    {"hex": "#4a9eff", "label": "Blue"},
    {"hex": "#5fbf6a", "label": "Green"},
    {"hex": "#e05252", "label": "Red"},
    {"hex": "#c9ccd1", "label": "Silver"},
    {"hex": "#8fb3d6", "label": "Blueprint steel"},
]
_HEX_RE = re.compile(r"^#[0-9a-f]{6}$")


def _settings_block():
    return ContentBlock.query.filter_by(section_key=SETTINGS_KEY).first()


def _chosen_keys():
    """Saved keys, or None when the admin never saved this setting."""
    block = _settings_block()
    if block is None or block.extra is None:
        return None
    return {k.strip() for k in block.extra.split(",")}


def enabled_scene_keys():
    chosen = _chosen_keys()
    if chosen is None:
        return list(SCENE_KEYS)
    return [k for k in SCENE_KEYS if k in chosen]


def hammers_enabled():
    chosen = _chosen_keys()
    return chosen is None or HAMMERS_KEY in chosen


def normalize_color(value):
    value = (value or "").strip().lower()
    return value if _HEX_RE.match(value) else None


def animation_color():
    block = _settings_block()
    return (block and normalize_color(block.title)) or DEFAULT_COLOR


def _mix(hex_color, other, amount):
    a = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


def animation_palette(color=None):
    """CSS variables for the scenes; empty for the original gold (SVG colors as drawn).

    The four secondary tones are derived from the accent the same way the
    original palette relates to #e7aa35 (lighter highlight, muted line color,
    near-black fill, darker shade). The live preview script in
    templates/admin/editar_contenido.html mirrors this formula.
    """
    color = normalize_color(color) or animation_color()
    if color == DEFAULT_COLOR:
        return {}
    return {
        "--hb-accent": color,
        "--hb-light": _mix(color, "#ffffff", 0.45),
        "--hb-line": _mix(color, "#a0a0a0", 0.25),
        "--hb-dark": _mix(color, "#17120f", 0.78),
        "--hb-shade": _mix(color, "#000000", 0.2),
    }


def palette_style(palette):
    return "".join(f"{name}:{value};" for name, value in palette.items())


def get_hero_scenes():
    """Enabled scenes in display order, ready for the home template."""
    enabled = set(enabled_scene_keys())
    return [
        dict(s, partial=f"partials/hero_bg/{s['key']}.html")
        for s in HERO_SCENES
        if s["key"] in enabled
    ]


def save_hero_background(scene_keys, hammers, color=None):
    keys = [k for k in SCENE_KEYS if k in set(scene_keys)]
    block = _settings_block()
    if block is None:
        block = ContentBlock(section_key=SETTINGS_KEY, label="Hero background animations")
        db.session.add(block)
    block.extra = ",".join(keys + ([HAMMERS_KEY] if hammers else []))
    block.title = normalize_color(color) or DEFAULT_COLOR
    db.session.commit()
    return keys
