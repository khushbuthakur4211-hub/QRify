"""QRify - Multi-purpose QR code generator (Flask backend)."""
import base64, io, json, os, re, uuid
from urllib.parse import urlparse

import qrcode
from flask import (Flask, abort, jsonify, render_template, request,
                   send_from_directory, url_for)
from PIL import Image, UnidentifiedImageError
from qrcode.constants import (ERROR_CORRECT_H, ERROR_CORRECT_L,
                              ERROR_CORRECT_M, ERROR_CORRECT_Q)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
GEN_DIR = os.path.join(BASE_DIR, "static", "generated")
ALLOWED_EXT = {"jpg", "jpeg", "png", "webp"}
EC_LEVELS = {"L": ERROR_CORRECT_L, "M": ERROR_CORRECT_M,
             "Q": ERROR_CORRECT_Q, "H": ERROR_CORRECT_H}
MAX_TEXT = 1500           # keeps the QR code scannable
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
NAME_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|svg|json)$")
IMG_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|jpeg|png|webp)$")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024   # 6 MB per request
for d in (UPLOAD_DIR, GEN_DIR):
    os.makedirs(d, exist_ok=True)


class InputError(Exception):
    """Raised for invalid user input; message is shown to the user."""


# ----------------------------------------------------------------- helpers
def luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def read_options():
    """Validate customisation options from the submitted form."""
    fg = request.form.get("fg", "#000000")
    bg = request.form.get("bg", "#ffffff")
    if not (HEX_RE.match(fg) and HEX_RE.match(bg)):
        raise InputError("Invalid colour value.")
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    if (hi + 0.05) / (lo + 0.05) < 3 or luminance(fg) > luminance(bg):
        raise InputError("Foreground must be darker than the background "
                         "with enough contrast to stay scannable.")
    try:
        size = int(request.form.get("size", 400))
    except ValueError:
        raise InputError("Invalid size.")
    ec = request.form.get("ec", "M").upper()
    if ec not in EC_LEVELS:
        raise InputError("Invalid error correction level.")
    return fg, bg, max(200, min(size, 1000)), ec


def read_logo():
    """Return a validated logo as a PIL image, or None."""
    f = request.files.get("logo")
    if not f or not f.filename:
        return None
    if f.filename.rsplit(".", 1)[-1].lower() not in ALLOWED_EXT:
        raise InputError("Logo must be JPG, PNG or WEBP.")
    try:
        return Image.open(f.stream).convert("RGBA")
    except (UnidentifiedImageError, OSError):
        raise InputError("The logo file is not a valid image.")


def make_qr(data, fg, bg, size, ec, logo):
    """Build the QR in PNG, JPG and SVG. Returns the shared unique id."""
    if logo:
        ec = "H"      # a logo hides modules, so use maximum redundancy
    qr = qrcode.QRCode(error_correction=EC_LEVELS[ec], border=4, box_size=10)
    try:
        qr.add_data(data)
        qr.make(fit=True)
    except Exception:
        raise InputError("Content is too long to fit in a QR code.")

    img = qr.make_image(fill_color=fg, back_color=bg).convert("RGBA")
    img = img.resize((size, size), Image.NEAREST)
    logo_b64 = None
    if logo:
        side = size // 5      # ~4% of the area: safe for level H
        lg = logo.resize((side, side), Image.LANCZOS)
        pad = max(4, side // 10)
        plate = Image.new("RGBA", (side + 2 * pad,) * 2, bg)
        pos = ((size - plate.width) // 2,) * 2
        img.paste(plate, pos)
        img.paste(lg, (pos[0] + pad, pos[1] + pad), lg)
        buf = io.BytesIO()
        lg.save(buf, "PNG")
        logo_b64 = base64.b64encode(buf.getvalue()).decode()

    uid = uuid.uuid4().hex
    img.convert("RGB").save(os.path.join(GEN_DIR, uid + ".png"))
    img.convert("RGB").save(os.path.join(GEN_DIR, uid + ".jpg"), quality=95)

    # SVG built from the module matrix (vector, crisp at any size)
    m = qr.get_matrix()
    n = len(m)
    rects = "".join(f'<rect x="{x}" y="{y}" width="1" height="1"/>'
                    for y, row in enumerate(m) for x, v in enumerate(row) if v)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'xmlns:xlink="http://www.w3.org/1999/xlink" width="{size}" '
           f'height="{size}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
           f'<rect width="{n}" height="{n}" fill="{bg}"/><g fill="{fg}">{rects}</g>')
    if logo_b64:
        s = n / 5
        o = (n - s) / 2
        svg += (f'<rect x="{o - .5}" y="{o - .5}" width="{s + 1}" height="{s + 1}" '
                f'fill="{bg}"/><image x="{o}" y="{o}" width="{s}" height="{s}" '
                f'xlink:href="data:image/png;base64,{logo_b64}"/>')
    with open(os.path.join(GEN_DIR, uid + ".svg"), "w", encoding="utf-8") as fh:
        fh.write(svg + "</svg>")
    return uid


def respond(uid, kind, content, extra=None):
    """Save metadata and build the JSON payload for the frontend."""
    meta = {"id": uid, "kind": kind, "content": content, **(extra or {})}
    with open(os.path.join(GEN_DIR, uid + ".json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)
    meta.update({
        "png": url_for("static", filename=f"generated/{uid}.png"),
        "downloads": {e: url_for("download", filename=f"{uid}.{e}")
                      for e in ("png", "jpg", "svg")},
        "result_url": url_for("result", uid=uid),
    })
    return jsonify(meta)


@app.errorhandler(InputError)
def handle_input_error(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="File too large. Maximum upload size is 6 MB."), 413


@app.errorhandler(Exception)
def handle_unexpected(e):
    code = getattr(e, "code", 500)
    if code == 500:
        app.logger.exception(e)
    if request.path.startswith("/generate"):
        return jsonify(error="Something went wrong. Please try again."), code
    return (render_template("result.html", meta=None), code) if code == 404 else (str(e), code)


# ------------------------------------------------------------------ routes
@app.route("/")
def index():
    return render_template("index.html")


@app.post("/generate/text")
def generate_text():
    text = request.form.get("text", "").strip()
    if not text:
        raise InputError("Please enter some text.")
    if len(text) > MAX_TEXT:
        raise InputError(f"Text is too long (max {MAX_TEXT} characters).")
    return respond(make_qr(text, *read_options(), read_logo()), "text", text)


@app.post("/generate/url")
def generate_url():
    link = request.form.get("url", "").strip()
    if not link:
        raise InputError("Please enter a URL.")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", link):
        link = "https://" + link
    p = urlparse(link)
    if p.scheme not in ("http", "https") or "." not in (p.hostname or "") \
            or " " in link or len(link) > MAX_TEXT:
        raise InputError("Please enter a valid http(s) URL, e.g. https://example.com")
    return respond(make_qr(link, *read_options(), read_logo()), "url", link)


@app.post("/generate/image")
def generate_image():
    f = request.files.get("image")
    if not f or not f.filename:
        raise InputError("Please choose an image to upload.")
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_EXT:
        raise InputError("Unsupported format. Use JPG, JPEG, PNG or WEBP.")
    try:   # verify it really is an image, then re-save under a safe name
        img = Image.open(f.stream)
        img.verify()
        f.stream.seek(0)
        img = Image.open(f.stream)
        w, h = img.size
        name = f"{uuid.uuid4().hex}.{'jpg' if ext == 'jpeg' else ext}"
        img.save(os.path.join(UPLOAD_DIR, name),
                 **({"quality": 90} if ext in ("jpg", "jpeg") else {}))
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise InputError("The file is not a valid image.")
    link = request.host_url.rstrip("/") + url_for("uploaded_file", filename=name)
    local = request.host.split(":")[0] in ("127.0.0.1", "localhost")
    return respond(make_qr(link, *read_options(), read_logo()), "image", link, {
        "image_url": url_for("uploaded_file", filename=name),
        "image_info": f"{w}×{h}px · {ext.upper()}",
        "local_warning": local,
    })


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    if not IMG_RE.match(filename):
        abort(404)
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/download/<filename>")
def download(filename):
    if not NAME_RE.match(filename) or filename.endswith(".json"):
        abort(404)
    return send_from_directory(GEN_DIR, filename, as_attachment=True,
                               download_name="qrify-" + filename[:8] + "." + filename.rsplit(".", 1)[1])


@app.route("/result/<uid>")
def result(uid):
    if not re.match(r"^[a-f0-9]{32}$", uid):
        abort(404)
    path = os.path.join(GEN_DIR, uid + ".json")
    if not os.path.exists(path):
        abort(404)
    with open(path, encoding="utf-8") as f:
        return render_template("result.html", meta=json.load(f))


if __name__ == "__main__":
    app.run(debug=True)
