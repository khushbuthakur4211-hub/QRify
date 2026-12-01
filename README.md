# QRify – Multi-Purpose QR Code Generator

Turn text, links and images into customised QR codes. Built with Flask, `qrcode` and Pillow.

## Install & run
```bash
cd QRify
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Features
- Text, Link (validated) and Image modes in tabs
- Foreground/background colour, size (200–1000 px), error correction, optional centre logo
- Preview panel, success toast, regenerate, reset, copy content
- Download PNG, JPG and SVG (SVG includes the logo when one is used)

## Notes
- **Scannability:** the generator rejects low-contrast or inverted colours, and adding a logo forces error correction level H.
- **Image mode:** the image is uploaded and re-saved under a random name; the QR code contains its URL (`/uploads/<name>`). On a local server (`127.0.0.1`) only your own machine can open it. To scan from a phone on the same Wi-Fi, run `flask run --host 0.0.0.0` and browse the site via your computer's LAN IP. Public scanning requires deploying to a public server.
- **Security:** user filenames are never used; uploads are verified with Pillow; downloads accept only generated-name patterns; upload limit is 6 MB.
- For production, run behind gunicorn and set `debug=False`.

## Structure
```
app.py  requirements.txt  README.md
static/{css/style.css, js/script.js, images, uploads, generated}
templates/{index.html, result.html}
```

Developed by Chinmay Kumar Jena
