import os

from flask import Flask, g, render_template, redirect, request, flash, url_for
from flask_wtf.csrf import CSRFError
from config import Config
from extensions import db, login_manager, csrf
from models import Admin
import ads_tracking
import translations


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    translations.init_app(app)

    from utils import ensure_external_url, whatsapp_url

    app.jinja_env.filters["external_url"] = ensure_external_url
    app.jinja_env.filters["whatsapp_url"] = whatsapp_url

    @app.url_defaults
    def _bust_upload_cache(endpoint, values):
        # Rotated images keep the same filename; the mtime param forces browsers to refetch
        filename = values.get("filename") if endpoint == "static" else None
        if filename and filename.startswith("uploads/"):
            try:
                values["v"] = int(os.path.getmtime(os.path.join(app.static_folder, filename)))
            except OSError:
                pass

    from public_routes import public_bp
    from admin_routes import admin_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(admin_bp)

    @login_manager.user_loader
    def load_user(user_id):
        return Admin.query.get(int(user_id))

    @app.errorhandler(CSRFError)
    def handle_csrf_error(e):
        flash(
            "The form session expired or the request is invalid. Please try again.",
            "danger",
        )
        target = request.referrer
        if not target:
            target = (
                url_for("admin.login")
                if (request.path or "").startswith("/admin")
                else url_for("public.index")
            )
        return redirect(target)

    @app.errorhandler(404)
    def not_found(e):
        return render_template(
            "error.html",
            code=404,
            title="Page not found",
            message="Sorry, the page you're looking for doesn't exist or was moved.",
        ), 404

    @app.errorhandler(500)
    def internal_error(e):
        return render_template(
            "error.html",
            code=500,
            title="Something went wrong",
            message="An unexpected error occurred. Please try again in a few minutes.",
        ), 500

    @app.before_request
    def _set_language():
        translations.set_language()

    @app.context_processor
    def inject_globals():
        from models import Service, ContentBlock, AdsSettings
        nav_services = list(
            Service.query.filter_by(active=True).order_by(Service.order).all()
        )
        site_info = ContentBlock.query.filter_by(section_key="site_info").first()
        site_logo = ContentBlock.query.filter_by(section_key="logo").first()
        site_socials = ContentBlock.query.filter_by(section_key="socials").first()
        license_block = ContentBlock.query.filter_by(section_key="license").first()
        license_number = ((license_block.title if license_block else "") or "").strip()
        ads_settings = AdsSettings.query.first()
        wa_explicit = (site_socials.eyebrow if site_socials else "") or ""
        wa_phone = (site_info.eyebrow if site_info else "") or ""
        site_whatsapp_url = whatsapp_url(wa_phone, wa_explicit)
        if getattr(g, "lang", "en") == "es":
            nav_services = [translations.localize_service(s) for s in nav_services]
        # Hasta 2 servicios en la barra; el resto va a "More services"
        return {
            "nav_services": nav_services,
            "nav_services_visible": nav_services[:2],
            "nav_services_extra": nav_services[2:],
            "site_info": site_info,
            "site_logo": site_logo,
            "site_socials": site_socials,
            "license_number": license_number,
            "site_whatsapp_url": site_whatsapp_url,
            "ads_settings": ads_settings,
            "ads_tag": ads_tracking.tag_config(ads_settings),
            "ads_consent_regions": ads_tracking.CONSENT_REQUIRED_REGIONS,
            "current_lang": getattr(g, "lang", "en"),
            "t": translations.t,
        }

    with app.app_context():
        db.create_all()
        # Migración automática: agregar columna is_superadmin si falta (SQLite)
        try:
            db.session.execute(db.text("ALTER TABLE admins ADD COLUMN is_superadmin BOOLEAN DEFAULT 0"))
            db.session.commit()
        except Exception:
            pass
        # Migración: video opcional en servicios
        try:
            db.session.execute(db.text("ALTER TABLE services ADD COLUMN video_path VARCHAR(300)"))
            db.session.commit()
        except Exception:
            pass
        # Migración: métodos de trabajo por servicio
        try:
            db.session.execute(db.text("ALTER TABLE services ADD COLUMN work_methods TEXT"))
            db.session.commit()
        except Exception:
            pass
        # Migración: reseñas destacadas (carrusel)
        try:
            db.session.execute(db.text("ALTER TABLE reviews ADD COLUMN featured BOOLEAN DEFAULT 0"))
            db.session.commit()
        except Exception:
            pass
        # Migración: rotación de preview de certificaciones
        try:
            db.session.execute(db.text("ALTER TABLE certifications ADD COLUMN rotation INTEGER DEFAULT 0"))
            db.session.commit()
        except Exception:
            pass
        # Migración: posición en el carrusel del home (left/center/right)
        try:
            db.session.execute(db.text("ALTER TABLE certifications ADD COLUMN home_slot VARCHAR(20)"))
            db.session.commit()
        except Exception:
            pass
        # Migración: Brevo / SMTP login separado + BCC
        try:
            db.session.execute(db.text("ALTER TABLE email_settings ADD COLUMN smtp_username VARCHAR(200)"))
            db.session.commit()
        except Exception:
            pass
        try:
            db.session.execute(db.text("ALTER TABLE email_settings ADD COLUMN bcc_email VARCHAR(150)"))
            db.session.commit()
        except Exception:
            pass
        # Ciudades de cobertura: lista inicial (una sola vez)
        try:
            from coverage_data import seed_coverage_cities
            seed_coverage_cities()
        except Exception:
            db.session.rollback()
        # Migrar imagen única del hero a la galería (una sola vez)
        try:
            from models import ContentBlock, HeroSlide, AboutSlide, QuoteGlassCard, TrustCard
            # Admin CMS labels in English (visible in Site content panel)
            _block_labels_en = {
                "logo": "Logo",
                "hero": "Homepage (Hero)",
                "about": "About Us",
                "mission": "Mission",
                "vision": "Vision",
                "support": "24/7 Support",
                "why_us": "What Sets Us Apart",
                "site_info": "Contact Info (Header & Footer)",
                "socials": "Social Media (Footer)",
                "cotizacion": "Quote (Glass Cards)",
                "resenas": "Reviews (Stacked Cards)",
                "license": "License Number",
            }
            labels_changed = False
            for key, en_label in _block_labels_en.items():
                block = ContentBlock.query.filter_by(section_key=key).first()
                if block and block.label != en_label:
                    block.label = en_label
                    labels_changed = True
            if labels_changed:
                db.session.commit()

            # Seed default highlight cards (What sets us apart)
            if TrustCard.query.count() == 0:
                defaults = [
                    ("+30", "Years of Standing Seam warranty",
                     "Long-lasting protection with certified roof systems and real backing.", "shield"),
                    ("24/7", "Customer support",
                     "Continuous support for emergencies, maintenance and project follow-up.", "support"),
                    ("100%", "Professional installation",
                     "Specialized crews, flawless finishes and safety in every project.", "install"),
                    ("3", "Construction systems",
                     "Standing Seam, thermoacoustic panels and modules adapted to each project.", "systems"),
                ]
                for i, (metric, title, body, icon_key) in enumerate(defaults):
                    db.session.add(
                        TrustCard(
                            metric=metric,
                            title=title,
                            body=body,
                            icon_key=icon_key,
                            sort_order=i,
                            active=True,
                        )
                    )
                db.session.commit()

            if HeroSlide.query.count() == 0:
                hero = ContentBlock.query.filter_by(section_key="hero").first()
                if hero and hero.image_path:
                    db.session.add(
                        HeroSlide(
                            image_path=hero.image_path,
                            caption="Standing Seam · Panel 5G · Modules",
                            sort_order=0,
                            active=True,
                        )
                    )
                    db.session.commit()
            if AboutSlide.query.count() == 0:
                about = ContentBlock.query.filter_by(section_key="about").first()
                if about and about.image_path:
                    db.session.add(
                        AboutSlide(
                            image_path=about.image_path,
                            sort_order=0,
                            active=True,
                        )
                    )
                    db.session.commit()
            # Create social media block if it doesn't exist
            if not ContentBlock.query.filter_by(section_key="socials").first():
                db.session.add(
                    ContentBlock(
                        section_key="socials",
                        label="Social Media (Footer)",
                        eyebrow="",  # WhatsApp URL optional
                        title="",  # Facebook URL
                        body="",  # Instagram URL
                        extra="",  # TikTok URL
                        image_path=None,
                    )
                )
                db.session.commit()
            # Quote block (editable glass cards)
            if not ContentBlock.query.filter_by(section_key="cotizacion").first():
                db.session.add(
                    ContentBlock(
                        section_key="cotizacion",
                        label="Quote (Glass Cards)",
                        eyebrow="Quote",
                        title="Tell us about your project",
                        body="Give us the location, describe what you need and upload site photos.",
                        extra="No obligation · Quick response",
                        image_path=None,
                    )
                )
                db.session.commit()
            # Reviews block (editable stacked cards)
            if not ContentBlock.query.filter_by(section_key="resenas").first():
                db.session.add(
                    ContentBlock(
                        section_key="resenas",
                        label="Reviews (Stacked Cards)",
                        eyebrow="Reviews",
                        title="Our customers' experience",
                        body="Completed projects, real opinions. Share yours too.",
                        extra="",
                        image_path=None,
                    )
                )
                db.session.commit()
            # License number (footer + certifications page)
            if not ContentBlock.query.filter_by(section_key="license").first():
                db.session.add(
                    ContentBlock(
                        section_key="license",
                        label="License Number",
                        eyebrow="CA License",
                        title="",  # license number edited from admin Certifications
                        body="Licensed & insured roofing contractor.",
                        extra="",
                        image_path=None,
                    )
                )
                db.session.commit()
        except Exception:
            db.session.rollback()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
