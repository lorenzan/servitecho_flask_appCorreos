"""Animated hero background scenes for the home page.

The enabled scenes (plus the ``martillos`` flag for the falling hammers) are
stored as a comma-separated list in the ``extra`` column of the
``hero_animations`` content block. A missing row means "everything enabled";
no scenes means the hero falls back to the photo cards.

Each SVG partial prefixes its <defs> ids with ``hb<N>-`` (N = position in
HERO_SCENES), so every scene can be rendered on the same page.
"""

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


def get_hero_scenes():
    """Enabled scenes in display order, ready for the home template."""
    enabled = set(enabled_scene_keys())
    return [
        dict(s, partial=f"partials/hero_bg/{s['key']}.html")
        for s in HERO_SCENES
        if s["key"] in enabled
    ]


def save_hero_background(scene_keys, hammers):
    keys = [k for k in SCENE_KEYS if k in set(scene_keys)]
    block = _settings_block()
    if block is None:
        block = ContentBlock(section_key=SETTINGS_KEY, label="Hero background animations")
        db.session.add(block)
    block.extra = ",".join(keys + ([HAMMERS_KEY] if hammers else []))
    db.session.commit()
    return keys
