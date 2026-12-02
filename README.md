# SignSentry — QR Payment Sign Security & Tamper Detection System

> **"Protect Every Scan. Detect Every Change."**

SignSentry is a local-first web application built with Flask and OpenCV that helps business owners detect suspicious physical or digital alterations to their payment QR signs. Owners register a reference photograph of their entire genuine payment sign (including surrounding logos, merchant name, borders, and QR code) and later photograph the sign again to detect QR swaps, visual pattern changes, sticker overlays, or partial occlusion.

> **Important Security Notice:** SignSentry does not guarantee physical authenticity or prevent all fraud. It detects suspicious visual and payload changes compared against a previously registered reference photograph.

---

## Technology Stack

- **Backend:** Python, Flask, Flask-Login, Flask-SQLAlchemy, Flask-WTF (CSRF), Werkzeug
- **Computer Vision:** OpenCV (`QRCodeDetector`, ORB, BFMatcher, RANSAC Homography, `warpPerspective`, CLAHE, Canny), NumPy, scikit-image (SSIM)
- **Database:** SQLite via SQLAlchemy
- **Frontend:** HTML5, custom dark-security CSS3, JavaScript (`getUserMedia` camera capture + file upload fallback)

---

## Project Structure

```text
SignSentry/
├── app.py                      # Flask application factory & error handlers
├── config.py                   # Security, upload, and SQLite configuration
├── models.py                   # User, RegisteredSign, ScanRecord models
├── auth.py                     # Signup, login, logout, account settings
├── utils.py                    # Image validation, EXIF normalization, safe paths
├── computer_vision/
│   ├── qr_detection.py         # OpenCV QRCodeDetector (single & multi-QR)
│   ├── image_quality.py        # Resolution, Laplacian blur, exposure, framing checks
│   ├── perspective.py          # Perspective warping & valid-pixel masking
│   ├── alignment.py            # Surrounding-area ORB + RANSAC homography alignment
│   ├── comparison.py           # CLAHE lighting normalization, SSIM, multi-scale & edge diff
│   ├── tamper_detection.py     # Sticker/occlusion analysis & 3-class classification
│   ├── visualization.py        # Difference heatmap & color-coded annotated output
│   └── pipeline.py             # End-to-end 8-stage CV orchestrator
├── routes/
│   ├── dashboard.py            # Overview dashboard & authenticated /media/<path>
│   ├── registration.py         # Register, list, rename, delete signs, multi-QR selection
│   ├── verification.py         # Scan UI, /api/verify, and detailed comparison report
│   └── history.py              # Filterable scan history & security reports
├── templates/                  # Responsive dark security Jinja2 templates
├── static/
│   ├── css/style.css
│   └── js/
│       ├── camera.js
│       └── verify.js
├── uploads/                    # Local-only storage (reference, scans, results)
├── tests/
│   └── test_signsentry.py      # Automated CV & Flask integration tests
├── requirements.txt
└── README.md
```

---

## Installation & Running Locally (Windows PowerShell)

1. Navigate to the project folder:
   ```powershell
   cd C:\Users\bb\.gemini\antigravity\scratch\SignSentry
   ```

2. Create and activate the virtual environment (already created if set up):
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

4. Run the application:
   ```powershell
   python app.py
   ```

5. Open in your browser:
   ```text
   http://127.0.0.1:5000
   ```

*(Note: On mobile devices, `getUserMedia()` camera access requires `localhost` or HTTPS.)*

---

## Running Automated Tests

Run the pytest suite covering the 5 core CV scenarios (original match, swapped QR sticker, partially covered sign, angled perspective, lighting variation), quality rejections, multi-QR detection, and user data isolation:

```powershell
.\venv\Scripts\python.exe -m pytest -v
```

---

## Known Technical Limitations

1. **Camera Resolution & Physical Detail:** SignSentry can only detect changes that are resolved in the captured photograph. Microscopic print alterations or very subtle color shifts lost to camera compression cannot be reliably detected.
2. **Featureless Backgrounds:** ORB feature alignment relies on visual landmarks (logos, text, borders) around the QR code. If a QR sticker is mounted on a completely blank surface with no surrounding printed features, alignment falls back to QR corner geometry, which reduces sensitivity to small shifts outside the QR.
3. **Sticker Edge Detection:** The sticker/overlay analyzer looks for new edge boundaries and texture discontinuities around the QR perimeter. Perfectly flush, borderless transparent overlays or identical-color matte stickers may not trigger the boundary detector alone (though QR payload or pattern changes will still be caught).
4. **Extreme Glare or Motion Blur:** Severe specular reflections or motion blur trigger `RETAKE PHOTO` rather than attempting a low-confidence comparison.
