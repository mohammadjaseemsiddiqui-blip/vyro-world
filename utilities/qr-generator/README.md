# QR Code Generator (free utility)
- What it does: turns any text/URL into a QR code image.
- How: client-side page; the QR image is drawn by the free public `api.qrserver.com` image service (no key, no account). Your text is sent to that service only to render the image; nothing is stored by this site.
- Test (6 Dec 2026): `curl api.qrserver.com/v1/create-qr-code/?size=200x200&data=hello` → HTTP 200. Page tested in a browser-equivalent check: Generate button builds the correct image URL (see `../TEST-NOTES.md`).
- Requires internet for the image. No server, no keys, $0.
