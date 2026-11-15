"""WhatsApp link helpers."""

import unittest

from utils import whatsapp_url


class WhatsAppUrlTests(unittest.TestCase):
    def test_us_ten_digit_gets_country_code(self):
        self.assertEqual(
            whatsapp_url("(949) 691-7752"),
            "https://wa.me/19496917752",
        )

    def test_explicit_url_wins(self):
        self.assertEqual(
            whatsapp_url("9496917752", "https://wa.me/15551234567"),
            "https://wa.me/15551234567",
        )

    def test_already_international(self):
        self.assertEqual(
            whatsapp_url("+1 (949) 691-7752"),
            "https://wa.me/19496917752",
        )

    def test_empty(self):
        self.assertEqual(whatsapp_url(""), "")
        self.assertEqual(whatsapp_url(None), "")


if __name__ == "__main__":
    unittest.main()
