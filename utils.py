import os
import uuid
from io import BytesIO
from werkzeug.utils import secure_filename
from flask import current_app

try:
    from PIL import Image, ImageOps
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

ROTATABLE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}


def _ext(filename):
    if not filename or "." not in filename:
        return None
    return filename.rsplit(".", 1)[1].lower()


def allowed_file(filename):
    ext = _ext(filename)
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def allowed_video(filename):
    ext = _ext(filename)
    return ext in current_app.config.get("ALLOWED_VIDEO_EXTENSIONS", set())


def allowed_pdf(filename):
    ext = _ext(filename)
    return ext in current_app.config.get("ALLOWED_PDF_EXTENSIONS", {"pdf"})


def ensure_external_url(url):
    """Make sure a social / external link opens off-site (avoid relative 404s).

    Values like ``facebook.com/page`` become ``https://facebook.com/page``.
    Empty / whitespace-only values stay empty.
    """
    if url is None:
        return ""
    value = str(url).strip()
    if not value:
        return ""
    lower = value.lower()
    if lower.startswith(("http://", "https://", "mailto:", "tel:")):
        return value
    if value.startswith("//"):
        return "https:" + value
    return "https://" + value


def phone_digits(value):
    """Keep only digits from a phone display string."""
    return "".join(c for c in str(value or "") if c.isdigit())


def whatsapp_url(phone=None, explicit_url=None, default_country="1"):
    """Build a wa.me link from an optional full URL or a phone number.

    Prefer ``explicit_url`` when set (admin Socials → WhatsApp). Otherwise
    strip the phone to digits; 10-digit numbers get ``default_country``
    prepended (US ``1`` by default).
    """
    explicit = (explicit_url or "").strip()
    if explicit:
        return ensure_external_url(explicit)
    digits = phone_digits(phone)
    if not digits:
        return ""
    if len(digits) == 10:
        digits = f"{default_country}{digits}"
    return f"https://wa.me/{digits}"


def _optimize_image(file_storage, original_ext, preserve_alpha=False):
    """
    Optimize uploaded image using Pillow.
    - Resize if width > 1600px (maintain aspect ratio)
    - Save as JPEG quality 82, or PNG/lossless WebP when transparency is present
    - preserve_alpha=True forces lossless PNG (logos)
    Returns (optimized_bytes, new_ext) or (None, None) on failure.
    """
    if not PIL_AVAILABLE:
        return None, None

    try:
        # Read file into memory
        file_storage.stream.seek(0)
        img_data = file_storage.stream.read()
        file_storage.stream.seek(0)

        img = Image.open(BytesIO(img_data))
        # Phones store portrait photos as landscape pixels + an EXIF orientation
        # flag; the flag is lost on re-encode, so bake the rotation into the pixels.
        img = ImageOps.exif_transpose(img)

        has_transparency = img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        )
        # Palette / LA must become RGBA or WebP/PNG drops the alpha channel
        if has_transparency and img.mode != "RGBA":
            img = img.convert("RGBA")

        # Resize if too wide (logos stay sharper with a lower cap still OK)
        max_width = 1200 if preserve_alpha else 1600
        if img.width > max_width:
            ratio = max_width / img.width
            new_height = int(img.height * ratio)
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

        orig_ext = (original_ext or "").lower()

        # Logos / alpha: keep real transparency (lossy WebP softens/kills edges)
        if preserve_alpha or has_transparency:
            output_ext = "png"
            if img.mode not in ("RGBA", "RGB"):
                img = img.convert("RGBA" if has_transparency or preserve_alpha else "RGB")
            save_kwargs = {"format": "PNG", "optimize": True}
        elif orig_ext == "webp":
            output_ext = "webp"
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            save_kwargs = {
                "format": "WEBP",
                "quality": 82,
                "method": 6,
                "lossless": False,
            }
        else:
            # Photos without transparency → JPEG
            output_ext = "jpg"
            if img.mode != "RGB":
                img = img.convert("RGB")
            save_kwargs = {"format": "JPEG", "quality": 82, "optimize": True}

        output = BytesIO()
        img.save(output, **save_kwargs)
        output.seek(0)
        return output.getvalue(), output_ext

    except Exception:
        # Any failure: return None to trigger fallback
        return None, None


def resolve_upload_path(rel_path):
    """Absolute path for a DB image path like ``uploads/content/x.jpg``.

    Returns None if the path escapes static/uploads or isn't a rotatable image.
    """
    if not rel_path or not isinstance(rel_path, str):
        return None
    rel_path = rel_path.strip().replace("\\", "/")
    if not rel_path.startswith("uploads/") or _ext(rel_path) not in ROTATABLE_EXTENSIONS:
        return None
    uploads_root = os.path.realpath(os.path.join(current_app.static_folder, "uploads"))
    full_path = os.path.realpath(os.path.join(current_app.static_folder, rel_path))
    if not full_path.startswith(uploads_root + os.sep) or not os.path.isfile(full_path):
        return None
    return full_path


def rotate_saved_image(rel_path, direction):
    """Rotate an uploaded image in place by 90°. direction: "left" or "right".

    Returns (ok: bool, message: str).
    """
    if not PIL_AVAILABLE:
        return False, "Image rotation is not available (Pillow is not installed)."
    if direction not in ("left", "right"):
        return False, "Invalid rotation direction."
    full_path = resolve_upload_path(rel_path)
    if not full_path:
        return False, "Image not found."

    ext = _ext(full_path)
    try:
        with Image.open(full_path) as img:
            if getattr(img, "is_animated", False):
                return False, "Animated GIFs cannot be rotated."
            img.load()
            img = ImageOps.exif_transpose(img)
            # Pillow rotates counter-clockwise for positive angles
            rotated = img.rotate(90 if direction == "left" else -90, expand=True)

        out = BytesIO()
        if ext in ("jpg", "jpeg"):
            if rotated.mode != "RGB":
                rotated = rotated.convert("RGB")
            rotated.save(out, format="JPEG", quality=90, optimize=True)
        elif ext == "webp":
            if rotated.mode in ("RGBA", "LA") or (
                rotated.mode == "P" and "transparency" in getattr(rotated, "info", {})
            ):
                if rotated.mode != "RGBA":
                    rotated = rotated.convert("RGBA")
                rotated.save(out, format="WEBP", lossless=True, method=6)
            else:
                if rotated.mode not in ("RGB", "RGBA"):
                    rotated = rotated.convert("RGB")
                rotated.save(out, format="WEBP", quality=90, method=6)
        elif ext == "png":
            if rotated.mode in ("LA", "P"):
                rotated = rotated.convert("RGBA")
            rotated.save(out, format="PNG", optimize=True)
        else:
            rotated.save(out, format="GIF")

        tmp_path = full_path + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(out.getvalue())
        os.replace(tmp_path, full_path)
        return True, "Image rotated."
    except Exception as e:
        return False, f"Could not rotate the image: {e}"


def save_upload(file_storage, subfolder, media="image"):
    """Save an uploaded file to static/uploads/<subfolder> with a unique name.

    media: "image" (default), "logo" (lossless alpha), "video", or "pdf"
    Returns the relative path (from /static/) to store in the DB, or None.
    """
    if not file_storage or file_storage.filename == "":
        return None

    if media == "video":
        if not allowed_video(file_storage.filename):
            return None
    elif media == "pdf":
        if not allowed_pdf(file_storage.filename):
            return None
    elif not allowed_file(file_storage.filename):
        return None

    original_ext = _ext(file_storage.filename)
    filename = f"{uuid.uuid4().hex}"

    if subfolder == "content":
        folder = current_app.config["UPLOAD_FOLDER_CONTENT"]
        rel_prefix = "uploads/content/"
    elif subfolder == "certs":
        folder = current_app.config["UPLOAD_FOLDER_CERTS"]
        rel_prefix = "uploads/certs/"
    else:
        folder = current_app.config["UPLOAD_FOLDER_QUOTES"]
        rel_prefix = "uploads/quotes/"

    os.makedirs(folder, exist_ok=True)

    # Try to optimize if it's an image and PIL is available
    if media in ("image", "logo") and PIL_AVAILABLE:
        optimized_bytes, new_ext = _optimize_image(
            file_storage,
            original_ext,
            preserve_alpha=(media == "logo"),
        )
        if optimized_bytes is not None and new_ext is not None:
            filename = f"{filename}.{new_ext}"
            filepath = os.path.join(folder, filename)
            with open(filepath, "wb") as f:
                f.write(optimized_bytes)
            return f"{rel_prefix}{filename}"

    # Fallback: save original file unchanged
    filename = f"{filename}.{original_ext}"
    filepath = os.path.join(folder, filename)
    file_storage.save(filepath)
    return f"{rel_prefix}{filename}"
