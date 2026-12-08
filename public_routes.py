from types import SimpleNamespace

import os

from flask import Blueprint, current_app, g, render_template, request, redirect, url_for, flash, Response, make_response, send_file, abort
from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models import ContentBlock, Service, Review, Quote, QuoteImage, HeroSlide, AboutSlide, QuoteGlassCard, ReviewStackCard, TrustCard, Certification
from utils import save_upload
from coverage_data import get_coverage_counties, county_silhouettes
from hero_scenes import get_hero_scenes, hammers_enabled, animation_palette, palette_style
from ads_tracking import mark_quote_conversion, pop_quote_conversion
from utils_email import notify_new_review, notify_new_quote
from utils_spam import verify_recaptcha, is_spam
import translations

public_bp = Blueprint("public", __name__)


def _home_carousel_certs(active_certs):
    """Order home carousel as left → center → right when slots are set.

    Returns (ordered_list, start_index) where start_index is the center card.
    """
    if not active_certs:
        return [], 0

    by_slot = {}
    for c in active_certs:
        slot = c.home_slot_key
        if slot and slot not in by_slot:
            by_slot[slot] = c

    ordered = []
    for slot in ("left", "center", "right"):
        if slot in by_slot:
            ordered.append(by_slot[slot])

    if ordered:
        used = {c.id for c in ordered}
        for c in active_certs:
            if c.id not in used:
                ordered.append(c)
        # Cap carousel at a reasonable size
        ordered = ordered[:8]
        start = next(
            (i for i, c in enumerate(ordered) if c.home_slot_key == "center"),
            0,
        )
        return ordered, start

    # Fallback: sort_order, first item is center
    return active_certs[:8], 0


@public_bp.route("/lang/<lang>")
def set_lang(lang):
    """Legacy route — site is English-only; ignore requested language."""
    referrer = request.referrer or ""
    target = referrer if request.host in referrer else url_for("public.index")
    resp = redirect(target)
    resp.set_cookie("lang", "en", max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


def get_blocks(*keys):
    """Fetch several content blocks at once as a dict keyed by section_key."""
    blocks = ContentBlock.query.filter(ContentBlock.section_key.in_(keys)).all()
    return {b.section_key: b for b in blocks}


@public_bp.route("/")
def index():
    blocks = get_blocks(
        "hero", "about", "mission", "vision", "values", "support", "why_us"
    )
    services = Service.query.filter_by(active=True).order_by(Service.order).all()
    reviews = (
        Review.query.filter_by(approved=True)
        .order_by(desc(Review.featured), desc(Review.created_at))
        .limit(6)
        .all()
    )
    reviews_avg = None
    if reviews:
        reviews_avg = round(sum(r.rating for r in reviews) / len(reviews), 1)
    hero_slides = (
        HeroSlide.query.filter_by(active=True)
        .order_by(HeroSlide.sort_order, HeroSlide.id)
        .all()
    )
    # Fallback: imagen única antigua del bloque hero
    if not hero_slides and blocks.get("hero") and blocks["hero"].image_path:
        hero_slides = [
            SimpleNamespace(
                image_path=blocks["hero"].image_path,
                caption="Standing Seam · Panel 5G · Modules",
            )
        ]

    # Animación de 3 cards en el hero (usa las primeras 3 activas)
    hero_cards = list(hero_slides[:3]) if hero_slides else []
    if hero_cards and len(hero_cards) < 3:
        while len(hero_cards) < 3:
            hero_cards.extend(hero_slides[:3])
        hero_cards = hero_cards[:3]

    about_slides = (
        AboutSlide.query.filter_by(active=True)
        .order_by(AboutSlide.sort_order, AboutSlide.id)
        .all()
    )
    if not about_slides and blocks.get("about") and blocks["about"].image_path:
        about_slides = [SimpleNamespace(image_path=blocks["about"].image_path)]

    # Repetir fotos si hay pocas para que el anillo 3D se vea completo
    about_gallery = list(about_slides)
    if about_gallery and len(about_gallery) < 6:
        while len(about_gallery) < 6:
            about_gallery.extend(about_slides)
        about_gallery = about_gallery[:6]

    trust_cards = (
        TrustCard.query.filter_by(active=True)
        .order_by(TrustCard.sort_order, TrustCard.id)
        .all()
    )
    active_certs = (
        Certification.query.filter_by(active=True)
        .order_by(Certification.sort_order, Certification.id)
        .all()
    )
    certifications, certs_start_index = _home_carousel_certs(active_certs)
    license_block = ContentBlock.query.filter_by(section_key="license").first()

    if getattr(g, "lang", "en") == "es":
        blocks = {k: translations.localize_block(b) for k, b in blocks.items()}
        services = [translations.localize_service(s) for s in services]
        reviews = [translations.localize_review(r) for r in reviews]
        trust_cards = [translations.localize_trust_card(c) for c in trust_cards]
    return render_template(
        "index.html",
        blocks=blocks,
        services=services,
        reviews=reviews,
        reviews_avg=reviews_avg,
        hero_slides=hero_slides,
        hero_cards=hero_cards,
        about_gallery=about_gallery,
        trust_cards=trust_cards,
        certifications=certifications,
        certs_start_index=certs_start_index,
        license_block=license_block,
        coverage_counties=get_coverage_counties(),
        county_shapes=county_silhouettes(),
        hero_scenes=get_hero_scenes(),
        hero_hammers=hammers_enabled(),
        hero_palette_style=palette_style(animation_palette()),
    )


@public_bp.route("/certificaciones")
def certificaciones():
    certifications = (
        Certification.query.filter_by(active=True)
        .order_by(Certification.sort_order, Certification.id)
        .all()
    )
    license_block = ContentBlock.query.filter_by(section_key="license").first()
    return render_template(
        "certificaciones.html",
        certifications=certifications,
        license_block=license_block,
    )


@public_bp.route("/certificaciones/ver/<int:cert_id>")
def certificacion_ver(cert_id):
    """Inline PDF for modal preview (no attachment / download filename)."""
    cert = Certification.query.filter_by(id=cert_id, active=True).first_or_404()
    rel = (cert.pdf_path or "").replace("\\", "/").lstrip("/")
    if not rel.startswith("uploads/certs/") or ".." in rel:
        abort(404)
    full = os.path.join(current_app.static_folder, rel.replace("/", os.sep))
    if not os.path.isfile(full):
        abort(404)
    resp = send_file(
        full,
        mimetype="application/pdf",
        as_attachment=False,
        conditional=True,
        max_age=3600,
    )
    resp.headers["Content-Disposition"] = "inline"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


@public_bp.route("/servicios/<slug>")
def servicio_detalle(slug):
    servicio = Service.query.filter_by(slug=slug, active=True).first_or_404()
    otros = (
        Service.query.filter(Service.slug != slug, Service.active == True)
        .order_by(Service.order)
        .all()
    )
    gallery = [
        img
        for img in sorted(
            servicio.gallery_images,
            key=lambda g: (g.sort_order or 0, g.id or 0),
        )
        if img.active
    ]
    if getattr(g, "lang", "es") == "en":
        servicio = translations.localize_service(servicio)
        otros = [translations.localize_service(o) for o in otros]
    return render_template(
        "servicio_detalle.html",
        servicio=servicio,
        otros=otros,
        gallery=gallery,
    )


@public_bp.route("/resenas", methods=["GET", "POST"])
def resenas():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        rating = request.form.get("rating", "5")
        comment = request.form.get("comment", "").strip()

        errors = []
        if not name:
            errors.append("Name is required.")
        if not comment:
            errors.append("Comment is required.")
        try:
            rating = int(rating)
            if rating < 1 or rating > 5:
                raise ValueError
        except ValueError:
            errors.append("Rating must be between 1 and 5.")

        # --- Honeypot: campo oculto que los humanos no ven pero los bots llenan ---
        honeypot = request.form.get("website", "").strip()
        if honeypot:
            # Bot detectado: no revelamos que es honeypot, solo error genérico
            flash("Invalid submission. Please try again.", "danger")
            current_app.logger.warning(f"Honeypot activado: IP={request.remote_addr}, nombre={name}")
            return render_template(
                "resenas.html",
                reviews=[],
                featured=[],
                review_stack_cards=[],
            )

        # --- reCAPTCHA: validar token solo si está configurado ---
        recaptcha_secret = current_app.config.get("RECAPTCHA_SECRET_KEY")
        if recaptcha_secret:
            # v2 usa 'g-recaptcha-response', v3 usa 'recaptcha_token' (hidden input)
            recaptcha_token = request.form.get("g-recaptcha-response") or request.form.get("recaptcha_token", "")
            ok, msg = verify_recaptcha(recaptcha_token)
            if not ok:
                flash(msg, "danger")
                current_app.logger.warning(f"reCAPTCHA fallido: {msg} | IP={request.remote_addr}, nombre={name}")
                return render_template(
                    "resenas.html",
                    reviews=[],
                    featured=[],
                    review_stack_cards=[],
                )

        # --- Filtro anti-spam en backend ---
        spam_flag, spam_reason = is_spam(name, comment, email)
        if spam_flag:
            flash(f"Your review could not be published: {spam_reason}", "danger")
            current_app.logger.warning(
                f"Spam bloqueado: {spam_reason} | IP={request.remote_addr} | nombre={name} | email={email}"
            )
            return render_template(
                "resenas.html",
                reviews=[],
                featured=[],
                review_stack_cards=[],
            )

        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            review = Review(name=name, email=email, rating=rating, comment=comment)
            db.session.add(review)
            db.session.commit()
            notify_new_review(review)
            flash("Thank you for your review! It has been published on the site.", "success")
            return redirect(url_for("public.resenas"))

    reviews = (
        Review.query.filter_by(approved=True)
        .order_by(desc(Review.created_at))
        .all()
    )
    featured = (
        Review.query.filter_by(approved=True, featured=True)
        .order_by(desc(Review.rating), desc(Review.created_at))
        .limit(8)
        .all()
    )
    # Si nadie está marcada como destacada, usamos las mejor calificadas
    if not featured:
        featured = (
            Review.query.filter_by(approved=True)
            .order_by(desc(Review.rating), desc(Review.created_at))
            .limit(6)
            .all()
        )
    if getattr(g, "lang", "es") == "en":
        reviews = [translations.localize_review(r) for r in reviews]
        featured = [translations.localize_review(r) for r in featured]

    review_stack_cards = (
        ReviewStackCard.query.filter_by(active=True)
        .order_by(ReviewStackCard.sort_order, ReviewStackCard.id)
        .limit(3)
        .all()
    )
    return render_template(
        "resenas.html",
        reviews=reviews,
        featured=featured,
        review_stack_cards=review_stack_cards,
    )


def _parse_coordinate(value, limit):
    """Map pin coordinate from a hidden field; invalid or tampered values are dropped."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if -limit <= number <= limit else None


@public_bp.route("/cotizacion", methods=["GET", "POST"])
def cotizacion():
    services = Service.query.filter_by(active=True).order_by(Service.order).all()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        location = request.form.get("location", "").strip()
        latitude = request.form.get("latitude", "").strip()
        longitude = request.form.get("longitude", "").strip()
        service_type = request.form.get("service_type", "").strip()
        description = request.form.get("description", "").strip()

        errors = []
        if not name:
            errors.append("Name is required.")
        if not phone:
            errors.append("Phone is required.")
        if not location:
            errors.append("Location is required.")
        if not description:
            errors.append("Please describe what you need.")

        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            try:
                quote = Quote(
                    name=name,
                    phone=phone,
                    email=email,
                    location=location,
                    latitude=_parse_coordinate(latitude, 90),
                    longitude=_parse_coordinate(longitude, 180),
                    service_type=service_type,
                    description=description,
                )
                db.session.add(quote)
                db.session.flush()  # get quote.id before commit

                files = request.files.getlist("images")
                for f in files[:6]:  # cap at 6 images
                    rel_path = save_upload(f, "quotes")
                    if rel_path:
                        db.session.add(QuoteImage(quote_id=quote.id, image_path=rel_path))

                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                current_app.logger.exception("Could not save quote request")
                flash("We couldn't save your request. Please try again in a few minutes or call us.", "danger")
            else:
                # A conversion is a quote stored in the database; email delivery is not part of it
                mark_quote_conversion(quote)
                notify_new_quote(quote)
                return redirect(url_for("public.cotizacion_gracias"))

    if getattr(g, "lang", "es") == "en":
        services = [translations.localize_service(s) for s in services]

    quote_glass_cards = (
        QuoteGlassCard.query.filter_by(active=True)
        .order_by(QuoteGlassCard.sort_order, QuoteGlassCard.id)
        .limit(3)
        .all()
    )
    # Rotaciones estilo Uiverse para el abanico
    glass_rotations = [-15, 5, 25]
    return render_template(
        "cotizacion.html",
        services=services,
        quote_glass_cards=quote_glass_cards,
        glass_rotations=glass_rotations,
    )


@public_bp.route("/cotizacion/gracias")
def cotizacion_gracias():
    resp = make_response(
        render_template("cotizacion_gracias.html", quote_conversion_id=pop_quote_conversion())
    )
    # Back/forward and reloads must hit the server so the one-shot conversion isn't replayed
    resp.headers["Cache-Control"] = "no-store"
    return resp


@public_bp.route("/cobertura")
def cobertura():
    counties = get_coverage_counties()
    return render_template(
        "cobertura.html",
        counties=counties,
        total_cities=sum(len(c["cities"]) for c in counties),
    )


# ---------- SEO: robots.txt y sitemap.xml ----------

def _site_base_url():
    """Dominio público para enlaces absolutos (SITE_URL si está configurado,
    si no el Host de la petición)."""
    configured = current_app.config.get("SITE_URL", "").rstrip("/")
    return configured or request.host_url.rstrip("/")


@public_bp.route("/robots.txt")
def robots():
    base = _site_base_url()
    text = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin/\n"
        "Disallow: /lang/\n"
        "\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return text, 200, {"Content-Type": "text/plain; charset=utf-8"}


@public_bp.route("/sitemap.xml")
def sitemap():
    base = _site_base_url()
    services = Service.query.filter_by(active=True).order_by(Service.order).all()

    lastmod_home = db.session.query(db.func.max(ContentBlock.updated_at)).scalar()
    lastmod_resenas = db.session.query(db.func.max(Review.created_at)).scalar()

    def fmt(dt):
        return dt.strftime("%Y-%m-%d") if dt else None

    urls = [
        {
            "loc": base + url_for("public.index"),
            "priority": "1.0",
            "changefreq": "weekly",
            "lastmod": fmt(lastmod_home),
        },
        {
            "loc": base + url_for("public.resenas"),
            "priority": "0.7",
            "changefreq": "weekly",
            "lastmod": fmt(lastmod_resenas),
        },
        {
            "loc": base + url_for("public.cotizacion"),
            "priority": "0.8",
            "changefreq": "monthly",
            "lastmod": None,
        },
        {
            "loc": base + url_for("public.cobertura"),
            "priority": "0.7",
            "changefreq": "monthly",
            "lastmod": None,
        },
        {
            "loc": base + url_for("public.certificaciones"),
            "priority": "0.6",
            "changefreq": "monthly",
            "lastmod": None,
        },
    ]
    for s in services:
        urls.append(
            {
                "loc": base + url_for("public.servicio_detalle", slug=s.slug),
                "priority": "0.8",
                "changefreq": "monthly",
                "lastmod": None,
            }
        )
    xml = render_template("sitemap.xml", urls=urls)
    return Response(xml, mimetype="application/xml")
