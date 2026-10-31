"""Hero background: scene selection, hammers and animation color.

Run from the project root:  py -m unittest discover -s tests -v
"""

import re
import unittest

from app_setup import app, db

from models import Admin, ContentBlock
import hero_scenes


class HeroBackgroundTestCase(unittest.TestCase):
    def setUp(self):
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        with app.app_context():
            ContentBlock.query.filter_by(section_key=hero_scenes.SETTINGS_KEY).delete()
            Admin.query.delete()
            admin = Admin(username="tester")
            admin.set_password("irrelevant-pass-123")
            db.session.add(admin)
            if not ContentBlock.query.filter_by(section_key="hero").first():
                db.session.add(ContentBlock(section_key="hero", label="Homepage (Hero)", eyebrow="We protect your home", title="Roofs", body="", extra=""))
            db.session.commit()
            self.admin_id = admin.id

    def login(self):
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.admin_id)
            sess["_fresh"] = True

    def save(self, **data):
        self.login()
        return self.client.post("/admin/contenido/hero/animaciones", data=data)

    def home(self):
        return self.client.get("/").get_data(as_text=True)

    @staticmethod
    def stage_style(html):
        m = re.search(r'<div class="hb-stage" aria-hidden="true"(?: style="([^"]*)")?>', html)
        return m and (m.group(1) or "")

    def test_default_is_original_gold_with_no_overrides(self):
        html = self.home()
        self.assertEqual(self.stage_style(html), "")
        self.assertIn("hero-bg__hammers", html)
        self.assertEqual(len(re.findall(r'class="hb-scene hb-scene--', html)), 5)

    def test_custom_color_sets_palette_on_stage(self):
        self.save(scenes=hero_scenes.SCENE_KEYS, color="#4A9EFF")
        style = self.stage_style(self.home())
        self.assertIn("--hb-accent:#4a9eff;", style)
        for name in ("--hb-light", "--hb-line", "--hb-dark", "--hb-shade"):
            self.assertRegex(style, name + r":#[0-9a-f]{6};")

    def test_choosing_gold_again_removes_overrides(self):
        self.save(scenes=hero_scenes.SCENE_KEYS, color="#4a9eff")
        self.save(scenes=hero_scenes.SCENE_KEYS, color="#e7aa35")
        self.assertEqual(self.stage_style(self.home()), "")

    def test_invalid_color_falls_back_to_gold(self):
        self.save(scenes=hero_scenes.SCENE_KEYS, color='red;"><script>alert(1)</script>')
        html = self.home()
        self.assertEqual(self.stage_style(html), "")
        self.assertNotIn("alert(1)", html)

    def test_color_kept_with_scene_and_hammer_choices(self):
        self.save(scenes=["canaleta"], hammers="1", color="#5fbf6a")
        html = self.home()
        self.assertEqual(re.findall(r'class="hb-scene hb-scene--(\w+)"', html), ["canaleta"])
        self.assertIn("hero-bg__hammers", html)
        self.assertIn("--hb-accent:#5fbf6a;", self.stage_style(html))

    def test_admin_shows_saved_color_and_presets(self):
        self.save(scenes=hero_scenes.SCENE_KEYS, color="#d9622b")
        self.login()
        page = self.client.get("/admin/contenido/hero").get_data(as_text=True)
        self.assertIn('name="color" value="#d9622b"', page)
        self.assertIn('data-color="#d9622b"', page)
        self.assertRegex(page, r'hero-anim-admin__swatch is-selected" data-color="#d9622b"')
        self.assertIn('id="heroAnimGrid" style="--hb-accent:#d9622b;', page)

    def test_rain_drops_are_blue_in_css(self):
        css = app.test_client().get("/static/css/hero-bg.css").get_data(as_text=True)
        self.assertIn(".hb-scene--canaleta .rain .drop{ stroke:#5cb8ff; }", css)

    def test_palette_derivation(self):
        self.assertEqual(hero_scenes.animation_palette("#e7aa35"), {})
        palette = hero_scenes.animation_palette("#000000")
        self.assertEqual(palette["--hb-light"], "#737373")
        self.assertEqual(palette["--hb-shade"], "#000000")


if __name__ == "__main__":
    unittest.main()
