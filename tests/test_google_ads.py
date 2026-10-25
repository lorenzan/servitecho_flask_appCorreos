"""Google Ads / GA4 tag and quote conversion tests.

Run from the project root:  py -m unittest discover -s tests -v
Uses a throwaway SQLite file; instance/tecuns.db is never touched.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_db_fd, _DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_db_fd)

import config  # noqa: E402

config.Config.SQLALCHEMY_DATABASE_URI = "sqlite:///" + _DB_PATH.replace("\\", "/")
config.Config.WTF_CSRF_ENABLED = False

from sqlalchemy.exc import OperationalError  # noqa: E402

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from models import Admin, AdsSettings, Quote  # noqa: E402
import ads_tracking  # noqa: E402

ADS_ID = "AW-123456789"
LABEL = "AbC-dEf_123"
GA4_ID = "G-ABC123XYZ9"

VALID_QUOTE = {
    "name": "Test Customer",
    "phone": "5550001111",
    "email": "customer@example.com",
    "location": "Anaheim, CA",
    "description": "Roof repair",
    "latitude": "33.83",
    "longitude": "-117.91",
}


def tearDownModule():
    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    try:
        os.remove(_DB_PATH)
    except OSError:
        pass


class GoogleAdsTestCase(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        with app.app_context():
            Quote.query.delete()
            AdsSettings.query.delete()
            Admin.query.delete()
            admin = Admin(username="tester")
            admin.set_password("irrelevant-pass-123")
            db.session.add(admin)
            db.session.commit()
            self.admin_id = admin.id

    def set_ads(self, enabled=True, ads_id="", label="", ga4=""):
        with app.app_context():
            AdsSettings.query.delete()
            db.session.add(AdsSettings(enabled=enabled, google_ads_id=ads_id, conversion_label=label, ga4_measurement_id=ga4))
            db.session.commit()

    def get_ads(self):
        with app.app_context():
            s = AdsSettings.query.first()
            return None if s is None else (s.enabled, s.google_ads_id, s.conversion_label, s.ga4_measurement_id)

    def login(self):
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.admin_id)
            sess["_fresh"] = True

    def page(self, path="/"):
        resp = self.client.get(path)
        return resp, resp.get_data(as_text=True)

    @staticmethod
    def loader_count(html):
        return html.count("googletagmanager.com/gtag/js")

    @staticmethod
    def has_conversion(html):
        return "gtag('event', 'conversion'" in html

    def submit_quote(self, data=None):
        return self.client.post("/cotizacion", data=data or VALID_QUOTE)

    # ---------- Tag loading ----------

    def test_ads_enabled_with_valid_id_and_label(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        _, html = self.page("/")
        self.assertEqual(self.loader_count(html), 1)
        self.assertIn('gtag/js?id=AW-123456789', html)
        self.assertIn('gtag(\'config\', "AW-123456789")', html)
        self.assertNotIn('gtag(\'config\', "G-', html)
        self.assertFalse(self.has_conversion(html), "no conversion on normal pages")

    def test_ads_disabled_loads_nothing(self):
        self.set_ads(enabled=False, ads_id=ADS_ID, label=LABEL, ga4=GA4_ID)
        for path in ("/", "/cotizacion", "/cotizacion/gracias"):
            _, html = self.page(path)
            self.assertEqual(self.loader_count(html), 0, path)
            self.assertNotIn("gtag(", html, path)

    def test_no_settings_row_loads_nothing(self):
        with app.app_context():
            AdsSettings.query.delete()
            db.session.commit()
        _, html = self.page("/")
        self.assertEqual(self.loader_count(html), 0)

    def test_enabled_without_any_id_loads_nothing(self):
        self.set_ads(ads_id="", label=LABEL)
        _, html = self.page("/")
        self.assertEqual(self.loader_count(html), 0)

    def test_enabled_ads_without_label_loads_tag_but_no_conversion(self):
        self.set_ads(ads_id=ADS_ID)
        self.submit_quote()
        _, html = self.page("/cotizacion/gracias")
        self.assertEqual(self.loader_count(html), 1)
        self.assertFalse(self.has_conversion(html))

    def test_ga4_without_ads(self):
        self.set_ads(ga4=GA4_ID)
        _, html = self.page("/")
        self.assertEqual(self.loader_count(html), 1)
        self.assertIn("gtag/js?id=G-ABC123XYZ9", html)
        self.assertIn('gtag(\'config\', "G-ABC123XYZ9")', html)
        self.assertNotIn("AW-", html)

    def test_ads_and_ga4_share_one_loader(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL, ga4=GA4_ID)
        _, html = self.page("/")
        self.assertEqual(self.loader_count(html), 1)
        self.assertIn('gtag(\'config\', "AW-123456789")', html)
        self.assertIn('gtag(\'config\', "G-ABC123XYZ9")', html)

    def test_consent_defaults_come_before_config(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        _, html = self.page("/")
        self.assertLess(html.index("gtag('consent', 'default'"), html.index("gtag('config'"))
        self.assertIn('"DE"', html)
        self.assertIn("globalPrivacyControl", html)

    def test_invalid_stored_values_never_reach_javascript(self):
        evil = "AW-1');alert(1);//"
        self.set_ads(ads_id=evil, label="x'</script><script>alert(1)</script>", ga4="G-1'+alert(1)+'")
        _, html = self.page("/")
        self.assertEqual(self.loader_count(html), 0)
        self.assertNotIn("alert(1)", html)

    # ---------- Conversion ----------

    def test_valid_quote_fires_conversion_once(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        resp = self.submit_quote()
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.headers["Location"].endswith("/cotizacion/gracias"))
        with app.app_context():
            quote = Quote.query.one()
            self.assertEqual(quote.name, "Test Customer")
            expected_tid = f"quote-{quote.id}"

        resp, html = self.page("/cotizacion/gracias")
        self.assertTrue(self.has_conversion(html))
        self.assertIn("'send_to': \"AW-123456789/AbC-dEf_123\"", html)
        self.assertIn(f"'transaction_id': \"{expected_tid}\"", html)
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
        self.assertNotIn("customer@example.com", html)
        self.assertNotIn("5550001111", html)

    def test_reload_thank_you_does_not_fire_again(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        self.submit_quote()
        _, first = self.page("/cotizacion/gracias")
        _, second = self.page("/cotizacion/gracias")
        _, third = self.page("/cotizacion/gracias")
        self.assertTrue(self.has_conversion(first))
        self.assertFalse(self.has_conversion(second))
        self.assertFalse(self.has_conversion(third))

    def test_direct_access_to_thank_you_does_not_fire(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        resp, html = self.page("/cotizacion/gracias")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.loader_count(html), 1)
        self.assertFalse(self.has_conversion(html))

    def test_invalid_form_does_not_save_or_mark_conversion(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        resp = self.submit_quote({"name": "", "phone": "", "location": "", "description": ""})
        self.assertEqual(resp.status_code, 200)
        with app.app_context():
            self.assertEqual(Quote.query.count(), 0)
        _, html = self.page("/cotizacion/gracias")
        self.assertFalse(self.has_conversion(html))

    def test_tampered_coordinates_do_not_crash(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        resp = self.submit_quote(dict(VALID_QUOTE, latitude="abc", longitude="999"))
        self.assertEqual(resp.status_code, 302)
        with app.app_context():
            quote = Quote.query.one()
            self.assertIsNone(quote.latitude)
            self.assertIsNone(quote.longitude)

    def test_database_error_does_not_mark_conversion(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        with mock.patch.object(db.session, "commit", side_effect=OperationalError("INSERT", {}, Exception("disk I/O error"))):
            resp = self.submit_quote()
        self.assertEqual(resp.status_code, 200)
        self.assertIn("couldn", resp.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(Quote.query.count(), 0)
        _, html = self.page("/cotizacion/gracias")
        self.assertFalse(self.has_conversion(html))

    def test_email_failure_still_counts_as_conversion(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        with mock.patch("utils_email.get_settings", side_effect=RuntimeError("SMTP down")):
            resp = self.submit_quote()
        self.assertEqual(resp.status_code, 302)
        _, html = self.page("/cotizacion/gracias")
        self.assertTrue(self.has_conversion(html))

    def test_ads_disabled_quote_still_works(self):
        self.set_ads(enabled=False, ads_id=ADS_ID, label=LABEL)
        resp = self.submit_quote()
        self.assertEqual(resp.status_code, 302)
        _, html = self.page("/cotizacion/gracias")
        self.assertFalse(self.has_conversion(html))
        with app.app_context():
            self.assertEqual(Quote.query.count(), 1)

    # ---------- Admin ----------

    def test_unauthenticated_cannot_view_or_change_settings(self):
        self.set_ads(enabled=False)
        resp = self.client.get("/admin/configuracion/marketing")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin/login", resp.headers["Location"])
        resp = self.client.post("/admin/configuracion/marketing", data={"enabled": "on", "google_ads_id": ADS_ID})
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin/login", resp.headers["Location"])
        self.assertEqual(self.get_ads(), (False, "", "", ""))

    def test_admin_post_without_csrf_token_is_rejected(self):
        self.set_ads(enabled=False)
        self.login()
        app.config["WTF_CSRF_ENABLED"] = True
        try:
            resp = self.client.post("/admin/configuracion/marketing", data={"enabled": "on", "google_ads_id": ADS_ID})
        finally:
            app.config["WTF_CSRF_ENABLED"] = False
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.get_ads(), (False, "", "", ""))

    def test_admin_saves_valid_settings(self):
        self.login()
        resp = self.client.post("/admin/configuracion/marketing", data={
            "enabled": "on", "google_ads_id": " aw-123456789 ", "conversion_label": LABEL, "ga4_measurement_id": "g-abc123xyz9",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.get_ads(), (True, ADS_ID, LABEL, GA4_ID))

    def test_admin_accepts_pasted_send_to(self):
        self.login()
        self.client.post("/admin/configuracion/marketing", data={"enabled": "on", "google_ads_id": f"{ADS_ID}/{LABEL}"})
        self.assertEqual(self.get_ads(), (True, ADS_ID, LABEL, ""))

    def test_admin_rejects_invalid_values_and_keeps_existing(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL)
        self.login()
        resp = self.client.post("/admin/configuracion/marketing", data={
            "enabled": "on", "google_ads_id": "123456789", "conversion_label": "bad label/x", "ga4_measurement_id": "UA-1234-1",
        })
        self.assertEqual(resp.status_code, 400)
        body = resp.get_data(as_text=True)
        self.assertIn("Google Ads ID must look like", body)
        self.assertIn("Conversion label can only contain", body)
        self.assertIn("GA4 ID must look like", body)
        self.assertIn('value="123456789"', body, "submitted values are kept in the form")
        self.assertEqual(self.get_ads(), (True, ADS_ID, LABEL, ""))

    def test_admin_can_disable_and_clear(self):
        self.set_ads(ads_id=ADS_ID, label=LABEL, ga4=GA4_ID)
        self.login()
        self.client.post("/admin/configuracion/marketing", data={})
        self.assertEqual(self.get_ads(), (False, "", "", ""))

    def test_admin_warns_on_incomplete_config(self):
        self.login()
        resp = self.client.post("/admin/configuracion/marketing", data={"enabled": "on", "google_ads_id": ADS_ID}, follow_redirects=True)
        self.assertIn("conversions are not reported", resp.get_data(as_text=True))
        resp = self.client.post("/admin/configuracion/marketing", data={"enabled": "on"}, follow_redirects=True)
        self.assertIn("no Google script will load", resp.get_data(as_text=True))


class ValidationUnitTests(unittest.TestCase):
    def test_tag_config_requires_enabled_and_valid_ids(self):
        S = type("S", (), {})

        def make(**kw):
            s = S()
            s.enabled, s.google_ads_id, s.conversion_label, s.ga4_measurement_id = (
                kw.get("enabled", True), kw.get("ads", ""), kw.get("label", ""), kw.get("ga4", ""))
            return s

        self.assertIsNone(ads_tracking.tag_config(None))
        self.assertIsNone(ads_tracking.tag_config(make(enabled=False, ads=ADS_ID)))
        self.assertIsNone(ads_tracking.tag_config(make(ads="AW-abc")))
        cfg = ads_tracking.tag_config(make(ads=ADS_ID, label=LABEL, ga4=GA4_ID))
        self.assertEqual(cfg["ids"], [ADS_ID, GA4_ID])
        self.assertEqual(cfg["conversion_send_to"], f"{ADS_ID}/{LABEL}")
        self.assertIsNone(ads_tracking.tag_config(make(ga4=GA4_ID))["conversion_send_to"])


if __name__ == "__main__":
    unittest.main()
