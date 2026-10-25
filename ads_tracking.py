"""Google tag (Google Ads + GA4) helpers built on the AdsSettings row.

- IDs are validated when saved in the admin and again before rendering, so a
  bad legacy value can never reach the page's JavaScript.
- A quote conversion is reported only once per saved quote: the quote route
  stores a one-shot marker in the session and the thank-you page consumes it.
"""

import re

from flask import session

ADS_ID_RE = re.compile(r"^AW-\d{6,15}$")
GA4_ID_RE = re.compile(r"^G-[A-Z0-9]{4,20}$")
CONVERSION_LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{4,100}$")

QUOTE_CONVERSION_SESSION_KEY = "ads_quote_conversion"

# EEA + UK + Switzerland: Google requires consent before ad/analytics storage.
# The site has no consent banner, so these visitors stay "denied" (cookieless).
CONSENT_REQUIRED_REGIONS = [
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE", "IS", "LI", "NO", "GB", "CH",
]


def _clean(value):
    return (value or "").strip()


def validate_ads_form(form):
    """Normalize and validate the marketing form.

    Returns (values, errors, warnings). Nothing should be saved when errors
    is not empty.
    """
    raw_ads_id = _clean(form.get("google_ads_id")).replace(" ", "")
    label = _clean(form.get("conversion_label"))
    ga4_id = _clean(form.get("ga4_measurement_id")).upper().replace(" ", "")
    enabled = form.get("enabled") == "on"

    errors = []
    warnings = []

    # Google shows the conversion as "AW-123456789/AbC-dEf"; accept it pasted whole
    if "/" in raw_ads_id:
        raw_ads_id, _, pasted_label = raw_ads_id.partition("/")
        if not label:
            label = pasted_label
        elif label != pasted_label:
            errors.append("The Google Ads ID includes a conversion label that differs from the Conversion label field.")
    ads_id = raw_ads_id.upper()

    if ads_id and not ADS_ID_RE.match(ads_id):
        errors.append("Google Ads ID must look like AW-123456789 (AW- followed by digits).")
    if label and not CONVERSION_LABEL_RE.match(label):
        errors.append("Conversion label can only contain letters, numbers, - and _ (no spaces or slashes).")
    if ga4_id and not GA4_ID_RE.match(ga4_id):
        errors.append("GA4 ID must look like G-XXXXXXXXXX (G- followed by letters and numbers).")

    if not errors:
        if label and not ads_id:
            warnings.append("A conversion label without a Google Ads ID is ignored.")
        if enabled and not ads_id and not ga4_id:
            warnings.append("Tracking is enabled but no ID is set, so no Google script will load.")
        elif enabled and ads_id and not label:
            warnings.append("Google Ads will load, but quote conversions are not reported until you add the conversion label.")

    values = {
        "enabled": enabled,
        "google_ads_id": ads_id,
        "conversion_label": label,
        "ga4_measurement_id": ga4_id,
    }
    return values, errors, warnings


def tag_config(settings):
    """What the public pages should load, or None when nothing valid is enabled."""
    if not settings or not settings.enabled:
        return None
    ads_id = _clean(settings.google_ads_id).upper()
    ga4_id = _clean(settings.ga4_measurement_id).upper()
    label = _clean(settings.conversion_label)
    ads_id = ads_id if ADS_ID_RE.match(ads_id) else ""
    ga4_id = ga4_id if GA4_ID_RE.match(ga4_id) else ""
    ids = [i for i in (ads_id, ga4_id) if i]
    if not ids:
        return None
    conversion = f"{ads_id}/{label}" if ads_id and CONVERSION_LABEL_RE.match(label) else None
    return {
        "ids": ids,
        "loader_id": ids[0],
        "ads_id": ads_id,
        "ga4_id": ga4_id,
        "conversion_send_to": conversion,
    }


def mark_quote_conversion(quote):
    """Call only after the quote is committed to the database."""
    session[QUOTE_CONVERSION_SESSION_KEY] = f"quote-{quote.id}"


def pop_quote_conversion():
    """Transaction id of a just-saved quote (once), or None."""
    return session.pop(QUOTE_CONVERSION_SESSION_KEY, None)
