from datetime import datetime, timezone
from pathlib import Path
import secrets
import string

from reportlab.lib.colors import HexColor
import numpy as np
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.certificates.logo_shape import LOGO_POLYGONS


PAGE_WIDTH = 842
PAGE_HEIGHT = 536
# GAMKERS theme: dark background, brand green accents, light text.
BACKGROUND = HexColor("#070907")
GLOW = HexColor("#0E2E18")
GREEN = HexColor("#22C55E")
GREEN_SOFT = HexColor("#4ADE80")
TEXT = HexColor("#FFFFFF")
MUTED = HexColor("#9AA79D")
LINE = HexColor("#1E3A27")

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONTS = {"regular": "Helvetica", "semibold": "Helvetica-Bold", "bold": "Helvetica-Bold"}


def _register_fonts():
    """Use the bundled Inter TTFs (subset-embedded); fall back to Helvetica."""
    if FONTS["regular"] == "Inter-Regular":
        return
    try:
        for key, name in (
            ("regular", "Inter-Regular"),
            ("semibold", "Inter-SemiBold"),
            ("bold", "Inter-ExtraBold"),
        ):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f"{name}.ttf")))
            FONTS[key] = name
    except Exception:
        FONTS.update(regular="Helvetica", semibold="Helvetica-Bold", bold="Helvetica-Bold")


def render_description(description, name, college_name, certificate_number, date):
    replacements = {
        "{name}": name,
        "{college_name}": college_name,
        "{certificate_number}": certificate_number,
        "{date}": date,
    }
    for variable, value in replacements.items():
        description = description.replace(variable, value)
    return description


def generate_certificate_number():
    """Return a non-sequential, human-readable public certificate number."""
    year = datetime.now(timezone.utc).year
    alphabet = string.ascii_uppercase + string.digits
    random_code = "".join(secrets.choice(alphabet) for _ in range(8))
    return f"CERT-{year}-{random_code}"


def generate_public_token():
    return secrets.token_urlsafe(32)


def fit_font_size(text, font_name, max_size, max_width, min_size=14):
    size = max_size
    while size > min_size and stringWidth(text, font_name, size) > max_width:
        size -= 1
    return size


def wrap_text(text, font_name, font_size, max_width):
    lines = []
    for paragraph in text.splitlines() or [""]:
        current_line = ""
        for word in paragraph.split():
            if stringWidth(word, font_name, font_size) > max_width:
                if current_line:
                    lines.append(current_line)
                    current_line = ""
                chunk = ""
                for character in word:
                    if chunk and stringWidth(
                        chunk + character, font_name, font_size
                    ) > max_width:
                        lines.append(chunk)
                        chunk = character
                    else:
                        chunk += character
                current_line = chunk
                continue
            test_line = f"{current_line} {word}".strip()
            if stringWidth(test_line, font_name, font_size) <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word
        if current_line:
            lines.append(current_line)
    return lines


def draw_logo(pdf, x, y, size, color, alpha=1.0):
    """Draw the GAMKERS logo as vector paths (keeps the PDF free of raster images)."""
    pdf.saveState()
    pdf.setFillColor(color)
    pdf.setFillAlpha(alpha)
    for polygon in LOGO_POLYGONS:
        path = pdf.beginPath()
        first_x, first_y = polygon[0]
        path.moveTo(x + first_x * size, y + first_y * size)
        for point_x, point_y in polygon[1:]:
            path.lineTo(x + point_x * size, y + point_y * size)
        path.close()
        pdf.drawPath(path, fill=1, stroke=0)
    pdf.restoreState()


def draw_spaced(pdf, text, x, y, font, size, spacing, align="left"):
    """Draw letter-spaced text; x is the left edge, centre or right edge per align."""
    width = stringWidth(text, font, size) + spacing * max(len(text) - 1, 0)
    if align == "center":
        x -= width / 2
    elif align == "right":
        x -= width
    # save/restore so the character spacing does not leak into later text
    pdf.saveState()
    text_object = pdf.beginText()
    text_object.setTextOrigin(x, y)
    text_object.setFont(font, size)
    text_object.setCharSpace(spacing)
    text_object.textOut(text)
    pdf.drawText(text_object)
    pdf.restoreState()
    return width


LOGO_STRIP_BOTTOM = 122
LOGO_STRIP_HEIGHT = 44


def adapt_logo_for_dark(image):
    """Adjust a logo made for white paper so it reads on the dark certificate.

    White background connected to the edges becomes transparent (white inside a
    badge stays). Very dark ink, such as black or navy wordmarks, is blended
    towards white, keeping a hint of its colour; brighter colours are unchanged.
    """
    image = image.convert("RGBA")
    rgba = np.array(image, dtype=np.int16)
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    white = (rgb.min(axis=2) > 232) & (alpha > 0)
    # copy(): an image made from an array shares its read-only buffer, so fills would be lost
    mask = Image.fromarray(np.where(white, 255, 0).astype(np.uint8)).copy()
    for x, y in _border_points(mask.width, mask.height):
        if mask.getpixel((x, y)) == 255:
            ImageDraw.floodfill(mask, (x, y), 128)
    background = np.array(mask) == 128
    luminance = rgb @ np.array([299, 587, 114]) // 1000
    dark = (luminance < 85) & (alpha > 0) & ~background
    rgb[dark] = rgb[dark] * 3 // 10 + 178
    alpha[background] = 0
    rgba[..., :3], rgba[..., 3] = rgb, alpha
    return Image.fromarray(rgba.astype(np.uint8), "RGBA")


def _border_points(width, height):
    for x in range(width):
        yield x, 0
        yield x, height - 1
    for y in range(height):
        yield 0, y
        yield width - 1, y


def _fit_image(pdf, path, x, y, box_w, box_h, align="center"):
    """Draw an image scaled to fit the box; returns the drawn width."""
    image = ImageReader(str(path))
    width, height = image.getSize()
    scale = min(box_w / width, box_h / height)
    draw_w, draw_h = width * scale, height * scale
    left = x + (box_w - draw_w) / 2 if align == "center" else x
    pdf.drawImage(image, left, y + (box_h - draw_h) / 2, draw_w, draw_h, mask="auto")
    return draw_w


def _header_partners(pdf, partners, start_x, semibold, bold):
    """Organiser / venue blocks after the GAMKERS wordmark: divider, logo, caption, name."""
    x = start_x
    limit = PAGE_WIDTH - 58
    for partner in partners:
        pdf.setStrokeColor(LINE)
        pdf.setLineWidth(1)
        pdf.line(x, 446, x, 482)
        x += 16
        logo_w = _fit_image(pdf, partner["path"], x, 446, 36, 36, align="left")
        text_x = x + logo_w + 9
        room = max(limit - text_x, 40)
        name = partner.get("name") or ""
        caption = (partner.get("caption") or "").upper()
        name_size = fit_font_size(name, bold, 11, room, min_size=6)
        caption_size = fit_font_size(caption, semibold, 6.5, room, min_size=4)
        pdf.setFillColor(GREEN)
        caption_w = draw_spaced(pdf, caption, text_x, 472, semibold, caption_size, 1.1)
        pdf.setFillColor(TEXT)
        pdf.setFont(bold, name_size)
        pdf.drawString(text_x, 455, name)
        x = text_x + max(caption_w, stringWidth(name, bold, name_size)) + 16


def _logo_sections(pdf, sections, semibold):
    """Labelled logo groups (e.g. event sponsors, community partners).

    Each section gets width in proportion to its logo count, split by a thin rule.
    """
    sections = [section for section in sections if section["paths"]]
    left, right = 58, PAGE_WIDTH - 58
    gap = 18
    usable = right - left - 16 - gap * (len(sections) - 1)
    total = sum(len(section["paths"]) for section in sections)
    x = left + 8
    for index, section in enumerate(sections):
        width = usable * len(section["paths"]) / total
        pdf.setFillColor(GREEN)
        draw_spaced(pdf, (section.get("label") or "").upper(), x, LOGO_STRIP_BOTTOM + LOGO_STRIP_HEIGHT + 7, semibold, 6, 1.4)
        slot = width / len(section["paths"])
        for number, path in enumerate(section["paths"]):
            _fit_image(pdf, path, x + number * slot + 3, LOGO_STRIP_BOTTOM + 6, slot - 6, LOGO_STRIP_HEIGHT - 12)
        x += width
        if index < len(sections) - 1:
            pdf.setStrokeColor(LINE)
            pdf.setLineWidth(0.8)
            pdf.line(x + gap / 2, LOGO_STRIP_BOTTOM + 8, x + gap / 2, LOGO_STRIP_BOTTOM + LOGO_STRIP_HEIGHT - 8)
            x += gap


def _corner_brackets(pdf, inset, length):
    left, right = inset, PAGE_WIDTH - inset
    bottom, top = inset, PAGE_HEIGHT - inset
    pdf.setStrokeColor(GREEN)
    pdf.setLineWidth(1.6)
    for corner_x, corner_y, dx, dy in (
        (left, top, 1, -1),
        (right, top, -1, -1),
        (left, bottom, 1, 1),
        (right, bottom, -1, 1),
    ):
        pdf.line(corner_x, corner_y, corner_x + dx * length, corner_y)
        pdf.line(corner_x, corner_y, corner_x, corner_y + dy * length)


def generate_pdf(
    title,
    description,
    name,
    college_name,
    certificate_number,
    output_path,
    issue_date=None,
    verify_url=None,
    partners=None,
):
    """Draw one certificate. partners: {"header": [{path, caption, name}],
    "sections": [{label, paths}]} adds labelled partner logos; None leaves them out."""
    partners = partners or {}
    header_partners = partners.get("header") or []
    sections = [section for section in partners.get("sections") or [] if section.get("paths")]
    _register_fonts()
    regular, semibold, bold = FONTS["regular"], FONTS["semibold"], FONTS["bold"]
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output_path), pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    pdf.setTitle(f"{title} — {name}")
    pdf.setAuthor("GAMKERS")
    pdf.setSubject(f"Certificate {certificate_number}")
    center_x = PAGE_WIDTH / 2
    content_width = PAGE_WIDTH - 240
    issue_date = issue_date or datetime.now(timezone.utc).strftime("%d %B %Y")

    # Background: dark page, soft green glow from the top, faint logo watermark.
    pdf.setFillColor(BACKGROUND)
    pdf.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, fill=1, stroke=0)
    pdf.saveState()
    clip = pdf.beginPath()
    clip.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT)
    pdf.clipPath(clip, stroke=0, fill=0)
    pdf.radialGradient(center_x, PAGE_HEIGHT + 60, 560, (GLOW, BACKGROUND), extend=True)
    pdf.restoreState()
    draw_logo(pdf, PAGE_WIDTH - 330, 60, 360, GREEN, alpha=0.05)

    # Frame: thin outer rule plus green corner brackets.
    pdf.setStrokeColor(LINE)
    pdf.setLineWidth(0.8)
    pdf.rect(16, 16, PAGE_WIDTH - 32, PAGE_HEIGHT - 32, fill=0, stroke=1)
    _corner_brackets(pdf, 24, 34)

    # Header: logo + wordmark (left), certificate number (right).
    draw_logo(pdf, 58, 444, 44, GREEN)
    pdf.setFillColor(TEXT)
    draw_spaced(pdf, "GAMKERS", 114, 471, bold, 18, 2.4)
    pdf.setFillColor(GREEN)
    tagline_w = draw_spaced(pdf, "CYBERSECURITY & TECHNOLOGY COMMUNITY", 115, 455, semibold, 6.5, 1.3)
    if header_partners:
        # Partners take the header's right side; the number moves to the footer.
        _header_partners(pdf, header_partners, 115 + tagline_w + 18, semibold, bold)
    else:
        pdf.setFillColor(MUTED)
        draw_spaced(pdf, "CERTIFICATE NO.", PAGE_WIDTH - 58, 471, semibold, 6.5, 1.3, align="right")
        pdf.setFillColor(TEXT)
        draw_spaced(pdf, certificate_number, PAGE_WIDTH - 58, 455, semibold, 10, 0.6, align="right")

    # Eyebrow with rules either side.
    pdf.setFillColor(GREEN)
    eyebrow_width = draw_spaced(pdf, "CERTIFICATE", center_x, 394, semibold, 9, 3.2, align="center")
    pdf.setStrokeColor(GREEN)
    pdf.setLineWidth(1)
    pdf.line(center_x - eyebrow_width / 2 - 44, 397, center_x - eyebrow_width / 2 - 14, 397)
    pdf.line(center_x + eyebrow_width / 2 + 14, 397, center_x + eyebrow_width / 2 + 44, 397)

    title_size = fit_font_size(title, bold, 26, content_width, min_size=12)
    pdf.setFillColor(TEXT)
    pdf.setFont(bold, title_size)
    pdf.drawCentredString(center_x, 360, title)

    pdf.setFillColor(MUTED)
    draw_spaced(pdf, "THIS CERTIFICATE IS PROUDLY PRESENTED TO", center_x, 324, semibold, 8, 1.8, align="center")

    name_size = fit_font_size(name, bold, 40, content_width, min_size=16)
    pdf.setFillColor(TEXT)
    pdf.setFont(bold, name_size)
    pdf.drawCentredString(center_x, 280, name)
    name_width = min(stringWidth(name, bold, name_size) + 50, content_width)
    pdf.setStrokeColor(GREEN)
    pdf.setLineWidth(2)
    pdf.line(center_x - name_width / 2, 266, center_x + name_width / 2, 266)

    college_size = fit_font_size(college_name, semibold, 11, content_width, min_size=8)
    pdf.setFillColor(GREEN_SOFT)
    pdf.setFont(semibold, college_size)
    pdf.drawCentredString(center_x, 244, college_name)

    rendered_description = render_description(
        description, name, college_name, certificate_number, issue_date
    )
    # With partner logos below, the description keeps to two lines above them;
    # longer text is set smaller so it still fits.
    max_lines = 2 if sections else 3
    for description_size in (10, 9.5, 9, 8.5, 8):
        lines = wrap_text(rendered_description, regular, description_size, content_width)
        if len(lines) <= max_lines:
            break
    pdf.setFillColor(MUTED)
    pdf.setFont(regular, description_size)
    description_y = 216
    for line in lines[:max_lines]:
        pdf.drawCentredString(center_x, description_y, line)
        description_y -= description_size + 4.5

    if sections:
        _logo_sections(pdf, sections, semibold)

    # Footer: date issued | issued by GAMKERS | verification.
    pdf.setStrokeColor(LINE)
    pdf.setLineWidth(0.8)
    pdf.line(58, 112, PAGE_WIDTH - 58, 112)

    pdf.setFillColor(MUTED)
    draw_spaced(pdf, "DATE ISSUED", 62, 86, semibold, 6.5, 1.3)
    pdf.setFillColor(TEXT)
    pdf.setFont(semibold, 10.5)
    pdf.drawString(62, 69, issue_date)
    if header_partners:
        pdf.setFillColor(MUTED)
        draw_spaced(pdf, "CERTIFICATE NO.", 210, 86, semibold, 6.5, 1.3)
        pdf.setFillColor(TEXT)
        pdf.setFont(semibold, 10.5)
        pdf.drawString(210, 69, certificate_number)

    pdf.setFillColor(MUTED)
    draw_spaced(pdf, "ISSUED BY", center_x, 86, semibold, 6.5, 1.3, align="center")
    draw_logo(pdf, center_x - 50, 64, 16, GREEN)
    pdf.setFillColor(TEXT)
    draw_spaced(pdf, "GAMKERS", center_x - 28, 68, bold, 12, 1.6)
    pdf.setFillColor(MUTED)
    pdf.setFont(regular, 7)
    pdf.drawCentredString(center_x, 52, "Learn. Build. Share. Grow.")

    pdf.setFillColor(MUTED)
    draw_spaced(pdf, "VERIFY THIS CERTIFICATE", PAGE_WIDTH - 62, 86, semibold, 6.5, 1.3, align="right")
    verify_text = (verify_url or "").split("://", 1)[-1] or certificate_number
    verify_size = fit_font_size(verify_text, semibold, 8.5, 230, min_size=6)
    pdf.setFillColor(GREEN_SOFT)
    pdf.setFont(semibold, verify_size)
    pdf.drawRightString(PAGE_WIDTH - 62, 69, verify_text)
    if verify_url:
        pdf.linkURL(verify_url, (PAGE_WIDTH - 62 - 230, 62, PAGE_WIDTH - 62, 80), relative=0)
    pdf.save()
